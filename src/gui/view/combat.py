import tkinter as tk
from tkinter import ttk
from src.gui.interfaces import LabelFrame
from src.gui import theme
from src.common import config


class Combat(LabelFrame):
    """Attack speed presets for the loaded command book. Each button changes the real key timing."""

    NAMES = ('Careful', 'Balanced', 'Fast')

    def __init__(self, parent, **kwargs):
        super().__init__(parent, 'Attack speed', **kwargs)
        self.buttons = {}
        row = tk.Frame(self, bg=theme.CARD)
        row.pack(side=tk.TOP, fill=tk.X, expand=True)
        for i, name in enumerate(self.NAMES):
            row.grid_columnconfigure(i, weight=1, uniform='speed')    # three equal columns: always centered
            b = theme.CrystalButton(row, name, command=lambda n=name: self.choose(n), kind='soft',
                                    width=88, height=32, size=10)
            b.grid(row=0, column=i)
            self.buttons[name] = b
        self.caption = tk.Label(self, text='', bg=theme.CARD, fg=theme.MUTED, font=theme.bold_font(8))
        self.caption.pack(side=tk.TOP, pady=(0, 2))
        self.chain = tk.BooleanVar(value=True)
        self.chain_box = ttk.Checkbutton(self, text='Chain skills while moving', variable=self.chain,
                                         command=self.toggle_chain)
        self.chain_box.pack(side=tk.TOP, pady=(4, 2))
        self._shown = None

    @staticmethod
    def _module():
        book = getattr(getattr(config, 'bot', None), 'command_book', None)
        return getattr(book, 'module', None)

    def choose(self, name):
        module = self._module()
        if module is not None and hasattr(module, 'apply_speed'):
            module.apply_speed(name)
            self.refresh(force=True)

    def toggle_chain(self):
        module = self._module()
        if module is not None and hasattr(module, 'set_chain_while_moving'):
            module.set_chain_while_moving(self.chain.get())
        self.refresh(force=True)

    def refresh(self, force=False):
        module = self._module()
        supported = module is not None and hasattr(module, 'apply_speed')
        current = getattr(module, 'SPEED_NAME', None) if supported else None
        chain = getattr(module, 'CHAIN_WHILE_MOVING', True)
        if not force and (current, chain) == self._shown:
            return
        self._shown = (current, chain)
        self.chain.set(bool(chain))
        self.chain_box.configure(state='normal' if hasattr(module, 'set_chain_while_moving') else 'disabled')
        for name, b in self.buttons.items():
            b.configure(kind='primary' if name == current else 'soft',
                        state='normal' if supported else 'disabled')
        if supported:
            cap = getattr(module, 'MAX_INPUTS_PER_SEC', '?')
            self.caption.config(text=f'at most {cap} skill presses per second')
        else:
            self.caption.config(text='load a command book with speed presets')
