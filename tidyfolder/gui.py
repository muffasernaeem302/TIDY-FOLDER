"""Tkinter desktop interface for TidyFolder."""

from __future__ import annotations

import queue
import json
import math
import os
import threading
import tkinter as tk
from collections import defaultdict
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from .categories import category_for
from .organizer import execute_plan
from .reports import build_report_rows, export_report
from .history import read_history
from .scanner import UnsafePathError, build_plan, validate_target
from .undo import latest_log, undo_last

CATEGORY_ICONS = {
    "Images": "🖼", "Documents": "📄", "Spreadsheets": "📊",
    "Presentations": "📽", "Videos": "🎞", "Audio": "🎵",
    "Archives": "🗜", "Programs": "⚙", "Code": "</>", "Others": "📦",
}


class TidyFolderApp:
    """Responsive Tkinter application; worker threads report via a UI queue."""

    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        root.title("TidyFolder")
        screen_width = root.winfo_screenwidth()
        screen_height = root.winfo_screenheight()
        initial_width = max(850, min(1064, screen_width - 80))
        initial_height = max(620, min(760, screen_height - 80))
        root.geometry(f"{initial_width}x{initial_height}+{max(0, (screen_width - initial_width) // 2)}+{max(0, (screen_height - initial_height) // 2)}")
        root.minsize(min(860, initial_width), min(580, initial_height))
        self.path = tk.StringVar()
        self.recursive = tk.BooleanVar(value=False)
        self.by_date = tk.BooleanVar(value=False)
        self.status = tk.StringVar(value="Choose a folder to preview its files.")
        self.events: queue.Queue[tuple[str, object]] = queue.Queue()
        self.current_plan: list[tuple[Path, Path, str]] = []
        self.result_rows: list[tuple[str, str, str]] = []
        self.report_metadata: dict[tuple[str, str, str], dict[str, object]] = {}
        self.result_is_history = False
        self.item_paths: dict[str, tuple[Path, Path]] = {}
        self._configure_style()
        self._build()
        root.after(100, self._poll)

    def _configure_style(self) -> None:
        """Apply the pastel palette and styles used throughout the window."""
        style = ttk.Style(self.root)
        if "clam" in style.theme_names():
            style.theme_use("clam")
        self.root.configure(background="#fff5f8")
        style.configure("TFrame", background="#fff5f8")
        style.configure("Sidebar.TFrame", background="#fff8fc")
        style.configure("Workspace.TFrame", background="#fff5f8")
        style.configure("Card.TFrame", background="#fffdfd")
        style.configure("TLabel", background="#fff5f8", foreground="#35115c", font=("Segoe UI", 10))
        style.configure("Sidebar.TLabel", background="#fff8fc", foreground="#35115c")
        style.configure("Card.TLabel", background="#fffdfd", foreground="#35115c")
        style.configure("Title.TLabel", font=("Segoe UI", 27, "bold"), foreground="#35115c")
        style.configure("Subtitle.TLabel", font=("Segoe UI", 11), foreground="#694c78")
        style.configure("Brand.TLabel", background="#fff8fc", font=("Segoe UI", 14, "bold"), foreground="#35115c")
        style.configure("SidebarTitle.TLabel", background="#fff8fc", font=("Segoe UI", 27, "bold"), foreground="#35115c")
        style.configure("HeroIcon.TLabel", background="#fff8fc", font=("Segoe UI Emoji", 62), foreground="#a43bca")
        style.configure("Section.TLabel", background="#fffdfd", font=("Segoe UI", 13, "bold"), foreground="#35115c")
        style.configure("TCheckbutton", background="#fffdfd", foreground="#35115c", font=("Segoe UI", 10))
        style.map("TCheckbutton", background=[("active", "#fffdfd")], foreground=[("selected", "#6f39d2")])
        style.configure("TLabelframe", background="#fffdfd", bordercolor="#f2d0e3", relief="solid", padding=7)
        style.configure("TLabelframe.Label", background="#fffdfd", foreground="#35115c",
                        font=("Segoe UI", 11, "bold"))
        style.configure("TEntry", padding=(9, 8), fieldbackground="#fffdfd", foreground="#35115c",
                        bordercolor="#e5c8df", lightcolor="#e5c8df", darkcolor="#e5c8df")
        style.configure("TCombobox", padding=(7, 6), fieldbackground="#fffdfd", foreground="#35115c")
        style.configure("TButton", padding=(13, 9), font=("Segoe UI", 10, "bold"),
                        background="#fffdfd", foreground="#35115c", bordercolor="#edcce2", relief="raised")
        style.map("TButton", background=[("active", "#fce7f3"), ("pressed", "#f7d2e8")])
        style.configure("Primary.TButton", background="#f451a3", foreground="#ffffff", bordercolor="#f451a3")
        style.map("Primary.TButton", background=[("active", "#e63c91"), ("pressed", "#d92f84")],
                  foreground=[("active", "#ffffff")])
        style.configure("Preview.TButton", background="#c7a2fb", foreground="#35115c", bordercolor="#b78bf5")
        style.map("Preview.TButton", background=[("active", "#b98af4"), ("pressed", "#aa78ed")])
        style.configure("Soft.TButton", background="#ffe3f2", foreground="#35115c", bordercolor="#f5c2e1")
        style.map("Soft.TButton", background=[("active", "#fbd2e9"), ("pressed", "#f6c0df")])
        style.configure("Nav.TButton", background="#fff8fc", foreground="#35115c", anchor="w",
                        padding=(15, 12), font=("Segoe UI", 11))
        style.map("Nav.TButton", background=[("active", "#fde7f1")])
        style.configure("Treeview", background="#fffdfd", fieldbackground="#fffdfd",
                        foreground="#35115c", rowheight=34, font=("Segoe UI", 10), borderwidth=0)
        style.map("Treeview", background=[("selected", "#f6d9ee")], foreground=[("selected", "#35115c")])
        style.configure("Treeview.Heading", background="#faedf5", foreground="#56346b",
                        font=("Segoe UI", 10, "bold"), padding=(9, 10), relief="flat")
        style.map("Treeview.Heading", background=[("active", "#f4deed")])
        style.configure("Horizontal.TProgressbar", background="#b47df1", troughcolor="#f3ddec")

    def _build(self) -> None:
        self.canvas = tk.Canvas(self.root, background="#fff0f5", highlightthickness=0)
        self.canvas.pack(fill="both", expand=True)
        self.path_entry = ttk.Entry(self.canvas, textvariable=self.path)
        self.recursive_check = ttk.Checkbutton(self.canvas, text="Include subfolders", variable=self.recursive)
        self.date_check = ttk.Checkbutton(self.canvas, text="Sort by date", variable=self.by_date)

        self.table_frame = ttk.Frame(self.canvas, style="Card.TFrame")
        self.table_frame.columnconfigure(0, weight=1)
        self.table_frame.rowconfigure(0, weight=1)
        self.tree = ttk.Treeview(self.table_frame,
                                 columns=("source", "destination", "file_type", "size", "modified"),
                                 show="tree headings", selectmode="extended")
        for column, title in (("#0", "Category"), ("source", "File name"),
                              ("destination", "Sorted location"), ("file_type", "Type"),
                              ("size", "Size"), ("modified", "Modified")):
            self.tree.heading(column, text=title)
        self.tree.column("#0", width=125, stretch=False)
        self.tree.column("source", width=230, minwidth=110)
        self.tree.column("destination", width=260, minwidth=130)
        self.tree.column("file_type", width=90, stretch=False)
        self.tree.column("size", width=80, anchor="e", stretch=False)
        self.tree.column("modified", width=145, stretch=False)
        self.tree.grid(row=0, column=0, sticky="nsew")
        self.tree_scroll = ttk.Scrollbar(self.table_frame, orient="vertical", command=self.tree.yview)
        self.tree_scroll.grid(row=0, column=1, sticky="ns")
        self.tree_xscroll = ttk.Scrollbar(self.table_frame, orient="horizontal", command=self.tree.xview)
        self.tree_xscroll.grid(row=1, column=0, sticky="ew")
        self.tree.configure(yscrollcommand=self.tree_scroll.set, xscrollcommand=self.tree_xscroll.set)
        self.progress = ttk.Progressbar(self.canvas, mode="indeterminate")
        self.canvas_windows = {
            "path": self.path_entry,
            "recursive": self.recursive_check, "by_date": self.date_check,
            "table": self.table_frame, "progress": self.progress,
        }
        self.canvas_window_items: dict[str, int] = {}
        self.canvas.bind("<Configure>", self._redraw_layout)
        self.status.trace_add("write", lambda *_args: self._refresh_canvas_status())
        self.root.after_idle(self._redraw_layout)

    def _round_rect(self, x: float, y: float, width: float, height: float,
                    radius: float, fill: str, outline: str = "", line_width: int = 1,
                    tags: tuple[str, ...] = ()) -> int:
        """Draw a smoothed rounded rectangle on the layout canvas."""
        radius = max(1, min(radius, width / 2, height / 2))
        points: list[float] = []
        for cx, cy, start in ((x + width - radius, y + radius, -90),
                              (x + width - radius, y + height - radius, 0),
                              (x + radius, y + height - radius, 90),
                              (x + radius, y + radius, 180)):
            for step in range(7):
                angle = math.radians(start + step * 15)
                points.extend((cx + radius * math.cos(angle), cy + radius * math.sin(angle)))
        return self.canvas.create_polygon(points, smooth=True, splinesteps=12, fill=fill,
                                          outline=outline, width=line_width, tags=tags)

    @staticmethod
    def _mix_color(first: str, second: str, ratio: float) -> str:
        a = tuple(int(first[i:i + 2], 16) for i in (1, 3, 5))
        b = tuple(int(second[i:i + 2], 16) for i in (1, 3, 5))
        return "#" + "".join(f"{round(x + (y - x) * ratio):02x}" for x, y in zip(a, b))

    def _gradient_button(self, x: float, y: float, width: float, height: float,
                         label: str, callback: object, color1: str, color2: str,
                         tag: str, scale: float, dark_text: bool = True) -> None:
        """Paint a clickable pill with a clipped horizontal pastel gradient."""
        radius = height / 2
        self._round_rect(x + 1, y + 3 * scale, width, height, radius, "#f0cce3", tags=(tag,))
        step = max(2 * scale, 1)
        count = max(2, int(width / step))
        for index in range(count):
            px = x + (index + 0.5) * width / count
            edge = min(px - x, x + width - px)
            inset = 0 if edge >= radius else radius - math.sqrt(max(0, radius * radius - (radius - edge) ** 2))
            self.canvas.create_line(px, y + inset + scale, px, y + height - inset - scale,
                                    fill=self._mix_color(color1, color2, index / (count - 1)),
                                    width=width / count + 1, tags=(tag,))
        self._round_rect(x, y, width, height, radius, "", "#e6b8d8", max(1, scale), (tag,))
        self.canvas.create_text(x + width / 2, y + height / 2, text=label,
                                fill="#37145d" if dark_text else "#ffffff",
                                font=("Segoe UI", max(8, int(10 * scale)), "bold"), tags=(tag,))
        self.canvas.tag_bind(tag, "<Button-1>", lambda _event, fn=callback: fn())
        self.canvas.tag_bind(tag, "<Enter>", lambda _event: self.canvas.configure(cursor="hand2"))
        self.canvas.tag_bind(tag, "<Leave>", lambda _event: self.canvas.configure(cursor=""))

    def _put_widget(self, key: str, x: float, y: float, width: float, height: float,
                    scale: float, offset_x: float, offset_y: float) -> None:
        map_x = getattr(self, "_map_canvas_x", lambda value: value)
        mapped_x = map_x(x)
        mapped_width = map_x(x + width) - mapped_x
        coords = (offset_x + mapped_x * scale, offset_y + y * scale)
        if key in self.canvas_window_items:
            item = self.canvas_window_items[key]
            self.canvas.coords(item, *coords)
            self.canvas.itemconfigure(item, width=mapped_width * scale, height=height * scale)
        else:
            self.canvas_window_items[key] = self.canvas.create_window(
                *coords, window=self.canvas_windows[key], width=mapped_width * scale,
                height=height * scale, anchor="nw")

    def _redraw_layout(self, _event: object = None) -> None:
        """Draw the pastel scene and place real controls at responsive positions."""
        if not hasattr(self, "canvas_windows"):
            return
        canvas = self.canvas
        width, height = max(1, canvas.winfo_width()), max(1, canvas.winfo_height())
        scale = min(width / 1064, height / 760)
        ox, oy = 0, 0
        stretch = (width / scale - 195) / (1064 - 195)
        def map_x(x: float) -> float:
            return x if x <= 195 else 195 + (x - 195) * stretch
        self._map_canvas_x = map_x
        window_items = set(self.canvas_window_items.values())
        for item in canvas.find_all():
            if item not in window_items:
                canvas.delete(item)
        canvas.configure(background="#fff0f5")
        def point(x: float, y: float) -> tuple[float, float]:
            return ox + map_x(x) * scale, oy + y * scale
        def oval(x: float, y: float, w: float, h: float, color: str) -> None:
            px, py = point(x, y)
            canvas.create_oval(px, py, ox + map_x(x + w) * scale, py + h * scale, fill=color, outline="")
        def round_rect(x: float, y: float, w: float, h: float, radius: float,
                       fill: str, outline: str = "", line_width: int = 1,
                       tags: tuple[str, ...] = ()) -> int:
            left = ox + map_x(x) * scale
            right = ox + map_x(x + w) * scale
            return self._round_rect(left, oy + y * scale, right - left, h * scale,
                                    radius * scale, fill, outline, line_width, tags)
        def button(x: float, y: float, w: float, h: float, label: str, callback: object,
                   color1: str, color2: str, tag: str, dark_text: bool = True) -> None:
            left = ox + map_x(x) * scale
            right = ox + map_x(x + w) * scale
            self._gradient_button(left, oy + y * scale, right - left, h * scale,
                                  label, callback, color1, color2, tag, scale, dark_text)

        # Airy pastel sky, soft clouds and the blush sidebar.
        oval(-100, -90, 420, 210, "#ffe0ed")
        oval(730, -110, 450, 225, "#f2d9fa")
        oval(740, 85, 370, 180, "#efdcfb")
        oval(615, 140, 330, 150, "#e8d9fc")
        oval(-100, 620, 350, 230, "#e9ddff")
        oval(35, 675, 260, 150, "#ffe2ef")
        oval(870, 680, 300, 180, "#f1dcfa")
        canvas.create_rectangle(0, 0, map_x(195) * scale, height, fill="#fff8fc", outline="")
        canvas.create_line(map_x(194) * scale, 0, map_x(194) * scale, height, fill="#f1cce1", width=max(1, scale))

        # Floating white cards.
        round_rect(216, 180, 830, 140, 22, "#fffdfd", "#f5cfe4", max(1, scale))
        round_rect(216, 447, 830, 313, 18, "#fffdfd", "#f5cfe4", max(1, scale))

        # Simple vector folder illustration with a heart accent.
        fx, fy = point(53, 99)
        s = scale
        canvas.create_polygon(fx+8*s, fy+18*s, fx+42*s, fy+18*s, fx+53*s, fy+30*s,
                              fx+114*s, fy+30*s, fx+114*s, fy+91*s, fx+8*s, fy+91*s,
                              fill="#ffc94f", outline="#35145f", width=2*s, smooth=True)
        canvas.create_polygon(fx+14*s, fy+39*s, fx+106*s, fy+39*s, fx+115*s, fy+86*s,
                              fx+12*s, fy+86*s, fill="#ffdc78", outline="#35145f", width=2*s, smooth=True)
        hx, hy = point(151, 144)
        canvas.create_text(hx, hy, text="♡", fill="#f0449d", font=("Segoe UI", max(20, int(30*s)), "bold"))

        # App header and trust badge.
        tx, ty = point(230, 60)
        canvas.create_text(tx, ty, text="TidyFolder", anchor="nw", fill="#35115c",
                           font=("Segoe UI", max(23, int(35*s)), "bold"))
        canvas.create_text(tx, ty+61*s, text="Organize files safely. Preview every move and", anchor="nw",
                           fill="#53326c", font=("Segoe UI", max(10, int(15*s))))
        canvas.create_text(tx, ty+82*s, text="keep a clear undo history.", anchor="nw",
                           fill="#53326c", font=("Segoe UI", max(10, int(15*s))))
        button(837, 53, 205, 50, "◆  Smart • Safe • Simple",
               self._about, "#fff8ff", "#f7e1fa", "badge")

        # Sidebar identity, navigation, and footer card.
        px, py = point(15, 15)
        canvas.create_text(px, py, text="📁  TidyFolder", anchor="nw", fill="#35115c",
                           font=("Segoe UI", max(10, int(14*s)), "bold"))
        px, py = point(27, 260)
        canvas.create_text(px, py, text="TidyFolder", anchor="nw", fill="#35115c",
                           font=("Segoe UI", max(20, int(25*s)), "bold"))
        px, py = point(30, 298)
        canvas.create_text(px, py, text="Organize files safely.", anchor="nw", fill="#53326c",
                           font=("Segoe UI", max(9, int(11*s))))
        nav = (("⌂", "Home", self._go_home), ("◷", "History", self._show_history),
               ("⚙", "Settings", self._show_settings), ("ⓘ", "About", self._about))
        for index, (icon, label, callback) in enumerate(nav):
            top = 340 + 55 * index
            tag = f"nav_{label}"
            if index == 0:
                round_rect(8, top, 174, 44, 17, "#ffd8e9", "#f6c1dc", max(1, scale), (tag,))
                canvas.create_rectangle(map_x(8)*s, (top+8)*s, map_x(13)*s, (top+36)*s,
                                        fill="#f0449d", outline="", tags=(tag,))
            px, py = point(31, top+10)
            canvas.create_text(px, py, text=f"{icon}    {label}", anchor="nw", fill="#35115c",
                               font=("Segoe UI", max(10, int(13*s)), "bold" if index == 0 else "normal"), tags=(tag,))
            canvas.tag_bind(tag, "<Button-1>", lambda _event, fn=callback: fn())
            canvas.tag_bind(tag, "<Enter>", lambda _event: canvas.configure(cursor="hand2"))
            canvas.tag_bind(tag, "<Leave>", lambda _event: canvas.configure(cursor=""))
        round_rect(17, 650, 166, 72, 17, "#ffe4f1", "#f2c3de", max(1, scale))
        px, py = point(34, 666)
        canvas.create_text(px, py, text="♡   Keep your files\n     organized!", anchor="nw",
                           fill="#35115c", font=("Segoe UI", max(9, int(11*s)), "bold"))

        # Main folder card and real editable controls.
        px, py = point(238, 198)
        canvas.create_text(px, py, text="📁  Folder to organize", anchor="nw", fill="#35115c",
                           font=("Segoe UI", max(12, int(16*s)), "bold"))
        self._put_widget("path", 289, 231, 615, 38, s, ox, oy)
        button(914, 230, 115, 42, "▱  Browse…", self._browse, "#f8e3ff", "#e8c7ff", "browse")
        self._put_widget("recursive", 239, 279, 185, 30, s, ox, oy)
        self._put_widget("by_date", 430, 279, 150, 30, s, ox, oy)
        main_buttons = (("◉  Preview", 235, 168, "#d1b4ff", "#b48af2", self._preview, "preview", True),
                        ("▶  Sort Now", 414, 192, "#ff80bd", "#ef439d", self._sort, "sort", False),
                        ("↶  Undo Last Sort", 617, 207, "#ffe8f5", "#ffd3eb", self._undo, "undo", True),
                        ("↶  Undo Selected", 836, 207, "#ffe8f5", "#ffd3eb", self._undo_selected, "undo_selected", True))
        for label, x, w, c1, c2, callback, tag, dark in main_buttons:
            button(x, 338, w, 46, label, callback, c1, c2, tag, dark)
        secondary = (("⇩  Export PDF", 226, 190, lambda: self._export(".pdf"), "pdf"),
                     ("▦  Export Excel", 426, 190, lambda: self._export(".xlsx"), "excel"),
                     ("▱  Open File", 626, 190, self._open_selected_file, "openfile"),
                     ("▱  Open Folder", 826, 210, self._open_selected_folder, "openfolder"))
        for label, x, w, callback, tag in secondary:
            button(x, 392, w, 41, label, callback, "#fffaff", "#ffe4f3", tag)

        px, py = point(235, 457)
        canvas.create_text(px, py, text="Results", anchor="nw", fill="#35115c",
                           font=("Segoe UI", max(10, int(12*s)), "bold"))

        # Sparkles and bottom progress/status.
        for sx, sy, color, size in ((25, 82, "#ffae38", 8), (157, 62, "#ffae38", 8),
                                    (786, 72, "#ffae38", 10), (831, 118, "#f58bca", 6),
                                    (1015, 136, "#ffbd48", 8), (1017, 286, "#90b8ff", 11),
                                    (168, 590, "#ffae38", 7), (1035, 592, "#e99ade", 6)):
            px, py = point(sx, sy)
            r = size*s
            canvas.create_polygon(px, py-r, px+r*.35, py-r*.35, px+r, py,
                                  px+r*.35, py+r*.35, px, py+r, px-r*.35, py+r*.35,
                                  px-r, py, px-r*.35, py-r*.35, fill=color, outline="white", width=max(1, s))
        self._put_widget("table", 219, 477, 824, 248, s, ox, oy)
        self._put_widget("progress", 219, 750, 824, 7, s, ox, oy)
        px, py = point(219, 742)
        self.status_item = canvas.create_text(px, py, text=self.status.get(), anchor="sw", fill="#624578",
                                              font=("Segoe UI", max(8, int(9*s))))
        for item in window_items:
            canvas.tag_raise(item)

    def _refresh_canvas_status(self) -> None:
        """Keep the canvas status message synchronized with operations."""
        if hasattr(self, "status_item"):
            self.canvas.itemconfigure(self.status_item, text=self.status.get())

    def _go_home(self) -> None:
        """Return focus to the folder picker and main results."""
        self.path_entry.focus_set()

    def _show_settings(self) -> None:
        """Let the user resize the window with one of three fitted presets."""
        dialog = tk.Toplevel(self.root)
        dialog.title("TidyFolder Settings")
        dialog.configure(background="#fff5f8")
        dialog.resizable(False, False)
        dialog.transient(self.root)
        dialog.geometry("390x230")
        dialog.minsize(390, 230)

        content = ttk.Frame(dialog, style="Workspace.TFrame", padding=20)
        content.pack(fill="both", expand=True)
        ttk.Label(content, text="Window size", style="Section.TLabel").pack(anchor="w")
        ttk.Label(content, text="Choose a layout that fits your screen. You can also resize the window by dragging its edges.",
                  style="Subtitle.TLabel", wraplength=345, justify="left").pack(anchor="w", pady=(6, 14))

        sizes = {"Compact": (960, 640), "Medium": (1080, 720), "Large": (1280, 820)}
        choice = tk.StringVar(value="Compact")
        current_width, current_height = self.root.winfo_width(), self.root.winfo_height()
        for name, (width, height) in sizes.items():
            if abs(current_width - width) < 90 and abs(current_height - height) < 90:
                choice.set(name)
                break
        ttk.Combobox(content, textvariable=choice, values=tuple(sizes), state="readonly").pack(fill="x", pady=(0, 14))

        def apply_size() -> None:
            screen_w, screen_h = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
            requested_w, requested_h = sizes[choice.get()]
            width = min(requested_w, max(640, screen_w - 80))
            height = min(requested_h, max(480, screen_h - 80))
            x, y = max(0, (screen_w - width) // 2), max(0, (screen_h - height) // 2)
            self.root.minsize(min(860, width), min(580, height))
            self.root.geometry(f"{width}x{height}+{x}+{y}")
            dialog.destroy()

        actions = ttk.Frame(content, style="Workspace.TFrame")
        actions.pack(fill="x")
        ttk.Button(actions, text="Cancel", command=dialog.destroy, style="Soft.TButton").pack(side="right")
        ttk.Button(actions, text="Apply", command=apply_size, style="Primary.TButton").pack(side="right", padx=(0, 8))

    def _about(self) -> None:
        messagebox.showinfo("About TidyFolder", "TidyFolder organizes files into categories, previews planned moves, and keeps undo history on this computer.")

    def _browse(self) -> None:
        selected = filedialog.askdirectory(title="Choose a folder")
        if selected:
            self.path.set(selected)
            self._load_latest_sort()

    def _start(self, label: str, callback: object) -> None:
        self.progress.start(12)
        self.status.set(label)
        threading.Thread(target=callback, daemon=True).start()  # type: ignore[arg-type]

    def _preview(self) -> None:
        folder, recursive, by_date = self.path.get(), self.recursive.get(), self.by_date.get()
        self._start("Scanning…", lambda: self._scan(folder, recursive, by_date))

    def _sort(self) -> None:
        try:
            folder = str(validate_target(self.path.get()))
        except (UnsafePathError, OSError) as exc:
            messagebox.showerror("Cannot sort", str(exc))
            return
        if not messagebox.askyesno("Sort files", "Move eligible files now? Preview first to review the list."):
            return
        options = (folder, self.recursive.get(), self.by_date.get())
        self._start("Sorting…", lambda: self._execute(*options))

    def _undo(self) -> None:
        try:
            root = validate_target(self.path.get())
            if latest_log(root) is None:
                messagebox.showinfo("Nothing to undo", "No available undo log was found.")
                return
        except (UnsafePathError, OSError) as exc:
            messagebox.showerror("Cannot undo", str(exc))
            return
        if messagebox.askyesno("Undo last sort", "Restore files from the most recent sort?"):
            self._start("Restoring files…", lambda: self._execute_undo(str(root)))

    def _scan(self, folder: str, recursive: bool, by_date: bool) -> None:
        try:
            plan = build_plan(folder, recursive, by_date)
            self.events.put(("plan", (plan, False)))
        except Exception as exc:
            self.events.put(("error", str(exc)))

    def _execute(self, folder: str, recursive: bool, by_date: bool) -> None:
        try:
            plan = build_plan(folder, recursive, by_date)
            result = execute_plan(folder, plan)
            self.events.put(("sorted", result))
        except Exception as exc:
            self.events.put(("error", str(exc)))

    def _execute_undo(self, folder: str, selected_originals: list[str] | None = None,
                      log_path: str | None = None) -> None:
        try:
            self.events.put(("undone", undo_last(folder, log_path=log_path,
                                                  selected_originals=selected_originals)))
        except Exception as exc:
            self.events.put(("error", str(exc)))

    def _undo_selected(self) -> None:
        if not self.result_is_history:
            messagebox.showinfo("No sorted files selected", "Preview rows cannot be undone. Select rows from completed sort results first.")
            return
        selected_rows: list[str] = []
        for item in self.tree.selection():
            paths = self.item_paths.get(item)
            if paths:
                selected_rows.append(str(paths[0]))
        if not selected_rows:
            messagebox.showinfo("Select files", "Select one or more file rows to undo.")
            return
        if messagebox.askyesno("Undo selected files", f"Restore {len(selected_rows)} selected file(s)?"):
            folder = str(Path(self.path.get()).expanduser())
            self._start("Restoring selected files…", lambda: self._execute_undo(folder, selected_rows))

    def _export(self, extension: str) -> None:
        if not self.result_rows:
            messagebox.showinfo("Nothing to export", "Preview or sort files before exporting a report.")
            return
        dialog = filedialog.asksaveasfilename(
            title="Export sort report", defaultextension=extension,
            filetypes={
                ".pdf": [("PDF report", "*.pdf")],
                ".xlsx": [("Excel workbook", "*.xlsx")],
            }.get(extension, [("Report", f"*{extension}")]),
        )
        if not dialog:
            return
        try:
            visible = self._visible_rows()
            target = export_report(visible, dialog)
            messagebox.showinfo("Report exported", f"Saved {len(visible)} row(s) to:\n{target}")
        except (OSError, ValueError) as exc:
            messagebox.showerror("Export failed", str(exc))

    def _poll(self) -> None:
        try:
            while True:
                kind, value = self.events.get_nowait()
                self.progress.stop()
                if kind == "plan":
                    plan, _for_sort = value  # type: ignore[misc]
                    self.current_plan = plan
                    self._show_plan(plan)
                    self.status.set(f"Preview: {len(plan)} file(s) across {len(set(x[2] for x in plan))} categories.")
                    if not plan:
                        if not self._load_latest_sort():
                            messagebox.showinfo("No files", "No eligible files or previous sort results were found in this folder.")
                elif kind == "sorted":
                    self.current_plan = []
                    self._show_moves(value["moves"])  # type: ignore[index]
                    self.status.set(f"Moved {value['moved']}; skipped {value['skipped']}.")  # type: ignore[index]
                    messagebox.showinfo("Sort complete", f"Moved {value['moved']} file(s); skipped {value['skipped']}.\nUndo log: {value['undo_log']}")  # type: ignore[index]
                elif kind == "undone":
                    pending = value.get("pending_moves", [])  # type: ignore[union-attr]
                    if pending:
                        self._show_moves(pending, undoable=True)
                    else:
                        self._show_moves(value.get("moves", []), undoable=False)  # type: ignore[union-attr]
                    self.status.set(f"Restored {value['restored']} file(s).")  # type: ignore[index]
                    messagebox.showinfo("Undo complete", f"Restored {value['restored']} file(s).")  # type: ignore[index]
                else:
                    self.status.set("Operation failed.")
                    messagebox.showerror("TidyFolder", str(value))
        except queue.Empty:
            pass
        self.root.after(100, self._poll)

    def _show_plan(self, plan: list[tuple[Path, Path, str]]) -> None:
        self.result_is_history = False
        self.result_rows = [(category, str(source), str(destination)) for source, destination, category in plan]
        self._refresh_report_metadata()
        self._render_rows()

    def _show_moves(self, moves: list[dict[str, str]], undoable: bool = True) -> None:
        """Display completed moves in the same grouped results table."""
        self.result_is_history = undoable
        root = Path(self.path.get()).expanduser().resolve()
        rows: list[tuple[str, str, str]] = []
        for move in moves:
            original = Path(move["original"])
            new_path = Path(move["new"])
            try:
                relative = new_path.relative_to(root)
                category = relative.parts[0] if relative.parts and relative.parts[0] in CATEGORY_ICONS else category_for(new_path)
            except ValueError:
                category = category_for(new_path)
            rows.append((category, str(original), str(new_path)))
        self.result_rows = rows
        self._refresh_report_metadata()
        self._render_rows()

    def _refresh_report_metadata(self) -> None:
        self.report_metadata = {
            (str(row["category"]), str(row["source"]), str(row["destination"])): row
            for row in build_report_rows(self.result_rows)
        }

    def _render_rows(self) -> None:
        """Render all result rows grouped by category."""
        filtered = self.result_rows
        groups: dict[str, list[tuple[str, str, str]]] = defaultdict(list)
        for row in filtered:
            groups[row[0]].append(row)
        self.tree.delete(*self.tree.get_children())
        self.item_paths.clear()
        self.tree.tag_configure("row_even", background="#f8fafc")
        self.tree.tag_configure("row_odd", background="#ffffff")
        folder = Path(self.path.get()).expanduser().resolve()
        for category in sorted(groups):
            icon = CATEGORY_ICONS.get(category, "📁")
            parent = self.tree.insert("", "end", text=f"{icon} {category} ({len(groups[category])})",
                                      values=("", "", "", "", ""), open=False)
            for index, (row_category, source, destination) in enumerate(groups[category]):
                details = self.report_metadata[(row_category, source, destination)]
                size = details["size_bytes"]
                if isinstance(size, int):
                    size_text = self._format_size(size)
                else:
                    size_text = ""
                file_type = str(details["file_type"])
                icon = "📄" if file_type != "(no extension)" else "📦"
                type_text = f"{icon} {file_type}"
                modified = str(details["modified"])
                if "T" in modified:
                    modified = modified.replace("T", " ")[:19]
                source_path, destination_path = Path(source), Path(destination)
                try:
                    destination_display = destination_path.relative_to(folder).as_posix()
                except ValueError:
                    destination_display = destination_path.name
                item = self.tree.insert(parent, "end", text="",
                                        values=(source_path.name, destination_display,
                                                type_text, size_text, modified),
                                        tags=("row_even" if index % 2 == 0 else "row_odd",))
                self.item_paths[item] = (source_path, destination_path)

    def _visible_rows(self) -> list[tuple[str, str, str]]:
        """Return the complete result list for reports and display."""
        return list(self.result_rows)

    @staticmethod
    def _format_size(size: int) -> str:
        """Return a compact, readable file size."""
        value = float(size)
        for unit in ("B", "KB", "MB", "GB", "TB"):
            if value < 1024 or unit == "TB":
                return f"{value:.0f} {unit}" if unit == "B" else f"{value:.1f} {unit}"
            value /= 1024

    def _selected_paths(self) -> tuple[Path, Path] | None:
        """Return source/destination for the selected file row, if any."""
        selection = self.tree.selection()
        if not selection:
            messagebox.showinfo("Select a file", "Select a file row in the results table first.")
            return None
        paths = self.item_paths.get(selection[0])
        if paths is None:
            messagebox.showinfo("Select a file", "Select a file row, not a category heading.")
            return None
        return paths

    def _open_path(self, path: Path) -> None:
        """Open a file or directory with the operating system's default app."""
        if not path.exists():
            messagebox.showerror("Cannot open", f"This path no longer exists:\n{path}")
            return
        try:
            if os.name == "nt":
                os.startfile(str(path))  # type: ignore[attr-defined]
            else:
                messagebox.showinfo("Open unavailable", "Open File and Open Folder are currently supported on Windows.")
        except OSError as exc:
            messagebox.showerror("Cannot open", str(exc))

    def _open_selected_file(self) -> None:
        paths = self._selected_paths()
        if paths:
            source, destination = paths
            self._open_path(destination if destination.exists() else source)

    def _open_selected_folder(self) -> None:
        paths = self._selected_paths()
        if paths:
            source, destination = paths
            current = destination if destination.exists() else source
            self._open_path(current if current.is_dir() else current.parent)

    def _load_latest_sort(self) -> bool:
        """Show the most recent completed sort, including after restarting the app."""
        try:
            log_path = latest_log(self.path.get())
            if log_path is None:
                return False
            data = json.loads(log_path.read_text(encoding="utf-8"))
            restored = set(data.get("restored", []))
            moves = [move for move in data.get("moves", []) if move.get("original") not in restored]
            self._show_moves(moves)
            self.status.set(f"Last sort: {len(moves)} file(s). Preview to scan for files still to sort.")
            return bool(moves)
        except (OSError, ValueError, json.JSONDecodeError):
            return False

    def _show_history(self) -> None:
        """Open a review window for every recorded sort run."""
        try:
            runs = read_history(self.path.get())
        except (UnsafePathError, OSError) as exc:
            messagebox.showerror("Cannot read history", str(exc))
            return
        if not runs:
            messagebox.showinfo("Sort history", "No sort history was found for this folder.")
            return

        window = tk.Toplevel(self.root)
        window.title("TidyFolder — Sort History")
        window.geometry("1050x560")
        window.minsize(760, 420)
        history_header = ttk.Frame(window)
        history_header.pack(fill="x", padx=12, pady=(12, 4))
        ttk.Label(history_header, text="Sort history", font=("Segoe UI", 14, "bold")).pack(side="left")
        ttk.Label(window, text="Select a run, then select file rows to undo only those files.").pack(anchor="w", padx=12, pady=(0, 10))
        panes = ttk.Panedwindow(window, orient="horizontal")
        panes.pack(fill="both", expand=True, padx=12, pady=(0, 10))
        run_frame = ttk.Frame(panes, padding=4)
        detail_frame = ttk.Frame(panes, padding=4)
        panes.add(run_frame, weight=1)
        panes.add(detail_frame, weight=3)
        run_toolbar = ttk.Frame(run_frame)
        run_toolbar.pack(fill="x", pady=(0, 6))
        undo_button = ttk.Button(run_toolbar, text="Undo selected sort", state="disabled")
        undo_button.pack(fill="x")
        run_tree = ttk.Treeview(run_frame, columns=("timestamp", "moved", "restored", "status"),
                                show="headings", selectmode="browse")
        for column, title, width in (("timestamp", "Date", 180), ("moved", "Moved", 55),
                                     ("restored", "Restored", 65), ("status", "Undo status", 125)):
            run_tree.heading(column, text=title)
            run_tree.column(column, width=width, stretch=column in {"timestamp", "status"})
        run_tree.pack(fill="both", expand=True)
        details = ttk.Treeview(detail_frame, columns=("source", "destination"), show="tree headings",
                               selectmode="extended")
        details.heading("#0", text="Category")
        details.heading("source", text="Original path")
        details.heading("destination", text="Sorted path")
        details.column("#0", width=110, stretch=False)
        details.column("source", width=300)
        details.column("destination", width=300)
        details.pack(fill="both", expand=True)
        status_text = tk.StringVar(value="Choose a history entry to see its file changes.")
        ttk.Label(window, textvariable=status_text).pack(anchor="w", padx=12, pady=(0, 8))
        run_lookup: dict[str, dict[str, object]] = {}

        def selected_file_originals(run: dict[str, object]) -> tuple[list[str], bool]:
            restored_paths = run["restored_paths"]
            selected: list[str] = []
            has_file_selection = False
            for item in details.selection():
                values = details.item(item, "values")
                if not values or not values[0]:
                    continue
                has_file_selection = True
                original = str(values[0])
                if original not in restored_paths:
                    selected.append(original)
            return selected, has_file_selection

        def update_undo_button(_event: object = None) -> None:
            selection = run_tree.selection()
            if not selection:
                undo_button.configure(text="Undo selected sort", state="disabled")
                return
            run = run_lookup[selection[0]]
            selected_files, has_file_selection = selected_file_originals(run)
            remaining = int(run["moved"]) - int(run["restored"])
            if has_file_selection:
                undo_button.configure(text=f"Undo selected file(s) ({len(selected_files)})",
                                       state="normal" if selected_files else "disabled")
            else:
                undo_button.configure(text="Undo selected sort",
                                       state="normal" if remaining > 0 else "disabled")

        def undo_selected_run() -> None:
            selection = run_tree.selection()
            if not selection:
                return
            run = run_lookup[selection[0]]
            remaining = int(run["moved"]) - int(run["restored"])
            selected_files, has_file_selection = selected_file_originals(run)
            if has_file_selection and not selected_files:
                messagebox.showinfo("Nothing to undo", "The selected file(s) have already been restored.", parent=window)
                return
            undo_files = selected_files if has_file_selection else None
            restore_count = len(undo_files) if undo_files is not None else remaining
            if restore_count <= 0:
                messagebox.showinfo("Nothing to undo", "This sort has already been fully undone.", parent=window)
                return
            if not messagebox.askyesno(
                "Undo selected history items",
                f"Restore {restore_count} file(s) from the sort dated {run['timestamp']}?",
                parent=window,
            ):
                return
            try:
                folder = str(validate_target(self.path.get()))
            except (UnsafePathError, OSError) as exc:
                messagebox.showerror("Cannot undo", str(exc), parent=window)
                return
            selected_log = str(run["log_path"])
            window.destroy()
            self._start("Restoring selected sort…",
                        lambda: self._execute_undo(folder, selected_originals=undo_files,
                                                   log_path=selected_log))

        def show_selected(_event: object = None) -> None:
            selection = run_tree.selection()
            if not selection:
                return
            run = run_lookup[selection[0]]
            details.delete(*details.get_children())
            restored_paths = run["restored_paths"]
            moves = run["moves"]
            grouped: dict[str, list[dict[str, str]]] = defaultdict(list)
            for move in moves:  # type: ignore[union-attr]
                destination = Path(move["new"])
                try:
                    relative = destination.relative_to(Path(self.path.get()).expanduser().resolve())
                    category = relative.parts[0] if relative.parts else "Files"
                except ValueError:
                    category = "Files"
                if move.get("original") in restored_paths:
                    category += " (undone)"
                grouped[category].append(move)
            for category in sorted(grouped):
                parent = details.insert("", "end", text=f"{category} ({len(grouped[category])})",
                                        values=("", ""), open=True)
                for move in grouped[category]:
                    details.insert(parent, "end", text="", values=(move["original"], move["new"]))
            status_text.set(f"{run['timestamp']} — {run['moved']} file(s) moved; {run['restored']} restored; {run['status']}.")
            update_undo_button()

        undo_button.configure(command=undo_selected_run)

        run_tree.bind("<<TreeviewSelect>>", show_selected)
        details.bind("<<TreeviewSelect>>", update_undo_button)
        for index, run in enumerate(runs):
            item_id = f"run_{index}"
            run_lookup[item_id] = run
            run_tree.insert("", "end", iid=item_id,
                            values=(run["timestamp"], run["moved"], run["restored"], run["status"]))
        first = run_tree.get_children()
        if first:
            run_tree.selection_set(first[0])
            show_selected()


def main() -> None:
    """Launch the desktop application."""
    root = tk.Tk()
    TidyFolderApp(root)
    root.mainloop()
