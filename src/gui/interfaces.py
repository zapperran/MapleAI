"""Interfaces that are used by various GUI pages."""

import tkinter as tk
from src.gui import theme


class Frame(tk.Frame):
    def __init__(self, parent, **kwargs):
        kwargs.setdefault('bg', theme.bg_of(parent))      # blend in with whatever it is placed on
        super().__init__(parent, **kwargs)
        self.parent = parent


class LabelFrame(theme.Card):
    """A smoked-glass panel with a ruby title bubble."""

    def __init__(self, parent, name, **kwargs):
        super().__init__(parent, theme.title_case(name), **kwargs)
        self.parent = parent


class Tab(Frame):
    def __init__(self, parent, name, **kwargs):
        kwargs.setdefault('bg', theme.BG)
        super().__init__(parent, **kwargs)
        parent.add(self, text=name)


class MenuBarItem(tk.Menu):
    def __init__(self, parent, label, **kwargs):
        super().__init__(parent, **kwargs)
        parent.add_cascade(label=label, menu=self)

