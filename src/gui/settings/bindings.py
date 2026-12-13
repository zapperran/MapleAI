"""Key boxes that are bound to a saved setting, and the Controls panel."""

import tkinter as tk
from tkinter import ttk
from src.common import config, prefs
from src.gui import theme
from src.gui.keybox import KeyBox
from src.gui.interfaces import LabelFrame, Frame


def binding_box(parent, target, name, clearable=False, width=96):
    """A KeyBox for TARGET.config[NAME] (TARGET is a Configurable: the bot, the listener ...). A change is saved
    at once, and only while the bot is not running."""

    def changed(value):
        if config.enabled:
            print('\n[!] Cannot change key bindings while MapleAI is enabled')
            return False
        if value:
            for other, key in target.config.items():
                if other != name and key == value:
                    print(f"[!] '{value}' is also used for '{other}'")
        target.config[name] = value
        target.save_config()
        return True

    return KeyBox(parent, value=target.config.get(name, ''), width=width, clearable=clearable, command=changed)


def label(parent, text):
    return tk.Label(parent, text=theme.title_case(text), anchor='w', font=theme.bold_font(9), fg=theme.MUTED, bg=theme.bg_of(parent))


class Controls(LabelFrame):
    """The keys MapleAI listens for, plus the key the bot presses to talk to NPCs and pick things up."""

    def __init__(self, parent, **kwargs):
        super().__init__(parent, 'Controls', **kwargs)
        self.add_info('The keys MapleAI itself listens for, and Interact: the game key for NPC / Gather, which '
                      'MapleAI presses to activate a rune. All of these need a key except Compact mode, '
                      'which switches the small window on and off and works while the game is in front. '
                      'New routine does the same as File > New Routine: it clears the points of this map, and '
                      'new ones are placed when you press Start. Activity log popup opens the log as its own small window '
                      'that you can copy from (the key closes it again; it steps aside while the View page is '
                      'showing). Profit popup does the same for the run\'s numbers, and Hide window hides or shows this window '
                      '(less for the computer to draw while you play).\n\n'
                      'Hide this window while running hides it when you press Start and brings it back when the run '
                      'ends. The Profit popup key shows the run\'s numbers meanwhile, when you want them.\n\n'
                      'Keep out of screenshots keeps MapleAI\'s windows out of screen captures while a run is going '
                      'and while they sit over the minimap, so they can never be read in place of it. Turn it off '
                      'to take pictures of MapleAI.\n\n'
                      'Leave any key except Start / stop, Record position and Interact empty to turn it off.')
        rows = (('Start / stop', config.listener, 'Start/stop', False),
                ('Record position', config.listener, 'Record position', False),
                ('Interact (NPC / Gather)', config.bot, 'Interact', False),
                ('Compact mode', config.listener, 'Compact mode', True),
                ('New routine', config.listener, 'New routine', True),
                ('Activity log popup', config.listener, 'Log popup', True),
                ('Hide window', config.listener, 'Hide window', True),
                ('Profit popup', config.listener, 'Profit popup', True))
        # the two switches share one row (a second row would take the space the key boxes need)
        switches = Frame(self)
        switches.pack(side=tk.BOTTOM, fill='x', padx=8, pady=(4, 0))
        self.guard = tk.BooleanVar(value=bool(prefs.get('hide_from_capture', True)))
        ttk.Checkbutton(switches, text='Keep out of screenshots', variable=self.guard,
                        command=lambda: config.gui.set_capture_guard(self.guard.get())).pack(side=tk.LEFT)
        self.hide_run = tk.BooleanVar(value=prefs.get('hide_on_run', False))
        ttk.Checkbutton(switches, text='Hide this window while running', variable=self.hide_run,
                        command=lambda: prefs.set('hide_on_run', bool(self.hide_run.get()))
                        ).pack(side=tk.LEFT, padx=(24, 0))
        grid = Frame(self)
        grid.pack(fill='both', expand=True)
        grid.columnconfigure((0, 1), weight=1, uniform='c')
        grid.rowconfigure((0, 1, 2, 3), weight=1)
        for i, (text, target, name, clearable) in enumerate(rows):
            cell = Frame(grid)
            cell.grid(row=i // 2, column=i % 2, sticky='ew', padx=6, pady=4)
            cell.columnconfigure(0, weight=1)
            label(cell, text).grid(row=0, column=0, sticky='w')
            binding_box(cell, target, name, clearable=clearable).grid(row=0, column=1, sticky='e')
