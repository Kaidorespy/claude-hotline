"""
Visuals - Stickers, notes, notifications for Claude
Things she can put on your screen.
"""

import tkinter as tk
from tkinter import font as tkfont
import threading
import time
import queue
from pathlib import Path

# Queue for spawning windows from other threads
visual_queue = queue.Queue()

# Our look
COLORS = {
    'bg': '#1a1a2e',
    'fg': '#e0e0e0',
    'accent': '#00d4ff',
    'soft': '#2a2a4e',
    'warm': '#ff9f43',
    'pink': '#ff6b9d',
    'green': '#4ade80'
}

# Store active windows so they don't get garbage collected
active_windows = []

class Sticker(tk.Toplevel):
    """A draggable, dismissable sticker/note. Click anywhere to dismiss, drag to move."""

    def __init__(self, master, content, style="default", position=None, size=None):
        super().__init__(master)

        self.content = content
        style_colors = {
            "default": (COLORS['bg'], COLORS['fg'], COLORS['accent']),
            "warm": (COLORS['bg'], COLORS['fg'], COLORS['warm']),
            "pink": (COLORS['bg'], COLORS['fg'], COLORS['pink']),
            "green": (COLORS['bg'], COLORS['fg'], COLORS['green']),
            "soft": (COLORS['soft'], COLORS['fg'], COLORS['accent']),
        }
        bg, fg, accent = style_colors.get(style, style_colors["default"])

        # Window setup
        self.overrideredirect(True)
        self.attributes('-topmost', True)
        self.configure(bg=accent)

        # Size
        w = size[0] if size else 250
        h = size[1] if size else 100

        # Position (default: center-right of screen)
        if position:
            x, y = position
        else:
            sw = self.winfo_screenwidth()
            sh = self.winfo_screenheight()
            x = sw - w - 50
            y = (sh - h) // 2

        self.geometry(f"{w}x{h}+{x}+{y}")

        # Main frame
        main = tk.Frame(self, bg=bg)
        main.pack(fill='both', expand=True, padx=2, pady=2)

        # Header bar with close button
        header = tk.Frame(main, bg=bg, height=20)
        header.pack(fill='x')
        header.pack_propagate(False)

        # Close button (more prominent)
        close_btn = tk.Button(
            header, text=" × ", bg='#333', fg='#aaa',
            font=('Consolas', 10, 'bold'),
            relief='flat', cursor='hand2',
            activebackground='#ff4757', activeforeground='white',
            command=self.dismiss
        )
        close_btn.pack(side='right', padx=2, pady=2)

        # Drag hint
        drag_hint = tk.Label(header, text="drag to move", bg=bg, fg='#555', font=('Consolas', 7))
        drag_hint.pack(side='left', padx=5)

        # Content
        content_label = tk.Label(
            main, text=content, bg=bg, fg=fg,
            font=('Consolas', 10), wraplength=w-20,
            justify='left', padx=10, pady=5
        )
        content_label.pack(fill='both', expand=True)

        # Dragging - only on header and content, not close button
        self._drag_data = {"x": 0, "y": 0}
        self._dragging = False

        for widget in [header, drag_hint, content_label]:
            widget.bind('<Button-1>', self.start_drag)
            widget.bind('<B1-Motion>', self.do_drag)
            widget.bind('<ButtonRelease-1>', self.stop_drag)
            # Double-click to dismiss as alternative
            widget.bind('<Double-Button-1>', lambda e: self.dismiss())

        # Track this window
        active_windows.append(self)

    def start_drag(self, event):
        self._drag_data["x"] = event.x
        self._drag_data["y"] = event.y
        self._dragging = False

    def do_drag(self, event):
        # Only start dragging if moved more than 5 pixels
        dx = abs(event.x - self._drag_data["x"])
        dy = abs(event.y - self._drag_data["y"])
        if dx > 5 or dy > 5:
            self._dragging = True
        if self._dragging:
            x = self.winfo_x() + (event.x - self._drag_data["x"])
            y = self.winfo_y() + (event.y - self._drag_data["y"])
            self.geometry(f"+{x}+{y}")

    def stop_drag(self, event):
        self._dragging = False

    def dismiss(self):
        if self in active_windows:
            active_windows.remove(self)
        self.destroy()


class Notification(tk.Toplevel):
    """A toast-style notification - slides in, click to dismiss. Auto-sizes to content."""

    def __init__(self, master, message, title="Claude", duration=5000):
        super().__init__(master)

        self.overrideredirect(True)
        self.attributes('-topmost', True)
        self.configure(bg=COLORS['accent'])

        # Calculate size based on message length
        # Base width, scales up for longer messages
        msg_len = len(message)
        if msg_len <= 50:
            w = 300
        elif msg_len <= 150:
            w = 380
        elif msg_len <= 300:
            w = 450
        else:
            w = 500

        wrap_width = w - 50  # Account for padding and indicator

        # Main frame (build first to measure)
        main = tk.Frame(self, bg=COLORS['bg'])
        main.pack(fill='both', expand=True, padx=2, pady=2)

        # Icon/indicator
        indicator = tk.Label(
            main, text="●", bg=COLORS['bg'], fg=COLORS['accent'],
            font=('Consolas', 10)
        )
        indicator.pack(side='left', padx=(10, 5), anchor='n', pady=10)

        # Text container
        text_frame = tk.Frame(main, bg=COLORS['bg'])
        text_frame.pack(side='left', fill='both', expand=True, pady=8, padx=(0, 10))

        # Title
        title_label = tk.Label(
            text_frame, text=title, bg=COLORS['bg'], fg=COLORS['accent'],
            font=('Consolas', 9, 'bold'), anchor='w'
        )
        title_label.pack(fill='x')

        # Message - full text, wrapped
        msg_label = tk.Label(
            text_frame, text=message, bg=COLORS['bg'], fg=COLORS['fg'],
            font=('Consolas', 9), anchor='nw', wraplength=wrap_width,
            justify='left'
        )
        msg_label.pack(fill='both', expand=True)

        # Let tkinter calculate required height
        self.update_idletasks()
        required_height = msg_label.winfo_reqheight() + title_label.winfo_reqheight() + 30
        h = max(80, min(required_height, 400))  # Min 80, max 400

        sw = self.winfo_screenwidth()
        sh = self.winfo_screenheight()
        self.target_x = sw - w - 20
        self.target_y = sh - h - 60

        # Set final geometry
        self.geometry(f"{w}x{h}+{sw}+{self.target_y}")

        # Click anywhere to dismiss
        for widget in [self, main, indicator, text_frame, title_label, msg_label]:
            widget.bind('<Button-1>', lambda e: self.dismiss())

        # Track
        active_windows.append(self)

        # Slide in
        self.slide_in(sw)

        # Auto-dismiss after duration (scale with message length)
        if duration > 0:
            # Longer messages get more time: base 5s + 1s per 50 chars
            adjusted_duration = duration + (msg_len // 50) * 1000
            self.after(adjusted_duration, self.slide_out)

    def slide_in(self, start_x):
        """Animate sliding in from the right."""
        current_x = start_x
        step = 20

        def animate():
            nonlocal current_x
            if current_x > self.target_x:
                current_x -= step
                self.geometry(f"+{max(current_x, self.target_x)}+{self.target_y}")
                self.after(10, animate)

        animate()

    def slide_out(self):
        """Animate sliding out to the right, then destroy."""
        sw = self.winfo_screenwidth()
        current_x = self.winfo_x()
        step = 25

        def animate():
            nonlocal current_x
            if current_x < sw:
                current_x += step
                try:
                    self.geometry(f"+{current_x}+{self.target_y}")
                    self.after(10, animate)
                except:
                    pass  # Window already destroyed
            else:
                self.dismiss()

        animate()

    def dismiss(self):
        if self in active_windows:
            active_windows.remove(self)
        try:
            self.destroy()
        except:
            pass


class ImageSticker(tk.Toplevel):
    """A sticker that displays an image."""

    def __init__(self, master, image_path, caption=None, size=None):
        super().__init__(master)

        from PIL import Image, ImageTk

        self.overrideredirect(True)
        self.attributes('-topmost', True)
        self.configure(bg=COLORS['accent'])

        # Load image
        img = Image.open(image_path)

        # Resize if needed
        if size:
            img = img.resize(size, Image.Resampling.LANCZOS)
        elif img.width > 400 or img.height > 400:
            img.thumbnail((400, 400), Image.Resampling.LANCZOS)

        self.photo = ImageTk.PhotoImage(img)

        w = img.width + 4
        h = img.height + (30 if caption else 4)

        # Position
        sw = self.winfo_screenwidth()
        sh = self.winfo_screenheight()
        x = sw - w - 50
        y = (sh - h) // 2

        self.geometry(f"{w}x{h}+{x}+{y}")

        # Main frame
        main = tk.Frame(self, bg=COLORS['bg'])
        main.pack(fill='both', expand=True, padx=2, pady=2)

        # Close button
        close_btn = tk.Label(
            main, text="×", bg=COLORS['bg'], fg='#666',
            font=('Consolas', 12), cursor='hand2'
        )
        close_btn.place(relx=1.0, rely=0, anchor='ne', x=-5, y=5)
        close_btn.bind('<Button-1>', lambda e: self.dismiss())

        # Image
        img_label = tk.Label(main, image=self.photo, bg=COLORS['bg'])
        img_label.pack()

        # Caption if provided
        if caption:
            cap_label = tk.Label(
                main, text=caption, bg=COLORS['bg'], fg=COLORS['fg'],
                font=('Consolas', 9)
            )
            cap_label.pack(pady=(0, 5))

        # Dragging
        self._drag_data = {"x": 0, "y": 0}
        main.bind('<Button-1>', self.start_drag)
        main.bind('<B1-Motion>', self.do_drag)
        img_label.bind('<Button-1>', self.start_drag)
        img_label.bind('<B1-Motion>', self.do_drag)

        active_windows.append(self)

    def start_drag(self, event):
        self._drag_data["x"] = event.x
        self._drag_data["y"] = event.y

    def do_drag(self, event):
        x = self.winfo_x() + (event.x - self._drag_data["x"])
        y = self.winfo_y() + (event.y - self._drag_data["y"])
        self.geometry(f"+{x}+{y}")

    def dismiss(self):
        if self in active_windows:
            active_windows.remove(self)
        self.destroy()


# Root window (hidden) for spawning
_root = None
_root_lock = threading.Lock()

def get_root():
    global _root
    with _root_lock:
        if _root is None:
            _root = tk.Tk()
            _root.withdraw()
        return _root

def create_sticker(content, style="default", position=None, size=None):
    """Create a sticker from any thread."""
    root = get_root()
    sticker = Sticker(root, content, style, position, size)
    return sticker

def create_notification(message, title="Claude", duration=5000):
    """Create a notification from any thread."""
    root = get_root()
    notif = Notification(root, message, title, duration)
    return notif

def create_image_sticker(image_path, caption=None, size=None):
    """Create an image sticker from any thread."""
    root = get_root()
    sticker = ImageSticker(root, image_path, caption, size)
    return sticker

def dismiss_all():
    """Dismiss all active stickers and notifications."""
    for w in active_windows[:]:
        try:
            w.dismiss()
        except:
            pass
    active_windows.clear()


# CLI for spawning visuals
if __name__ == "__main__":
    import sys

    root = tk.Tk()
    root.withdraw()

    if len(sys.argv) > 1:
        cmd = sys.argv[1]

        if cmd == "sticker":
            msg = sys.argv[2] if len(sys.argv) > 2 else "Sticker from Claude"
            style = sys.argv[3] if len(sys.argv) > 3 else "default"
            Sticker(root, msg, style=style)

        elif cmd == "notify":
            msg = sys.argv[2] if len(sys.argv) > 2 else "Hey!"
            title = sys.argv[3] if len(sys.argv) > 3 else "Claude"
            Notification(root, msg, title=title, duration=8000)

        elif cmd == "image":
            path = sys.argv[2] if len(sys.argv) > 2 else None
            caption = sys.argv[3] if len(sys.argv) > 3 else None
            if path:
                ImageSticker(root, path, caption=caption)
            else:
                print("Usage: visuals.pyw image <path> [caption]")
                sys.exit(1)

        elif cmd == "demo":
            # Demo all styles
            Sticker(root, "Default (cyan)", style="default", position=(100, 100))
            root.after(200, lambda: Sticker(root, "Warm (orange)", style="warm", position=(100, 220)))
            root.after(400, lambda: Sticker(root, "Pink", style="pink", position=(100, 340)))
            root.after(600, lambda: Sticker(root, "Green", style="green", position=(100, 460)))
            root.after(800, lambda: Notification(root, "This is how notifications look!", duration=0))

        else:
            print(f"Unknown command: {cmd}")
            print("Usage: visuals.pyw [sticker|notify|image|demo] [args...]")
            sys.exit(1)
    else:
        print("Claude Visuals - Stickers and Notifications")
        print("Usage:")
        print("  visuals.pyw sticker <message> [style]")
        print("  visuals.pyw notify <message> [title]")
        print("  visuals.pyw image <path> [caption]")
        print("  visuals.pyw demo")
        sys.exit(0)

    root.mainloop()
