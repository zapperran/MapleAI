"""Safety settings: what MapleAI does when another player's dot shows up on the minimap."""

import tkinter as tk
from tkinter import ttk
from src.gui import theme
from src.gui.interfaces import LabelFrame, Frame
from src.gui.settings.bindings import label
from src.modules.safety import SafetySettings, REACTIONS, EVENT_REACTIONS
from src.common import config

ROWS = (('Strangers', 'Strangers (red)'), ('Party', 'Party (orange)'), ('Guild', 'Guild (blue)'))
EVENT_ROWS = (('Death', 'Death (revive window)'), ('Moved', 'Moved (map changed)'))


class SafetyCard(LabelFrame):
    def __init__(self, parent, **kwargs):
        super().__init__(parent, 'Safety', **kwargs)
        self.add_info('Watches the minimap while MapleAI is running. When another player\'s dot shows up '
                      'on the minimap at all, MapleAI does what you pick for that kind of dot.\n\n'
                      'Ignore: nothing.\nOnly warn me: a line in the Activity Log.\n'
                      'Pause until they leave: stops, then carries on by itself once the map is clear.\n'
                      'Stop MapleAI: stops and stays stopped.\n'
                      'Close the game: stops MapleAI and ends the game straight away, then shows you why and '
                      'suggests restarting and changing channel. Type the game\'s program or window name in '
                      'Game name.\n\nYellow is you and green is an NPC, so neither counts as a player.\n\n'
                      'Death: the revive window is showing, so your character died.\n'
                      'Moved: the map changed while MapleAI was running (the map name above the minimap is '
                      'different, a light-blue quest NPC is on the minimap, or a new NPC marker showed up), which usually means a portal was taken or your '
                      'character was moved. Both can be Ignore, Only warn '
                      'me, Stop MapleAI or Close the game.\n\n'
                      'Maximum run time: tick it and set the minutes, and a run that lasts that long ends by '
                      'itself, the game is closed and you get a message. Each Start begins a new count.')
        safety = getattr(config, 'safety', None)
        self.settings = safety.settings if safety is not None else SafetySettings('safety')

        self.enabled = tk.BooleanVar(value=bool(self.settings.get('Enabled')))
        self.name = tk.StringVar(value=self.settings.get('Game name'))
        self.vars = {key: tk.StringVar(value=self.settings.get(key)) for key, _ in ROWS + EVENT_ROWS}
        self.limit_on = tk.BooleanVar(value=bool(self.settings.config.get('Limit run', False)))
        self.limit_min = tk.StringVar(value=str(self.settings.config.get('Limit minutes', 120)))

        body = Frame(self)
        body.pack(fill='both', expand=True)
        body.columnconfigure(1, weight=1)
        body.rowconfigure((0, 1, 2, 3, 4, 5, 6), weight=1)

        ttk.Checkbutton(body, text='Watch for other players', variable=self.enabled, command=self._save
                        ).grid(row=0, column=0, sticky='w', padx=6)
        right = Frame(body)
        right.grid(row=0, column=1, sticky='e', padx=6)
        label(right, 'Game name').pack(side=tk.LEFT, padx=(0, 8))
        entry = tk.Entry(right, textvariable=self.name, width=16, justify='center', font=theme.bold_font(9))
        entry.pack(side=tk.LEFT, ipady=3)
        entry.bind('<FocusOut>', lambda e: self._save())
        entry.bind('<Return>', lambda e: self._save())

        for i, (key, text) in enumerate(ROWS, start=1):
            label(body, text).grid(row=i, column=0, sticky='w', padx=6)
            menu = ttk.OptionMenu(body, self.vars[key], self.vars[key].get(), *REACTIONS,
                                  command=lambda v: self._save())
            menu.grid(row=i, column=1, sticky='e', padx=6)
        for i, (key, text) in enumerate(EVENT_ROWS, start=len(ROWS) + 1):
            label(body, text).grid(row=i, column=0, sticky='w', padx=6)
            menu = ttk.OptionMenu(body, self.vars[key], self.vars[key].get(), *EVENT_REACTIONS,
                                  command=lambda v: self._save())
            menu.grid(row=i, column=1, sticky='e', padx=6)

        row = len(ROWS) + len(EVENT_ROWS) + 1
        ttk.Checkbutton(body, text='Maximum run time', variable=self.limit_on, command=self._save
                        ).grid(row=row, column=0, sticky='w', padx=6)
        right = Frame(body)
        right.grid(row=row, column=1, sticky='e', padx=6)
        spin = tk.Entry(right, textvariable=self.limit_min, width=6, justify='center', font=theme.bold_font(9))
        spin.pack(side=tk.LEFT, ipady=3)
        spin.bind('<FocusOut>', lambda e: self._save())
        spin.bind('<Return>', lambda e: self._save())
        label(right, 'minutes').pack(side=tk.LEFT, padx=(8, 0))

    def _save(self):
        try:
            minutes = max(1, min(1440, int(float(self.limit_min.get()))))
        except ValueError:
            minutes = 120
        self.limit_min.set(str(minutes))
        self.settings.set('Limit run', bool(self.limit_on.get()))
        self.settings.set('Limit minutes', minutes)
        self.settings.set('Enabled', self.enabled.get())
        self.settings.set('Game name', self.name.get().strip())
        for key, _ in ROWS + EVENT_ROWS:
            self.settings.set(key, self.vars[key].get())
        self.settings.save_config()
