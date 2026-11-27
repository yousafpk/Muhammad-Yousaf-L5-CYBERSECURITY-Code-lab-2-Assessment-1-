"""
Student Manager
===============
A Tkinter desktop application for viewing and managing student marks.

The application opens on a welcome screen. No student data is displayed
until the user chooses an option from the sidebar. Adding, deleting and
updating records saves the changes straight back to the marks file.

Data file format (studentMarks.txt):
    Line 1      : number of students in the class
    Other lines : code,name,coursework1,coursework2,coursework3,exam
                  e.g.  8439,Jake Hobbs,10,11,10,43

Marking scheme:
    3 coursework marks (each out of 20)  -> 60 marks
    1 examination mark (out of 100)      -> 100 marks
    Overall percentage = (coursework + exam) / 160 * 100

Grades:  A 70%+ | B 60-69% | C 50-59% | D 40-49% | F under 40%

Run:  python student_manager.py
"""

# Allow modern type hints
from __future__ import annotations

# Tkinter is the GUI library
import tkinter as tk
# Creates simple data classes
from dataclasses import dataclass
# Work with file paths
from pathlib import Path
# File chooser, pop-up boxes and themed widgets
from tkinter import filedialog, messagebox, ttk

# --------------------------------------------------------------------------
# Constants
# --------------------------------------------------------------------------
# Window title and data file name
APP_TITLE = "Student Manager"
DATA_FILENAME = "studentMarks.txt"

# Marking scheme
COURSEWORK_COUNT = 3
COURSEWORK_MAX_EACH = 20
EXAM_MAX = 100
COURSEWORK_MAX = COURSEWORK_COUNT * COURSEWORK_MAX_EACH
TOTAL_MAX = COURSEWORK_MAX + EXAM_MAX  # 160

# Range of valid student numbers
CODE_MIN, CODE_MAX = 1000, 9999

# (grade, minimum percentage), highest first
GRADE_BOUNDARIES = (("A", 70), ("B", 60), ("C", 50), ("D", 40), ("F", 0))

# Colour palette
# Window and sidebar colours
C_BG = "#f4f6fa"
C_SIDEBAR = "#0f172a"
C_SIDEBAR_HOVER = "#1e293b"
C_SIDEBAR_TEXT = "#cbd5e1"
C_SIDEBAR_MUTED = "#7c8aa5"
# Card, text, border and highlight colours
C_CARD = "#ffffff"
C_SOFT = "#f8fafc"
C_TEXT = "#0f172a"
C_MUTED = "#64748b"
C_BORDER = "#e2e8f0"
C_ACCENT = "#2563eb"
C_ACCENT_SOFT = "#eff6ff"
C_SELECT = "#dbeafe"

# Colour for each grade
GRADE_COLOURS = {
    "A": "#15803d",
    "B": "#1d4ed8",
    "C": "#b45309",
    "D": "#c2410c",
    "F": "#b91c1c",
}

# Font used across the app
FONT = "Segoe UI"


# Work out a grade
def grade_for(percentage: float) -> str:
    """Return the letter grade for a percentage."""
    # Return the first grade whose minimum is reached
    return next(g for g, floor in GRADE_BOUNDARIES if percentage >= floor)


# --------------------------------------------------------------------------
# Data model
# --------------------------------------------------------------------------
# A student record that cannot be changed after creation
@dataclass(frozen=True)
# One student
class Student:
    """A single student's record with derived results."""

    # Student number
    code: int
    # Student name
    name: str
    # Coursework marks
    coursework: tuple[int, ...]
    # Exam mark
    exam: int

    # Total coursework mark
    @property
    def coursework_total(self) -> int:
        # Add the coursework marks
        return sum(self.coursework)

    # Total of all marks
    @property
    def overall_total(self) -> int:
        # Coursework plus exam
        return self.coursework_total + self.exam

    # Overall percentage
    @property
    def percentage(self) -> float:
        # Based on the 160 marks available
        return self.overall_total / TOTAL_MAX * 100

    # Letter grade
    @property
    def grade(self) -> str:
        # Based on the percentage
        return grade_for(self.percentage)


# Check one number
def _whole_number(text: str, label: str, low: int, high: int) -> int:
    """Convert text to a whole number and check that it is in range."""
    # Try to convert the text
    try:
        # Remove spaces and convert
        value = int(text.strip())
    # It was not a whole number
    except ValueError:
        # Show a clear error message
        raise ValueError(f"{label} must be a whole number.") from None
    # Check the allowed range
    if not low <= value <= high:
        # Reject values outside it
        raise ValueError(f"{label} must be between {low} and {high}.")
    # Return the valid number
    return value


# Check all the details of a student
def make_student(code: str, name: str, marks: list[str]) -> Student:
    """Check the raw text values and build a Student from them.

    The file loader and the on-screen form both use this, so they
    always follow the same rules.
    """
    # Check the student number
    number = _whole_number(code, "Student number", CODE_MIN, CODE_MAX)
    # Remove extra spaces from the name
    name = name.strip()
    # A name is required
    if not name:
        # Report a missing name
        raise ValueError("Student name is required.")
    # Commas would break the file format
    if "," in name:
        # Report the problem
        raise ValueError("Student name cannot contain a comma.")
    # Check each coursework mark
    coursework = tuple(
        _whole_number(mark, f"Coursework {i}", 0, COURSEWORK_MAX_EACH)
        for i, mark in enumerate(marks[:COURSEWORK_COUNT], 1)
    )
    # Check the exam mark
    exam = _whole_number(marks[COURSEWORK_COUNT], "Exam mark", 0, EXAM_MAX)
    # Create the student
    return Student(number, name, coursework, exam)


# Custom error for file loading problems
class DataLoadError(Exception):
    """Raised when the marks file cannot be used at all."""


# Handles the student data and the file
class StudentRepository:
    """Loads, validates and queries student records."""

    # Start with no data
    def __init__(self) -> None:
        # Loaded students
        self.students: list[Student] = []
        # Problems found while loading
        self.warnings: list[str] = []
        # The data file in use
        self.source: Path | None = None
        self._skipped_lines: list[str] = []  # kept so saving never loses them

    # -- loading -----------------------------------------------------------
    # Read the marks file
    def load(self, path: Path) -> None:
        # Reading can fail, so catch errors
        try:
            # utf-8-sig also handles a hidden byte-order mark
            lines = path.read_text(encoding="utf-8-sig").splitlines()
        # The file cannot be opened or decoded
        except (OSError, UnicodeError) as exc:
            # Report it as a loading error
            raise DataLoadError(f"Could not read '{path.name}': {exc}") from exc

        # Keep the real line numbers so that warnings point to the right place
        numbered = [(n, ln.strip()) for n, ln in enumerate(lines, 1) if ln.strip()]
        # Check for an empty file
        if not numbered:
            # Report it
            raise DataLoadError("The file is empty.")

        # Read the student count
        try:
            # It is on the first line
            expected = int(numbered[0][1])
        # The first line is not a number
        except ValueError as exc:
            # Report the problem
            raise DataLoadError(
                "The first line must be a single integer (number of students)."
            ) from exc

        # Valid students
        students: list[Student] = []
        # Warning messages
        warnings: list[str] = []
        # Student numbers already used
        seen_codes: set[int] = set()
        # Lines that could not be used
        skipped: list[str] = []

        # Check every line after the first
        for line_no, line in numbered[1:]:
            # Try to read the line
            try:
                # Turn it into a student
                student = self._parse_line(line)
            # The line is invalid
            except ValueError as exc:
                # Record a warning
                warnings.append(f"Line {line_no}: {exc}")
                # Keep the line for later saving
                skipped.append(line)
                # Move to the next line
                continue
            # Check for a repeated student number
            if student.code in seen_codes:
                # Record a warning
                warnings.append(f"Line {line_no}: duplicate student code {student.code}.")
                # Keep the line
                skipped.append(line)
                # Skip the duplicate
                continue
            # Remember this number
            seen_codes.add(student.code)
            # Add the student
            students.append(student)

        # A header of 0 with no records is a valid, empty class
        if not students and (expected != 0 or skipped):
            # Nothing usable was found
            raise DataLoadError("No valid student records were found in the file.")
        # Check the count against the header
        if len(students) != expected:
            # Warn if they do not match
            warnings.append(
                f"File header says {expected} students but {len(students)} valid "
                f"records were loaded."
            )

        # Store the results only after loading succeeds
        self.students = students
        self.warnings = warnings
        self.source = path
        self._skipped_lines = skipped

    # This method does not need the object
    @staticmethod
    # Read one line from the file
    def _parse_line(line: str) -> Student:
        # Split it at the commas
        parts = line.split(",")
        # Number of values expected
        expected_fields = 2 + COURSEWORK_COUNT + 1
        # Check the number of values
        if len(parts) != expected_fields:
            # Report an incorrect line
            raise ValueError(f"expected {expected_fields} fields, found {len(parts)}.")
        # Separate the number, name and marks
        code, name, *marks = parts
        # Validate and create the student
        return make_student(code, name, marks)

    # -- changing records --------------------------------------------------
    # Find a student by number
    def find(self, code: int) -> Student | None:
        # Return the match, or None
        return next((s for s in self.students if s.code == code), None)

    # Add a new student
    def add(self, student: Student) -> None:
        # Student numbers must be unique
        if self.find(student.code):
            # Reject a duplicate
            raise ValueError(f"Student number {student.code} is already in use.")
        # Save the list with the new student
        self._save(self.students + [student])

    # Delete a student
    def delete(self, code: int) -> None:
        # Save every record except this one
        self._save([s for s in self.students if s.code != code])

    # Replace a student's record
    def update(self, old_code: int, student: Student) -> None:
        # A changed number must not belong to someone else
        if student.code != old_code and self.find(student.code):
            # Reject a duplicate
            raise ValueError(f"Student number {student.code} is already in use.")
        # Save with the updated record in the same position
        self._save([student if s.code == old_code else s for s in self.students])

    # Save all the records
    def _save(self, students: list[Student]) -> None:
        """Write the records to file, then update the list in memory.

        The data goes to a temporary file first, which then replaces the
        original. A failed save therefore leaves the old file untouched.
        """
        # A file must be open
        if self.source is None:
            # Report that there is none
            raise OSError("No data file is open.")
        # The first line is the student count
        lines = [str(len(students))]
        # Add one line for each student
        lines += [
            ",".join(map(str, (s.code, s.name, *s.coursework, s.exam)))
            for s in students
        ]
        # Keep the invalid lines at the end
        lines += self._skipped_lines
        # Name of the temporary file
        temp = self.source.with_name(self.source.name + ".tmp")
        # Write the temporary file
        temp.write_text("\n".join(lines) + "\n", encoding="utf-8")
        # Replace the original file
        temp.replace(self.source)
        # Update memory only after saving succeeds
        self.students = students

    # -- queries -----------------------------------------------------------
    # Can be read like a variable
    @property
    # Class average percentage
    def average_percentage(self) -> float:
        # With no students...
        if not self.students:
            # ...the average is zero
            return 0.0
        # Add the percentages and divide by the count
        return sum(s.percentage for s in self.students) / len(self.students)

    # Find the top students
    def highest(self) -> list[Student]:
        # Highest total score
        top = max(s.overall_total for s in self.students)
        # Include everyone with that score
        return [s for s in self.students if s.overall_total == top]

    # Find the bottom students
    def lowest(self) -> list[Student]:
        # Lowest total score
        bottom = min(s.overall_total for s in self.students)
        # Include everyone with that score
        return [s for s in self.students if s.overall_total == bottom]

    # Search by name or number
    def search(self, text: str) -> list[Student]:
        # Ignore case and extra spaces
        needle = text.strip().lower()
        # Return every student that matches
        return [
            s for s in self.students
            if needle in s.name.lower() or needle in str(s.code)
        ]


# Find the data file
def locate_data_file() -> Path | None:
    """Look for the marks file in the usual places."""
    # Folder that contains this program
    base = Path(__file__).resolve().parent
    # Places to check, in order
    candidates = [
        base / "resources" / DATA_FILENAME,
        base / DATA_FILENAME,
        Path.cwd() / "resources" / DATA_FILENAME,
        Path.cwd() / DATA_FILENAME,
    ]
    # Return the first file that exists, or None
    return next((p for p in candidates if p.is_file()), None)


# --------------------------------------------------------------------------
# Reusable widgets
# --------------------------------------------------------------------------
# Base class for the white panels
class Card(tk.Frame):
    """A white panel with a subtle border."""

    # Create the card
    def __init__(self, parent: tk.Misc, bg: str = C_CARD, **kw) -> None:
        # Set up the frame with a thin border
        super().__init__(
            parent, bg=bg, highlightbackground=C_BORDER,
            highlightcolor=C_BORDER, highlightthickness=1, **kw
        )


# A summary box on the table screen
class StatTile(Card):
    """A small caption/value tile used for summary figures."""

    # Create the box
    def __init__(self, parent: tk.Misc, caption: str) -> None:
        # Set up the card
        super().__init__(parent)
        # Small caption
        tk.Label(self, text=caption.upper(), font=(FONT, 8, "bold"),
                 bg=C_CARD, fg=C_MUTED).pack(anchor="w", padx=18, pady=(14, 0))
        # Large value
        self.value = tk.Label(self, font=(FONT, 22, "bold"), bg=C_CARD, fg=C_TEXT)
        # Show the value
        self.value.pack(anchor="w", padx=18, pady=(0, 12))

    # Change the displayed value
    def set(self, text: str, colour: str = C_TEXT) -> None:
        # Update its text and colour
        self.value.config(text=text, fg=colour)


# A button in the left menu
class SidebarButton(tk.Frame):
    """Flat navigation button with an accent bar, hover and active states."""

    # Create the button
    def __init__(self, parent: tk.Misc, text: str, command, key_hint: str = "") -> None:
        # Set up its frame; it can also be selected with the Tab key
        super().__init__(parent, bg=C_SIDEBAR, cursor="hand2",
                         takefocus=True, highlightthickness=1,
                         highlightbackground=C_SIDEBAR, highlightcolor=C_ACCENT)
        # Action to run when selected
        self._command = command
        # Is this the current menu option?
        self._active = False
        # Is the mouse over it?
        self._hover = False

        # Coloured bar on the left edge
        self.marker = tk.Frame(self, width=4, bg=C_SIDEBAR)
        # Show the bar
        self.marker.pack(side="left", fill="y")
        # Shortcut number
        self.hint = tk.Label(self, text=key_hint, font=(FONT, 9, "bold"), width=3)
        # Only show it if one was given
        if key_hint:
            # Place it on the left
            self.hint.pack(side="left", padx=(10, 0))
        # Button text
        self.label = tk.Label(self, text=text, anchor="w", pady=7)
        # Show the text
        self.label.pack(side="left", fill="x", expand=True, padx=(8, 8))

        # Make every part clickable
        for widget in (self, self.marker, self.hint, self.label):
            # Run the action on a left click
            widget.bind("<Button-1>", lambda _e: self._command())
        # Enter also runs the action
        self.bind("<Return>", lambda _e: self._command())
        # So does the space bar
        self.bind("<space>", lambda _e: self._command())
        # Highlight when the mouse enters
        self.bind("<Enter>", lambda _e: self._set_hover(True))
        # Remove the highlight when it leaves
        self.bind("<Leave>", lambda _e: self._set_hover(False))
        # Apply the starting colours
        self._paint()

    # Mark the button as selected or not
    def set_active(self, active: bool) -> None:
        # Store the state
        self._active = active
        # Redraw
        self._paint()

    # Handle mouse hover
    def _set_hover(self, hover: bool) -> None:
        # Store the state
        self._hover = hover
        # Redraw
        self._paint()

    # Colour the button to match its state
    def _paint(self) -> None:
        # Highlight if selected or hovered
        highlighted = self._active or self._hover
        # Choose the background
        bg = C_SIDEBAR_HOVER if highlighted else C_SIDEBAR
        # Choose the text colour
        fg = "#ffffff" if highlighted else C_SIDEBAR_TEXT
        # Colour the frame
        self.config(bg=bg, highlightbackground=bg)
        # Show the blue bar when selected
        self.marker.config(bg="#3b82f6" if self._active else bg)
        # Colour the shortcut number
        self.hint.config(bg=bg, fg="#60a5fa" if self._active else C_SIDEBAR_MUTED)
        # Use bold text when selected
        self.label.config(
            bg=bg, fg=fg, font=(FONT, 11, "bold" if self._active else "normal")
        )


# Shows one student's full results
class RecordCard(Card):
    """Detailed view of one student's results."""

    # Create the card
    def __init__(self, parent: tk.Misc) -> None:
        # Set up the base card
        super().__init__(parent)
        # Let the content stretch
        self.columnconfigure(0, weight=1)

        # Message strip at the top
        self.banner = tk.Label(
            self, font=(FONT, 10, "bold"), bg=C_ACCENT_SOFT, fg=C_ACCENT,
            anchor="w", justify="left", padx=24, pady=8,
        )
        # Wrap long messages to fit the width
        self.banner.bind(
            "<Configure>", lambda e: self.banner.config(wraplength=max(e.width - 48, 200))
        )

        # Top row for the name and grade
        head = tk.Frame(self, bg=C_CARD)
        # Place the row
        head.grid(row=1, column=0, sticky="ew", padx=24, pady=(22, 12))
        # Let the name side stretch
        head.columnconfigure(0, weight=1)

        # Frame for the name and number
        names = tk.Frame(head, bg=C_CARD)
        # Place it on the left
        names.grid(row=0, column=0, sticky="w")
        # Student name
        self.name_lbl = tk.Label(names, font=(FONT, 22, "bold"), bg=C_CARD, fg=C_TEXT)
        # Show it
        self.name_lbl.pack(anchor="w")
        # Student number
        self.code_lbl = tk.Label(names, font=(FONT, 11), bg=C_CARD, fg=C_MUTED)
        # Show it
        self.code_lbl.pack(anchor="w")

        # Frame for the grade
        badge_box = tk.Frame(head, bg=C_CARD)
        # Place it on the right
        badge_box.grid(row=0, column=1, sticky="e")
        # Coloured grade box
        self.badge = tk.Label(badge_box, font=(FONT, 26, "bold"), fg="#ffffff",
                              width=3, pady=4)
        # Show it
        self.badge.pack()
        # Caption under the grade
        tk.Label(badge_box, text="GRADE", font=(FONT, 8, "bold"),
                 bg=C_CARD, fg=C_MUTED).pack(pady=(4, 0))

        # Row of result boxes
        tiles = tk.Frame(self, bg=C_CARD)
        # Place the row
        tiles.grid(row=2, column=0, sticky="ew", padx=24, pady=8)
        # Make three columns...
        for i in range(3):
            # ...of equal width
            tiles.columnconfigure(i, weight=1, uniform="t")
        # Coursework box
        self.cw_tile = self._tile(tiles, 0, "Total coursework")
        # Exam box
        self.exam_tile = self._tile(tiles, 1, "Exam mark")
        # Percentage box
        self.pct_tile = self._tile(tiles, 2, "Overall percentage")

        # Area for the progress bar
        bar_wrap = tk.Frame(self, bg=C_CARD)
        # Place it
        bar_wrap.grid(row=3, column=0, sticky="ew", padx=24, pady=(14, 24))
        # Let it stretch
        bar_wrap.columnconfigure(0, weight=1)
        # Total score text
        self.bar_caption = tk.Label(bar_wrap, font=(FONT, 10), bg=C_CARD,
                                    fg=C_MUTED, anchor="w")
        # Place it
        self.bar_caption.grid(row=0, column=0, sticky="w", pady=(0, 6))
        # Canvas used as a progress bar
        self.bar = tk.Canvas(bar_wrap, height=10, bg=C_BORDER, highlightthickness=0)
        # Place it
        self.bar.grid(row=1, column=0, sticky="ew")
        # Individual coursework marks
        self.breakdown_lbl = tk.Label(bar_wrap, font=(FONT, 9), bg=C_CARD,
                                      fg=C_MUTED, anchor="w")
        # Place them
        self.breakdown_lbl.grid(row=2, column=0, sticky="w", pady=(10, 0))

        # Percentage shown by the bar
        self._pct = 0.0
        # Bar colour
        self._colour = C_ACCENT
        # Redraw the bar when its size changes
        self.bar.bind("<Configure>", lambda _e: self._draw_bar())

    # This method does not need the object
    @staticmethod
    # Create one result box
    def _tile(parent: tk.Misc, col: int, caption: str) -> tk.Label:
        # Box with a soft background
        box = Card(parent, bg=C_SOFT)
        # Place it in its column
        box.grid(row=0, column=col, sticky="nsew", padx=(0 if col == 0 else 8, 0))
        # Caption
        tk.Label(box, text=caption, font=(FONT, 9), bg=C_SOFT, fg=C_MUTED).pack(
            anchor="w", padx=14, pady=(10, 0))
        # Value
        value = tk.Label(box, font=(FONT, 18, "bold"), bg=C_SOFT, fg=C_TEXT)
        # Show the value
        value.pack(anchor="w", padx=14, pady=(0, 10))
        # Return the label so it can be updated
        return value

    # Display a student
    def show(self, student: Student, note: str = "") -> None:
        # If there is a message...
        if note:
            # ...set its text
            self.banner.config(text=note)
            # ...and show it
            self.banner.grid(row=0, column=0, sticky="ew")
        # Otherwise...
        else:
            # ...hide the strip
            self.banner.grid_remove()

        # Colour for this grade
        colour = GRADE_COLOURS[student.grade]
        # Fill in the name
        self.name_lbl.config(text=student.name)
        # Fill in the number
        self.code_lbl.config(text=f"Student number  {student.code}")
        # Fill in the grade
        self.badge.config(text=student.grade, bg=colour)
        # Fill in the coursework total
        self.cw_tile.config(text=f"{student.coursework_total} / {COURSEWORK_MAX}")
        # Fill in the exam mark
        self.exam_tile.config(text=f"{student.exam} / {EXAM_MAX}")
        # Fill in the percentage
        self.pct_tile.config(text=f"{student.percentage:.1f}%", fg=colour)
        # Fill in the total score
        self.bar_caption.config(
            text=f"Total score: {student.overall_total} of {TOTAL_MAX} marks")
        # List each coursework mark
        self.breakdown_lbl.config(text="     ".join(
            f"Coursework {i}: {mark}/{COURSEWORK_MAX_EACH}"
            for i, mark in enumerate(student.coursework, 1)))
        # Remember the bar's value and colour
        self._pct, self._colour = student.percentage, colour
        # Draw the bar
        self._draw_bar()

    # Draw the progress bar
    def _draw_bar(self) -> None:
        # Clear the old bar
        self.bar.delete("all")
        # Width matches the percentage
        width = self.bar.winfo_width() * self._pct / 100
        # Draw the filled part
        self.bar.create_rectangle(0, 0, width, 10, fill=self._colour, width=0)


# --------------------------------------------------------------------------
# Main application
# --------------------------------------------------------------------------
# The main window
class StudentManagerApp(tk.Tk):
    # Table columns: key, heading, width and alignment
    COLUMNS = (
        ("name", "Student Name", 200, "w"),
        ("code", "Student No.", 100, "center"),
        ("coursework", f"Coursework (/{COURSEWORK_MAX})", 140, "center"),
        ("exam", f"Exam (/{EXAM_MAX})", 100, "center"),
        ("percent", "Overall %", 100, "center"),
        ("grade", "Grade", 70, "center"),
    )

    # Sort options shown in the drop-down
    SORT_CHOICES = {
        "Student name": "name",
        "Student number": "code",
        "Total coursework": "coursework",
        "Exam mark": "exam",
        "Overall percentage": "percent",
    }

    # How to sort each column
    SORT_KEYS = {
        "name": lambda s: s.name.lower(),
        "code": lambda s: s.code,
        "coursework": lambda s: s.coursework_total,
        "exam": lambda s: s.exam,
        "percent": lambda s: s.percentage,
        "grade": lambda s: s.percentage,
    }

    # Set up the app
    def __init__(self, repo: StudentRepository) -> None:
        # Create the Tk window
        super().__init__()
        # Keep the data object
        self.repo = repo
        # Window title
        self.title(APP_TITLE)
        # Starting size
        self.geometry("1140x720")
        # Smallest size allowed
        self.minsize(1020, 640)
        # Background colour
        self.configure(bg=C_BG)

        self._sort: tuple[str, bool] | None = None  # (column, descending)
        # Current search results
        self._search_results: list[Student] = []
        self._mode = ""  # the menu option currently open
        # Menu buttons by name
        self._nav_buttons: dict[str, SidebarButton] = {}

        # Create the styles
        self._style()
        # Create the screens
        self._build_layout()
        # Set up keyboard shortcuts
        self._bind_shortcuts()
        self.show_home()  # start with NO student data on screen

    # -- styling -----------------------------------------------------------
    # Style the themed widgets
    def _style(self) -> None:
        # Style object
        style = ttk.Style(self)
        # The clam theme allows custom colours
        if "clam" in style.theme_names():
            # Use it if available
            style.theme_use("clam")
        # Table rows
        style.configure(
            "Treeview", font=(FONT, 10), rowheight=34, background=C_CARD,
            fieldbackground=C_CARD, borderwidth=0, foreground=C_TEXT,
        )
        # Remove the table's default border
        style.layout("Treeview", [("Treeview.treearea", {"sticky": "nsew"})])
        # Table headings
        style.configure(
            "Treeview.Heading", font=(FONT, 10, "bold"), background=C_SOFT,
            foreground="#475569", relief="flat", padding=(8, 10),
        )
        # Colour of the selected row
        style.map("Treeview", background=[("selected", C_SELECT)],
                  foreground=[("selected", C_TEXT)])
        # Heading colour on hover
        style.map("Treeview.Heading", background=[("active", C_BORDER)])
        # Scrollbar colours
        style.configure(
            "Vertical.TScrollbar", troughcolor=C_SOFT, background="#cbd5e1",
            bordercolor=C_SOFT, lightcolor="#cbd5e1", darkcolor="#cbd5e1",
            arrowcolor=C_MUTED,
        )

    # -- layout ------------------------------------------------------------
    # Arrange the window
    def _build_layout(self) -> None:
        # Let the content area stretch sideways
        self.columnconfigure(1, weight=1)
        # Let the window content stretch downwards
        self.rowconfigure(0, weight=1)
        # Create the menu
        self._build_sidebar()

        # Content area on the right
        content = tk.Frame(self, bg=C_BG)
        # Place it beside the menu
        content.grid(row=0, column=1, sticky="nsew", padx=28, pady=24)
        # Let it stretch sideways
        content.columnconfigure(0, weight=1)
        # Let the body stretch downwards
        content.rowconfigure(1, weight=1)

        # Page header
        self.header = tk.Frame(content, bg=C_BG)
        # Place it at the top
        self.header.grid(row=0, column=0, sticky="ew", pady=(0, 16))
        # Page title
        self.title_lbl = tk.Label(self.header, font=(FONT, 20, "bold"),
                                  bg=C_BG, fg=C_TEXT, anchor="w")
        # Show it
        self.title_lbl.pack(fill="x")
        # Page description
        self.sub_lbl = tk.Label(self.header, font=(FONT, 10), bg=C_BG,
                                fg=C_MUTED, anchor="w")
        # Show it
        self.sub_lbl.pack(fill="x")

        # Area where the screens appear
        self.body = tk.Frame(content, bg=C_BG)
        # Place it
        self.body.grid(row=1, column=0, sticky="nsew")
        # Let screens stretch sideways
        self.body.columnconfigure(0, weight=1)
        # Let screens stretch downwards
        self.body.rowconfigure(0, weight=1)

        # Create all four screens
        self._build_home_view()
        self._build_table_view()
        self._build_record_view()
        self._build_form_view()

    # Create the left menu
    def _build_sidebar(self) -> None:
        # Menu frame with a fixed width
        sidebar = tk.Frame(self, bg=C_SIDEBAR, width=260)
        # Place it on the left
        sidebar.grid(row=0, column=0, sticky="ns")
        # Stop its contents resizing it
        sidebar.pack_propagate(False)

        # App name
        brand = tk.Label(sidebar, text="Student Manager", font=(FONT, 17, "bold"),
                         bg=C_SIDEBAR, fg="#ffffff", anchor="w", cursor="hand2")
        # Show it
        brand.pack(fill="x", padx=20, pady=(20, 2))
        # Clicking the name returns to the welcome screen
        brand.bind("<Button-1>", lambda _e: self.show_home())
        # Subtitle
        tk.Label(sidebar, text="Marks & grade analysis", font=(FONT, 9),
                 bg=C_SIDEBAR, fg=C_SIDEBAR_MUTED, anchor="w").pack(
            fill="x", padx=20, pady=(0, 16))
        # Menu heading
        tk.Label(sidebar, text="MENU", font=(FONT, 8, "bold"), bg=C_SIDEBAR,
                 fg=C_SIDEBAR_MUTED, anchor="w").pack(fill="x", padx=20, pady=(0, 6))

        # Menu options: key, text and action
        menu = (
            ("all", "View all student records", self.show_all),
            ("single", "View individual record", self.show_individual),
            ("high", "Highest total score", self.show_highest),
            ("low", "Lowest total score", self.show_lowest),
            ("sort", "Sort student records", self.show_sort),
            ("add", "Add a student record", self.show_add),
            ("delete", "Delete a student record", self.show_delete),
            ("update", "Update a student record", self.show_update),
        )
        # Create buttons numbered 1 to 8
        for number, (key, label, command) in enumerate(menu, 1):
            # Create the button
            button = SidebarButton(sidebar, label, command, str(number))
            # Show it
            button.pack(fill="x", pady=1)
            # Store it so it can be highlighted
            self._nav_buttons[key] = button

        # Packed from the bottom upwards
        # Button for choosing another file
        SidebarButton(sidebar, "Open another file...", self.choose_file).pack(
            side="bottom", fill="x", pady=(0, 16))
        # Label showing the current file
        self.source_lbl = tk.Label(sidebar, font=(FONT, 8), bg=C_SIDEBAR,
                                   fg=C_SIDEBAR_MUTED, anchor="w",
                                   justify="left", wraplength=220)
        # Show it
        self.source_lbl.pack(side="bottom", fill="x", padx=22, pady=(0, 6))
        # Dividing line
        tk.Frame(sidebar, bg=C_SIDEBAR_HOVER, height=1).pack(
            side="bottom", fill="x", padx=20, pady=(0, 12))
        # Fill in the file name
        self._refresh_source_label()

    def _build_home_view(self) -> None:
        """Welcome screen. It deliberately contains no student data."""
        # White card for the screen
        self.home_view = Card(self.body)
        # Frame for the centred content
        centre = tk.Frame(self.home_view, bg=C_CARD)
        # Place it near the middle
        centre.place(relx=0.5, rely=0.47, anchor="center")

        # Canvas for a simple icon
        icon = tk.Canvas(centre, width=76, height=76, bg=C_CARD, highlightthickness=0)
        # Draw the circle
        icon.create_oval(2, 2, 74, 74, fill=C_ACCENT_SOFT, outline="")
        # Choose the position of each bar
        for x, top in ((22, 42), (34, 32), (46, 22)):
            # Draw it
            icon.create_rectangle(x, top, x + 8, 54, fill=C_ACCENT, outline="")
        # Show the icon
        icon.pack(pady=(0, 18))

        # Welcome heading
        tk.Label(centre, text="Welcome to Student Manager",
                 font=(FONT, 22, "bold"), bg=C_CARD, fg=C_TEXT).pack()
        # Instruction
        tk.Label(centre, text="Choose an option from the menu on the left to begin.",
                 font=(FONT, 11), bg=C_CARD, fg=C_MUTED).pack(pady=(8, 20))
        # Shortcut help
        tk.Label(centre, text="Keyboard shortcuts:  1 - 8 open a menu option,  "
                 "Esc returns here", font=(FONT, 9), bg=C_SOFT, fg=C_MUTED,
                 padx=14, pady=7).pack()

    # Create the table screen
    def _build_table_view(self) -> None:
        # Frame for the screen
        self.table_view = tk.Frame(self.body, bg=C_BG)
        # Let it stretch sideways
        self.table_view.columnconfigure(0, weight=1)
        # Give spare height to the table
        self.table_view.rowconfigure(2, weight=1)

        # Row of summary boxes
        tiles = tk.Frame(self.table_view, bg=C_BG)
        # Place the row
        tiles.grid(row=0, column=0, sticky="ew", pady=(0, 14))
        # Make three columns...
        for i in range(3):
            # ...of equal width
            tiles.columnconfigure(i, weight=1, uniform="s")
        # Student count
        self.count_tile = StatTile(tiles, "Students in class")
        # Place it
        self.count_tile.grid(row=0, column=0, sticky="ew", padx=(0, 8))
        # Class average
        self.avg_tile = StatTile(tiles, "Class average mark")
        # Place it
        self.avg_tile.grid(row=0, column=1, sticky="ew", padx=8)
        # Average grade
        self.avg_grade_tile = StatTile(tiles, "Average grade")
        # Place it
        self.avg_grade_tile.grid(row=0, column=2, sticky="ew", padx=(8, 0))

        # Sort controls (only visible for menu option 5)
        # Card for the sort controls
        self.sort_bar = Card(self.table_view)
        # Sort label
        tk.Label(self.sort_bar, text="Sort by", font=(FONT, 10, "bold"),
                 bg=C_CARD, fg=C_TEXT).pack(side="left", padx=(16, 8), pady=12)
        # Selected sort field
        self.sort_field = tk.StringVar(value="Student name")
        # Drop-down list of fields
        ttk.Combobox(self.sort_bar, textvariable=self.sort_field, state="readonly",
                     values=list(self.SORT_CHOICES), width=22,
                     font=(FONT, 10)).pack(side="left")
        # False means ascending
        self.sort_descending = tk.BooleanVar(value=False)
        # Create two choices
        for text, value in (("Ascending", False), ("Descending", True)):
            # Option button for the direction
            tk.Radiobutton(
                self.sort_bar, text=text, value=value,
                variable=self.sort_descending, font=(FONT, 10), bg=C_CARD,
                fg=C_TEXT, activebackground=C_CARD, highlightthickness=0,
            ).pack(side="left", padx=(16, 0))
        # Button that applies the sort
        self._button(self.sort_bar, "Apply sort", self._apply_sort).pack(
            side="right", padx=12)

        # Card that holds the table
        holder = Card(self.table_view)
        # Place it
        holder.grid(row=2, column=0, sticky="nsew")
        # Let it stretch sideways
        holder.columnconfigure(0, weight=1)
        # Let it stretch downwards
        holder.rowconfigure(0, weight=1)

        # Create the table
        self.tree = ttk.Treeview(
            holder, columns=[c[0] for c in self.COLUMNS], show="headings",
            selectmode="browse", height=5,
        )
        # Set up each column
        for key, heading, width, anchor in self.COLUMNS:
            # Heading; clicking it sorts the table
            self.tree.heading(key, text=heading, anchor=anchor,
                              command=lambda k=key: self._sort_by(k))
            # Column width and alignment
            self.tree.column(key, width=width, anchor=anchor, minwidth=60)

        # Create the scrollbar
        self.table_scroll = ttk.Scrollbar(holder, orient="vertical",
                                          command=self.tree.yview)
        # Let the table control the scrollbar
        self.tree.configure(yscrollcommand=self._auto_scroll)
        # Place the table
        self.tree.grid(row=0, column=0, sticky="nsew")
        # Place the scrollbar
        self.table_scroll.grid(row=0, column=1, sticky="ns")

        # Shade every other row
        self.tree.tag_configure("odd", background=C_SOFT)
        # Show failing students in red
        self.tree.tag_configure("fail", foreground=GRADE_COLOURS["F"])
        # Double-click opens a student
        self.tree.bind("<Double-1>", self._open_row)
        # Enter does the same
        self.tree.bind("<Return>", self._open_selected)

        # Help text below the table
        tk.Label(self.table_view, text="Click a column heading to sort. "
                 "Double-click a row to open that student's record.",
                 font=(FONT, 9), bg=C_BG, fg=C_MUTED, anchor="w").grid(
            row=3, column=0, sticky="ew", pady=(8, 0))

    # Create the single student screen
    def _build_record_view(self) -> None:
        # Frame for the screen
        self.record_view = tk.Frame(self.body, bg=C_BG)
        # Let the record area stretch sideways
        self.record_view.columnconfigure(1, weight=1)
        # Let it stretch downwards
        self.record_view.rowconfigure(0, weight=1)

        # Search panel (only visible for menu options 2, 7 and 8)
        # Card for searching
        self.search_panel = Card(self.record_view)
        # Let it stretch sideways
        self.search_panel.columnconfigure(0, weight=1)
        # Give spare height to the list
        self.search_panel.rowconfigure(3, weight=1)
        # Search heading
        tk.Label(self.search_panel, text="Find a student", font=(FONT, 11, "bold"),
                 bg=C_CARD, fg=C_TEXT).grid(row=0, column=0, sticky="w",
                                            padx=14, pady=(14, 0))
        # Search instruction
        tk.Label(self.search_panel, text="Type a name or student number",
                 font=(FONT, 9), bg=C_CARD, fg=C_MUTED).grid(
            row=1, column=0, sticky="w", padx=14)

        # Text typed in the search box
        self.search_var = tk.StringVar()
        # Update the results as the user types
        self.search_var.trace_add("write", lambda *_: self._refresh_search())
        # Search box
        self.search_entry = tk.Entry(
            self.search_panel, textvariable=self.search_var, font=(FONT, 11),
            relief="flat", highlightthickness=1, highlightbackground=C_BORDER,
            highlightcolor=C_ACCENT, bg=C_CARD, fg=C_TEXT,
        )
        # Place it
        self.search_entry.grid(row=2, column=0, sticky="ew", padx=14, pady=8, ipady=6)
        # Enter selects the first result
        self.search_entry.bind("<Return>", self._select_first_result)

        # Frame for the results list
        list_frame = tk.Frame(self.search_panel, bg=C_CARD)
        # Place it
        list_frame.grid(row=3, column=0, sticky="nsew", padx=14)
        # Let it stretch sideways
        list_frame.columnconfigure(0, weight=1)
        # Let it stretch downwards
        list_frame.rowconfigure(0, weight=1)
        # List of matching students
        self.listbox = tk.Listbox(
            list_frame, font=(FONT, 10), activestyle="none", relief="flat",
            width=27, height=5, highlightthickness=0, selectbackground=C_SELECT,
            selectforeground=C_TEXT, bg=C_CARD, fg=C_TEXT, exportselection=False,
        )
        # Scrollbar for the list
        lb_scroll = ttk.Scrollbar(list_frame, orient="vertical",
                                  command=self.listbox.yview)
        # Link them together
        self.listbox.configure(yscrollcommand=lb_scroll.set)
        # Place the list
        self.listbox.grid(row=0, column=0, sticky="nsew")
        # Place the scrollbar
        lb_scroll.grid(row=0, column=1, sticky="ns")
        # Show the record when a name is chosen
        self.listbox.bind("<<ListboxSelect>>", self._on_list_select)

        # Number of matches
        self.match_lbl = tk.Label(self.search_panel, font=(FONT, 9),
                                  bg=C_CARD, fg=C_MUTED)
        # Place it
        self.match_lbl.grid(row=4, column=0, sticky="w", padx=14, pady=(6, 12))

        # Detail area
        # Area for the student record
        self.detail_area = tk.Frame(self.record_view, bg=C_BG)
        # Place it on the right
        self.detail_area.grid(row=0, column=1, sticky="nsew")
        # Let it stretch
        self.detail_area.columnconfigure(0, weight=1)
        # Record card
        self.record_card = RecordCard(self.detail_area)
        # Space for the delete or update button
        self.action_holder = tk.Frame(self.detail_area, bg=C_BG)
        # Message shown when nobody is selected
        self.empty_lbl = tk.Label(
            self.detail_area, text="Select a student from the list\nto see their results.",
            font=(FONT, 12), bg=C_BG, fg=C_MUTED, justify="center",
        )

    # This method does not need the object
    @staticmethod
    # Create a button in the app's style
    def _button(parent: tk.Misc, text: str, command, colour: str = C_ACCENT) -> tk.Button:
        # Return the finished button
        return tk.Button(
            parent, text=text, command=command, font=(FONT, 10, "bold"),
            bg=colour, fg="#ffffff", activebackground=C_SIDEBAR_HOVER,
            activeforeground="#ffffff", relief="flat", borderwidth=0,
            padx=20, pady=8, cursor="hand2",
        )

    # Create the input form
    def _build_form_view(self) -> None:
        """One form, shared by 'Add' (option 6) and 'Update' (option 8)."""
        # Frame for the screen
        self.form_view = tk.Frame(self.body, bg=C_BG)
        # Let it stretch
        self.form_view.columnconfigure(0, weight=1)
        # White card for the form
        form = Card(self.form_view)
        # Place it at the top
        form.grid(row=0, column=0, sticky="new")
        # Three equal columns
        form.columnconfigure((0, 1, 2), weight=1, uniform="f")

        # Sub-menu for choosing what to change (updates only)
        # Row for the update choice
        self.choice_row = tk.Frame(form, bg=C_CARD)
        # Question for the user
        tk.Label(self.choice_row, text="What would you like to update?",
                 font=(FONT, 10, "bold"), bg=C_CARD, fg=C_TEXT).pack(side="left")
        # Selected choice
        self.update_choice = tk.StringVar()
        # Names of the form fields
        labels = ["Student number", "Student name"]
        # One for each coursework mark
        labels += [f"Coursework {i}" for i in range(1, COURSEWORK_COUNT + 1)]
        # Exam field
        labels.append("Exam mark")
        # Drop-down of choices
        box = ttk.Combobox(
            self.choice_row, textvariable=self.update_choice, state="readonly",
            values=["All details"] + labels, width=20, font=(FONT, 10))
        # Show it
        box.pack(side="left", padx=12)
        # Apply the choice when it changes
        box.bind("<<ComboboxSelected>>", lambda _e: self._apply_update_choice())

        # Hint for each field
        limits = [f"{CODE_MIN} to {CODE_MAX}", "No commas"]
        # Coursework limits
        limits += [f"0 to {COURSEWORK_MAX_EACH}"] * COURSEWORK_COUNT
        # Exam limit
        limits.append(f"0 to {EXAM_MAX}")

        # Text boxes by field name
        self.fields: dict[str, tk.Entry] = {}
        # Build each field
        for index, (label, limit) in enumerate(zip(labels, limits)):
            # Container for one field
            cell = tk.Frame(form, bg=C_CARD)
            # Number and name on the first row, marks underneath
            # Work out its row and column
            row, column = (1, index) if index < 2 else (2 + (index - 2) // 3, (index - 2) % 3)
            # Place it; the name spans two columns
            cell.grid(row=row, column=column, sticky="ew", padx=20, pady=10,
                      columnspan=2 if index == 1 else 1)
            # Field label
            tk.Label(cell, text=label, font=(FONT, 10, "bold"), bg=C_CARD,
                     fg=C_TEXT).pack(anchor="w")
            # Text box
            entry = tk.Entry(
                cell, font=(FONT, 12), relief="flat", highlightthickness=1,
                highlightbackground=C_BORDER, highlightcolor=C_ACCENT,
                bg=C_CARD, fg=C_TEXT, disabledbackground=C_SOFT,
                disabledforeground=C_MUTED)
            # Show it
            entry.pack(fill="x", ipady=6, pady=(4, 2))
            # Enter submits the form
            entry.bind("<Return>", lambda _e: self._submit_form())
            # Hint under the box
            tk.Label(cell, text=limit, font=(FONT, 8), bg=C_CARD,
                     fg=C_MUTED).pack(anchor="w")
            # Store the box
            self.fields[label] = entry

        # Label for error messages
        self.error_lbl = tk.Label(form, font=(FONT, 10), bg=C_CARD,
                                  fg=GRADE_COLOURS["F"], anchor="w")
        # Place it
        self.error_lbl.grid(row=4, column=0, columnspan=3, sticky="ew", padx=20)
        # Row of form buttons
        buttons = tk.Frame(form, bg=C_CARD)
        # Place it
        buttons.grid(row=5, column=0, columnspan=3, sticky="e", padx=20, pady=(8, 20))
        # Cancel button
        self._button(buttons, "Cancel", self._cancel_form, C_MUTED).pack(side="left", padx=8)
        # Submit button; its text changes with the task
        self.submit_btn = self._button(buttons, "Save", self._submit_form)
        # Show it
        self.submit_btn.pack(side="left")

        self._editing: Student | None = None  # None means we are adding

    # -- keyboard ----------------------------------------------------------
    # Set up the keyboard shortcuts
    def _bind_shortcuts(self) -> None:
        # Actions in menu order
        actions = (self.show_all, self.show_individual,
                   self.show_highest, self.show_lowest, self.show_sort,
                   self.show_add, self.show_delete, self.show_update)
        # Link each number to its action
        for number, action in enumerate(actions, 1):
            # a=action keeps the correct action for each key
            self.bind(str(number), lambda e, a=action: self._shortcut(e, a))
        # Escape returns to the welcome screen
        self.bind("<Escape>", lambda _e: self.show_home())

    # Handle a number key
    def _shortcut(self, event: tk.Event, action) -> None:
        # Ignore the key while typing in a text box
        if not isinstance(event.widget, tk.Entry):  # allow digits in the search box
            # Run the menu action
            action()

    # -- view switching ----------------------------------------------------
    # Show one screen
    def _switch_view(self, view: tk.Widget) -> None:
        # Go through all screens
        for frame in (self.home_view, self.table_view, self.record_view,
                      self.form_view):
            # Hide each one
            frame.grid_remove()
        # Show the chosen one
        view.grid(row=0, column=0, sticky="nsew")

    # Prepare a menu page
    def _activate(self, key: str, title: str, subtitle: str) -> None:
        # Remember the current mode
        self._mode = key
        # Go through the menu buttons
        for name, button in self._nav_buttons.items():
            # Highlight only the current one
            button.set_active(name == key)
        # Set the title
        self.title_lbl.config(text=title)
        # Set the description
        self.sub_lbl.config(text=subtitle)
        # Show the header
        self.header.grid()

    # Show the record screen
    def _show_record_view(self, with_search: bool) -> None:
        # Switch to it
        self._switch_view(self.record_view)
        # If searching is needed...
        if with_search:
            # ...show the search panel
            self.search_panel.grid(row=0, column=0, sticky="ns", padx=(0, 16))
        # Otherwise...
        else:
            # ...hide it
            self.search_panel.grid_remove()

    # Show a student's record
    def _display_record(self, student: Student | None, note: str = "") -> None:
        # Look for old action buttons
        for widget in self.action_holder.winfo_children():
            # Remove them
            widget.destroy()
        # Hide the button area
        self.action_holder.grid_remove()
        # With no student selected...
        if student is None:
            # ...hide the card
            self.record_card.grid_remove()
            # ...and show the prompt
            self.empty_lbl.place(relx=0.5, rely=0.4, anchor="center")
            # Stop here
            return
        # Hide the prompt
        self.empty_lbl.place_forget()
        # Show the card
        self.record_card.grid(row=0, column=0, sticky="new")
        # Fill it in
        self.record_card.show(student, note)

        # Delete and update modes get an extra button under the record
        # Check the current mode
        if self._mode in ("delete", "update"):
            # Delete mode
            if self._mode == "delete":
                # Red delete button
                button = self._button(
                    self.action_holder, "Delete this student",
                    lambda: self._confirm_delete(student), GRADE_COLOURS["F"])
            # Update mode
            else:
                # Update button
                button = self._button(
                    self.action_holder, "Update this student",
                    lambda: self._open_form(student))
            # Show the button on the right
            button.pack(side="right")
            # Show the button area
            self.action_holder.grid(row=1, column=0, sticky="ew", pady=(12, 0))

    # -- menu actions ------------------------------------------------------
    # Show the welcome screen
    def show_home(self) -> None:
        # No menu option is open
        self._mode = ""
        # Go through the menu buttons
        for button in self._nav_buttons.values():
            # Remove all highlighting
            button.set_active(False)
        # Hide the page header
        self.header.grid_remove()
        # Show the welcome screen
        self._switch_view(self.home_view)
        # Move focus away from text boxes
        self.focus_set()

    # Open View all
    def show_all(self) -> None:
        """Menu 1: every student plus class summary."""
        # Set the headings
        self._activate("all", "All Student Records",
                       "Results for every student, with a class summary.")
        # Show the table without sort controls
        self._show_table(sort_controls=False)

    # Display the table screen
    def _show_table(self, sort_controls: bool) -> None:
        # Switch to it
        self._switch_view(self.table_view)
        # For the sort page...
        if sort_controls:
            # ...show the sort controls
            self.sort_bar.grid(row=1, column=0, sticky="ew", pady=(0, 14))
        # Otherwise...
        else:
            # ...hide them
            self.sort_bar.grid_remove()
        # Start in file order
        self._sort = None
        # Clear the sort arrows
        self._update_headings()
        # Fill the table
        self._fill_table(self.repo.students)

        # Count the students
        count = len(self.repo.students)
        # Get the class average
        average = self.repo.average_percentage
        # A grade needs at least one student
        grade = grade_for(average) if count else "-"
        # Choose the colour
        colour = GRADE_COLOURS.get(grade, C_TEXT)
        # Show the count
        self.count_tile.set(str(count))
        # Show the average
        self.avg_tile.set(f"{average:.1f}%" if count else "-", colour)
        # Show the average grade
        self.avg_grade_tile.set(grade, colour)
        # Allow keyboard use of the table
        self.tree.focus_set()

    # Open the individual record page
    def show_individual(self) -> None:
        """Menu 2: search for and view one student."""
        # Use the student search screen
        self._show_picker("single", "Individual Student Record",
                          "Search by name or student number, then pick a student.")

    # Open the delete page
    def show_delete(self) -> None:
        """Menu 7: pick a student and delete their record."""
        # Use the same search screen
        self._show_picker("delete", "Delete a Student Record",
                          "Find the student, then press the delete button.")

    # Open the update page
    def show_update(self) -> None:
        """Menu 8: pick a student and change their record."""
        # Use the same search screen
        self._show_picker("update", "Update a Student Record",
                          "Find the student, then press the update button.")

    # Shared setup for the search pages
    def _show_picker(self, key: str, title: str, subtitle: str) -> None:
        # If there are no students...
        if not self._has_data():
            # ...stop
            return
        # Set the headings
        self._activate(key, title, subtitle)
        # Show the search panel
        self._show_record_view(with_search=True)
        # Clear the search
        self.search_var.set("")
        # List the students
        self._refresh_search()
        # Show no record yet
        self._display_record(None)
        # Delay focus so a "2" shortcut is not typed into the search box
        self.after_idle(self.search_entry.focus_set)

    # Open Highest score
    def show_highest(self) -> None:
        """Menu 3: student(s) with the highest total score."""
        # Only if there are students
        if self._has_data():
            # Show the top result
            self._show_extreme("high", "highest", self.repo.highest())

    # Open Lowest score
    def show_lowest(self) -> None:
        """Menu 4: student(s) with the lowest total score."""
        # Only if there are students
        if self._has_data():
            # Show the bottom result
            self._show_extreme("low", "lowest", self.repo.lowest())

    # Shared display for highest and lowest
    def _show_extreme(self, key: str, word: str, students: list[Student]) -> None:
        # Set the headings
        self._activate(key, f"{word.title()} Total Score",
                       f"{word.title()} result out of {TOTAL_MAX} available marks.")
        # Hide the search panel
        self._show_record_view(with_search=False)
        # Show the first match and mention any ties
        self._display_record(students[0], self._tie_note(students, word))
        # Keep keyboard shortcuts working
        self.focus_set()

    # Open the sort page
    def show_sort(self) -> None:
        """Menu 5: sort the records in either direction."""
        # If there are no students...
        if not self._has_data():
            # ...stop
            return
        # Set the headings
        self._activate("sort", "Sort Student Records",
                       "Choose a field and a direction, then press Apply sort.")
        # Show the table and sort controls
        self._show_table(sort_controls=True)
        # Sort straight away
        self._apply_sort()

    # Sort using the chosen options
    def _apply_sort(self) -> None:
        # Get the chosen column
        column = self.SORT_CHOICES[self.sort_field.get()]
        # Store the column and direction
        self._sort = (column, self.sort_descending.get())
        # Redraw the table
        self._refresh_table()

    # Open the add page
    def show_add(self) -> None:
        """Menu 6: add a new student."""
        # A data file must be open
        if self.repo.source is None:
            # Tell the user
            messagebox.showinfo(
                APP_TITLE, "Open a marks file first using 'Open another file...'.")
            # Stop here
            return
        # Open an empty form
        self._open_form(None)

    # -- add, update and delete --------------------------------------------
    # Open the form to add or update
    def _open_form(self, student: Student | None) -> None:
        # Remember which student is being edited
        self._editing = student
        # Adding a student
        if student is None:
            # Set the headings
            self._activate("add", "Add a Student Record",
                           "Fill in every field, then press Add student.")
            # Hide the update choices
            self.choice_row.grid_remove()
            # Set the button text
            self.submit_btn.config(text="Add student")
        # Updating a student
        else:
            # Set the headings
            self._activate("update", f"Update {student.name}",
                           "Pick what to change, edit it, then save.")
            # Show the update choices
            self.choice_row.grid(row=0, column=0, columnspan=3, sticky="w",
                                 padx=20, pady=(20, 4))
            # Set the button text
            self.submit_btn.config(text="Save changes")
            # Start with all details editable
            self.update_choice.set("All details")

        # Use blank values or the current details
        values = [""] * len(self.fields) if student is None else [
            student.code, student.name, *student.coursework, student.exam]
        # Go through each box
        for entry, value in zip(self.fields.values(), values):
            # Unlock it
            entry.config(state="normal")
            # Clear it
            entry.delete(0, "end")
            # Insert the value
            entry.insert(0, str(value))
        # Clear old errors
        self.error_lbl.config(text="")
        # Show the form
        self._switch_view(self.form_view)
        # Delayed so a number shortcut is not typed into the first box
        self.after_idle(self.fields["Student number"].focus_set)

    # Apply the update choice
    def _apply_update_choice(self) -> None:
        """Unlock only the field chosen in the update sub-menu."""
        # Get the chosen item
        choice = self.update_choice.get()
        # Start again from the saved values so no hidden edits are kept
        # Get the student being edited
        student = self._editing
        # List the saved values
        values = [student.code, student.name, *student.coursework, student.exam]
        # Go through each box
        for (label, entry), value in zip(self.fields.items(), values):
            # Unlock it so it can be refilled
            entry.config(state="normal")
            # Clear it
            entry.delete(0, "end")
            # Restore the saved value
            entry.insert(0, str(value))
            # If it was not chosen...
            if choice not in ("All details", label):
                # ...lock it
                entry.config(state="disabled")
        # If one item was chosen...
        if choice != "All details":
            # ...move the cursor to it
            self.fields[choice].focus_set()
            # ...and select its text
            self.fields[choice].select_range(0, "end")
        # Clear old errors
        self.error_lbl.config(text="")

    # Save the form
    def _submit_form(self) -> None:
        # Read all the boxes
        code, name, *marks = [entry.get() for entry in self.fields.values()]
        # The original record, if updating
        old = self._editing
        # Validation or saving can fail
        try:
            # Check the values
            student = make_student(code, name, marks)
            # No original means a new student
            if old is None:
                # Add it
                self.repo.add(student)
            # Otherwise...
            else:
                # ...update the old record
                self.repo.update(old.code, student)
        # Invalid details
        except ValueError as exc:
            # Show the message on the form
            self.error_lbl.config(text=str(exc))
            # Stay on the form
            return
        # The file could not be saved
        except OSError as exc:
            # Show an error box
            messagebox.showerror(APP_TITLE, f"Could not save the file:\n{exc}")
            # Stay on the form
            return

        # Choose the wording
        action = "added" if old is None else "updated"
        # Show the saved record
        self._show_saved(student, f"{student.name} was {action} and saved to file.")

    # Show a confirmation page
    def _show_saved(self, student: Student, message: str) -> None:
        """Show the saved record so the user can check it."""
        # Highlight the matching menu option
        key = "add" if self._editing is None else "update"
        # Set the headings
        self._activate(key, "Record Saved", f"Saved to {self.repo.source.name}.")
        # This mode hides the action buttons
        self._mode = "saved"
        # Hide the search panel
        self._show_record_view(with_search=False)
        # Show the record and message
        self._display_record(student, message)
        # Keep keyboard shortcuts working
        self.focus_set()

    # Handle the Cancel button
    def _cancel_form(self) -> None:
        # When adding...
        if self._editing is None:
            # ...go to the welcome screen
            self.show_home()
        # When updating...
        else:
            # ...go back to the student search
            self.show_update()

    # Delete after confirmation
    def _confirm_delete(self, student: Student) -> None:
        # Ask the user; the default answer is No
        if not messagebox.askyesno(
                APP_TITLE,
                f"Delete {student.name} ({student.code})?\n\nThis cannot be undone.",
                icon="warning", default="no"):
            # Stop if not confirmed
            return
        # Saving can fail
        try:
            # Delete the record
            self.repo.delete(student.code)
        # The file could not be saved
        except OSError as exc:
            # Show an error box
            messagebox.showerror(APP_TITLE, f"Could not save the file:\n{exc}")
            # Stop here
            return
        # Confirm the deletion
        messagebox.showinfo(APP_TITLE, f"{student.name} has been deleted.")
        # If students remain...
        if self.repo.students:
            # ...return to the delete page
            self.show_delete()
        # Otherwise...
        else:
            # ...show the welcome screen
            self.show_home()

    # -- helpers -----------------------------------------------------------
    # Check that there are students
    def _has_data(self) -> bool:
        # If there are...
        if self.repo.students:
            # ...allow the action
            return True
        # Otherwise, explain why
        messagebox.showinfo(
            APP_TITLE, "There are no student records yet.\n"
            "Add a student or open another file.")
        # Block the action
        return False

    # This method does not need the object
    @staticmethod
    # Message for the highest or lowest student
    def _tie_note(students: list[Student], word: str) -> str:
        # Their total score
        score = students[0].overall_total
        # Only one student has it
        if len(students) == 1:
            # Return a simple message
            return f"Student with the {word} total score ({score} marks)"
        # List the other tied students
        others = ", ".join(s.name for s in students[1:])
        # Return the tie message
        return (f"{len(students)} students share the {word} score "
                f"({score} marks). Also: {others}")

    # Put students into the table
    def _fill_table(self, students: list[Student]) -> None:
        # Clear the old rows
        self.tree.delete(*self.tree.get_children())
        # Go through the students
        for index, s in enumerate(students):
            # Mark every other row for shading
            tags = ("odd",) if index % 2 else ()
            # If the student failed...
            if s.grade == "F":
                # ...mark the row red
                tags += ("fail",)
            # Add the row, using the student number as its ID
            self.tree.insert(
                "", "end", iid=str(s.code), tags=tags,
                values=(s.name, s.code, s.coursework_total, s.exam,
                        f"{s.percentage:.1f}%", s.grade),
            )

    # Control the table scrollbar
    def _auto_scroll(self, first: str, last: str) -> None:
        """Show the table scrollbar only when it is needed."""
        # If every row fits...
        if float(first) <= 0 and float(last) >= 1:
            # ...hide the scrollbar
            self.table_scroll.grid_remove()
        # Otherwise...
        else:
            # ...show it
            self.table_scroll.grid()
        # Update its position
        self.table_scroll.set(first, last)

    # Sort when a heading is clicked
    def _sort_by(self, column: str) -> None:
        # A second click on an ascending column reverses it
        descending = self._sort == (column, False)
        # Remember the sort
        self._sort = (column, descending)
        # Keep the option 5 controls in step with the table
        # On the sort page only
        if self._mode == "sort":
            # Find the matching option
            for label, key in self.SORT_CHOICES.items():
                # Grade sorting matches percentage sorting
                if key == ("percent" if column == "grade" else column):
                    # Select it
                    self.sort_field.set(label)
            # Match the direction buttons
            self.sort_descending.set(descending)
        # Redraw the table
        self._refresh_table()

    # Redraw the sorted table
    def _refresh_table(self) -> None:
        # Get the sort settings
        column, descending = self._sort
        # Update the arrows
        self._update_headings()
        # Fill the table in sorted order
        self._fill_table(sorted(self.repo.students, key=self.SORT_KEYS[column],
                                reverse=descending))

    # Show the sort arrows
    def _update_headings(self) -> None:
        # Go through the columns
        for key, heading, *_ in self.COLUMNS:
            # Find the sorted column
            if self._sort and self._sort[0] == key:
                # Add an up or down arrow
                heading += "  ▼" if self._sort[1] else "  ▲"
            # Update the heading
            self.tree.heading(key, text=heading)

    # Handle a double-click
    def _open_row(self, event: tk.Event) -> None:
        if self.tree.identify_row(event.y):  # ignore headings and blank space
            # Open the clicked student
            self._open_selected()

    # Open the selected table row
    def _open_selected(self, _event=None) -> None:
        # Get the selection
        selection = self.tree.selection()
        # If nothing is selected...
        if not selection:
            # ...stop
            return
        # Get the student number
        code = int(selection[0])
        # Find the student
        student = self.repo.find(code)
        # Go to the individual record page
        self.show_individual()
        # Find their place in the list
        idx = self._search_results.index(student)
        # Select them
        self.listbox.selection_set(idx)
        # Scroll so they are visible
        self.listbox.see(idx)
        # Show their record
        self._display_record(student)

    # Update the search results
    def _refresh_search(self) -> None:
        # Find matches and sort them by name
        self._search_results = sorted(
            self.repo.search(self.search_var.get()), key=lambda s: s.name.lower())
        # Clear the list
        self.listbox.delete(0, "end")
        # Go through the matches
        for s in self._search_results:
            # Add each one
            self.listbox.insert("end", f"{s.name}  ({s.code})")
        # Count them
        count = len(self._search_results)
        # Show the number of matches
        self.match_lbl.config(
            text=f"{count} match{'' if count == 1 else 'es'}" if count
            else "No matching students")
        # Clear the displayed record
        self._display_record(None)

    # Handle Enter in the search box
    def _select_first_result(self, _event=None) -> None:
        # If there are matches...
        if self._search_results:
            # ...clear the old selection
            self.listbox.selection_clear(0, "end")
            # ...select the first one
            self.listbox.selection_set(0)
            # ...and show it
            self._display_record(self._search_results[0])

    # Handle a click in the list
    def _on_list_select(self, _event=None) -> None:
        # Get the selection
        selection = self.listbox.curselection()
        # If something is selected...
        if selection:
            # ...show that student
            self._display_record(self._search_results[selection[0]])

    # -- file handling -----------------------------------------------------
    # Show the data file name
    def _refresh_source_label(self) -> None:
        # Use a message if no file is loaded
        name = self.repo.source.name if self.repo.source else "No file loaded"
        # Update the label
        self.source_lbl.config(text=f"Data file: {name}")

    # Load a data file
    def load_file(self, path: Path) -> None:
        # Loading can fail
        try:
            # Read the file
            self.repo.load(path)
        # It could not be used
        except DataLoadError as exc:
            # Show the reason
            messagebox.showerror(APP_TITLE, str(exc))
            # Keep the current data
            return
        # Update the file name
        self._refresh_source_label()
        self.show_home()  # new data also stays hidden until a button is clicked
        # Report any skipped lines
        report_warnings(self.repo)

    # Let the user choose a file
    def choose_file(self) -> None:
        # Open the file chooser
        path = filedialog.askopenfilename(
            title="Select student marks file",
            filetypes=[("Text files", "*.txt"), ("All files", "*.*")],
        )
        # If a file was chosen...
        if path:
            # ...load it
            self.load_file(Path(path))


# Show loading warnings
def report_warnings(repo: StudentRepository) -> None:
    # Only if there are any
    if repo.warnings:
        # Show no more than 12
        shown = "\n".join(repo.warnings[:12])
        # Say how many more there are
        extra = (f"\n...and {len(repo.warnings) - 12} more."
                 if len(repo.warnings) > 12 else "")
        # Display the warning box
        messagebox.showwarning(
            APP_TITLE, f"Data loaded with some issues:\n\n{shown}{extra}")


# --------------------------------------------------------------------------
# Entry point
# --------------------------------------------------------------------------
# Program entry point
def main() -> None:
    # Create the app
    app = StudentManagerApp(StudentRepository())
    # Look for the data file
    path = locate_data_file()
    # If it was found...
    if path is not None:
        # ...load it once the window has opened
        app.after(200, lambda: app.load_file(path))
    # Otherwise...
    else:
        # ...explain how to choose a file
        app.after(200, lambda: messagebox.showinfo(
            APP_TITLE,
            f"'{DATA_FILENAME}' was not found.\n"
            "Use 'Open another file...' to select it."))
    # Keep the window running
    app.mainloop()


# Run only when this file is started directly
if __name__ == "__main__":
    # Start the app
    main()
