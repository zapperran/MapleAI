"""The Past Runs window, opened from the Profits page: every saved run in a list, with buttons to delete the
selected runs or the whole history."""

import tkinter as tk
from tkinter import ttk
from src.common import config, profits
from src.common.profits import FIELDS, LABELS
from src.gui import theme

_open = []                  # the one window that may be open
ALL_MAPS = 'All maps'


def open_history(parent):
    """Shows the window (or brings the open one forward)."""
    if _open and _open[0].winfo_exists():
        _open[0].deiconify()
        _open[0].lift()
        return _open[0]
    win = tk.Toplevel(parent)
    win.title('MapleAI Past Runs')
    win.configure(bg=theme.BG)
    gui = getattr(config, 'gui', None)
    try:
        win.iconphoto(False, gui._icon)
    except Exception:
        pass
    _History(win)
    root = parent.winfo_toplevel()
    win.update_idletasks()
    w, h = max(win.winfo_reqwidth(), 900), 560
    x = root.winfo_rootx() + max(0, (root.winfo_width() - w) // 2)
    y = root.winfo_rooty() + 70
    win.geometry(f'{w}x{h}+{x}+{y}')
    win.minsize(760, 380)
    win.attributes('-topmost', True)
    win.after(600, lambda: win.attributes('-topmost', False))
    _open[:] = [win]
    try:                                # keep it out of screen captures like the Run Report
        gui._reports = [r for r in getattr(gui, '_reports', []) if r.winfo_exists()] + [win]
        gui._guard_capture()
    except Exception:
        pass
    return win


class _History:
    def __init__(self, win):
        self.win = win
        self.runs = []
        self._confirm = None
        top = tk.Frame(win, bg=theme.BG)
        top.pack(fill=tk.BOTH, expand=True, padx=18, pady=(18, 8))
        pick = tk.Frame(top, bg=theme.BG)
        pick.pack(fill=tk.X, pady=(0, 6))
        tk.Label(pick, text='Map', bg=theme.BG, fg=theme.MUTED, font=theme.bold_font(10)).pack(side=tk.LEFT)
        self.map_var = tk.StringVar(value=ALL_MAPS)
        self.map_box = ttk.Combobox(pick, textvariable=self.map_var, state='readonly', width=34, values=[ALL_MAPS])
        self.map_box.pack(side=tk.LEFT, padx=(8, 0))
        self.map_box.bind('<<ComboboxSelected>>', lambda e: self.reload())
        self.average = tk.Label(pick, anchor='e', bg=theme.BG, fg=theme.MUTED, font=theme.bold_font(10))
        self.average.pack(side=tk.RIGHT)
        self.head = tk.Label(top, anchor='w', bg=theme.BG, fg=theme.MUTED, font=theme.bold_font(10))
        self.head.pack(fill=tk.X)
        body = tk.Frame(top, bg=theme.BG)
        body.pack(fill=tk.BOTH, expand=True, pady=(4, 0))
        self.list = tk.Listbox(body, selectmode=tk.EXTENDED, activestyle='none', borderwidth=0, highlightthickness=1,
                               highlightbackground=theme.RUBY_DARK, highlightcolor=theme.RUBY,
                               bg=theme.INSET, fg=theme.TEXT, selectbackground=theme.RUBY,
                               selectforeground='#FFFFFF', font=theme.bold_font(11))
        scroll = ttk.Scrollbar(body, command=self.list.yview)
        self.list.configure(yscrollcommand=scroll.set)
        scroll.pack(side=tk.RIGHT, fill=tk.Y)
        self.list.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        self.list.bind('<<ListboxSelect>>', lambda e: self._buttons())
        self.list.bind('<Control-a>', lambda e: (self.list.select_set(0, tk.END), self._buttons(), 'break')[-1])

        bar = tk.Frame(win, bg=theme.BG)
        bar.pack(fill=tk.X, padx=18, pady=(0, 16))
        self.note = tk.Label(bar, anchor='w', bg=theme.BG, fg=theme.MUTED, font=theme.bold_font(10))
        self.note.pack(side=tk.LEFT)
        theme.CrystalButton(bar, 'Close', command=win.destroy, kind='primary', width=110).pack(side=tk.RIGHT)
        self.delete_all = theme.CrystalButton(bar, 'Delete All', command=self._ask_all, kind='dark', width=150)
        self.delete_all.pack(side=tk.RIGHT, padx=(0, 10))
        self.delete_sel = theme.CrystalButton(bar, 'Delete Selected', command=self._delete_selected, kind='dark',
                                              width=170)
        self.delete_sel.pack(side=tk.RIGHT, padx=(0, 10))
        self.reload()

    # ---- list ------------------------------------------------------------------------------------
    def reload(self):
        self.all_runs = profits.load_runs()
        names = sorted({r.get('map') for r in self.all_runs if r.get('map')})
        self.map_box.configure(values=[ALL_MAPS] + names)
        if self.map_var.get() not in names:
            self.map_var.set(ALL_MAPS)
        chosen = self.map_var.get()
        self.runs = self.all_runs if chosen == ALL_MAPS else [r for r in self.all_runs if r.get('map') == chosen]
        avg = profits.averages(self.runs) if self.runs else None
        self.average.configure(text=('Average: ' + '   '.join(f'{LABELS[f]} {profits.fmt_rate(f, avg[f])} / Hr'
                                                              for f in FIELDS if avg[f] is not None)) if avg else '')
        self.list.delete(0, tk.END)
        heads = ['When'.ljust(18), 'Time'.ljust(9)] + [f'{LABELS[f]} / Hr'.rjust(16) for f in FIELDS] + ['Map']
        self.head.configure(text='   '.join(heads) if self.runs else '')
        for run in reversed(self.runs):                    # newest first
            cells = [str(run.get('when', '')).ljust(18), profits.fmt_duration(run.get('seconds', 0)).ljust(9)]
            for field in FIELDS:
                cells.append(profits.fmt_rate(field, (run.get('hour') or {}).get(field)).rjust(16))
            cells.append(run.get('map') or '-')
            self.list.insert(tk.END, '   '.join(cells))
        self._confirm = None
        self._buttons()

    def _selected(self):
        """The saved runs that are selected (the list shows newest first)."""
        n = len(self.runs)
        return [self.runs[n - 1 - i] for i in self.list.curselection() if 0 <= n - 1 - i < n]

    def _buttons(self):
        count = len(self._selected())
        self.note.configure(text=(f'{count} selected' if count else
                                  (f'{len(self.runs)} saved runs' if self.runs else 'No saved runs yet')))

    # ---- deleting --------------------------------------------------------------------------------
    def _changed(self):
        tracker = getattr(config, 'tracker', None)
        if tracker is not None:
            tracker.runs = profits.load_runs()          # the Profits page and the averages follow at once
        self.reload()

    def _delete_selected(self):
        chosen = self._selected()
        if not chosen:
            self.note.configure(text='Select one or more runs first (Shift or Ctrl click)')
            return
        profits.remove_runs(chosen)
        self._changed()

    def _ask_all(self):
        """Delete All needs a second press within 4 seconds, so one stray click can't wipe the history."""
        if not self.runs:
            return
        if self._confirm is None:
            self.note.configure(text=f'Press Delete All again to remove all {len(self.runs)} runs')
            self._confirm = self.win.after(4000, self._cancel_confirm)
            return
        self.win.after_cancel(self._confirm)
        self._confirm = None
        if self.map_var.get() == ALL_MAPS:
            profits.clear_runs()
        else:
            profits.remove_runs(self.runs)               # only the runs of the map being shown
        self._changed()

    def _cancel_confirm(self):
        self._confirm = None
        self._buttons()
