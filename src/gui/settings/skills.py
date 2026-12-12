"""The Skills editor (Settings tab): add, remove and edit the skills of the loaded command book, and the
Frequent skill key. The list is saved per command book (see src/common/skills.py)."""

import tkinter as tk
from tkinter import ttk
from src.common import config, utils, skills as skilldata
from src.gui import theme
from src.gui.keybox import KeyBox
from src.gui.interfaces import LabelFrame, Frame
from src.gui.settings.bindings import label
from src.gui.settings.chain_window import open_chain

NO_COOLDOWN = '—'
CHAIN_FIRST = 'Chain'
PICK = 'Select a skill'
# Column widths shared by the header and every row, so the titles sit exactly over their boxes.
# (On, Skill, Key, Cooldown, Casts, Role, Remove)
COLS = (36, 0, 104, 94, 64, 160, 84)


class SkillsModel:
    """What is saved for the command book that is loaded right now."""

    def __init__(self):
        self.book = None
        self.module = None
        self.skills = []
        self.frequent = ''
        self.catalog = []          # every skill the command book knows (name, key, cooldown, role)

    def reload(self):
        command_book = getattr(config.bot, 'command_book', None)
        if command_book is None:
            self.book, self.module, self.skills, self.frequent, self.catalog = None, None, [], '', []
            return
        self.book, self.module = command_book.name, command_book.module
        self.skills, self.frequent = skilldata.load(self.book, self.module)
        self.catalog = skilldata.defaults(self.module)[0]

    def save(self, skills=None, frequent=None):
        """Saves the list and applies it to the command book at once (no restart needed)."""
        if skills is not None:
            self.skills = skilldata.save(self.book, skills, self.frequent if frequent is None else frequent)
        if frequent is not None:
            self.frequent = frequent
            self.skills = skilldata.save(self.book, self.skills, frequent)
        command_book = getattr(config.bot, 'command_book', None)
        if command_book is not None:
            command_book.apply_skills()


    def chain_entries(self):
        """The chain rules in order (see src/common/chain.py) for the skills that are chain skills now."""
        return skilldata.chain_entries(self.book, self.module, self.skills)

    def save_chain(self, entries):
        """Saves the chain order / use / after and applies it to the command book at once."""
        self.skills = skilldata.save(self.book, self.skills, self.frequent, chain=entries)
        command_book = getattr(config.bot, 'command_book', None)
        if command_book is not None:
            command_book.apply_skills()


def _fmt(value):
    return str(int(value)) if float(value) == int(value) else f'{float(value):g}'


class _Row:
    """One line of the table. The skill is picked from the command book's own list (no typing), which fills
    in its role and its usual cooldown. The key and the cooldown stay editable, since the game can change
    a cooldown and the book cannot know."""

    def __init__(self, table, skill):
        self.id = skill.get('id')
        self.table = table
        self.enabled = tk.BooleanVar(value=skill.get('enabled', True))
        self.name = tk.StringVar(value=skill.get('name') or PICK)
        self.role = tk.StringVar(value=skill.get('role', 'Cooldown skill'))
        self.cooldown = tk.StringVar(value=_fmt(skill.get('cooldown', 0)))
        self.casts = tk.StringVar(value=str(int(skill.get('casts', 1) or 1)))
        body = table.body
        r = table.next_row()
        self.widgets = []

        def put(widget, column, **grid):
            grid.setdefault('sticky', '')
            widget.grid(row=r, column=column, pady=3, **grid)
            self.widgets.append(widget)
            return widget

        put(ttk.Checkbutton(body, variable=self.enabled, command=self._dim), 0, padx=4)
        self.name_menu = put(ttk.OptionMenu(body, self.name, self.name.get(), *table.choices_for(self),
                                            command=self._pick), 1, sticky='ew', padx=4)
        self.name_menu.configure(width=24)
        self.key = put(KeyBox(body, value=skill.get('key', ''), width=92), 2, padx=4)
        known = table.catalog_entry(self.name.get())
        self._default_key = known['key'] if known else None   # lets a swap tell "untouched" from "customised"
        self.cd_entry = put(tk.Entry(body, textvariable=self.cooldown, width=8, justify='center',
                                     font=theme.bold_font(9)), 3, padx=4, ipady=3)
        self.casts_entry = put(tk.Entry(body, textvariable=self.casts, width=4, justify='center',
                                        font=theme.bold_font(9)), 4, padx=4, ipady=3)
        self.role_menu = put(ttk.OptionMenu(body, self.role, self.role.get(), *skilldata.ROLES,
                                            command=lambda v: self._role()), 5, padx=4)
        self.role_menu.configure(width=15)
        self.remove = put(theme.BubbleButton(body, 'Remove', command=lambda: table.remove(self), kind='soft',
                                             width=72, height=26, size=9), 6, padx=4)
        self._role(first=True)
        self._dim()

    def set_choices(self, choices):
        """Offers only skills that are not already used by another row (plus this row's own)."""
        menu = self.name_menu['menu']
        menu.delete(0, 'end')
        for choice in choices:
            menu.add_command(label=choice, command=lambda c=choice: (self.name.set(c), self._pick(c)))

    def _pick(self, name):
        """A skill was chosen: take its id, role and usual cooldown from the command book."""
        entry = self.table.catalog_entry(name)
        if entry is not None:
            self.id = entry['id']
            self.role.set(entry['role'])
            self.cooldown.set(_fmt(entry['cooldown']))
            self.casts.set(str(int(entry.get('casts', 1) or 1)))
            if not self.key.get() or self.key.get() == self._default_key:
                self.key.set(entry['key'])                   # an untouched key follows the new skill
            self._default_key = entry['key']
            self.enabled.set(True)                           # choosing a skill means you want it used
            self._dim()
            self._role()
        self.table.update_choices()

    def _role(self, first=False):
        if self.role.get() == 'Movement':
            self.cooldown.set(NO_COOLDOWN)
            self.cd_entry.configure(state='disabled')
            self.casts.set('1')
            self.casts_entry.configure(state='disabled')
        else:
            self.cd_entry.configure(state='normal')
            self.casts_entry.configure(state='normal' if self.role.get() == 'Cooldown skill' else 'disabled')
            if self.role.get() != 'Cooldown skill':
                self.casts.set('1')
            if self.cooldown.get() == NO_COOLDOWN:
                self.cooldown.set('0' if self.role.get() == CHAIN_FIRST else '10')

    def _dim(self):
        for entry in (self.cd_entry, self.casts_entry):
            entry.configure(fg=theme.TEXT if self.enabled.get() else theme.MUTED, disabledforeground=theme.MUTED)

    def collect(self):
        try:
            cooldown = float(self.cooldown.get())
        except ValueError:
            cooldown = 0.0
        name = '' if self.name.get() == PICK else self.name.get().strip()
        try:
            casts = max(1, int(float(self.casts.get())))
        except ValueError:
            casts = 1
        return {'id': self.id, 'name': name, 'key': self.key.get(), 'cooldown': cooldown, 'casts': casts,
                'role': self.role.get(), 'enabled': bool(self.enabled.get())}

    def destroy(self):
        for widget in self.widgets:
            widget.destroy()


class Skills(LabelFrame):
    def __init__(self, parent, model, **kwargs):
        super().__init__(parent, 'Skills', **kwargs)
        self.model = model
        self.rows = []
        self._next = 1
        self.add_info('Chain skills are pressed back to back, to attack and to travel. Cooldown skills are cast '
                      'as soon as they are ready; the Chain order button sets the order, how often and when (after what) each chain skill is used; Casts is how many times the key is pressed each time (some skills can be cast '
                      'several times before their cooldown starts: add a few extra, since not every press goes through). Movement keys (Jump, Rope Lift) are what MapleAI uses to '
                      'get around.\n\nRemove a skill or untick it and MapleAI simply uses the others more. '
                      'Click a Key box and press a key; the x (or Backspace / Delete) clears it.')

        self.message = tk.Label(self, text='Load a command book (File menu)\nto edit its skills here.',
                                fg=theme.MUTED, justify='center', font=theme.bold_font(10), bg=theme.CARD)

        self.content = Frame(self)
        heads = Frame(self.content)
        heads.pack(fill='x')
        for col, (text, width) in enumerate(zip(('On', 'Skill', 'Key', 'Cooldown (s)', 'Casts', 'Role', ''), COLS)):
            heads.columnconfigure(col, minsize=width, weight=1 if col == 1 else 0)
            lab = label(heads, text)
            lab.configure(anchor='w' if col == 1 else 'center')
            lab.grid(row=0, column=col, sticky='ew', padx=4)
        self.heads = heads

        area = Frame(self.content)
        area.pack(fill='both', expand=True, pady=(4, 6))
        self.canvas = tk.Canvas(area, bd=0, highlightthickness=0, bg=theme.CARD)
        bar = ttk.Scrollbar(area, orient='vertical', command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=bar.set)
        bar.pack(side=tk.RIGHT, fill='y')
        self.update_idletasks()
        heads.pack_configure(padx=(0, bar.winfo_reqwidth()))   # same width as the rows underneath
        self.canvas.pack(side=tk.LEFT, fill='both', expand=True)
        self.body = Frame(self.canvas)
        for col, width in enumerate(COLS):
            self.body.columnconfigure(col, minsize=width, weight=1 if col == 1 else 0)
        self._window = self.canvas.create_window((0, 0), window=self.body, anchor='nw')
        self.body.bind('<Configure>', lambda e: self.canvas.configure(scrollregion=self.canvas.bbox('all')))
        self.canvas.bind('<Configure>', lambda e: self.canvas.itemconfigure(self._window, width=e.width))
        for widget in (self.canvas, self.body):
            widget.bind('<Enter>', self._wheel_on)
            widget.bind('<Leave>', self._wheel_off)

        bar_row = Frame(self.content)
        bar_row.pack(fill='x')
        self.add_button = theme.BubbleButton(bar_row, '+  Add skill', command=self.add_skill, kind='soft',
                                             width=130, height=34)
        self.add_button.pack(side=tk.LEFT)
        self.chain_button = theme.BubbleButton(bar_row, 'Chain order', command=lambda: open_chain(self, self.model),
                                               kind='soft', width=130, height=34)
        self.chain_button.pack(side=tk.LEFT, padx=(8, 0))
        self.save_button = theme.BubbleButton(bar_row, 'Save skills', command=self.save, kind='primary',
                                              width=150, height=34)
        self.save_button.pack(side=tk.RIGHT)
        tk.Label(bar_row, text='Saved for the loaded command book', fg=theme.MUTED, bg=theme.CARD,
                 font=theme.bold_font(8)).pack(expand=True)
        self.refresh()

    # ---- table ---------------------------------------------------------------------------------
    def next_row(self):
        r = self._next
        self._next += 1
        return r

    def _wheel_on(self, _):
        self.canvas.bind_all('<MouseWheel>', self._wheel)

    def _wheel_off(self, _):
        self.canvas.unbind_all('<MouseWheel>')

    def _wheel(self, e):
        if self.body.winfo_height() > self.canvas.winfo_height():
            self.canvas.yview_scroll(-1 if e.delta > 0 else 1, 'units')

    def catalog_entry(self, name):
        return next((c for c in self.model.catalog if c['name'] == name), None)

    def choices_for(self, row=None):
        """Skill names the command book offers that no other row already uses."""
        used = {r.name.get() for r in self.rows if r is not row}
        names = [c['name'] for c in self.model.catalog if c['name'] not in used]
        own = row.name.get() if row is not None else ''
        if own and own != PICK and own not in names:
            names.insert(0, own)                     # a saved skill the book does not list stays visible
        return names or [PICK]

    def update_choices(self):
        for row in self.rows:
            row.set_choices(self.choices_for(row))

    def refresh(self):
        """Shows the saved skills of the loaded command book."""
        for row in self.rows:
            row.destroy()
        self.rows = []
        self._next = 1
        if self.model.book is None:
            self.content.pack_forget()
            self.message.pack(expand=True)
            return
        self.message.pack_forget()
        self.content.pack(fill='both', expand=True)
        for skill in self.model.skills:
            self.rows.append(_Row(self, skill))
        self.update_choices()
        self.canvas.yview_moveto(0)

    def add_skill(self):
        free = [c for c in self.model.catalog if c['name'] not in {r.name.get() for r in self.rows}]
        if not free:
            print('\n[!] Every skill of this command book is already in the list')
            return
        first = free[0]                              # starts on the next unused skill; change it in the dropdown
        row = _Row(self, {'id': first['id'], 'name': first['name'], 'key': first['key'],
                          'cooldown': first['cooldown'], 'casts': first.get('casts', 1), 'role': first['role'], 'enabled': True})
        self.rows.append(row)
        self.update_choices()
        self.update_idletasks()
        self.canvas.yview_moveto(1)

    def remove(self, row):
        row.destroy()
        self.rows.remove(row)
        self.update_choices()

    @utils.run_if_disabled('\n[!] Cannot save skills while MapleAI is enabled')
    def save(self):
        collected = [r.collect() for r in self.rows]
        unnamed = sum(1 for s in collected if not s['name'])
        self.model.save(collected)
        utils.print_separator()
        print(f"[~] Saved {len(self.model.skills)} skills for '{self.model.book}'")
        if unnamed:
            print(f' !  {unnamed} row(s) without a name were left out')
        self.refresh()


class Frequent(LabelFrame):
    def __init__(self, parent, model, **kwargs):
        super().__init__(parent, 'Frequent skill', **kwargs)
        self.model = model
        self.add_info('The key MapleAI presses over and over to attack while it moves around. It is used when no '
                      'chain skill is switched on.\n\nLeave it empty to use none.')
        self.body = Frame(self)
        self.body.pack(fill='both', expand=True)
        self.body.columnconfigure(0, weight=1)
        label(self.body, 'Key').grid(row=0, column=0, sticky='w', padx=6)
        self.box = KeyBox(self.body, value='', width=110, clearable=True, command=self._changed)
        self.box.grid(row=0, column=1, sticky='e', padx=6)
        self.body.rowconfigure(0, weight=1)

    def refresh(self):
        self.box.set(self.model.frequent)

    def _changed(self, value):
        if self.model.book is None:
            print('\n[!] Load a command book first (File menu)')
            return False
        if config.enabled:
            print('\n[!] Cannot change the Frequent skill while MapleAI is enabled')
            return False
        self.model.save(frequent=value)
        return True
