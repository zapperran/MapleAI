"""The run's profit numbers as a small window of their own. With "Hide this window while running" on, this is all that
shows during a run; a key (Settings > Controls) opens and closes it at any time.

Like the activity log popup it never takes the keyboard from the game and stays out of screen captures."""

import tkinter as tk
from src.common import config, prefs
from src.gui import theme, popup
from src.gui.profits.table import ProfitTable


class ProfitPopup:
    def __init__(self, gui):
        self.gui = gui
        self.wanted = False
        self.shown = False
        self.auto = False                   # opened by a run starting (and closed again when it ends)
        win = self.win = tk.Toplevel(gui.root)
        win.withdraw()
        win.title('MapleAI Profits')
        win.configure(bg=theme.BG)
        try:
            win.iconphoto(False, gui._icon)
        except Exception:
            pass
        win.attributes('-topmost', True)
        win.protocol('WM_DELETE_WINDOW', lambda: self.set_wanted(False))
        self.table = ProfitTable(win, title='Current Run')
        self.table.pack(fill=tk.BOTH, expand=True, padx=12, pady=12)
        win.update_idletasks()
        w, h = max(win.winfo_reqwidth(), 700), win.winfo_reqheight()
        saved = prefs.get('profit_popup_geometry', '')
        try:
            win.geometry(saved or f'{w}x{h}+{max(0, win.winfo_screenwidth() - w - 40)}+{520}')
        except Exception:
            win.geometry(f'{w}x{h}+80+520')
        win.bind('<Configure>', self._remember, add='+')
        popup.no_activate(win)
        popup.keep_out_of_captures(gui, win)
        self._tick()

    def _remember(self, _event=None):
        if self.shown and self.win.state() == 'normal':
            self._geometry = self.win.geometry()
            if getattr(self, '_job', None):
                self.win.after_cancel(self._job)
            self._job = self.win.after(800, lambda: prefs.set('profit_popup_geometry', self._geometry))

    def set_wanted(self, on, auto=False):
        self.wanted = bool(on)
        self.auto = bool(on and auto)
        self.sync()

    def toggle(self):
        self.set_wanted(not self.wanted)
        self.gui.show_toast('Profit popup ' + ('on' if self.wanted else 'off'), 'Press the key again to switch it.', 2)

    def sync(self):
        if self.wanted and not self.shown:
            self.refresh()
            popup.show_without_focus(self.win)
            self.shown = True
        elif not self.wanted and (self.shown or self.win.winfo_ismapped()):
            self.win.withdraw()                   # also closes a window that is showing while the popup thinks it is off
            self.shown = False

    def refresh(self):
        tracker = getattr(config, 'tracker', None)
        if tracker is not None:
            self.table.render(tracker.snapshot())

    def _tick(self):
        try:
            self.sync()
            if self.shown:
                self.refresh()
        except Exception as e:
            print(f'[!] Profit popup: {e}')
        self.gui.root.after(1000, self._tick)
