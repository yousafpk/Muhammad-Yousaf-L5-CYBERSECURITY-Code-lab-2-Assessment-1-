"""
Maths Quiz - Professional Edition (Tkinter)

Features: three difficulty levels, per-question timer, review table,
persistent leaderboard and a dark / light theme toggle.
"""

# Standard library modules used by the app
import json
import math
import os
import random
import tkinter as tk
from datetime import datetime, timezone
from tkinter import messagebox, ttk

# ---------------------------------------------------------------------------
# Settings
# ---------------------------------------------------------------------------
# Folder containing this script, so the scores file is always saved beside it
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
SCORES_FILE = os.path.join(BASE_DIR, "scores.json")
# Quiz and leaderboard limits
MAX_QUESTIONS = 10
LEADERBOARD_SIZE = 5
MAX_NAME_LENGTH = 20
# How long feedback stays on screen (in milliseconds)
FEEDBACK_DELAY_MS = 1200
DEFAULT_THEME = "dark"
FONT = "Segoe UI"

# Rules for each level: operators, number range, decimals and seconds per question
DIFFICULTY_SETTINGS = {
    "Easy": {"operators": ["+", "-", "*"], "min": 1, "max": 10, "allow_decimal": False, "timer": 30},
    "Medium": {"operators": ["+", "-", "*", "/"], "min": 1, "max": 50, "allow_decimal": False, "timer": 20},
    "Hard": {"operators": ["+", "-", "*", "/"], "min": -50, "max": 100, "allow_decimal": True, "timer": 15},
}

# Symbols shown on screen in place of the Python operators
OPERATOR_SYMBOLS = {"+": "+", "-": "\u2212", "*": "\u00d7", "/": "\u00f7"}

# Colour sets for dark mode and light mode
THEMES = {
    "dark": {
        "bg": "#0f172a", "card": "#1e293b", "card_alt": "#273449", "input_bg": "#0f172a",
        "text": "#e5e7eb", "muted": "#94a3b8", "border": "#334155",
        "accent": "#6366f1", "accent_hover": "#818cf8", "accent_text": "#ffffff",
        "good": "#22c55e", "bad": "#ef4444", "warn": "#f59e0b",
    },
    "light": {
        "bg": "#f1f5f9", "card": "#ffffff", "card_alt": "#eef2ff", "input_bg": "#ffffff",
        "text": "#0f172a", "muted": "#64748b", "border": "#cbd5e1",
        "accent": "#4f46e5", "accent_hover": "#6366f1", "accent_text": "#ffffff",
        "good": "#16a34a", "bad": "#dc2626", "warn": "#d97706",
    },
}


# ---------------------------------------------------------------------------
# Quiz logic
# ---------------------------------------------------------------------------
# Work out a sum, refusing division by zero and unknown operators
def safe_calculate(n1, op, n2):
    if op == "+":
        return n1 + n2
    if op == "-":
        return n1 - n2
    if op == "*":
        return n1 * n2
    if op == "/":
        if n2 == 0:
            raise ZeroDivisionError("Cannot divide by zero")
        return n1 / n2
    raise ValueError("Invalid operator")


# Round to 2 decimal places on decimal levels, otherwise return a whole number
def format_answer(ans, allow_decimal):
    return round(float(ans), 2) if allow_decimal else int(round(ans))


# Check what the user typed before using it
def parse_number(text):
    """Turn text into a float, or return None if it is not a usable number."""
    try:
        value = float(text.strip())
    except (ValueError, AttributeError):
        return None
    # Reject "nan" and "inf", which float() would otherwise accept
    if math.isnan(value) or math.isinf(value):
        return None
    return value


# Tidy numbers before showing them
def format_number(value, wrap_negative=False):
    """Pretty-print a number: 5.0 -> '5', 3.50 -> '3.5', None -> a dash."""
    if value is None:
        return "\u2014"
    if isinstance(value, float):
        text = str(int(value)) if value.is_integer() else f"{value:.2f}".rstrip("0").rstrip(".")
    else:
        text = str(value)
    # Put brackets around negative numbers so questions are easier to read
    if wrap_negative and value < 0:
        return f"({text})"
    return text


# Stores one question and checks the user's answer
class Question:
    # Save both numbers and the operator, then calculate the correct answer
    def __init__(self, n1, op, n2, allow_decimal=False):
        self.n1 = n1
        self.op = op
        self.n2 = n2
        self.allow_decimal = allow_decimal
        self.answer = format_answer(safe_calculate(n1, op, n2), allow_decimal)

    # Build the question text shown on screen
    def text(self):
        return (f"{format_number(self.n1, True)} {OPERATOR_SYMBOLS[self.op]} "
                f"{format_number(self.n2, True)} = ?")

    # Compare the user's answer with the correct one
    def check(self, user_input):
        """Returns (is_correct, parsed_value, expected_answer)."""
        value = parse_number(user_input)
        if value is None:
            return False, None, self.answer
        # Decimal answers are compared with a small tolerance
        if self.allow_decimal:
            parsed = round(value, 2)
            return abs(parsed - self.answer) <= 0.005, parsed, self.answer
        parsed = int(value) if value.is_integer() else value
        return value == self.answer, parsed, self.answer


# Handles the quiz rules and progress, separately from the screen
class QuizEngine:
    # Set up a new quiz with the score and history cleared
    def __init__(self, difficulty_name="Easy", max_questions=MAX_QUESTIONS):
        self.settings = DIFFICULTY_SETTINGS[difficulty_name]
        self.max_questions = max_questions
        self.difficulty_name = difficulty_name
        self.score = 0
        self.asked = 0
        self.history = []
        self.current_question = None
        self.rng = random.Random()

    # Pick a random number with 1 decimal place
    def _random_decimal(self, low, high, avoid_small=False):
        while True:
            value = round(self.rng.uniform(low, high), 1)
            # For divisors, avoid zero and values close to zero
            if not avoid_small or abs(value) >= 1:
                return value

    # Create a random question that suits the chosen level
    def new_question(self):
        ops = self.settings["operators"]
        low, high = self.settings["min"], self.settings["max"]
        allow = self.settings["allow_decimal"]
        op = self.rng.choice(ops)

        # Decimal numbers for levels that allow them
        if allow:
            a = self._random_decimal(low, high)
            b = self._random_decimal(low, high, avoid_small=(op == "/"))
        # Whole-number division is built backwards from the divisor
        elif op == "/":
            b = self.rng.randint(max(1, low), high)
            a = b * self.rng.randint(1, 10)       # always divides evenly
        # All other whole-number questions
        else:
            a = self.rng.randint(low, high)
            b = self.rng.randint(low, high)

        self.current_question = Question(a, op, b, allow)
        return self.current_question

    # Mark the answer, update the score and keep it for the review table
    def submit_answer(self, text):
        correct, parsed, expected = self.current_question.check(text)
        self.asked += 1
        if correct:
            self.score += 1
        self.history.append((self.current_question.text(), parsed, expected, correct))
        return correct, parsed, expected

    # True once every question has been answered
    def is_finished(self):
        return self.asked >= self.max_questions

    # Final score as a percentage
    def percentage(self):
        return round(100 * self.score / self.max_questions) if self.max_questions else 0

    # Turn the percentage into a grade and a message
    def grade(self):
        pct = self.percentage()
        if pct >= 90:
            return "A+", "Outstanding!"
        if pct >= 80:
            return "A", "Excellent work!"
        if pct >= 70:
            return "B", "Great job!"
        if pct >= 60:
            return "C", "Good effort!"
        if pct >= 50:
            return "D", "Keep practising!"
        return "F", "Don't give up, try again!"


# Keeps the top scores and stores them in a JSON file
class Leaderboard:
    # Load any saved scores when the app starts
    def __init__(self, filename=SCORES_FILE, size=LEADERBOARD_SIZE):
        self.filename = filename
        self.size = size
        self.scores = self._load()

    # Return an empty list if the file is missing, unreadable or not a list
    def _load(self):
        if not os.path.exists(self.filename):
            return []
        try:
            with open(self.filename, "r", encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, ValueError):
            return []
        return data if isinstance(data, list) else []

    # Write scores to the file; if saving fails, the app carries on
    def _save(self):
        try:
            with open(self.filename, "w", encoding="utf-8") as f:
                json.dump(self.scores, f, indent=2)
        except OSError:
            pass

    # Add a score, rank the list and keep only the best ones
    def add_score(self, name, score, difficulty):
        self.scores.append({
            "name": name, "score": score, "difficulty": difficulty,
            "date": datetime.now(timezone.utc).isoformat(),
        })
        # Highest score first; for ties, the earlier score ranks higher
        self.scores.sort(key=lambda x: (-x["score"], x["date"]))
        self.scores = self.scores[:self.size]
        self._save()

    # Return a copy so the stored list is not changed by accident
    def top_scores(self):
        return list(self.scores)


# ---------------------------------------------------------------------------
# GUI
# ---------------------------------------------------------------------------
# The window: builds the screens and responds to the user
class QuizGUI:
    # Set up the window, app state and widgets, then show the start screen
    def __init__(self, master):
        self.master = master
        master.title("Maths Quiz")
        master.geometry("1020x680")
        master.minsize(940, 640)

        self.theme_name = DEFAULT_THEME
        self.colors = THEMES[DEFAULT_THEME]
        self.difficulty = tk.StringVar(value="Easy")
        self.player_name = tk.StringVar(value="Player")
        self.answer_var = tk.StringVar()

        # IDs of scheduled events (so they can be cancelled) and current quiz state
        self.timer_id = None
        self.next_id = None
        self.time_left = 0
        self.locked = False
        self.feedback_kind = "muted"

        self.engine = QuizEngine("Easy")
        self.leaderboard = Leaderboard()

        # The "clam" theme allows custom colours
        self.style = ttk.Style()
        self.style.theme_use("clam")
        self.style.layout("Treeview", [("Treeview.treearea", {"sticky": "nswe"})])

        self._build_layout()
        self.apply_theme(DEFAULT_THEME)
        self._update_difficulty_info()
        self._refresh_leaderboard()
        self.show_start_screen()

    # -- layout -------------------------------------------------------------
    # Arrange the header, sidebar, main area and footer
    def _build_layout(self):
        self.container = ttk.Frame(self.master, style="Bg.TFrame", padding=18)
        self.container.pack(fill="both", expand=True)

        # header
        header = ttk.Frame(self.container, style="Bg.TFrame")
        header.pack(fill="x", pady=(0, 14))
        titles = ttk.Frame(header, style="Bg.TFrame")
        titles.pack(side="left")
        ttk.Label(titles, text="Maths Quiz", style="AppTitle.TLabel").pack(anchor="w")
        ttk.Label(titles, text="Sharpen your mental arithmetic", style="AppSub.TLabel").pack(anchor="w")
        self.theme_button = ttk.Button(header, style="Ghost.TButton", command=self._toggle_theme)
        self.theme_button.pack(side="right")

        # body
        body = ttk.Frame(self.container, style="Bg.TFrame")
        body.pack(fill="both", expand=True)
        self._build_sidebar(body)
        self.main = ttk.Frame(body, style="Card.TFrame", padding=26)
        self.main.pack(side="left", fill="both", expand=True)
        self._build_start_screen()
        self._build_quiz_screen()
        self._build_end_screen()

        # footer
        self.footer_status = ttk.Label(self.container, text="Ready", style="Status.TLabel")
        self.footer_status.pack(fill="x", pady=(10, 0))

    # Left panel: player name, difficulty and leaderboard
    def _build_sidebar(self, parent):
        side = ttk.Frame(parent, style="Card.TFrame", padding=18, width=290)
        side.pack(side="left", fill="y", padx=(0, 14))
        side.pack_propagate(False)

        ttk.Label(side, text="PLAYER", style="Section.TLabel").pack(anchor="w")
        # Stop the name going over the maximum length while typing
        vcmd = (self.master.register(lambda s: len(s) <= MAX_NAME_LENGTH), "%P")
        self.name_entry = ttk.Entry(side, textvariable=self.player_name, validate="key",
                                    validatecommand=vcmd, font=(FONT, 11))
        self.name_entry.pack(fill="x", pady=(6, 16))

        ttk.Label(side, text="DIFFICULTY", style="Section.TLabel").pack(anchor="w")
        self.diff_combo = ttk.Combobox(side, state="readonly", font=(FONT, 11),
                                       values=list(DIFFICULTY_SETTINGS.keys()),
                                       textvariable=self.difficulty)
        self.diff_combo.pack(fill="x", pady=(6, 18))
        self.diff_combo.bind("<<ComboboxSelected>>", self._on_difficulty_change)

        ttk.Separator(side).pack(fill="x", pady=(0, 14))
        ttk.Label(side, text="LEADERBOARD", style="Section.TLabel").pack(anchor="w", pady=(0, 6))
        self.lb_tree = ttk.Treeview(side, columns=("rank", "player", "score", "level"),
                                    show="headings", height=LEADERBOARD_SIZE, selectmode="none")
        for col, title, width, anchor in (("rank", "#", 32, "center"), ("player", "Player", 108, "w"),
                                          ("score", "Pts", 42, "center"), ("level", "Level", 66, "w")):
            self.lb_tree.heading(col, text=title)
            self.lb_tree.column(col, width=width, anchor=anchor, stretch=False)
        self.lb_tree.pack(fill="x")

    # Welcome screen with level details and the Start button
    def _build_start_screen(self):
        f = self.start_frame = ttk.Frame(self.main, style="Card.TFrame")
        ttk.Label(f, text="Ready to test your maths?", style="Title.TLabel").pack(pady=(70, 8))
        ttk.Label(f, text=f"{MAX_QUESTIONS} questions  \u00b7  beat the clock  \u00b7  climb the leaderboard",
                  style="Muted.TLabel").pack()
        self.start_info = ttk.Label(f, text="", style="Card.TLabel", justify="center")
        self.start_info.pack(pady=30)
        ttk.Button(f, text="Start Quiz", style="Accent.TButton", command=self._start_quiz).pack(ipadx=24)

    # Screen with the timer, question, answer box and buttons
    def _build_quiz_screen(self):
        f = self.quiz_frame = ttk.Frame(self.main, style="Card.TFrame")

        top = ttk.Frame(f, style="Card.TFrame")
        top.pack(fill="x")
        self.progress_label = ttk.Label(top, text="", style="Muted.TLabel")
        self.progress_label.pack(side="left")
        self.score_label = ttk.Label(top, text="", style="CardBold.TLabel")
        self.score_label.pack(side="right")

        self.timer_bar = ttk.Progressbar(f, style="Timer.Horizontal.TProgressbar", mode="determinate")
        self.timer_bar.pack(fill="x", pady=(14, 4))
        self.timer_label = ttk.Label(f, text="", style="Muted.TLabel")
        self.timer_label.pack(anchor="e")

        inset = ttk.Frame(f, style="Inset.TFrame", padding=(20, 40))
        inset.pack(fill="x", pady=(14, 0))
        self.question_label = ttk.Label(inset, text="", style="Question.TLabel",
                                        anchor="center", justify="center")
        self.question_label.pack(fill="x")

        self.answer_entry = ttk.Entry(f, textvariable=self.answer_var, font=(FONT, 22),
                                      justify="center", width=12)
        self.answer_entry.pack(pady=(26, 4))
        # Pressing Enter also submits the answer
        self.answer_entry.bind("<Return>", lambda e: self._submit_answer())
        self.hint_label = ttk.Label(f, text="", style="Muted.TLabel")
        self.hint_label.pack()

        buttons = ttk.Frame(f, style="Card.TFrame")
        buttons.pack(pady=18)
        self.submit_btn = ttk.Button(buttons, text="Submit", style="Accent.TButton", command=self._submit_answer)
        self.skip_btn = ttk.Button(buttons, text="Skip", style="Ghost.TButton", command=self._skip_question)
        self.quit_btn = ttk.Button(buttons, text="Quit", style="Ghost.TButton", command=self._confirm_quit)
        for btn in (self.submit_btn, self.skip_btn, self.quit_btn):
            btn.pack(side="left", padx=6)

        self.feedback_label = ttk.Label(f, text="", style="Feedback.TLabel", anchor="center")
        self.feedback_label.pack(fill="x")

    # Results screen with the grade and a review of every answer
    def _build_end_screen(self):
        f = self.end_frame = ttk.Frame(self.main, style="Card.TFrame")
        ttk.Label(f, text="Quiz complete!", style="Title.TLabel").pack(pady=(4, 2))
        self.end_summary = ttk.Label(f, text="", style="Muted.TLabel")
        self.end_summary.pack()

        stats = ttk.Frame(f, style="Card.TFrame")
        stats.pack(pady=10)
        self.grade_label = ttk.Label(stats, text="", style="Stat.TLabel")
        self.grade_label.pack(side="left", padx=(0, 18))
        self.grade_comment = ttk.Label(stats, text="", style="CardBold.TLabel")
        self.grade_comment.pack(side="left")

        table = ttk.Frame(f, style="Card.TFrame")
        table.pack(fill="both", expand=True)
        self.review_tree = ttk.Treeview(table, columns=("no", "question", "yours", "answer", "result"),
                                        show="headings", selectmode="none")
        for col, title, width, anchor in (("no", "#", 40, "center"), ("question", "Question", 190, "w"),
                                          ("yours", "Your answer", 110, "center"),
                                          ("answer", "Correct answer", 120, "center"),
                                          ("result", "Result", 80, "center")):
            self.review_tree.heading(col, text=title)
            self.review_tree.column(col, width=width, anchor=anchor)
        scrollbar = ttk.Scrollbar(table, orient="vertical", command=self.review_tree.yview)
        self.review_tree.configure(yscrollcommand=scrollbar.set)
        self.review_tree.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

        buttons = ttk.Frame(f, style="Card.TFrame")
        buttons.pack(pady=(14, 0))
        self.save_btn = ttk.Button(buttons, text="Save Score", style="Accent.TButton", command=self._save_score)
        self.save_btn.pack(side="left", padx=6)
        ttk.Button(buttons, text="Play Again", style="Ghost.TButton", command=self._start_quiz).pack(side="left", padx=6)
        ttk.Button(buttons, text="Home", style="Ghost.TButton", command=self.show_start_screen).pack(side="left", padx=6)

    # -- theming ------------------------------------------------------------
    # Shared button styling, including hover and disabled colours
    def _style_button(self, name, bg, fg, hover, disabled_bg, disabled_fg):
        s = self.style
        s.configure(name, background=bg, foreground=fg, bordercolor=bg, lightcolor=bg, darkcolor=bg,
                    focuscolor=bg, focusthickness=0, padding=(20, 10), relief="flat",
                    borderwidth=1, font=(FONT, 11, "bold"))
        s.map(name,
              background=[("disabled", disabled_bg), ("pressed", hover), ("active", hover)],
              foreground=[("disabled", disabled_fg)],
              bordercolor=[("disabled", disabled_bg), ("active", hover)],
              lightcolor=[("disabled", disabled_bg), ("active", hover)],
              darkcolor=[("disabled", disabled_bg), ("active", hover)])

    # Apply the chosen colours to every part of the window
    def apply_theme(self, name):
        self.theme_name = name
        c = self.colors = THEMES[name]
        s = self.style
        self.master.configure(bg=c["bg"])

        s.configure(".", background=c["card"], foreground=c["text"], font=(FONT, 11))
        s.configure("Bg.TFrame", background=c["bg"])
        s.configure("Card.TFrame", background=c["card"])
        s.configure("Inset.TFrame", background=c["card_alt"])

        s.configure("AppTitle.TLabel", background=c["bg"], foreground=c["text"], font=(FONT, 22, "bold"))
        s.configure("AppSub.TLabel", background=c["bg"], foreground=c["muted"], font=(FONT, 11))
        s.configure("Status.TLabel", background=c["bg"], foreground=c["muted"], font=(FONT, 10))
        s.configure("Card.TLabel", background=c["card"], foreground=c["text"])
        s.configure("CardBold.TLabel", background=c["card"], foreground=c["text"], font=(FONT, 12, "bold"))
        s.configure("Muted.TLabel", background=c["card"], foreground=c["muted"])
        s.configure("Section.TLabel", background=c["card"], foreground=c["muted"], font=(FONT, 9, "bold"))
        s.configure("Title.TLabel", background=c["card"], foreground=c["text"], font=(FONT, 24, "bold"))
        s.configure("Stat.TLabel", background=c["card"], foreground=c["accent"], font=(FONT, 40, "bold"))
        s.configure("Question.TLabel", background=c["card_alt"], foreground=c["text"], font=(FONT, 40, "bold"))
        s.configure("Feedback.TLabel", background=c["card"], foreground=c["text"], font=(FONT, 14, "bold"))

        self._style_button("Accent.TButton", c["accent"], c["accent_text"], c["accent_hover"],
                           c["border"], c["muted"])
        self._style_button("Ghost.TButton", c["card_alt"], c["text"], c["border"],
                           c["card_alt"], c["muted"])

        s.configure("TEntry", fieldbackground=c["input_bg"], foreground=c["text"], insertcolor=c["text"],
                    bordercolor=c["border"], lightcolor=c["border"], darkcolor=c["border"], padding=7)
        s.map("TEntry",
              fieldbackground=[("disabled", c["card_alt"])],
              foreground=[("disabled", c["muted"])],
              bordercolor=[("focus", c["accent"])],
              lightcolor=[("focus", c["accent"])],
              darkcolor=[("focus", c["accent"])])

        s.configure("TCombobox", fieldbackground=c["input_bg"], background=c["card_alt"],
                    foreground=c["text"], arrowcolor=c["text"], bordercolor=c["border"],
                    lightcolor=c["border"], darkcolor=c["border"], selectbackground=c["input_bg"],
                    selectforeground=c["text"], padding=7)
        s.map("TCombobox",
              fieldbackground=[("readonly", c["input_bg"]), ("disabled", c["card_alt"])],
              foreground=[("readonly", c["text"]), ("disabled", c["muted"])],
              selectbackground=[("readonly", c["input_bg"])],
              selectforeground=[("readonly", c["text"])],
              arrowcolor=[("disabled", c["muted"])])
        self._style_combo_popdown()

        s.configure("TSeparator", background=c["border"])

        s.configure("Treeview", background=c["card"], fieldbackground=c["card"], foreground=c["text"],
                    rowheight=30, borderwidth=0, font=(FONT, 10))
        s.map("Treeview", background=[("selected", c["card"])], foreground=[("selected", c["text"])])
        s.configure("Treeview.Heading", background=c["card_alt"], foreground=c["muted"], relief="flat",
                    font=(FONT, 10, "bold"), padding=(6, 7), borderwidth=0)
        s.map("Treeview.Heading", background=[("active", c["border"])])
        s.configure("Vertical.TScrollbar", background=c["card_alt"], troughcolor=c["card"],
                    arrowcolor=c["muted"], bordercolor=c["card"], lightcolor=c["card_alt"],
                    darkcolor=c["card_alt"])

        # Two timer bar styles: normal and low on time
        for style_name, color in (("Timer.Horizontal.TProgressbar", c["accent"]),
                                  ("Low.Horizontal.TProgressbar", c["bad"])):
            s.configure(style_name, troughcolor=c["card_alt"], background=color, bordercolor=c["card"],
                        lightcolor=color, darkcolor=color, thickness=10)

        # Colour tags for correct and wrong rows
        for tree in (self.lb_tree, self.review_tree):
            tree.tag_configure("good", foreground=c["good"])
            tree.tag_configure("bad", foreground=c["bad"])

        self.theme_button.config(text="\u2600  Light mode" if name == "dark" else "\u263e  Dark mode")
        self.feedback_label.config(foreground=c[self.feedback_kind])

    def _style_combo_popdown(self):
        """The drop-down list of a Combobox is a plain Tk listbox, so colour it directly."""
        c = self.colors
        try:
            popdown = self.master.tk.call("ttk::combobox::PopdownWindow", self.diff_combo)
            self.master.tk.call(f"{popdown}.f.l", "configure",
                                "-background", c["input_bg"], "-foreground", c["text"],
                                "-selectbackground", c["accent"], "-selectforeground", c["accent_text"])
        except tk.TclError:
            pass

    # Switch between dark and light mode
    def _toggle_theme(self):
        self.apply_theme("light" if self.theme_name == "dark" else "dark")

    # -- screens ------------------------------------------------------------
    # Show one screen and hide the others
    def _show(self, frame):
        for f in (self.start_frame, self.quiz_frame, self.end_frame):
            f.pack_forget()
        frame.pack(fill="both", expand=True)

    # Lock the name and difficulty while a quiz is running
    def _set_settings_enabled(self, enabled):
        self.name_entry.config(state="normal" if enabled else "disabled")
        self.diff_combo.config(state="readonly" if enabled else "disabled")

    # Stop any timers and return to the start screen
    def show_start_screen(self):
        self._cancel_timers()
        self._set_settings_enabled(True)
        self._update_difficulty_info()
        self._show(self.start_frame)
        self.footer_status.config(text="Ready.")

    # Show the rules of the selected level
    def _update_difficulty_info(self):
        name = self.difficulty.get()
        cfg = DIFFICULTY_SETTINGS[name]
        ops = "  ".join(OPERATOR_SYMBOLS[op] for op in cfg["operators"])
        lines = [f"{name} level", f"Operators:  {ops}",
                 f"Numbers:  {cfg['min']} to {cfg['max']}" + ("  (with decimals)" if cfg["allow_decimal"] else ""),
                 f"Time limit:  {cfg['timer']} seconds per question"]
        self.start_info.config(text="\n".join(lines))

    # Runs when a new difficulty is chosen
    def _on_difficulty_change(self, event=None):
        self._update_difficulty_info()
        self.footer_status.config(text=f"Difficulty set to {self.difficulty.get()}.")

    # -- quiz flow ----------------------------------------------------------
    # Check the player's name, then begin a new quiz
    def _start_quiz(self):
        name = self.player_name.get().strip()
        if not name:
            messagebox.showwarning("Name required", "Please enter your name first.")
            self._show(self.start_frame)
            self._set_settings_enabled(True)
            return
        self.player_name.set(name)
        self.engine = QuizEngine(self.difficulty.get(), MAX_QUESTIONS)
        self._cancel_timers()
        self._set_settings_enabled(False)
        self._show(self.quiz_frame)
        self.footer_status.config(text=f"Quiz started on {self.engine.difficulty_name}. Good luck, {name}!")
        self._present_next_question()

    # Show the next question, or the results if the quiz is over
    def _present_next_question(self):
        self._cancel_timers()
        if self.engine.is_finished():
            self._end_quiz()
            return

        q = self.engine.new_question()
        self.locked = False
        self.progress_label.config(text=f"Question {self.engine.asked + 1} of {self.engine.max_questions}")
        self.score_label.config(text=f"Score: {self.engine.score}")
        self.question_label.config(text=q.text())
        self.hint_label.config(text="Round to 2 decimal places if needed" if q.allow_decimal
                               else "Enter a whole number")
        self._set_feedback("", "muted")
        self.answer_entry.config(state="normal")
        self.answer_var.set("")
        self.answer_entry.focus_set()
        for btn in (self.submit_btn, self.skip_btn):
            btn.config(state="normal")
        self._start_timer(self.engine.settings["timer"])

    # Accept a typed answer only if it is a valid number
    def _submit_answer(self):
        # Ignore extra presses once a question has been answered
        if self.locked:
            return
        text = self.answer_var.get().strip()
        if parse_number(text) is None:
            self._set_feedback("Please enter a valid number.", "warn")
            return
        self._resolve_question(text, "answer")

    # A skipped question counts as incorrect
    def _skip_question(self):
        if not self.locked:
            self._resolve_question("", "skip")

    def _resolve_question(self, text, reason):
        """Record the answer, show feedback, then move on after a short pause."""
        self._cancel_timers()
        self.locked = True
        self.answer_entry.config(state="disabled")
        for btn in (self.submit_btn, self.skip_btn):
            btn.config(state="disabled")

        correct, _, expected = self.engine.submit_answer(text)
        answer = format_number(expected)
        if correct:
            self._set_feedback("\u2713  Correct!", "good")
        elif reason == "skip":
            self._set_feedback(f"Skipped. The answer was {answer}.", "warn")
        elif reason == "timeout":
            self._set_feedback(f"Time's up! The answer was {answer}.", "warn")
        else:
            self._set_feedback(f"\u2717  Incorrect. The answer was {answer}.", "bad")

        self.score_label.config(text=f"Score: {self.engine.score}")
        self.next_id = self.master.after(FEEDBACK_DELAY_MS, self._present_next_question)

    # Show a message and remember its type, so theme changes recolour it
    def _set_feedback(self, text, kind="muted"):
        self.feedback_kind = kind
        self.feedback_label.config(text=text, foreground=self.colors[kind])

    # Display the final grade and fill in the review table
    def _end_quiz(self):
        self._cancel_timers()
        e = self.engine
        grade, comment = e.grade()
        self.end_summary.config(text=f"{self.player_name.get()}, you scored {e.score} out of "
                                     f"{e.max_questions} ({e.percentage()}%) on {e.difficulty_name}")
        self.grade_label.config(text=grade)
        self.grade_comment.config(text=comment)

        self.review_tree.delete(*self.review_tree.get_children())
        for i, (qtext, user, expected, correct) in enumerate(e.history, 1):
            self.review_tree.insert("", "end", tags=("good" if correct else "bad",),
                                    values=(i, qtext, format_number(user), format_number(expected),
                                            "\u2713 Correct" if correct else "\u2717 Wrong"))
        self.save_btn.config(state="normal", text="Save Score")
        self._show(self.end_frame)
        self.footer_status.config(text="Quiz finished.")

    # Save the result, then disable the button to prevent saving twice
    def _save_score(self):
        name = self.player_name.get().strip()
        if not name:
            messagebox.showwarning("Name required", "Please enter a name.")
            return
        self.leaderboard.add_score(name, self.engine.score, self.engine.difficulty_name)
        self.save_btn.config(state="disabled", text="Saved \u2713")
        self._refresh_leaderboard()
        self.footer_status.config(text="Score saved to the leaderboard.")

    # Ask before leaving a quiz (the timer keeps running while asking)
    def _confirm_quit(self):
        if messagebox.askyesno("Quit quiz", "Quit this quiz and return to the menu?"):
            self.show_start_screen()

    # Redraw the leaderboard table
    def _refresh_leaderboard(self):
        self.lb_tree.delete(*self.lb_tree.get_children())
        for rank, entry in enumerate(self.leaderboard.top_scores(), 1):
            self.lb_tree.insert("", "end", values=(rank, entry.get("name", "?"), entry.get("score", 0),
                                                   entry.get("difficulty", "")))

    # -- timer --------------------------------------------------------------
    # Start the countdown for the current question
    def _start_timer(self, seconds):
        self.time_left = seconds
        self.timer_bar.config(maximum=seconds)
        self._tick()

    # Update the timer once a second; the bar turns red in the last 5 seconds
    def _tick(self):
        self.timer_label.config(text=f"Time left: {self.time_left}s")
        low = self.time_left <= 5
        self.timer_bar.config(value=self.time_left,
                              style="Low.Horizontal.TProgressbar" if low else "Timer.Horizontal.TProgressbar")
        if self.time_left <= 0:
            self.timer_id = None
            self._resolve_question("", "timeout")
            return
        self.time_left -= 1
        self.timer_id = self.master.after(1000, self._tick)

    # Cancel pending events so old timers cannot affect a new screen
    def _cancel_timers(self):
        for attr in ("timer_id", "next_id"):
            after_id = getattr(self, attr)
            if after_id:
                try:
                    self.master.after_cancel(after_id)
                except tk.TclError:
                    pass
            setattr(self, attr, None)

    # Stop the timers before closing the window
    def on_close(self):
        self._cancel_timers()
        self.master.destroy()


# Create the window and start the app
def main():
    root = tk.Tk()
    app = QuizGUI(root)
    root.protocol("WM_DELETE_WINDOW", app.on_close)
    root.mainloop()


# Run only when this file is started directly
if __name__ == "__main__":
    main()
