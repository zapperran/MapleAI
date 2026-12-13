"""KeyBox: a small rounded box for one key. Click it and press the key you want. A key that can be left
empty shows a small x on the right (or press Backspace / Delete while it is selected, or right-click it) to clear it."""

import sys
import tkinter as tk
from tkinter import font as tkfont
from src.gui import theme
from src.common.vkeys import KEY_MAP

_VK = {code: name for name, code in KEY_MAP.items()}        # Windows virtual-key code -> the bot's key name
_SYM = {'space': 'space', 'Return': 'enter', 'Tab': 'tab', 'Escape': 'esc', 'Insert': 'insert',
        'Delete': 'delete', 'BackSpace': 'backspace', 'Home': 'home', 'End': 'end', 'Prior': 'page up',
        'Next': 'page down', 'Left': 'left', 'Right': 'right', 'Up': 'up', 'Down': 'down',
        'Caps_Lock': 'caps lock', 'Num_Lock': 'num lock', 'Scroll_Lock': 'scroll lock',
        'Shift_L': 'shift', 'Shift_R': 'shift', 'Control_L': 'ctrl', 'Control_R': 'ctrl'}


def key_from_event(e):
    """The bot's name for the key of a Tk KeyPress event, or None if the bot cannot press it (Alt, for one)."""
    if sys.platform == 'win32' and e.keycode in _VK:
        return _VK[e.keycode]
    sym = e.keysym
    if sym in _SYM:
        return _SYM[sym]
    if sym.lower() in KEY_MAP:
        return sym.lower()
    if e.char and e.char in KEY_MAP:
        return e.char
    return None


class KeyBox(tk.Canvas):
    def __init__(self, parent, value='', width=96, height=24, clearable=True, command=None, **kwargs):
        super().__init__(parent, width=width, height=height, bg=theme.bg_of(parent), bd=0,
                         highlightthickness=0, takefocus=1, cursor='hand2', **kwargs)
        self._bw, self._bh = width, height
        self._value = value or ''
        self._clearable = clearable
        self._command = command
        self._listening = False
        self._font = tkfont.Font(family=theme.FONT, size=9, weight=theme.WEIGHT)
        self._img = self.create_image(0, 0, anchor='nw')
        self._text = self.create_text(0, height / 2, font=self._font, anchor='center')
        self._x = self.create_text(width - 13, height / 2, text='×', anchor='center',
                                   font=tkfont.Font(family=theme.FONT, size=11, weight='bold'),
                                   fill=theme.RUBY_LIGHT)
        self.bind('<ButtonRelease-1>', self._click)
        self.bind('<ButtonRelease-3>', self._right_click)
        self.bind('<KeyPress>', self._key)
        self.bind('<FocusOut>', lambda e: self._listen(False))
        self.bind('<Enter>', lambda e: self._draw(hover=True))
        self.bind('<Leave>', lambda e: self._draw())
        self._draw()

    def retheme(self):
        tk.Canvas.configure(self, bg=theme.bg_of(self.master))
        self.itemconfigure(self._x, fill=theme.RUBY_LIGHT)
        self._draw()

    # ---- value ---------------------------------------------------------------------------------
    def get(self):
        return self._value

    def set(self, value):
        self._value = value or ''
        self._draw()

    def _change(self, value):
        """Tries to change the key; the command may refuse (returns False), then nothing changes."""
        if self._command is not None and self._command(value) is False:
            return
        self._value = value
        self._draw()

    # ---- events --------------------------------------------------------------------------------
    def _click(self, e):
        if self._clearable and self._value and e.x >= self._bw - 24 and not self._listening:
            self._change('')
            return
        self.focus_set()
        self._listen(True)

    def _right_click(self, _event=None):
        """Right-click: bound to nothing (the key is turned off). Keys that must have a key say so instead."""
        self._listen(False)
        if not self._value:
            return
        if self._clearable:
            self._change('')
        else:
            print('[!] This one needs a key, so it cannot be set to nothing. Click it and press another key instead.')

    def _listen(self, on):
        self._listening = on
        self._draw()

    def _key(self, e):
        if not self._listening:
            return
        if e.keysym == 'Escape':
            self._listen(False)
            return
        if self._clearable and e.keysym in ('BackSpace', 'Delete'):
            self._listen(False)
            self._change('')
            return
        name = key_from_event(e)
        if name is None:
            print(f"[!] The key '{e.keysym}' can't be used: the bot is not able to press it.")
            return
        self._listen(False)
        self._change(name)

    # ---- drawing -------------------------------------------------------------------------------
    def _draw(self, hover=False):
        edge = theme.RUBY_LIGHT if (self._listening or hover) else theme.BORDER
        fill = theme.FIELD if (self._listening or hover) else theme.INSET
        self.itemconfigure(self._img, image=theme.rounded_image(self._bw, self._bh, fill, edge))
        show_x = bool(self._clearable and self._value and not self._listening)
        if self._listening:
            text, colour = 'press a key', theme.RUBY_LIGHT
        elif self._value:
            text, colour = self._value, theme.TEXT
        else:
            text, colour = 'none', theme.MUTED
        cx = (self._bw - 12) / 2 if show_x else self._bw / 2
        self.coords(self._text, cx, self._bh / 2)
        self.itemconfigure(self._text, text=text, fill=colour)
        self.itemconfigure(self._x, state='normal' if show_x else 'hidden')
