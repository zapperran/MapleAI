"""The Chain order window (Settings > Skills > Chain order): the order the chain skills are pressed in, how
often each one is used and when (after what). Rules are saved per command book (see src/common/chain.py)."""

import tkinter as tk
from tkinter import ttk
from src.common import config, utils, chain as rules
from src.gui import theme

_open = []                  # the one window that may be open
FLASH_NAME = 'Flash jump'
USE_HELP = {'Always': 'Every pass', 'Often': 'About 7 in every 10 passes', 'Sometimes': 'About 4 in every 10 passes',
            'Rarely': 'About 1 in every 7 passes'}
LEGEND = ('How often:  Always = every pass  |  Often = about 7 in 10  |  Sometimes = about 4 in 10  |  '
          'Rarely = about 1 in 7.   A pass is one round of the chain: a few presses in a row.')


def open_chain(parent, model):
    """Shows the window (or brings the open one forward)."""
    if model.book is None:
        print('\n[!] Load a command book first (File menu)')
        return None
    if _open and _open[0].winfo_exists():
        _open[0].destroy()
    win = tk.Toplevel(parent)
    win.title('MapleAI Chain order')
    win.configure(bg=theme.BG)
    try:
        win.iconphoto(False, config.gui._icon)
    except Exception:
        pass
    _Chain(win, model)
    root = parent.winfo_toplevel()
    win.update_idletasks()
    w, h = max(win.winfo_reqwidth(), 1040), max(win.winfo_reqheight(), 360)
    x = root.winfo_rootx() + max(0, (root.winfo_width() - w) // 2)
    y = root.winfo_rooty() + 90
    win.geometry(f'{w}x{h}+{x}+{y}')
    win.attributes('-topmost', True)
    win.after(600, lambda: win.attributes('-topmost', False))
    _open[:] = [win]
    return win


class _Chain:
    def __init__(self, win, model):
        self.win, self.model = win, model
        self.names = {s['id']: s['name'] for s in model.skills}
        self.names[rules.FLASH_JUMP] = FLASH_NAME
        self.items = []            # [{'id', 'use': StringVar, 'after': set of ids}] in the order they are pressed
        top = tk.Frame(win, bg=theme.BG)
        top.pack(fill=tk.BOTH, expand=True, padx=18, pady=(16, 8))
        tk.Label(top, anchor='w', justify='left', bg=theme.BG, fg=theme.MUTED, font=theme.bold_font(9),
                 text='Steps are pressed top to bottom on every pass of the chain. Use is how often a step joins a '
                      'pass. After limits it to passes where ANY of the ticked skills (higher in the list) was '
                      'pressed first: for example Thunderbolt after Tidal Crash and after Flash jump. Not after skips the step '
                      'when any of the ticked skills was pressed first (it wins over After). A skill can '
                      'have more than one step (+ Add step). Which skills are on, and their keys, are set in the '
                      'Skills table.', wraplength=980).pack(fill=tk.X, pady=(0, 10))
        self.table = tk.Frame(top, bg=theme.BG)
        self.table.pack(fill=tk.BOTH, expand=True)
        tk.Label(top, anchor='w', justify='left', bg=theme.BG, fg=theme.TEXT, font=theme.bold_font(9),
                 text=LEGEND, wraplength=980).pack(fill=tk.X, pady=(10, 0))
        self.table.columnconfigure(1, weight=1)
        for e in model.chain_entries():
            self.items.append({'id': e['id'], 'use': tk.StringVar(value=e['use']), 'after': set(e['after']),
                               'unless': set(e.get('unless', []))})
        self.draw()
        bar = tk.Frame(win, bg=theme.BG)
        bar.pack(fill=tk.X, padx=18, pady=(0, 16))
        self.note = tk.Label(bar, anchor='w', bg=theme.BG, fg=theme.MUTED, font=theme.bold_font(10))
        self.note.pack(side=tk.LEFT)
        theme.CrystalButton(bar, 'Close', command=win.destroy, kind='dark', width=110).pack(side=tk.RIGHT)
        theme.CrystalButton(bar, 'Save', command=self.save, kind='primary', width=110).pack(side=tk.RIGHT, padx=(0, 10))
        self.add_menu = tk.Menubutton(bar, text='+  Add step', bg=theme.INSET, fg=theme.TEXT, activebackground=theme.RUBY,
                                      activeforeground=theme.ON_ACCENT, relief='flat', font=theme.bold_font(10),
                                      padx=12, pady=6)
        self.add_menu.pack(side=tk.RIGHT, padx=(0, 10))
        self._fill_add_menu()

    # ---- rows ------------------------------------------------------------------------------------
    def _fill_add_menu(self):
        if not hasattr(self, 'add_menu'):          # the first draw happens before the button is built
            return
        menu = tk.Menu(self.add_menu, tearoff=0, bg=theme.INSET, fg=theme.TEXT, activebackground=theme.RUBY,
                       activeforeground=theme.ON_ACCENT)
        for sid in dict.fromkeys(i['id'] for i in self.items):
            if sum(1 for i in self.items if i['id'] == sid) < rules.MAX_STEPS_PER_SKILL:
                menu.add_command(label=self.names.get(sid, sid), command=lambda sid=sid: self.add(sid))
        self.add_menu.configure(menu=menu)

    def draw(self):
        """(Re)draws the rows: arrows, name, Use menu, After ticks and Remove (for extra steps)."""
        for widget in self.table.winfo_children():
            widget.destroy()
        for col, text in enumerate(('', 'Skill', 'Use', 'That means', 'After', 'Not after', '')):
            tk.Label(self.table, text=text, anchor='w', bg=theme.BG, fg=theme.MUTED,
                     font=theme.bold_font(9)).grid(row=0, column=col, sticky='w', padx=6, pady=(0, 4))
        seen = {}
        for r, item in enumerate(self.items, start=1):
            i = r - 1
            above = [o['id'] for o in self.items[:i] if o['id'] != item['id']]
            item['after'] &= set(above)                      # only what is pressed before it can be a trigger
            item['unless'] &= set(above)
            arrows = tk.Frame(self.table, bg=theme.BG)
            arrows.grid(row=r, column=0, padx=4, pady=3)
            theme.BubbleButton(arrows, '▲', command=lambda i=i: self.move(i, -1), kind='soft', width=30,
                               height=26, size=9).pack(side=tk.LEFT, padx=(0, 2))
            theme.BubbleButton(arrows, '▼', command=lambda i=i: self.move(i, 1), kind='soft', width=30,
                               height=26, size=9).pack(side=tk.LEFT)
            seen[item['id']] = seen.get(item['id'], 0) + 1
            name = self.names.get(item['id'], item['id']) + (f'  (step {seen[item["id"]]})' if
                   sum(1 for o in self.items if o['id'] == item['id']) > 1 else '')
            tk.Label(self.table, text=name, anchor='w', bg=theme.BG, fg=theme.TEXT,
                     font=theme.bold_font(10)).grid(row=r, column=1, sticky='w', padx=6)
            hint = tk.Label(self.table, text=USE_HELP[item['use'].get()], anchor='w', bg=theme.BG, fg=theme.MUTED,
                            font=theme.bold_font(9), width=26)
            use = ttk.OptionMenu(self.table, item['use'], item['use'].get(), *rules.USE_ORDER,
                                 command=lambda v, hint=hint: hint.configure(text=USE_HELP.get(v, '')))
            use.configure(width=11)
            use.grid(row=r, column=2, padx=6, pady=3)
            hint.grid(row=r, column=3, sticky='w', padx=6)
            self._after_button(r, 4, item, 'after', list(dict.fromkeys(above)))
            self._after_button(r, 5, item, 'unless', list(dict.fromkeys(above)))
            if sum(1 for o in self.items if o['id'] == item['id']) > 1 and seen[item['id']] > 1:
                theme.BubbleButton(self.table, 'Remove', command=lambda i=i: self.remove(i), kind='soft', width=72,
                                   height=26, size=9).grid(row=r, column=6, padx=6)
        self._fill_add_menu()

    def _after_button(self, r, column, item, key, above):
        """A button showing the ticked skills of KEY ('after' or 'unless'); its menu has one tick box for each skill
        above this step."""
        empty = 'Anything' if key == 'after' else 'Nothing'

        def text():
            ids = [a for a in above if a in item[key]]
            return ', '.join(self.names.get(a, a) for a in ids) if ids else empty
        button = tk.Menubutton(self.table, text=text(), bg=theme.INSET, fg=theme.TEXT, activebackground=theme.RUBY,
                               activeforeground=theme.ON_ACCENT, relief='flat', font=theme.bold_font(9), padx=10,
                               pady=4, width=20, anchor='w')
        menu = tk.Menu(button, tearoff=0, bg=theme.INSET, fg=theme.TEXT, activebackground=theme.RUBY,
                       activeforeground=theme.ON_ACCENT)
        for sid in above:
            var = tk.BooleanVar(value=sid in item[key])

            def toggle(sid=sid, var=var):
                (item[key].add if var.get() else item[key].discard)(sid)
                button.configure(text=text())
            menu.add_checkbutton(label=self.names.get(sid, sid), variable=var, command=toggle)
        if not above:
            menu.add_command(label='(nothing above this step)', state='disabled')
        button.configure(menu=menu)
        button.grid(row=r, column=column, padx=6, pady=3)

    def move(self, i, delta):
        j = i + delta
        if 0 <= j < len(self.items):
            self.items[i], self.items[j] = self.items[j], self.items[i]
            self.draw()

    def add(self, sid):
        self.items.append({'id': sid, 'use': tk.StringVar(value='Always'), 'after': set(), 'unless': set()})
        self.draw()

    def remove(self, i):
        del self.items[i]
        self.draw()

    @utils.run_if_disabled('\n[!] Cannot save the chain order while MapleAI is enabled')
    def save(self):
        entries = [{'id': i['id'], 'use': i['use'].get(), 'after': sorted(i['after']), 'unless': sorted(i['unless'])}
                   for i in self.items]
        self.model.save_chain(entries)
        utils.print_separator()
        print(f"[~] Saved the chain order for '{self.model.book}'")
        self.note.configure(text='Saved')
