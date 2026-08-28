"""
Sudoku Game GUI
===============
This file controls the playable game:

* 9x9 board and user input
* timer, mistakes, undo, levels
* visual feedback (green / red)
* AI hints and game completion

The AI solver itself lives in sudoku_solver.py.
This file only calls it.
"""

import tkinter as tk
from tkinter import messagebox

from ai_hint import get_hint
from scoring import calculate_score
from sudoku_generator import generate_puzzle
from sudoku_solver import is_board_complete_and_correct, is_correct_number


# ============================================================
# GAME SETTINGS  (edit these values to customize the game)
# ============================================================
# Easy:   more given numbers, 10 minutes
# Medium: fewer given numbers, 7 minutes
# Hard:   fewest given numbers, 5 minutes
DIFFICULTY_SETTINGS = {
    "Easy": {
        "time_seconds": 10 * 60,
        "clues": 40,
    },
    "Medium": {
        "time_seconds": 7 * 60,
        "clues": 32,
    },
    "Hard": {
        "time_seconds": 5 * 60,
        "clues": 26,
    },
}

# Give one AI hint after every 2 mistakes, up to 3 hints total.
MISTAKES_PER_AI_HINT = 2
MAX_AI_HINTS = 3

DEFAULT_DIFFICULTY = "Easy"

# ============================================================
# VISUAL DESIGN  — paper puzzle on a light desk
# ============================================================
UI_FONT = "Avenir Next"
PRINT_FONT = "Georgia"

COLORS = {
    "bg": "#E7E1D4",
    "header": "#F7F3EA",
    "surface": "#E7E1D4",
    "card": "#FFFCF6",
    "text": "#1C1917",
    "muted": "#78716C",
    "accent": "#B45309",
    "accent_deep": "#9A3412",
    "good": "#3F6F4A",
    "bad": "#B42318",
    "rule": "#DDD4C5",
    "board_frame": "#FBF7F0",
    "board_shadow": "#C9BBA8",
    "cell": "#FBF7F0",
    "cell_alt": "#F3EDE3",
    "cell_given": "#F4EFE6",
    "cell_hover": "#F4E6C4",
    "cell_peer": "#EEE6D8",
    "cell_same": "#F0D49A",
    "cell_selected": "#F3D57A",
    "cell_correct": "#C8E6C9",
    "cell_wrong": "#FFCDD2",
    "given_fg": "#1A1714",
    "player_fg": "#1E4B73",
    "correct_fg": "#15803D",
    "wrong_fg": "#C62828",
    "grid_thin": "#C5BBAE",
    "grid_thick": "#2A241F",
    "btn_text": "#FFFCF6",
    "btn_erase": "#8F3D36",
    "btn_undo": "#4A5568",
    "btn_hint": "#3D5C48",
    "btn_new": "#334155",
    "btn_number": "#FFFCF6",
    "btn_number_edge": "#D4CBBC",
    "btn_number_fg": "#1C1917",
    "btn_number_done": "#E8E0D4",
    "level_off": "#EFE8DC",
    "level_on": "#2A241F",
}

CELL_SIZE = 58
BOARD_PAD = 10
MIN_CELL_SIZE = 40
THIN_LINE = 1
THICK_LINE = 3


def format_time(seconds):
    """Turn 322 seconds into '05:22'."""
    seconds = max(0, int(seconds))
    minutes = seconds // 60
    secs = seconds % 60
    return f"{minutes:02d}:{secs:02d}"


def ui_font(size, weight="normal"):
    return (UI_FONT, size, weight)


def print_font(size, weight="bold"):
    """Serif face used for printed (given) clues."""
    return (PRINT_FONT, size, weight)


def _hex_rgb(hex_color):
    hex_color = hex_color.lstrip("#")
    return int(hex_color[0:2], 16), int(hex_color[2:4], 16), int(hex_color[4:6], 16)


def _lighten(hex_color, amount=0.14):
    """Mix a hex color toward white."""
    red, green, blue = _hex_rgb(hex_color)
    red = min(255, int(red + (255 - red) * amount))
    green = min(255, int(green + (255 - green) * amount))
    blue = min(255, int(blue + (255 - blue) * amount))
    return f"#{red:02x}{green:02x}{blue:02x}"


def _darken(hex_color, amount=0.08):
    """Mix a hex color toward black for hover on light controls."""
    red, green, blue = _hex_rgb(hex_color)
    red = max(0, int(red * (1 - amount)))
    green = max(0, int(green * (1 - amount)))
    blue = max(0, int(blue * (1 - amount)))
    return f"#{red:02x}{green:02x}{blue:02x}"


def _is_light(hex_color):
    red, green, blue = _hex_rgb(hex_color)
    return (red + green + blue) / 3 > 168


def _hover_fill(hex_color):
    return _darken(hex_color, 0.07) if _is_light(hex_color) else _lighten(hex_color, 0.12)


class SudokuGame:
    """Main Tkinter window and game controller."""

    def __init__(self, root):
        self.root = root
        self.root.title("Logic Puzzle Solver")
        self.root.configure(bg=COLORS["bg"])
        self.root.minsize(960, 700)
        self.root.resizable(True, True)

        self.cell_size = CELL_SIZE
        self.board_pad = BOARD_PAD
        self.fullscreen = False
        self._resize_job = None
        self.board_wrap = None
        self.fullscreen_btn = None

        # Game state
        self.difficulty = DEFAULT_DIFFICULTY
        self.puzzle = None
        self.solution = None
        self.current = None
        self.cell_status = None
        self.selected = None
        self.hover_cell = None
        self.undo_stack = []
        self.mistakes = 0
        self.hints_used = 0
        self.time_left = 0
        self.total_time = 0
        self.timer_id = None
        self.timer_started = False
        self.game_active = False
        self.paused = False
        self.previous_puzzle = None

        # Widgets filled in by _build_ui
        self.board_canvas = None
        self.stat_level = None
        self.stat_time = None
        self.stat_mistakes = None
        self.stat_hints = None
        self.stat_score = None
        self.status_label = None
        self.level_buttons = {}
        self.number_tiles = {}
        self._level_canvas = None
        self._pill_x = 0.0
        self._pill_target = 0.0
        self._pill_job = None
        self._generating = False
        self._new_game_job = None

        self._build_ui()
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)
        self.root.bind("<Key>", self._on_key)
        self.root.bind("<F11>", self.toggle_fullscreen)
        self.root.bind("<Escape>", self._on_escape)
        self.root.bind("<Command-Control-f>", self.toggle_fullscreen)

        # Start the first game after the window is drawn, then fill the screen.
        self.root.after(50, self.start_new_game)
        self.root.after(120, self.enter_fullscreen)

    # ----------------------------------------------------------
    # User interface
    # ----------------------------------------------------------
    def _build_ui(self):
        """Create the paper-style header, board, and side controls."""
        self._build_header()

        body = tk.Frame(self.root, bg=COLORS["bg"])
        body.pack(fill="both", expand=True, padx=28, pady=(10, 8))

        self._build_sidebar(body)
        self._build_board(body)
        self._build_status_bar()

    def _build_header(self):
        header = tk.Frame(self.root, bg=COLORS["header"])
        header.pack(fill="x")

        inner = tk.Frame(header, bg=COLORS["header"])
        inner.pack(fill="x", padx=28, pady=14)

        brand = tk.Frame(inner, bg=COLORS["header"])
        brand.pack(side="left")

        tk.Label(
            brand,
            text="LOGIC PUZZLE",
            font=ui_font(11, "bold"),
            bg=COLORS["header"],
            fg=COLORS["accent"],
        ).pack(anchor="w")
        tk.Label(
            brand,
            text="Solver",
            font=print_font(22, "bold"),
            bg=COLORS["header"],
            fg=COLORS["text"],
        ).pack(anchor="w")

        self.fullscreen_btn = tk.Label(
            brand,
            text="Exit full screen  ·  Esc",
            font=ui_font(10),
            bg=COLORS["header"],
            fg=COLORS["muted"],
            cursor="hand2",
        )
        self.fullscreen_btn.pack(anchor="w", pady=(6, 0))
        self.fullscreen_btn.bind("<Button-1>", lambda _event: self.toggle_fullscreen())
        self.fullscreen_btn.bind(
            "<Enter>",
            lambda _event: self.fullscreen_btn.config(fg=COLORS["accent"]),
        )
        self.fullscreen_btn.bind(
            "<Leave>",
            lambda _event: self.fullscreen_btn.config(fg=COLORS["muted"]),
        )

        stats = tk.Frame(inner, bg=COLORS["header"])
        stats.pack(side="right")

        self.stat_level = self._stat_card(stats, "Level", "Easy", width=108)
        self.stat_time = self._stat_card(stats, "Time left", "10:00", width=92)
        self.stat_mistakes = self._stat_card(stats, "Mistakes", "0", width=84)
        self.stat_hints = self._stat_card(stats, "Hints", "0/3", width=72)
        self.stat_score = self._stat_card(stats, "Score", "0", width=88)

        tk.Frame(self.root, bg=COLORS["rule"], height=1).pack(fill="x")

    def _stat_card(self, parent, caption, value, width=90):
        card = tk.Frame(parent, bg=COLORS["header"], width=width, height=52)
        card.pack(side="left", padx=(8, 0))
        card.pack_propagate(False)

        tk.Label(
            card,
            text=caption.upper(),
            font=ui_font(8),
            bg=COLORS["header"],
            fg=COLORS["muted"],
        ).pack(anchor="center", pady=(2, 0))
        value_label = tk.Label(
            card,
            text=value,
            font=print_font(18, "bold"),
            bg=COLORS["header"],
            fg=COLORS["text"],
            anchor="center",
        )
        value_label.pack(anchor="center", fill="x")
        return value_label

    def _build_board(self, parent):
        wrap = tk.Frame(parent, bg=COLORS["surface"])
        wrap.pack(side="left", fill="both", expand=True)
        self.board_wrap = wrap

        board_px = self._board_pixels()
        self.board_canvas = tk.Canvas(
            wrap,
            width=board_px,
            height=board_px,
            bg=COLORS["surface"],
            highlightthickness=0,
            cursor="hand2",
            takefocus=1,
        )
        self.board_canvas.pack(expand=True, fill="both")
        self.board_canvas.bind("<Button-1>", self._on_board_click)
        self.board_canvas.bind("<Motion>", self._on_board_move)
        self.board_canvas.bind("<Leave>", self._on_board_leave)
        wrap.bind("<Configure>", self._on_board_wrap_configure)
        self._draw_board()

    def _board_pixels(self):
        shadow = max(5, self.cell_size // 10)
        return self.board_pad * 2 + self.cell_size * 9 + shadow

    def _on_board_wrap_configure(self, event):
        if event.widget is not self.board_wrap:
            return
        if self._resize_job is not None:
            self.root.after_cancel(self._resize_job)
        self._resize_job = self.root.after(20, self._apply_board_size)

    def _apply_board_size(self):
        self._resize_job = None
        if self.board_wrap is None or self.board_canvas is None:
            return
        inner = min(self.board_wrap.winfo_width(), self.board_wrap.winfo_height()) - 20
        if inner < 220:
            return
        pad = max(14, min(28, inner // 28))
        cell = max(MIN_CELL_SIZE, (inner - 2 * pad) // 9)
        shadow = max(5, cell // 10)
        while pad * 2 + cell * 9 + shadow > inner and cell > MIN_CELL_SIZE:
            cell -= 1
            shadow = max(5, cell // 10)
        if cell == self.cell_size and pad == self.board_pad:
            return
        self.cell_size = cell
        self.board_pad = pad
        board_px = self._board_pixels()
        self.board_canvas.config(width=board_px, height=board_px)
        self._draw_board()

    def toggle_fullscreen(self, _event=None):
        if self.fullscreen:
            self.exit_fullscreen()
        else:
            self.enter_fullscreen()
        return "break"

    def enter_fullscreen(self, _event=None):
        try:
            self.root.attributes("-fullscreen", True)
            self.fullscreen = True
        except tk.TclError:
            self.fullscreen = False
        self._sync_fullscreen_button()
        self.root.after(40, self._apply_board_size)
        return "break"

    def exit_fullscreen(self, _event=None):
        try:
            self.root.attributes("-fullscreen", False)
        except tk.TclError:
            pass
        self.fullscreen = False
        screen_w = self.root.winfo_screenwidth()
        screen_h = self.root.winfo_screenheight()
        width = max(1100, int(screen_w * 0.92))
        height = max(760, int(screen_h * 0.88))
        x = max(0, (screen_w - width) // 2)
        y = max(0, (screen_h - height) // 2)
        self.root.geometry(f"{width}x{height}+{x}+{y}")
        self._sync_fullscreen_button()
        self.root.after(40, self._apply_board_size)
        return "break"

    def _on_escape(self, _event=None):
        if self.fullscreen:
            self.exit_fullscreen()
            return "break"

    def _sync_fullscreen_button(self):
        if self.fullscreen_btn is None:
            return
        if self.fullscreen:
            self.fullscreen_btn.config(text="Exit full screen  ·  Esc")
        else:
            self.fullscreen_btn.config(text="Full screen  ·  F11")

    def _build_sidebar(self, parent):
        side = tk.Frame(parent, bg=COLORS["bg"])
        side.pack(side="right", fill="y", padx=(22, 0))

        card = tk.Frame(side, bg=COLORS["card"], padx=20, pady=20)
        card.pack(fill="both", expand=True)

        tk.Label(
            card,
            text="DIFFICULTY",
            font=ui_font(8, "bold"),
            bg=COLORS["card"],
            fg=COLORS["muted"],
        ).pack(anchor="w", pady=(0, 8))

        self._level_canvas = tk.Canvas(
            card,
            height=40,
            bg=COLORS["card"],
            highlightthickness=0,
            cursor="hand2",
        )
        self._level_canvas.pack(fill="x")
        self._level_canvas.bind("<Button-1>", self._on_level_canvas_click)
        self._level_canvas.bind("<Configure>", lambda _event: self._draw_level_control())

        tk.Label(
            card,
            text="NUMBERS",
            font=ui_font(8, "bold"),
            bg=COLORS["card"],
            fg=COLORS["muted"],
        ).pack(anchor="w", pady=(22, 8))

        pad = tk.Frame(card, bg=COLORS["card"])
        pad.pack(fill="x")
        for index, number in enumerate(range(1, 10)):
            row = index // 3
            col = index % 3
            tile = self._number_tile(pad, number)
            tile.grid(row=row, column=col, padx=4, pady=4, sticky="nsew")
            pad.grid_columnconfigure(col, weight=1)

        tk.Label(
            card,
            text="ACTIONS",
            font=ui_font(8, "bold"),
            bg=COLORS["card"],
            fg=COLORS["muted"],
        ).pack(anchor="w", pady=(22, 8))

        actions = tk.Frame(card, bg=COLORS["card"])
        actions.pack(fill="x")
        self._action_tile(actions, "Erase", "Clear a cell", COLORS["btn_erase"], self.delete_number, 0, 0)
        self._action_tile(actions, "Undo", "Last move", COLORS["btn_undo"], self.undo, 0, 1)
        self._action_tile(actions, "AI Hint", "Candidates", COLORS["btn_hint"], self.show_ai_hint, 1, 0)
        self._action_tile(actions, "New Game", "New puzzle", COLORS["btn_new"], self.start_new_game, 1, 1)
        actions.grid_columnconfigure(0, weight=1)
        actions.grid_columnconfigure(1, weight=1)

    def _build_status_bar(self):
        """Quiet status line under the desk, not a neon banner."""
        bar = tk.Frame(self.root, bg=COLORS["header"])
        bar.pack(fill="x", padx=28, pady=(0, 16))
        tk.Frame(bar, bg=COLORS["rule"], height=1).pack(fill="x", pady=(0, 10))
        self.status_label = tk.Label(
            bar,
            text="Select a cell, then enter a number. The timer starts when you make a move.",
            font=ui_font(12),
            bg=COLORS["header"],
            fg=COLORS["muted"],
            justify="center",
            pady=4,
        )
        self.status_label.pack(fill="x")

    def _number_tile(self, parent, number):
        edge = tk.Frame(parent, bg=COLORS["btn_number_edge"])
        tile = tk.Frame(edge, bg=COLORS["btn_number"], padx=2, pady=7)
        tile.pack(fill="both", expand=True, padx=1, pady=(1, 3))
        number_label = tk.Label(
            tile,
            text=str(number),
            font=print_font(22, "bold"),
            bg=COLORS["btn_number"],
            fg=COLORS["btn_number_fg"],
        )
        number_label.pack()
        count_label = tk.Label(
            tile,
            text="9 left",
            font=ui_font(9),
            bg=COLORS["btn_number"],
            fg=COLORS["muted"],
        )
        count_label.pack()

        self.number_tiles[number] = {
            "edge": edge,
            "frame": tile,
            "number": number_label,
            "count": count_label,
        }
        self._bind_tile(tile, lambda n=number: self.enter_number(n), COLORS["btn_number"])
        return edge

    def _action_tile(self, parent, title, subtitle, color, command, row, col):
        tile = tk.Frame(parent, bg=color, padx=10, pady=11)
        tile.grid(row=row, column=col, padx=4, pady=4, sticky="nsew")
        tk.Label(
            tile,
            text=title,
            font=ui_font(12, "bold"),
            bg=color,
            fg=COLORS["btn_text"],
        ).pack()
        tk.Label(
            tile,
            text=subtitle,
            font=ui_font(10),
            bg=color,
            fg="#F5EDE3",
        ).pack(pady=(3, 0))
        self._bind_tile(tile, command, color)

    def _bind_tile(self, tile, command, color):
        """Make a Frame and its labels act like a colored button (works on macOS)."""
        def apply(fill):
            tile.configure(bg=fill)
            for child in tile.winfo_children():
                child.configure(bg=fill)

        def on_enter(_event):
            apply(_hover_fill(tile._normal_bg))

        def on_leave(_event):
            apply(tile._normal_bg)

        def on_click(_event):
            command()
            return "break"

        tile._normal_bg = color
        widgets = [tile] + list(tile.winfo_children())
        for widget in widgets:
            widget.configure(cursor="hand2", takefocus=0)
            widget.bind("<Button-1>", on_click)
            widget.bind("<Enter>", on_enter)
            widget.bind("<Leave>", on_leave)

    def _ui_button(self, parent, text, bg, command, width=12):
        button = tk.Label(
            parent,
            text=text,
            font=ui_font(12, "bold"),
            bg=bg,
            fg=COLORS["btn_text"],
            width=width,
            padx=12,
            pady=10,
            cursor="hand2",
            takefocus=0,
        )
        button._normal_bg = bg
        def on_click(_event):
            command()
            return "break"
        button.bind("<Button-1>", on_click)
        button.bind("<Enter>", lambda _event: button.config(bg=_hover_fill(button._normal_bg)))
        button.bind("<Leave>", lambda _event: button.config(bg=button._normal_bg))
        return button

    # ----------------------------------------------------------
    # Canvas board
    # ----------------------------------------------------------
    def _grid_origin(self):
        """Top-left of cell (0, 0), centered in the canvas so clicks match the drawing."""
        canvas = self.board_canvas
        width = int(canvas.winfo_width())
        height = int(canvas.winfo_height())
        grid = self.cell_size * 9
        shadow = max(5, self.cell_size // 10)
        if width <= 1:
            width = self._board_pixels()
        if height <= 1:
            height = self._board_pixels()
        ox = max(self.board_pad, (width - grid - shadow) // 2)
        oy = max(self.board_pad, (height - grid - shadow) // 2)
        return ox, oy

    def _cell_at(self, x, y):
        ox, oy = self._grid_origin()
        if self.cell_size <= 0:
            return None
        col = int((x - ox) // self.cell_size)
        row = int((y - oy) // self.cell_size)
        if 0 <= row < 9 and 0 <= col < 9:
            return (row, col)
        return None

    def _event_cell(self, event):
        canvas = event.widget
        x = canvas.canvasx(event.x)
        y = canvas.canvasy(event.y)
        return self._cell_at(x, y)

    def _on_board_click(self, event):
        cell = self._event_cell(event)
        if cell is not None:
            self.select_cell(*cell)
        return "break"

    def _on_board_move(self, event):
        cell = self._event_cell(event)
        if cell != self.hover_cell:
            self.hover_cell = cell
            self._draw_board()

    def _on_board_leave(self, _event):
        if self.hover_cell is not None:
            self.hover_cell = None
            self._draw_board()

    def refresh_board(self):
        self._draw_board()
        self._refresh_number_pad()

    def _draw_board(self):
        canvas = self.board_canvas
        canvas.delete("all")

        ox, oy = self._grid_origin()
        size = self.cell_size
        start_x, start_y = ox, oy
        end_x = ox + size * 9
        end_y = oy + size * 9
        digit_size = max(18, int(round(size * 0.40)))
        given_size = max(18, int(round(size * 0.44)))
        inset = max(2, size // 22)
        thick = max(3, size // 18)
        thin = 1
        shadow = max(5, size // 10)

        canvas.create_rectangle(
            start_x + shadow,
            start_y + shadow,
            end_x + shadow,
            end_y + shadow,
            fill=COLORS["board_shadow"],
            outline="",
        )
        canvas.create_rectangle(
            start_x - 3,
            start_y - 3,
            end_x + 3,
            end_y + 3,
            fill=COLORS["board_frame"],
            outline=COLORS["grid_thick"],
            width=1,
        )

        for row in range(9):
            for col in range(9):
                x1 = ox + col * size
                y1 = oy + row * size
                x2 = x1 + size
                y2 = y1 + size
                bg, fg, text, weight, printed = self._cell_style(row, col)
                canvas.create_rectangle(x1, y1, x2, y2, fill=bg, outline="")
                if text:
                    face = print_font(given_size, "bold") if printed else ui_font(digit_size, weight)
                    canvas.create_text(
                        (x1 + x2) / 2,
                        (y1 + y2) / 2 + (1 if printed else 0),
                        text=text,
                        fill=fg,
                        font=face,
                    )
                if self.selected == (row, col):
                    canvas.create_rectangle(
                        x1 + inset,
                        y1 + inset,
                        x2 - inset,
                        y2 - inset,
                        outline=COLORS["accent_deep"],
                        width=max(2, thick - 1),
                    )

        for index in range(10):
            pos_x = ox + index * size
            pos_y = oy + index * size
            is_thick = index % 3 == 0
            width = thick if is_thick else thin
            color = COLORS["grid_thick"] if is_thick else COLORS["grid_thin"]
            canvas.create_line(pos_x, start_y, pos_x, end_y, fill=color, width=width)
            canvas.create_line(start_x, pos_y, end_x, pos_y, fill=color, width=width)

        if self.current is None:
            canvas.create_text(
                (start_x + end_x) / 2,
                (start_y + end_y) / 2,
                text="Preparing the puzzle…",
                fill=COLORS["muted"],
                font=print_font(16),
            )

    def _cell_style(self, row, col):
        """Choose fill, ink, glyph, weight, and whether the digit is a printed clue."""
        if self.current is None:
            return COLORS["cell"], COLORS["given_fg"], "", "bold", True

        value = self.current[row][col]
        status = self.cell_status[row][col]
        text = "" if value == 0 else str(value)
        selected = self.selected == (row, col)
        hovered = self.hover_cell == (row, col)
        band = (row // 3 + col // 3) % 2 == 1
        printed = status == "given"

        if status == "given":
            bg = COLORS["cell_alt"] if band else COLORS["cell_given"]
            fg, weight = COLORS["given_fg"], "bold"
        elif status == "correct":
            bg, fg, weight = COLORS["cell_correct"], COLORS["correct_fg"], "bold"
        elif status == "incorrect":
            bg, fg, weight = COLORS["cell_wrong"], COLORS["wrong_fg"], "bold"
        else:
            bg = COLORS["cell_alt"] if band else COLORS["cell"]
            fg, weight = COLORS["player_fg"], "normal"

        # Keep green/red on judged digits. Yellow selection is only for empty clues.
        if status == "correct":
            bg = COLORS["cell_correct"]
        elif status == "incorrect":
            bg = COLORS["cell_wrong"]
        elif selected:
            bg = COLORS["cell_selected"]
        elif hovered and status in ("empty", "given"):
            bg = COLORS["cell_hover"]

        return bg, fg, text, weight, printed

    def _refresh_number_pad(self):
        if self.current is None:
            return
        for number, widgets in self.number_tiles.items():
            remaining = 9 - self._count_placed(number)
            done = remaining <= 0
            bg = COLORS["btn_number_done"] if done else COLORS["btn_number"]
            number_fg = COLORS["muted"] if done else COLORS["btn_number_fg"]
            count_fg = COLORS["muted"]
            text = "done" if done else f"{remaining} left"
            widgets["frame"]._normal_bg = bg
            widgets["frame"].configure(bg=bg)
            widgets["number"].configure(bg=bg, fg=number_fg)
            widgets["count"].configure(bg=bg, fg=count_fg, text=text)

    def _count_placed(self, number):
        total = 0
        for row in range(9):
            for col in range(9):
                if self.current[row][col] == number and self.cell_status[row][col] != "incorrect":
                    total += 1
        return total

    # ----------------------------------------------------------
    # Starting and resetting a game
    # ----------------------------------------------------------
    def start_new_game(self, difficulty=None):
        """Generate a new shuffled puzzle and reset all counters."""
        if difficulty is not None:
            self.difficulty = difficulty
        if self._new_game_job is not None:
            self.root.after_cancel(self._new_game_job)
            self._new_game_job = None

        self._stop_timer()
        self.game_active = False
        self.paused = True
        self._generating = True
        self._move_level_pill(animate=True)
        self.set_status("Generating a new puzzle...", "info")
        self.root.config(cursor="watch")
        self.refresh_header()
        self.root.update_idletasks()

        settings = DIFFICULTY_SETTINGS[self.difficulty]
        puzzle, solution = generate_puzzle(
            difficulty=self.difficulty,
            clue_count=settings["clues"],
            previous_puzzle=self.previous_puzzle,
        )

        self.previous_puzzle = [row[:] for row in puzzle]
        self.puzzle = puzzle
        self.solution = solution
        self.current = [row[:] for row in puzzle]
        self.cell_status = [
            ["given" if puzzle[r][c] != 0 else "empty" for c in range(9)]
            for r in range(9)
        ]
        self.selected = None
        self.hover_cell = None
        self.undo_stack = []
        self.mistakes = 0
        self.hints_used = 0
        self.total_time = settings["time_seconds"]
        self.time_left = settings["time_seconds"]
        self.timer_started = False
        self.paused = False
        self.game_active = True

        self.root.config(cursor="")
        self._generating = False
        self._move_level_pill(animate=True)
        self.refresh_board()
        self.refresh_header()
        self.set_status("Select a cell, then enter a number. The timer starts when you make a move.", "info")

    def change_difficulty(self, difficulty):
        """Highlight the new level immediately, then shuffle a matching puzzle."""
        if self._generating:
            return
        if difficulty == self.difficulty and self.game_active:
            return

        self.difficulty = difficulty
        settings = DIFFICULTY_SETTINGS[difficulty]
        self.time_left = settings["time_seconds"]
        self.total_time = settings["time_seconds"]
        self.mistakes = 0
        self.hints_used = 0
        self._generating = True
        self._move_level_pill(animate=True)
        self.refresh_header()
        self.set_status("Shuffling a new puzzle…", "info")
        if self._new_game_job is not None:
            self.root.after_cancel(self._new_game_job)
        self._new_game_job = self.root.after(220, lambda d=difficulty: self.start_new_game(d))

    def _level_names(self):
        return ("Easy", "Medium", "Hard")

    def _on_level_canvas_click(self, event):
        canvas = self._level_canvas
        if canvas is None:
            return
        width = max(1, canvas.winfo_width())
        index = min(2, max(0, int(event.x / (width / 3))))
        self.change_difficulty(self._level_names()[index])

    def _move_level_pill(self, animate=True):
        canvas = self._level_canvas
        if canvas is None:
            return
        width = canvas.winfo_width()
        if width <= 2:
            return
        slot = width / 3
        index = self._level_names().index(self.difficulty)
        self._pill_target = index * slot
        if not animate:
            self._pill_x = self._pill_target
            self._draw_level_control()
            return
        self._tick_level_pill()

    def _tick_level_pill(self):
        if self._pill_job is not None:
            self.root.after_cancel(self._pill_job)
            self._pill_job = None
        delta = self._pill_target - self._pill_x
        if abs(delta) < 0.7:
            self._pill_x = self._pill_target
            self._draw_level_control()
            return
        self._pill_x += delta * 0.28
        self._draw_level_control()
        self._pill_job = self.root.after(16, self._tick_level_pill)

    def _draw_level_control(self):
        canvas = self._level_canvas
        if canvas is None:
            return
        width = canvas.winfo_width()
        height = canvas.winfo_height()
        if width <= 2 or height <= 2:
            return
        slot = width / 3
        names = self._level_names()
        previous_slot = getattr(self, "_level_slot", 0)
        if previous_slot and abs(previous_slot - slot) > 0.5:
            scale = slot / previous_slot
            self._pill_x *= scale
            self._pill_target *= scale
        self._level_slot = slot
        index = names.index(self.difficulty)
        # First layout: sit on the current level without jumping from zero.
        if previous_slot == 0:
            self._pill_x = index * slot
            self._pill_target = self._pill_x
        canvas.delete("all")
        canvas.create_rectangle(0, 0, width, height, fill=COLORS["btn_number_edge"], outline="")
        canvas.create_rectangle(1, 1, width - 1, height - 1, fill=COLORS["level_off"], outline="")
        x0 = self._pill_x
        canvas.create_rectangle(
            x0 + 2,
            3,
            x0 + slot - 2,
            height - 3,
            fill=COLORS["level_on"],
            outline="",
        )
        for index, name in enumerate(names):
            center = slot * index + slot / 2
            inside = x0 <= center <= x0 + slot
            canvas.create_text(
                center,
                height / 2,
                text=name,
                font=ui_font(12, "bold"),
                fill=COLORS["btn_text"] if inside else COLORS["text"],
            )

    # ----------------------------------------------------------
    # Header and status
    # ----------------------------------------------------------
    def refresh_header(self):
        """Update level, timer, mistakes, and live score."""
        score = calculate_score(
            self.difficulty,
            self.time_left,
            self.mistakes,
            self.hints_used,
            completed=False,
        )
        self.stat_level.config(text=self.difficulty)
        self.stat_time.config(text=format_time(self.time_left))
        self.stat_mistakes.config(text=str(self.mistakes))
        self.stat_hints.config(text=f"{self.hints_used}/{MAX_AI_HINTS}")
        self.stat_score.config(text=str(score))

    def set_status(self, message, kind="info"):
        colors = {
            "correct": COLORS["good"],
            "incorrect": COLORS["bad"],
            "info": COLORS["muted"],
        }
        self.status_label.config(
            text=message,
            fg=colors.get(kind, COLORS["muted"]),
        )

    # ----------------------------------------------------------
    # Player actions
    # ----------------------------------------------------------
    def select_cell(self, row, col):
        if not self.game_active or self.current is None:
            return
        self._begin_timer()
        self.selected = (int(row), int(col))
        self.refresh_board()
        if self.board_canvas is not None:
            self.board_canvas.focus_set()

    def enter_number(self, number):
        """Place a number in the selected empty cell only. Never fill other cells."""
        if not self._can_edit() or self.current is None or self._generating:
            return
        try:
            number = int(number)
        except (TypeError, ValueError):
            return
        if number < 1 or number > 9:
            return

        self._begin_timer()
        if self.selected is None:
            self.set_status("Select an empty cell first.", "info")
            return

        row, col = self.selected
        if not (0 <= row < 9 and 0 <= col < 9):
            return
        if self.cell_status[row][col] == "given":
            self.set_status("Original numbers cannot be changed.", "info")
            return

        if self.current[row][col] == number:
            return

        self._save_undo(row, col)
        self.current[row][col] = number

        if is_correct_number(self.solution, row, col, number):
            self.cell_status[row][col] = "correct"
            self.set_status("Correct!", "correct")
        else:
            self.cell_status[row][col] = "incorrect"
            self.mistakes += 1
            self.set_status("Incorrect number.", "incorrect")
            self.refresh_board()
            self.refresh_header()
            if self.mistakes % MISTAKES_PER_AI_HINT == 0:
                self._give_mistake_hint()
            return

        self.refresh_board()
        self.refresh_header()
        self._check_completion()

    def delete_number(self):
        """Clear a player-entered number. Original clues stay locked."""
        if not self._can_edit():
            return
        self._begin_timer()
        if self.selected is None:
            self.set_status("Select a cell to delete.", "info")
            return

        row, col = self.selected
        if self.cell_status[row][col] == "given":
            self.set_status("Original numbers cannot be deleted.", "info")
            return
        if self.current[row][col] == 0:
            return

        self._save_undo(row, col)
        self.current[row][col] = 0
        self.cell_status[row][col] = "empty"
        self.refresh_board()
        self.refresh_header()
        self.set_status("Number deleted.", "info")

    def undo(self):
        """Undo the most recent player entry or delete."""
        if not self._can_edit():
            return
        self._begin_timer()
        if not self.undo_stack:
            self.set_status("Nothing to undo.", "info")
            return

        action = self.undo_stack.pop()
        row = action["row"]
        col = action["col"]
        self.current[row][col] = action["prev_value"]
        self.cell_status[row][col] = action["prev_status"]
        self.selected = (row, col)
        self.refresh_board()
        self.refresh_header()
        self.set_status("Last move undone.", "info")

    def show_ai_hint(self):
        """Show candidates and one AI recommendation for the selected cell."""
        if not self.game_active:
            return
        self._begin_timer()
        if self.hints_used >= MAX_AI_HINTS:
            self.set_status("No more AI hints remaining.", "info")
            return

        cell = self._cell_for_hint()
        if cell is None:
            self.set_status("Select an empty cell to get an AI hint.", "info")
            return

        row, col = cell
        self.selected = (row, col)
        self.refresh_board()

        hint = get_hint(self._board_for_hints(), row, col, self.solution)
        if hint is None:
            self.set_status("Select an empty cell to get an AI hint.", "info")
            return

        self.hints_used += 1
        self.refresh_header()
        self.paused = True
        messagebox.showinfo("AI Hint", hint["message"])
        self.paused = False
        self.set_status(
            f"AI Recommendation: {hint['recommendation']}",
            "info",
        )

    def _save_undo(self, row, col):
        self.undo_stack.append(
            {
                "row": row,
                "col": col,
                "prev_value": self.current[row][col],
                "prev_status": self.cell_status[row][col],
            }
        )

    def _can_edit(self):
        return (
            self.game_active
            and not self.paused
            and not self._generating
            and self.current is not None
        )

    def _cell_for_hint(self):
        """Use the selected empty cell, or the first empty cell if needed."""
        if self.selected is not None:
            row, col = self.selected
            if self.current[row][col] == 0:
                return (row, col)

        for row in range(9):
            for col in range(9):
                if self.current[row][col] == 0:
                    return (row, col)
        return None

    def _board_for_hints(self):
        """Copy the board but treat incorrect guesses as empty."""
        board = [row[:] for row in self.current]
        for row in range(9):
            for col in range(9):
                if self.cell_status[row][col] == "incorrect":
                    board[row][col] = 0
        return board

    def _digit_from_event(self, event):
        """Read a single digit 1-9 from a key event. Empty char is not a digit."""
        char = event.char or ""
        if len(char) == 1 and char in "123456789":
            return int(char)
        keysym = event.keysym or ""
        if keysym in "123456789":
            return int(keysym)
        if keysym.startswith("KP_") and keysym[3:] in "123456789":
            return int(keysym[3:])
        return None

    def _on_key(self, event):
        """Allow typing 1-9, Delete, Backspace, and arrow-key navigation."""
        if self._generating:
            return
        digit = self._digit_from_event(event)
        if digit is not None:
            self.enter_number(digit)
            return "break"
        if event.keysym in ("BackSpace", "Delete"):
            self.delete_number()
            return "break"
        if event.keysym in ("Up", "Down", "Left", "Right"):
            self._move_selection(event.keysym)
            return "break"

    def _move_selection(self, direction):
        if not self.game_active:
            return
        row, col = self.selected if self.selected is not None else (0, 0)
        if direction == "Up":
            row = (row - 1) % 9
        elif direction == "Down":
            row = (row + 1) % 9
        elif direction == "Left":
            col = (col - 1) % 9
        elif direction == "Right":
            col = (col + 1) % 9
        self.select_cell(row, col)

    # ----------------------------------------------------------
    # AI assistance after every 2 mistakes (max 3 hints)
    # ----------------------------------------------------------
    def _give_mistake_hint(self):
        """Automatically give an AI hint after 2, 4, and 6 mistakes."""
        if self.hints_used >= MAX_AI_HINTS:
            self.set_status("No more AI hints remaining.", "info")
            return
        self.show_ai_hint()

    # ----------------------------------------------------------
    # Timer
    # ----------------------------------------------------------
    def _begin_timer(self):
        """Start the countdown after the player's first action."""
        if self.timer_started or not self.game_active:
            return
        self.timer_started = True
        self._start_timer()

    def _start_timer(self):
        self._stop_timer()
        self.timer_id = self.root.after(1000, self._tick)

    def _stop_timer(self):
        if self.timer_id is not None:
            self.root.after_cancel(self.timer_id)
            self.timer_id = None

    def _tick(self):
        if not self.game_active:
            return

        if not self.paused:
            self.time_left -= 1
            if self.time_left <= 0:
                self.time_left = 0
                self.refresh_header()
                self._on_timeout()
                return
            self.refresh_header()

        self.timer_id = self.root.after(1000, self._tick)

    def _on_timeout(self):
        self.game_active = False
        self._stop_timer()
        messagebox.showinfo(
            "Time's Up!",
            "Time's Up!\n\n"
            "You could not complete the puzzle in time.\n\n"
            "A new shuffled puzzle will now start.",
        )
        self.start_new_game(self.difficulty)

    # ----------------------------------------------------------
    # Puzzle completion
    # ----------------------------------------------------------
    def _check_completion(self):
        if not is_board_complete_and_correct(self.current, self.solution):
            return

        self.game_active = False
        self._stop_timer()

        time_used = self.total_time - self.time_left
        score = calculate_score(
            self.difficulty,
            self.time_left,
            self.mistakes,
            self.hints_used,
            completed=True,
        )
        self.stat_score.config(text=str(score))
        self.set_status("Congratulations! You solved the Sudoku!", "correct")
        self._show_win_dialog(time_used, score)

    def _show_win_dialog(self, time_used, score):
        dialog = tk.Toplevel(self.root)
        dialog.title("Puzzle Complete")
        dialog.configure(bg=COLORS["bg"])
        dialog.resizable(False, False)
        dialog.transient(self.root)
        dialog.grab_set()

        card = tk.Frame(dialog, bg=COLORS["card"], padx=32, pady=28)
        card.pack(padx=10, pady=10)

        tk.Label(
            card,
            text="Puzzle complete",
            font=print_font(22, "bold"),
            bg=COLORS["card"],
            fg=COLORS["text"],
        ).pack(pady=(0, 4))
        tk.Label(
            card,
            text="You solved the Sudoku.",
            font=ui_font(12),
            bg=COLORS["card"],
            fg=COLORS["muted"],
        ).pack()

        summary = tk.Frame(card, bg=COLORS["level_off"])
        summary.pack(fill="x", pady=18)
        for label, value in (
            ("Time", format_time(time_used)),
            ("Mistakes", str(self.mistakes)),
            ("Hints", str(self.hints_used)),
            ("Score", str(score)),
        ):
            row = tk.Frame(summary, bg=COLORS["level_off"])
            row.pack(fill="x", padx=16, pady=7)
            tk.Label(row, text=label, font=ui_font(11), bg=COLORS["level_off"], fg=COLORS["muted"]).pack(side="left")
            tk.Label(row, text=value, font=print_font(13, "bold"), bg=COLORS["level_off"], fg=COLORS["text"]).pack(side="right")

        buttons = tk.Frame(card, bg=COLORS["card"])
        buttons.pack()
        self._ui_button(
            buttons,
            "Play Again",
            COLORS["btn_hint"],
            lambda: self._close_win_dialog(dialog, play_again=True),
        ).pack(side="left", padx=6)
        self._ui_button(
            buttons,
            "Change Level",
            COLORS["btn_new"],
            lambda: self._close_win_dialog(dialog, play_again=False),
        ).pack(side="left", padx=6)

        dialog.update_idletasks()
        self._center_dialog(dialog)

    def _close_win_dialog(self, dialog, play_again):
        dialog.destroy()
        if play_again:
            self.start_new_game(self.difficulty)
        else:
            self._show_level_picker()

    def _show_level_picker(self):
        picker = tk.Toplevel(self.root)
        picker.title("Change Level")
        picker.configure(bg=COLORS["bg"])
        picker.resizable(False, False)
        picker.transient(self.root)
        picker.grab_set()

        card = tk.Frame(picker, bg=COLORS["card"], padx=28, pady=24)
        card.pack(padx=10, pady=10)

        tk.Label(
            card,
            text="Choose a level",
            font=print_font(18, "bold"),
            bg=COLORS["card"],
            fg=COLORS["text"],
        ).pack(pady=(0, 14))

        row = tk.Frame(card, bg=COLORS["card"])
        row.pack()
        for name, color in (("Easy", COLORS["btn_hint"]), ("Medium", COLORS["btn_new"]), ("Hard", COLORS["btn_erase"])):
            self._ui_button(
                row,
                name,
                color,
                lambda d=name: self._pick_level(picker, d),
                width=10,
            ).pack(side="left", padx=6)

        picker.update_idletasks()
        self._center_dialog(picker)

    def _pick_level(self, picker, difficulty):
        picker.destroy()
        self.start_new_game(difficulty)

    def _center_dialog(self, dialog):
        dialog.update_idletasks()
        width = dialog.winfo_width()
        height = dialog.winfo_height()
        x = self.root.winfo_x() + (self.root.winfo_width() - width) // 2
        y = self.root.winfo_y() + (self.root.winfo_height() - height) // 2
        dialog.geometry(f"+{x}+{y}")

    def _on_close(self):
        self.game_active = False
        self._stop_timer()
        self.root.destroy()
