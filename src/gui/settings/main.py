"""Displays MapleAI's current settings and allows the user to edit them."""

from src.gui.settings.pets import Pets
from src.gui.settings.item_buffs import ItemBuffs
from src.gui.settings.bindings import Controls
from src.gui.settings.safety import SafetyCard
from src.gui.settings.skills import Skills, Frequent, SkillsModel
from src.gui.interfaces import Tab, Frame


class Settings(Tab):
    def __init__(self, parent, **kwargs):
        super().__init__(parent, 'Settings', **kwargs)
        self.model = SkillsModel()

        self.columnconfigure(0, weight=11, uniform='s')
        self.columnconfigure(1, weight=10, uniform='s')
        self.rowconfigure(0, weight=1)

        self.skills = Skills(self, self.model)
        self.skills.grid(row=0, column=0, sticky='nsew', padx=(12, 6), pady=12)

        right = Frame(self)
        self.right = right
        right.grid(row=0, column=1, sticky='nsew', padx=(6, 12), pady=12)
        right.columnconfigure((0, 1), weight=1, uniform='r')
        right.rowconfigure(0, weight=2)
        right.rowconfigure(1, weight=3)
        right.rowconfigure(2, weight=3)
        right.rowconfigure(3, weight=3)

        self.controls = Controls(right)
        self.controls.grid(row=0, column=0, columnspan=2, sticky='nsew', pady=(0, 10))
        self.item_buffs = ItemBuffs(right)
        self.item_buffs.grid(row=1, column=0, columnspan=2, sticky='nsew', pady=(0, 10))
        self.pets = Pets(right)
        self.pets.grid(row=2, column=0, sticky='nsew', padx=(0, 5), pady=(0, 10))
        self.frequent = Frequent(right, self.model)
        self.frequent.grid(row=2, column=1, sticky='nsew', padx=(5, 0), pady=(0, 10))
        self.safety = SafetyCard(right)
        self.safety.grid(row=3, column=0, columnspan=2, sticky='nsew')
        self.update_class_bindings()

    def set_compact(self, on):
        """Compact: the skill table is hidden; the controls, item buffs, pets and the frequent skill stay,
        using the whole width."""
        if on:
            self.skills.grid_remove()
            self.safety.grid_remove()
            self.right.rowconfigure(3, weight=0)
            self.right.grid_configure(column=0, columnspan=2, padx=12)
        else:
            self.skills.grid()
            self.safety.grid()
            self.right.rowconfigure(3, weight=3)
            self.right.grid_configure(column=1, columnspan=1, padx=(6, 12))

    def update_class_bindings(self):
        """Called when a command book is loaded: shows that book's skills."""
        self.model.reload()
        self.skills.refresh()
        self.frequent.refresh()
