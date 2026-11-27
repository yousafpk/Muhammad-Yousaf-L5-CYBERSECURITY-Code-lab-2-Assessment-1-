"""
Alexa, Tell Me a Joke  (Exercise 2)

Reads randomJokes.txt, where every line is a joke in the form
    - Setup of the joke?The punchline.
and tells jokes one at a time: the setup first, the punchline when asked.
"""

# Work with file and folder paths
import os
# Pick and shuffle jokes randomly
import random
# Remove bullets or numbers from the start of a line
import re
# Tkinter is the GUI library
import tkinter as tk
# File chooser, pop-up boxes and themed widgets
from tkinter import filedialog, messagebox, ttk

# Name of the file that holds the jokes
JOKE_FILE = "randomJokes.txt"
# Font used across the app
FONT = "Segoe UI"

# colours
# Window background, header and card colours
BG = "#eef2f7"
HEADER = "#1e1b4b"
CARD = "#ffffff"
# Normal text, faded text and border colours
TEXT = "#0f172a"
MUTED = "#64748b"
BORDER = "#e2e8f0"
# Main button colours
ACCENT = "#4f46e5"
ACCENT_HOVER = "#6366f1"
# Secondary button colours
GHOST = "#eef2ff"
GHOST_HOVER = "#e0e7ff"
GHOST_TEXT = "#3730a3"
# Quit button colours
QUIT = "#fee2e2"
QUIT_HOVER = "#fecaca"
QUIT_TEXT = "#b91c1c"
# Colour for warning messages
WARN = "#b45309"

# Number of steps in the punchline fade
FADE_STEPS = 10
# Delay between fade steps, in milliseconds
FADE_DELAY_MS = 30

# only used if randomJokes.txt can't be found
# List of (setup, punchline) pairs
BACKUP_JOKES = [
    ("Why did the chicken cross the road?", "To get to the other side."),
    ("What happens if you boil a clown?", "You get a laughing stock."),
    ("Why don't scientists trust atoms?", "Because they make up everything."),
    ("What do you call a fake noodle?", "An impasta."),
    ("Why did the scarecrow win an award?", "He was outstanding in his field."),
]


# ---------------------------------------------------------------------------
# Reading the jokes
# ---------------------------------------------------------------------------
# Turn one line of text into a joke
def parse_joke(line):
    """Split 'Setup?Punchline' into (setup, punchline), or return None if the line isn't a joke."""
    # Trim spaces, then remove any leading bullet or number
    line = re.sub(r"^\s*(?:[-\u2022*]|\d+[.)])\s*", "", line.strip())   # remove a leading "- " or "1. "
    # A joke needs a question mark...
    if "?" not in line:
        # ...otherwise skip the line
        return None
    # Split only at the first question mark
    setup, punchline = line.split("?", 1)
    # Trim spaces from both parts
    setup, punchline = setup.strip(), punchline.strip()
    # Both parts must contain text
    if not setup or not punchline:
        # Skip incomplete jokes
        return None
    # Put the question mark back on the setup
    return setup + "?", punchline


# Read all the jokes from a file
def load_jokes(path):
    """Return a list of (setup, punchline) tuples, or an empty list if the file can't be read."""
    # Try UTF-8 first, then the Windows encoding
    for encoding in ("utf-8-sig", "cp1252"):
        # Reading can fail, so catch errors
        try:
            # Open the file; it closes automatically
            with open(path, "r", encoding=encoding) as f:
                # Read every line
                lines = f.readlines()
            # It worked, so stop trying encodings
            break
        # Wrong encoding...
        except UnicodeDecodeError:
            # ...try the next one
            continue
        # The file could not be opened or read
        except OSError:
            # Return an empty list
            return []
    # Runs only if neither encoding worked
    else:
        # Return an empty list
        return []
    # Parse each line and keep only the valid jokes
    return [joke for joke in map(parse_joke, lines) if joke]


# Search for the joke file
def find_joke_file():
    """Look beside the script, then in a 'resources' folder, then where the program was started."""
    # Folder that contains this script
    here = os.path.dirname(os.path.abspath(__file__))
    # Possible locations, in the order they are checked
    places = [
        os.path.join(here, JOKE_FILE),
        os.path.join(here, "resources", JOKE_FILE),
        os.path.join(os.path.dirname(here), "resources", JOKE_FILE),
        os.path.join(os.getcwd(), JOKE_FILE),
        os.path.join(os.getcwd(), "resources", JOKE_FILE),
    ]
    # Check each location
    for place in places:
        # If the file is there...
        if os.path.isfile(place):
            # ...return its path
            return place
    # The file was not found
    return None


# Create an in-between colour for the fade effect
def blend(color_a, color_b, t):
    """Mix two #rrggbb colours. t=0 gives color_a, t=1 gives color_b."""
    # Split the first colour into red, green and blue numbers
    a = [int(color_a[i:i + 2], 16) for i in (1, 3, 5)]
    # Do the same for the second colour
    b = [int(color_b[i:i + 2], 16) for i in (1, 3, 5)]
    # Mix each channel and convert back to #rrggbb
    return "#" + "".join(f"{round(x + (y - x) * t):02x}" for x, y in zip(a, b))


# ---------------------------------------------------------------------------
# The application
# ---------------------------------------------------------------------------
# The window and all of its behaviour
class JokeApp:
    # Set up the app
    def __init__(self, root):
        # Keep a reference to the main window
        self.root = root
        # Window title
        root.title("Alexa Joke Assistant")
        # Window background colour
        root.configure(bg=BG)
        # Smallest size allowed
        root.minsize(620, 600)
        # Set the starting size and position
        self.center_window(720, 640)

        # All loaded jokes
        self.jokes = []
        self.deck = []              # indexes of jokes not yet told in this round
        self.last_index = None
        self.joke = None            # the joke currently on screen
        # True once the punchline has been revealed
        self.punch_shown = False
        # Number of jokes shown so far
        self.jokes_told = 0
        # ID of the scheduled fade step
        self.fade_id = None

        # Create the button styles
        self.setup_styles()
        # Create the widgets
        self.build_window()
        # Load the jokes
        self.load_default_jokes()
        # Enable or disable buttons to match the current state
        self.update_buttons()

        # Keyboard shortcuts: Enter continues
        root.bind("<Return>", self.on_enter_key)
        # Escape quits
        root.bind("<Escape>", lambda event: self.quit_app())
        # The window's close button also quits properly
        root.protocol("WM_DELETE_WINDOW", self.quit_app)

    # -- building the window -------------------------------------------------
    # Place the window on the screen
    def center_window(self, width, height):
        # Centre it horizontally
        x = (self.root.winfo_screenwidth() - width) // 2
        # Place it a little above the middle
        y = (self.root.winfo_screenheight() - height) // 3
        # Apply the size and position
        self.root.geometry(f"{width}x{height}+{x}+{y}")

    # Define how the buttons look
    def setup_styles(self):
        # Style object for themed widgets
        style = ttk.Style()
        # The clam theme allows custom colours
        style.theme_use("clam")
        # Each entry: background, text, hover colour, padding and font size
        looks = {
            "Main.TButton": (ACCENT, "white", ACCENT_HOVER, (20, 15), 14),
            "Ghost.TButton": (GHOST, GHOST_TEXT, GHOST_HOVER, (14, 12), 11),
            "Quit.TButton": (QUIT, QUIT_TEXT, QUIT_HOVER, (14, 12), 11),
        }
        # Apply the settings to each button style
        for name, (bg, fg, hover, pad, size) in looks.items():
            # Normal appearance
            style.configure(name, background=bg, foreground=fg, bordercolor=bg, lightcolor=bg,
                            darkcolor=bg, focuscolor=bg, focusthickness=0, relief="flat",
                            borderwidth=1, padding=pad, font=(FONT, size, "bold"))
            # Appearance when disabled, pressed or hovered over
            style.map(name,
                      background=[("disabled", "#f1f5f9"), ("pressed", hover), ("active", hover)],
                      foreground=[("disabled", "#94a3b8")],
                      bordercolor=[("disabled", "#f1f5f9"), ("active", hover)],
                      lightcolor=[("disabled", "#f1f5f9"), ("active", hover)],
                      darkcolor=[("disabled", "#f1f5f9"), ("active", hover)])
        # Colour of the dividing line
        style.configure("TSeparator", background=BORDER)

    # Create and arrange all the widgets
    def build_window(self):
        # dark title band across the top
        header = tk.Frame(self.root, bg=HEADER)
        # Stretch it across the window
        header.pack(fill="x")
        # Main heading
        tk.Label(header, text="Alexa, Tell Me a Joke", bg=HEADER, fg="white",
                 font=(FONT, 24, "bold")).pack(pady=(24, 2))
        # Subtitle
        tk.Label(header, text="Your personal joke-telling assistant", bg=HEADER, fg="#a5b4fc",
                 font=(FONT, 11)).pack(pady=(0, 22))

        # Area below the header
        page = tk.Frame(self.root, bg=BG)
        # Let it fill the rest of the window
        page.pack(fill="both", expand=True, padx=34, pady=(26, 16))

        # status line at the very bottom (packed before the card so it stays put)
        # Create the status label
        self.status_label = tk.Label(page, text="", bg=BG, fg=MUTED, font=(FONT, 10), anchor="w")
        # Place it at the bottom
        self.status_label.pack(side="bottom", fill="x", pady=(12, 0))

        # buttons
        # Frame that holds the buttons
        buttons = tk.Frame(page, bg=BG)
        # Place it above the status line
        buttons.pack(side="bottom", fill="x", pady=(18, 0))
        # Make three columns...
        for column in range(3):
            # ...of equal width
            buttons.columnconfigure(column, weight=1, uniform="buttons")
        # Main button for telling a joke
        self.tell_btn = ttk.Button(buttons, text="Alexa tell me a Joke", style="Main.TButton",
                                   command=self.tell_joke)
        # It spans all three columns
        self.tell_btn.grid(row=0, column=0, columnspan=3, sticky="ew", pady=(0, 10))
        # Button that reveals the punchline
        self.punch_btn = ttk.Button(buttons, text="Show Punchline", style="Ghost.TButton",
                                    command=self.show_punchline)
        # Bottom row, left
        self.punch_btn.grid(row=1, column=0, sticky="ew", padx=(0, 5))
        # Next Joke uses the same method as the main button
        self.next_btn = ttk.Button(buttons, text="Next Joke", style="Ghost.TButton",
                                   command=self.tell_joke)
        # Bottom row, middle
        self.next_btn.grid(row=1, column=1, sticky="ew", padx=5)
        # Quit button
        self.quit_btn = ttk.Button(buttons, text="Quit", style="Quit.TButton", command=self.quit_app)
        # Bottom row, right
        self.quit_btn.grid(row=1, column=2, sticky="ew", padx=(5, 0))

        # the white card that holds the joke
        # Create the card with a thin border
        card = tk.Frame(page, bg=CARD, highlightbackground=BORDER, highlightthickness=1)
        # It fills the remaining space
        card.pack(side="top", fill="both", expand=True)
        # Inner frame that adds spacing inside the card
        inner = tk.Frame(card, bg=CARD)
        # Place it inside the card
        inner.pack(fill="both", expand=True, padx=30, pady=22)

        # Setup heading
        tk.Label(inner, text="SETUP", bg=CARD, fg=MUTED, font=(FONT, 9, "bold")).pack()
        # Fixed-height box, so the layout does not jump
        setup_box = tk.Frame(inner, bg=CARD, height=120)
        # Show the box
        setup_box.pack(fill="x", pady=(6, 0))
        # Stop the text from resizing the box
        setup_box.pack_propagate(False)
        # Label that shows the setup
        self.setup_label = tk.Label(setup_box, bg=CARD, fg=MUTED, font=(FONT, 19, "bold"),
                                    justify="center", anchor="center")
        # Fill the box
        self.setup_label.pack(fill="both", expand=True)

        # Line between the setup and punchline
        ttk.Separator(inner).pack(fill="x", pady=12)

        # Punchline heading
        tk.Label(inner, text="PUNCHLINE", bg=CARD, fg=MUTED, font=(FONT, 9, "bold")).pack()
        # Fixed-height box for the punchline
        punch_box = tk.Frame(inner, bg=CARD, height=100)
        # Show the box
        punch_box.pack(fill="x", pady=(6, 0))
        # Keep its size fixed
        punch_box.pack_propagate(False)
        # Label that shows the punchline
        self.punch_label = tk.Label(punch_box, bg=CARD, fg=MUTED, font=(FONT, 19),
                                    justify="center", anchor="center")
        # Fill the box
        self.punch_label.pack(fill="both", expand=True)

        # Adjust text wrapping when the card changes size
        card.bind("<Configure>", self.on_card_resize)
        # Show the starting messages
        self.show_placeholders()

    # Runs when the card is resized
    def on_card_resize(self, event):
        wrap = max(240, event.width - 90)         # keep long jokes inside the card
        # Apply the new width to the setup
        self.setup_label.config(wraplength=wrap)
        # Apply it to the punchline too
        self.punch_label.config(wraplength=wrap)

    # Text shown before the first joke
    def show_placeholders(self):
        # Setup instruction
        self.setup_label.config(text="Click \u201cAlexa tell me a Joke\u201d to get started.", fg=MUTED)
        # Punchline placeholder
        self.punch_label.config(text="The punchline will appear here.", fg=MUTED)

    # -- loading jokes -------------------------------------------------------
    # Load jokes when the app starts
    def load_default_jokes(self):
        # Look for the joke file
        path = find_joke_file()
        # If it loads successfully...
        if path and self.use_file(path):
            # ...nothing else is needed
            return
        # couldn't find it: use built-in jokes now, then offer to locate the real file
        # Copy the built-in jokes
        self.jokes = list(BACKUP_JOKES)
        # Tell the user in the status line
        self.set_status("randomJokes.txt not found - using a few built-in jokes.", WARN)
        # Ask after a short delay, so the window can appear first
        self.root.after(300, self.offer_to_locate_file)

    # Try to use a chosen joke file
    def use_file(self, path):
        # Read its jokes
        jokes = load_jokes(path)
        # No valid jokes found...
        if not jokes:
            # ...report failure
            return False
        # Replace the current jokes
        self.jokes = jokes
        # Start a new shuffled round
        self.deck = []
        # Forget the previous joke
        self.last_index = None
        # Show how many jokes were loaded
        self.set_status(f"{len(jokes)} jokes loaded from {os.path.basename(path)}", MUTED)
        # Report success
        return True

    # Let the user find the file
    def offer_to_locate_file(self):
        # Ask whether they want to look for it
        if not messagebox.askyesno("Joke file not found",
                                   "I couldn't find randomJokes.txt.\n\nWould you like to locate it now?"):
            # Stop if they say no
            return
        # Open the file chooser
        path = filedialog.askopenfilename(title="Select randomJokes.txt",
                                          filetypes=[("Text files", "*.txt"), ("All files", "*.*")])
        # If a file was chosen but has no valid jokes...
        if path and not self.use_file(path):
            # ...show a warning
            messagebox.showwarning("No jokes found",
                                   "That file has no jokes in the 'Setup?Punchline' format, "
                                   "so the built-in jokes will be used.")

    # Update the status line
    def set_status(self, text, color):
        # Set its text and colour
        self.status_label.config(text=text, fg=color)

    # -- telling jokes -------------------------------------------------------
    # Choose the next joke
    def pick_joke(self):
        """Pick a random joke, never repeating one until every joke has been told."""
        # When every joke in the round has been used...
        if not self.deck:
            # ...make a new list of positions
            self.deck = list(range(len(self.jokes)))
            # Shuffle them
            random.shuffle(self.deck)
            # Avoid repeating the last joke straight away
            if len(self.deck) > 1 and self.deck[-1] == self.last_index:
                # Swap the first and last positions
                self.deck[0], self.deck[-1] = self.deck[-1], self.deck[0]
        # Take the next position from the end
        self.last_index = self.deck.pop()
        # Return that joke
        return self.jokes[self.last_index]

    # Show a new joke
    def tell_joke(self):
        """Used by both 'Alexa tell me a Joke' and 'Next Joke'."""
        # Stop any fade still running
        self.cancel_fade()
        # Choose a joke
        self.joke = self.pick_joke()
        # Hide the punchline again
        self.punch_shown = False
        # Add to the count
        self.jokes_told += 1
        # Show the setup
        self.setup_label.config(text=self.joke[0], fg=TEXT)
        # Reset the punchline area
        self.punch_label.config(text="The punchline will appear here.", fg=MUTED)
        # Update the buttons
        self.update_buttons()

    # Reveal the punchline
    def show_punchline(self):
        # Do nothing if there is no joke or it is already shown
        if self.joke is None or self.punch_shown:
            # Stop here
            return
        # Remember that it is shown
        self.punch_shown = True
        self.punch_label.config(text=self.joke[1], fg=CARD)     # start invisible, then fade in
        # Disable the punchline button
        self.update_buttons()
        # Start the fade from step 0
        self.fade(0)

    # Run one step of the fade
    def fade(self, step):
        # Move the text colour closer to the final colour
        self.punch_label.config(fg=blend(CARD, ACCENT, step / FADE_STEPS))
        # If steps remain...
        if step < FADE_STEPS:
            # ...schedule the next one
            self.fade_id = self.root.after(FADE_DELAY_MS, self.fade, step + 1)
        # Otherwise the fade is complete
        else:
            # Clear the stored ID
            self.fade_id = None

    # Stop a running fade
    def cancel_fade(self):
        # Only if a step is scheduled
        if self.fade_id is not None:
            # Cancelling can fail, so catch errors
            try:
                # Cancel the scheduled step
                self.root.after_cancel(self.fade_id)
            # Ignore errors from Tk
            except tk.TclError:
                pass
            # Clear the stored ID
            self.fade_id = None

    # Match the buttons to the current state
    def update_buttons(self):
        # Has a joke been shown?
        have_joke = self.joke is not None
        # Next Joke needs a current joke
        self.next_btn.config(state="normal" if have_joke else "disabled")
        # The punchline can be revealed only once
        can_reveal = have_joke and not self.punch_shown
        # Enable or disable that button
        self.punch_btn.config(state="normal" if can_reveal else "disabled")
        # Once jokes have started...
        if have_joke:
            # ...show the totals and keyboard help
            self.set_status(f"Jokes told: {self.jokes_told}   |   Library: {len(self.jokes)} jokes   |   "
                            "Enter = punchline / next joke, Esc = quit", MUTED)

    # Handle the Enter key
    def on_enter_key(self, event=None):
        # No joke yet, or the punchline is already shown
        if self.joke is None or self.punch_shown:
            # Tell a new joke
            self.tell_joke()
        # Otherwise...
        else:
            # ...reveal the punchline
            self.show_punchline()

    # Close the app
    def quit_app(self):
        # Stop the fade first
        self.cancel_fade()
        # Close the window
        self.root.destroy()


# Program entry point
def main():
    # Create the main window
    root = tk.Tk()
    # Build the app inside it
    JokeApp(root)
    # Keep the window running and responding
    root.mainloop()


# Run only when this file is started directly
if __name__ == "__main__":
    # Start the app
    main()
