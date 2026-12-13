"""The profit table: one picture of a run, used both live on the Profits page and frozen in the end-of-run report."""

import tkinter as tk
from src.common import profits
from src.common.profits import FIELDS, LABELS, COLORS
from src.gui.interfaces import LabelFrame
from src.gui import theme


class ProfitTable(LabelFrame):
    COLUMNS = ('', 'Start', 'Now', 'Gained', 'Per Hour', 'Average / Hr')

    def __init__(self, parent, title='Current Run', **kwargs):
        super().__init__(parent, title, **kwargs)
        for col in range(len(self.COLUMNS)):
            self.grid_columnconfigure(col, weight=1 if col else 0, uniform='c' if col else '')
        self._labels = {}
        small, big = theme.bold_font(10), theme.bold_font(13)

        self.status = tk.Label(self, anchor='w', font=theme.bold_font(11))
        self.status.grid(row=0, column=0, columnspan=len(self.COLUMNS), sticky=tk.EW, pady=(0, 6))
        for col, name in enumerate(self.COLUMNS):
            tk.Label(self, text=name, font=small, anchor='e' if col else 'w', name=f'head{col}') \
                .grid(row=1, column=col, sticky=tk.EW, padx=(0, 8), pady=(0, 4))
        for r, field in enumerate(FIELDS):
            row = 2 + r
            cells = {}
            cells['name'] = tk.Label(self, text=LABELS[field], font=big, anchor='w')
            cells['name'].grid(row=row, column=0, sticky=tk.W, padx=(0, 18))
            for col, key in enumerate(('start', 'now', 'gain', 'hour', 'avg'), start=1):
                cells[key] = tk.Label(self, text='-', font=big if key in ('gain', 'hour') else small, anchor='e')
                cells[key].grid(row=row, column=col, sticky=tk.EW, padx=(0, 8), pady=9)
            self._labels[field] = cells
        sep = 2 + len(FIELDS)
        self.runes = tk.Label(self, anchor='w', font=theme.bold_font(12))
        self.runes.grid(row=sep, column=0, columnspan=len(self.COLUMNS), sticky=tk.EW, pady=(10, 0))
        self.note = tk.Label(self, anchor='w', font=small, justify='left')
        self.note.grid(row=sep + 1, column=0, columnspan=len(self.COLUMNS), sticky=tk.EW, pady=(6, 0))
        self._last = None
        self.bind('<Configure>', self._resized, add='+')
        self.render(None)

    def _resized(self, event):
        self.note.configure(wraplength=max(220, event.width - 70))
        if getattr(self, '_fit_job', None) is None:            # once per pause, not once per pixel of a drag
            self._fit_job = self.after(100, self._fit_later)

    def _fit_later(self):
        self._fit_job = None
        self._fit()

    def _fit(self):
        """Every number gets the largest font (down to 8) that still fits its column, so a window that is small or in
        compact mode shows 11,813,319,142 meso in full instead of cutting off the front of it."""
        try:
            for r, field in enumerate(FIELDS):
                for col, key in enumerate(('start', 'now', 'gain', 'hour', 'avg'), start=1):
                    label = self._labels[field][key]
                    text = label.cget('text')
                    width = self.grid_bbox(col, 2 + r)[2] - 10          # the column's width minus the padding
                    base = 13 if key in ('gain', 'hour') else 10
                    size = base
                    while size > 8 and theme.bold_font(size).measure(text) > width:
                        size -= 1
                    label.configure(font=theme.bold_font(size))
        except tk.TclError:
            pass

    def _paint(self, widget, fg):
        widget.configure(fg=fg, bg=theme.CARD)

    def retheme(self):
        super().retheme()                     # the panel itself (its glass picture) ...
        self.render(self._last)               # ... then the table in it; None draws the empty table

    def render(self, data):
        """Draws DATA (see tracker.build). None draws the empty table."""
        self._last = data
        for child in self.winfo_children():
            if isinstance(child, tk.Label):
                child.configure(bg=theme.CARD)
        for col in range(len(self.COLUMNS)):
            self._paint(self.nametowidget(f'head{col}'), theme.MUTED)
        data = data or {'rows': {}, 'status': '', 'note': None, 'seconds': 0, 'runs': 0,
                        'runes_ok': 0, 'runes_fail': 0, 'live': False, 'started': None}
        seconds = data.get('seconds', 0)
        if data.get('started'):
            text = f"{data.get('status', '')}   |   {profits.fmt_duration(seconds)}   |   started {data['started']}"
        else:
            text = data.get('status', '')
        self.status.configure(text=text, fg=theme.TEXT, bg=theme.CARD)
        for field, cells in self._labels.items():
            row = data['rows'].get(field) or {}
            self._paint(cells['name'], COLORS[field])
            for key in ('start', 'now'):
                cells[key].configure(text=profits.fmt_value(field, row.get(key)))
                self._paint(cells[key], theme.TEXT if row.get(key) is not None else theme.MUTED)
            gain, rate, avg = row.get('gain'), row.get('hour'), row.get('avg')
            cells['gain'].configure(text=profits.fmt_value(field, gain, sign=True))
            cells['hour'].configure(text=profits.fmt_rate(field, rate))
            cells['avg'].configure(text=profits.fmt_rate(field, avg) if avg is not None else '-')
            color = profits.grade(rate, avg) or theme.MUTED
            self._paint(cells['gain'], color)
            self._paint(cells['hour'], color)
            self._paint(cells['avg'], theme.MUTED)
        ok, fail = data.get('runes_ok', 0), data.get('runes_fail', 0)
        total = ok + fail
        rate = f'   ({round(100 * ok / total)}% solved)' if total else ''
        self.runes.configure(text=f'Runes     {ok} solved   |   {fail} failed{rate}', fg=theme.TEXT, bg=theme.CARD)
        runs = data.get('runs', 0)
        where = data.get('on_map')
        compare = (f'The last column is the average of {runs} earlier run{"s" if runs != 1 else ""}'
                   + (f' on {where}' if where else '') + '; '
                   'green means this run beat it, red means it fell short.') if runs else \
                  ((f'No earlier runs on {where} yet. Colors start comparing once there are some.' if where else
                    'This is the first run on record. Colors start comparing once there are past runs.'))
        if data.get('note'):
            compare = data['note']
        self.note.configure(text=compare, fg=theme.MUTED, bg=theme.CARD)
        self.after_idle(self._fit)
