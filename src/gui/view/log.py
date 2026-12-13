import tkinter as tk
from tkinter import ttk
from src.gui.interfaces import LabelFrame
from src.gui import theme, console


def style_of(line):
    """The color tag of an activity-log line (shared by the page's log and the popup)."""
    if line.startswith('[!]') or 'Traceback' in line or 'Error' in line:
        return 'warn'
    if 'Solution found' in line or 'Started' in line:
        return 'good'
    if line.startswith('[~]') or line.startswith('[rune]') or line.startswith(' ~'):
        return 'info'
    return 'dim'


class ActivityLog(LabelFrame):
    """What the bot prints, shown inside the window (the console window still gets it too)."""

    NOISY = ('[thunder_breaker] step ', '[thunder_breaker] fighting', '[thunder_breaker] nudge',
             '[rune align] attempt', '[rune align] within', '[thunder_breaker] build loaded')
    MAX_LINES = 400

    def __init__(self, parent, **kwargs):
        super().__init__(parent, 'Activity log', **kwargs)
        bar = tk.Frame(self, bg=theme.CARD)
        bar.pack(side=tk.TOP, fill=tk.X, pady=(0, 6))
        self.hide = tk.BooleanVar(value=True)
        ttk.Checkbutton(bar, text='Hide movement details', variable=self.hide, style='TCheckbutton') \
            .pack(side=tk.LEFT)
        theme.CrystalButton(bar, 'Clear', command=self.clear, kind='soft', width=76, height=28, size=9) \
            .pack(side=tk.RIGHT)

        well = theme.Well(self, height=150)
        well.pack(side=tk.TOP, fill=tk.BOTH, expand=True)
        body = well.body
        self.scroll = ttk.Scrollbar(body)
        self.scroll.pack(side=tk.RIGHT, fill=tk.Y)
        self.text = tk.Text(body, height=8, wrap=tk.WORD, state=tk.DISABLED, bg=theme.LOG_BG,
                            fg=theme.LOG_FG, font=(theme.MONO, 9, theme.WEIGHT), relief=tk.FLAT, padx=6, pady=4,
                            highlightthickness=0, yscrollcommand=self.scroll.set)
        self.text.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        self.scroll.config(command=self.text.yview)
        self.text.tag_config('warn', foreground=theme.LOG_WARN)
        self.text.tag_config('good', foreground=theme.LOG_GOOD)
        self.text.tag_config('info', foreground=theme.LOG_INFO)
        self.text.tag_config('dim', foreground=theme.LOG_DIM)
        self._last = 0
        self._pinned = True                  # follow the newest line until the user scrolls up
        for seq in ('<MouseWheel>', '<Button-4>', '<Button-5>', '<ButtonRelease-1>', '<KeyRelease>'):
            self.text.bind(seq, self._user_scrolled, add='+')
            self.scroll.bind(seq, self._user_scrolled, add='+')
        self.scroll.bind('<B1-Motion>', self._user_scrolled, add='+')
        # a hidden or still-sizing text box cannot scroll, so re-pin when it is shown or resized
        self.text.bind('<Map>', lambda e: self._stick(), add='+')
        self.text.bind('<Configure>', lambda e: self._stick(), add='+')

    def _user_scrolled(self, _event=None):
        """Pin to the newest line only while the view is at (or very near) the bottom."""
        self.after(60, self._update_pin)

    def _update_pin(self):
        self._pinned = self.text.yview()[1] >= 0.97

    def _stick(self):
        if self._pinned:
            self.text.yview_moveto(1.0)

    def retheme(self):
        self.text.tag_config('warn', foreground=theme.LOG_WARN)
        self.text.tag_config('good', foreground=theme.LOG_GOOD)
        self.text.tag_config('info', foreground=theme.LOG_INFO)
        self.text.tag_config('dim', foreground=theme.LOG_DIM)
        theme.Card.retheme(self)

    def clear(self):
        self.text.config(state=tk.NORMAL)
        self.text.delete('1.0', tk.END)
        self.text.config(state=tk.DISABLED)

    def refresh(self):
        new = console.lines_since(self._last)
        if not new:
            return
        self._last = new[-1][0]
        hide = self.hide.get()
        rows = []
        for _, raw in new:
            line = raw.strip()
            if not line:
                continue
            if set(line) <= set('# '):
                continue
            if line.strip('# ') in ('ENABLED', 'DISABLED'):
                line = '▶ Started' if 'ENABLED' in line else '■ Stopped'
            if hide and raw.startswith(self.NOISY):
                continue
            rows.append((line, style_of(line)))
        if not rows:
            return
        self.text.config(state=tk.NORMAL)
        for line, tag in rows:
            self.text.insert(tk.END, line + '\n', tag)
        extra = int(self.text.index('end-1c').split('.')[0]) - self.MAX_LINES
        if extra > 0:
            self.text.delete('1.0', f'{extra + 1}.0')
        self.text.config(state=tk.DISABLED)
        if self._pinned:
            self.text.see(tk.END)
            self.text.after_idle(self._stick)
