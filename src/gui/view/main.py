"""The main page: minimap, run controls, live numbers and an activity log."""

import tkinter as tk
from src.gui.view.control import Banner
from src.gui.view.minimap import Minimap
from src.gui.view.status import Status
from src.gui.view.live import Live
from src.gui.view.combat import Combat
from src.gui.view.log import ActivityLog
from src.gui.interfaces import Tab
from src.gui import theme


class View(Tab):
    def __init__(self, parent, **kwargs):
        super().__init__(parent, 'View', **kwargs)

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)

        self.banner = Banner(self)
        self.banner.grid(row=0, column=0, sticky=tk.EW, padx=18, pady=(8, 4))

        body = tk.Frame(self, bg=theme.BG)
        self.body = body
        body.grid(row=1, column=0, sticky=tk.NSEW, padx=18, pady=(4, 16))
        body.grid_columnconfigure(0, weight=1)
        body.grid_columnconfigure(1, weight=0)
        body.grid_rowconfigure(0, weight=1)

        # left: the minimap on top, the (large) activity log under it
        left = tk.Frame(body, bg=theme.BG)
        self.left = left
        left.grid(row=0, column=0, sticky=tk.NSEW, padx=(0, 12))
        left.grid_columnconfigure(0, weight=1)
        left.grid_rowconfigure(1, weight=1)
        self.minimap = Minimap(left)
        self.minimap.grid(row=0, column=0, sticky=tk.EW)
        self.log = ActivityLog(left)
        self.log.grid(row=1, column=0, sticky=tk.NSEW, pady=(12, 0))

        # right: three panels that share the full height
        right = tk.Frame(body, bg=theme.BG)
        self.right = right
        right.grid(row=0, column=1, sticky=tk.NSEW)
        right.grid_columnconfigure(0, weight=1)
        for row, weight in enumerate((3, 6, 3)):
            right.grid_rowconfigure(row, weight=weight, uniform='side')
        self.status = Status(right)
        self.status.grid(row=0, column=0, sticky=tk.NSEW, pady=(0, 12))
        self.live = Live(right)
        self.live.grid(row=1, column=0, sticky=tk.NSEW, pady=(0, 12))
        self.combat = Combat(right)
        self.combat.grid(row=2, column=0, sticky=tk.NSEW)

        self.after(300, self._refresh)

    def set_compact(self, on):
        """Compact: just the minimap and the activity log (the side panels are hidden)."""
        self.minimap.set_compact(on)
        self.banner.set_compact(on)
        if on:
            self.right.grid_remove()
            self.left.grid_configure(padx=0)
        else:
            self.right.grid()
            self.left.grid_configure(padx=(0, 12))

    def _refresh(self):
        """Updates the live parts of this page a few times per second (only while the page is showing: the log reads
        everything it missed the moment it is back, so nothing is lost)."""
        if not self.winfo_ismapped():
            self.after(250, self._refresh)
            return
        for part in (self.banner, self.live, self.combat, self.log):
            try:
                part.refresh()
            except Exception:
                pass
        self.after(250, self._refresh)
