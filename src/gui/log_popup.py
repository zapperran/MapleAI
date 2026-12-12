"""The Activity log as its own small window (a hotkey opens and closes it), so the log can be read while playing and
copied to send along when something goes wrong.

    - The hotkey switches it on or off (Settings > Controls). The X on the window does the same.
    - While the View page is showing (it has the same log) the popup steps aside; when another page is shown, or the
      window is minimised, it is back. Switching it off with the key keeps it away until the key is pressed again.
    - It never takes the keyboard from the game (clicking it, selecting text or pressing its buttons is fine), and it
      is left out of screen captures during a run like the other MapleAI windows, so the minimap is never read from it.
    - Copy copies what is selected, or the whole log when nothing is selected."""

import os
import tkinter as tk
from tkinter import ttk
from src.common import config, prefs
from src.gui import theme, console

NOISY = ('[thunder_breaker] step ', '[thunder_breaker] fighting', '[thunder_breaker] nudge',
         '[rune align] attempt', '[rune align] within', '[thunder_breaker] build loaded')
MAX_LINES = 1500
GWL_EXSTYLE, WS_EX_NOACTIVATE = -20, 0x08000000


def _style(line):
    if line.startswith('[!]') or 'Traceback' in line or 'Error' in line:
        return 'warn'
    if 'Solution found' in line or 'Started' in line:
        return 'good'
    if line.startswith('[~]') or line.startswith('[rune]') or line.startswith(' ~'):
        return 'info'
    return 'dim'


class LogPopup:
    def __init__(self, gui):
        self.gui = gui
        self.wanted = False                 # switched on with the hotkey
        self.shown = False
        self._last = 0
        self._pinned = True
        self.win = None
        self._build()
        self._tick()

    # ---- window ----------------------------------------------------------------------------------
    def _build(self):
        gui = self.gui
        win = self.win = tk.Toplevel(gui.root)
        win.withdraw()
        win.title('MapleAI Activity Log')
        win.configure(bg=theme.BG)
        try:
            win.iconphoto(False, gui._icon)
        except Exception:
            pass
        win.attributes('-topmost', True)
        win.protocol('WM_DELETE_WINDOW', self.hide_by_user)
        win.minsize(360, 200)

        bar = tk.Frame(win, bg=theme.BG)
        bar.pack(side=tk.TOP, fill=tk.X, padx=12, pady=(10, 6))
        self.hide_noise = tk.BooleanVar(value=True)
        self.follow = tk.BooleanVar(value=True)
        ttk.Checkbutton(bar, text='Hide movement details', variable=self.hide_noise,
                        style='TCheckbutton').pack(side=tk.LEFT)
        ttk.Checkbutton(bar, text='Follow newest', variable=self.follow, command=self._follow_changed,
                        style='TCheckbutton').pack(side=tk.LEFT, padx=(12, 0))
        theme.CrystalButton(bar, 'Clear', command=self.clear, kind='soft', width=70, height=28,
                            size=9).pack(side=tk.RIGHT)
        theme.CrystalButton(bar, 'Copy', command=self.copy, kind='primary', width=80, height=28,
                            size=9).pack(side=tk.RIGHT, padx=(0, 6))

        body = tk.Frame(win, bg=theme.LOG_BG, highlightthickness=1, highlightbackground=theme.BORDER)
        body.pack(side=tk.TOP, fill=tk.BOTH, expand=True, padx=12, pady=(0, 6))
        self.scroll = ttk.Scrollbar(body)
        self.scroll.pack(side=tk.RIGHT, fill=tk.Y)
        self.text = tk.Text(body, wrap=tk.WORD, state=tk.DISABLED, bg=theme.LOG_BG, fg=theme.LOG_FG,
                            font=(theme.MONO, 9, theme.WEIGHT), relief=tk.FLAT, padx=6, pady=4,
                            highlightthickness=0, yscrollcommand=self.scroll.set, cursor='xterm',
                            selectbackground=theme.RUBY, selectforeground='#FFFFFF', exportselection=False)
        self.text.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        self.scroll.config(command=self.text.yview)
        self._tags()
        for seq in ('<MouseWheel>', '<ButtonRelease-1>', '<B1-Motion>'):
            self.text.bind(seq, self._user_scrolled, add='+')
        self.scroll.bind('<B1-Motion>', self._user_scrolled, add='+')
        self.scroll.bind('<ButtonRelease-1>', self._user_scrolled, add='+')
        self.text.bind('<Control-a>', lambda e: (self.text.tag_add(tk.SEL, '1.0', tk.END), 'break')[-1])
        self.text.bind('<Control-c>', lambda e: (self.copy(), 'break')[-1])

        foot = tk.Frame(win, bg=theme.BG)
        foot.pack(side=tk.BOTTOM, fill=tk.X, padx=12, pady=(0, 10))
        self.note = tk.Label(foot, anchor='w', bg=theme.BG, fg=theme.MUTED, font=theme.bold_font(9),
                             text='Select text with the mouse, then Copy (nothing selected copies everything).')
        self.note.pack(side=tk.LEFT)

        geometry = prefs.get('log_popup_geometry', '')
        if not geometry:
            w, h = 620, 380
            geometry = f'{w}x{h}+{max(0, win.winfo_screenwidth() - w - 40)}+90'
        try:
            win.geometry(geometry)
        except Exception:
            win.geometry('620x380+80+90')
        win.bind('<Configure>', self._remember_geometry, add='+')
        self._no_activate()
        try:                                # left out of screen captures during a run, like the other windows
            gui._reports = [w for w in getattr(gui, '_reports', []) if w.winfo_exists()] + [win]
        except Exception:
            pass

    def _tags(self):
        self.text.tag_config('warn', foreground=theme.LOG_WARN)
        self.text.tag_config('good', foreground=theme.LOG_GOOD)
        self.text.tag_config('info', foreground=theme.LOG_INFO)
        self.text.tag_config('dim', foreground=theme.LOG_DIM)

    def _no_activate(self):
        """Clicking the window must not move the keyboard from the game (the bot's key presses go to whatever window
        has it). Windows only."""
        if os.name != 'nt':
            return
        try:
            import ctypes
            self.win.update_idletasks()
            hwnd = ctypes.windll.user32.GetParent(self.win.winfo_id()) or self.win.winfo_id()
            style = ctypes.windll.user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
            ctypes.windll.user32.SetWindowLongW(hwnd, GWL_EXSTYLE, style | WS_EX_NOACTIVATE)
        except Exception:
            pass

    @staticmethod
    def _foreground():
        """The window that has the keyboard right now (the game), so it can be given back after showing the popup."""
        if os.name != 'nt':
            return None
        try:
            import ctypes
            return ctypes.windll.user32.GetForegroundWindow()
        except Exception:
            return None

    def _give_back(self, previous):
        """Showing a window can pull the keyboard to it: if it did, hand it straight back to the game."""
        if not previous:
            return
        try:
            import ctypes
            self.win.update_idletasks()
            if ctypes.windll.user32.GetForegroundWindow() != previous:
                ctypes.windll.user32.SetForegroundWindow(previous)
        except Exception:
            pass

    def _remember_geometry(self, _event=None):
        if self.shown and self.win.state() == 'normal':
            self._geometry = self.win.geometry()
            self.win.after_cancel(self._save_job) if getattr(self, '_save_job', None) else None
            self._save_job = self.win.after(800, lambda: prefs.set('log_popup_geometry', self._geometry))

    # ---- showing and hiding ----------------------------------------------------------------------
    def toggle(self):
        """The hotkey."""
        self.wanted = not self.wanted
        if self.wanted and self._view_showing():
            self.gui.show_toast('Activity log popup on',
                                'It shows as soon as you leave the View page (the log is on that page).', 4)
        elif not self.wanted:
            self.gui.show_toast('Activity log popup off', 'Press the key again to bring it back.', 2)
        self.sync()

    def hide_by_user(self):
        """The X on the window: the same as switching it off with the key."""
        self.wanted = False
        self.sync()

    def _view_showing(self):
        try:
            return self.gui.navigation.select() == str(self.gui.view)
        except Exception:
            return False

    def sync(self):
        """Shows or hides the window: wanted, and the View page (which has the same log) is not showing."""
        want = self.wanted and not self._view_showing()
        if want and not self.shown:
            previous = self._foreground()
            self._no_activate()
            self.win.deiconify()
            self.win.attributes('-topmost', True)
            self.win.lift()
            self._no_activate()
            self._give_back(previous)
            self.shown = True
            self._last = 0                     # fill it from the start of the recording
            self._pinned = True
            self.follow.set(True)
            self._clear_text()
            self.refresh()
        elif not want and self.shown:
            self.win.withdraw()
            self.shown = False

    # ---- text ------------------------------------------------------------------------------------
    def _follow_changed(self):
        self._pinned = bool(self.follow.get())
        if self._pinned:
            self._to_end()

    def _to_end(self):
        """Scrolls to the newest line (again once the window has laid the new text out)."""
        self.text.yview_moveto(1.0)
        self.win.after_idle(lambda: self.text.yview_moveto(1.0))

    def _user_scrolled(self, _event=None):
        self.win.after(60, self._update_pin)

    def _update_pin(self):
        at_end = self.text.yview()[1] >= 0.97
        self._pinned = at_end
        self.follow.set(at_end)

    def _clear_text(self):
        self.text.config(state=tk.NORMAL)
        self.text.delete('1.0', tk.END)
        self.text.config(state=tk.DISABLED)

    def clear(self):
        self._clear_text()
        self.note.configure(text='Cleared (the log file mapleai.log keeps everything).')

    def refresh(self):
        new = console.lines_since(self._last)
        if not new:
            return
        self._last = new[-1][0]
        hide = self.hide_noise.get()
        rows = []
        for _, raw in new:
            line = raw.strip()
            if not line or set(line) <= set('# '):
                continue
            if line.strip('# ') in ('ENABLED', 'DISABLED'):
                line = '▶ Started' if 'ENABLED' in line else '■ Stopped'
            if hide and raw.startswith(NOISY):
                continue
            rows.append((line, _style(line)))
        if not rows:
            return
        self.text.config(state=tk.NORMAL)
        for line, tag in rows:
            self.text.insert(tk.END, line + '\n', tag)
        extra = int(self.text.index('end-1c').split('.')[0]) - MAX_LINES
        if extra > 0:
            self.text.delete('1.0', f'{extra + 1}.0')
        self.text.config(state=tk.DISABLED)
        if self._pinned:
            self._to_end()

    def copy(self):
        """Copies the selected text, or everything when nothing is selected."""
        try:
            chosen = self.text.get(tk.SEL_FIRST, tk.SEL_LAST)
        except tk.TclError:
            chosen = ''
        data = chosen or self.text.get('1.0', 'end-1c')
        if not data.strip():
            self.note.configure(text='Nothing to copy yet.')
            return
        self.win.clipboard_clear()
        self.win.clipboard_append(data)
        self.win.update_idletasks()
        count = data.count('\n') + (0 if data.endswith('\n') else 1)
        self.note.configure(text=f'Copied {count} line{"s" if count != 1 else ""}'
                                 f'{" (the selection)" if chosen else ""}. Paste it into your message.')

    def retheme(self):
        self.win.configure(bg=theme.BG)
        self._tags()

    def _tick(self):
        """Feeds the window about three times a second (only while it is showing)."""
        try:
            self.sync()                         # the page can change without the tab event reaching us (compact mode)
            if self.shown:
                self.refresh()
        except Exception:
            pass
        self.gui.root.after(300, self._tick)
