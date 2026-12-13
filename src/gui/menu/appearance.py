"""System > Theme: a small picker window. The categories are on the left; resting the mouse on one lists its themes,
and resting on a theme shows its colors and button look beside the list. Clicking a theme switches the open window to
it (and saves the choice). Drag it by its top bar to move it; the X, Escape or System > Theme closes it."""

import tkinter as tk
from tkinter.messagebox import showinfo
from src.common import prefs, config
from src.gui import theme

PREVIEW_W, PREVIEW_H = 6 * 30 + 5 * 4 + 24, 128      # the colors box is always this size, so the picker never jumps


class Appearance:
    def __init__(self, system_menu):
        self.system = system_menu
        self.choice = tk.StringVar(value=theme.current_theme)
        self.colorful = tk.BooleanVar(value=bool(prefs.get('colorful_tabs', True)))
        theme.PillTabs.COLORFUL = self.colorful.get()
        self.win = None
        self._offset = (0, 0)
        self._rows = {}                         # category -> its row label
        self._items = None                      # the frame that lists the themes of the open category
        self._preview = None                    # the frame that holds the colors box
        self._group = None
        system_menu.add_command(label='Theme...', command=self.toggle)

    # ---- the window ----------------------------------------------------------------------------
    def toggle(self):
        if self.win is not None:
            self.close()
        else:
            self.open()

    def close(self, _event=None):
        win, self.win = self.win, None
        if win is not None:
            try:
                win.destroy()
            except Exception:
                pass

    def open(self):
        root = config.gui.root
        self._group = None
        win = self.win = tk.Toplevel(root)
        win.withdraw()
        win.overrideredirect(True)
        win.attributes('-topmost', True)
        win.configure(bg=theme.RIM)
        outer = tk.Frame(win, bg=theme.BG)
        outer.pack(padx=2, pady=2)
        bar = tk.Frame(outer, bg=theme.SURFACE, cursor='fleur')          # the top bar: drag it to move the picker
        bar.pack(fill=tk.X)
        title = tk.Label(bar, text='Theme', bg=theme.SURFACE, fg=theme.TEXT, font=theme.bold_font(10), anchor='w',
                         padx=12, pady=5, cursor='fleur')
        title.pack(side=tk.LEFT)
        close = tk.Label(bar, text='\u2715', bg=theme.SURFACE, fg=theme.TEXT, font=theme.bold_font(10), padx=12,
                         pady=5, cursor='hand2')
        close.pack(side=tk.RIGHT)
        close.bind('<Button-1>', self.close)
        for grip in (bar, title):
            grip.bind('<ButtonPress-1>', self._grab)
            grip.bind('<B1-Motion>', self._drag)
        body = tk.Frame(outer, bg=theme.BG)
        body.pack()
        left = tk.Frame(body, bg=theme.BG)
        left.grid(row=0, column=0, sticky='n', padx=(8, 4), pady=8)
        self._rows = {}
        groups = theme.theme_groups()
        current_group = next((g for g, names in groups if theme.current_theme in names), groups[0][0])
        for group, names in groups:
            row = self._label(left, f'{group}   ({len(names)})', width=18)
            row.pack(fill=tk.X, pady=1)
            row.bind('<Enter>', lambda e, g=group: self._open_group(g))
            self._rows[group] = row
        tk.Frame(left, bg=theme.BORDER, height=1).pack(fill=tk.X, pady=(8, 5))
        self._colorful_row = self._label(left, '', width=18)
        self._colorful_row.pack(fill=tk.X, pady=1)
        self._colorful_row.bind('<Button-1>', lambda e: self._toggle_colorful())
        self._paint_colorful()
        self._fx_row = self._label(left, '', width=18)
        self._fx_row.pack(fill=tk.X, pady=1)
        self._fx_row.bind('<Button-1>', lambda e: self._toggle_fx())
        self._paint_fx()
        self._items = tk.Frame(body, bg=theme.BG)
        self._items.grid(row=0, column=1, sticky='n', padx=4, pady=8)
        self._preview = tk.Frame(body, bg=theme.BG)
        self._preview.grid(row=0, column=2, sticky='n', padx=(4, 10), pady=8)
        self._open_group(current_group)
        self._show(theme.current_theme)

        win.update_idletasks()
        w = win.winfo_reqwidth()
        # on the same screen as the MapleAI window (the other monitors are none of its business), near its top
        rx, ry, rw = root.winfo_rootx(), root.winfo_rooty(), root.winfo_width()
        x = rx + max(10, min(60, rw - w - 10))
        y = ry + 60
        win.geometry(f'+{x}+{y}')
        win.deiconify()
        win.bind('<Escape>', self.close)
        try:                                      # never part of a screen capture while running
            gui = config.gui
            gui._reports = [r for r in getattr(gui, '_reports', []) if r.winfo_exists()] + [win]
            gui._guard_capture()
        except Exception:
            pass
        try:
            win.focus_force()
        except tk.TclError:
            pass

    def _grab(self, event):
        self._offset = (event.x_root - self.win.winfo_x(), event.y_root - self.win.winfo_y())

    def _drag(self, event):
        if self.win is not None:
            self.win.geometry(f'+{event.x_root - self._offset[0]}+{event.y_root - self._offset[1]}')

    # ---- rows ----------------------------------------------------------------------------------
    def _label(self, parent, text, width=20):
        label = tk.Label(parent, text=text, bg=theme.BG, fg=theme.TEXT, font=theme.bold_font(10), anchor='w',
                         padx=10, pady=4, width=width, cursor='hand2')
        return label

    def _light(self, label, on):
        label.configure(bg=theme.RUBY if on else theme.BG, fg=theme.ON_ACCENT if on else theme.TEXT)

    def _open_group(self, group):
        """Lists the themes of one category (the category row stays lit)."""
        if group == self._group:
            return
        self._group = group
        for name, row in self._rows.items():
            self._light(row, name == group)
        for child in self._items.winfo_children():
            child.destroy()
        names = next((n for g, n in theme.theme_groups() if g == group), [])
        for name in names:
            mark = '●  ' if name == theme.current_theme else '      '
            row = self._label(self._items, mark + name, width=19)
            row.pack(fill=tk.X, pady=1)
            row.bind('<Enter>', lambda e, r=row, n=name: self._on_theme_row(r, n))
            row.bind('<Leave>', lambda e, r=row: r.configure(bg=theme.BG))
            row.bind('<Button-1>', lambda e, n=name: self._pick(n))

    def _on_theme_row(self, row, name):
        row.configure(bg=theme.SURFACE_HI)
        self._show(name)

    def _toggle_colorful(self):
        on = not self.colorful.get()
        self.colorful.set(on)
        prefs.set('colorful_tabs', on)
        theme.PillTabs.COLORFUL = on
        self._paint_colorful()
        try:
            config.gui.tabs.build()
        except Exception as e:
            print(f'[!] Could not change the top buttons: {e}')

    def _paint_colorful(self):
        self._colorful_row.configure(text=('☑  ' if self.colorful.get() else '☐  ') + 'Colorful top buttons')

    def _toggle_fx(self):
        on = not theme.fx_enabled()
        prefs.set('theme_fx', on)
        self._paint_fx()
        try:
            theme.retheme(config.gui.root, theme.current_theme)      # the buttons are drawn again, with or without
        except Exception as e:
            print(f'[!] Could not change the effects while open: {e}')

    def _paint_fx(self):
        self._fx_row.configure(text=('☑  ' if theme.fx_enabled() else '☐  ') + 'Theme effects')

    def _pick(self, name):
        if name not in theme.THEMES:
            return
        self.choice.set(name)
        prefs.set('theme', name)
        try:
            theme.retheme(config.gui.root, name)          # recolors the open window; nothing is rebuilt
        except Exception as e:
            print(f'[!] Could not switch the theme while open: {e}')
            showinfo('Theme', f'{name} is saved.\n\nClose and reopen MapleAI to see it.')
            return
        # the picker was recolored with everything else: list the category again so the dot moves to the new theme
        group, self._group = self._group, None
        self._open_group(group)
        self._show(name)

    # ---- the colors box ----------------------------------------------------------------------------
    def _show(self, name):
        """A small box in the theme's own colors: its background, panel, accent and text colors, the extra neon
        colors some themes have, and a sample of its three button looks."""
        for child in self._preview.winfo_children():
            child.destroy()
        p = theme.build_palette(name)
        chips = [p['bg'], p['card'], p['accent'], p['accent_light'], p['text'], p['muted']]
        neon = p['neon'][:10]
        W, H, CH, G = PREVIEW_W, PREVIEW_H, 22, 4
        cv = tk.Canvas(self._preview, width=W, height=H, bg=p['bg'], bd=0, highlightthickness=2,
                       highlightbackground=p['rim'], highlightcolor=p['rim'])
        cv.pack()
        cv.create_text(12, 14, text=name, anchor='w', fill=p['text'], font=theme.bold_font(10))
        cv.create_text(W - 12, 14, text=p['style'], anchor='e', fill=p['muted'], font=theme.bold_font(8))
        y = 30
        for i, c in enumerate(chips):
            x = 12 + i * (30 + G)
            cv.create_rectangle(x, y, x + 30, y + CH, fill=c, outline=p['border'])
        y += CH + 8
        if neon:
            step = (W - 24 - G * (len(neon) - 1)) / len(neon)
            for i, c in enumerate(neon):
                x = 12 + i * (step + G)
                cv.create_rectangle(x, y, x + step, y + CH, fill=c, outline='')
        y = 30 + CH + 12 + CH + 8
        look = theme.LOOKS.get(p['style'], {})
        for i, kind in enumerate(('primary', 'dark', 'soft')):
            top, bottom, rim = p[kind][0], p[kind][1], p[kind][2]
            x = 12 + i * 62
            if p['style'] == 'glass':
                cv.create_rectangle(x, y + 4, x + 54, y + 24, fill=bottom, outline=rim)
                cv.create_rectangle(x + 1, y + 5, x + 53, y + 14, fill=top, outline='')
            elif look.get('dark'):                # a dark fill with a bright edge (and scan lines for the CRT look)
                cv.create_rectangle(x, y + 4, x + 54, y + 24, fill=bottom, outline=rim, width=2)
                if look.get('texture') == 'scan':
                    for ly in range(y + 6, y + 24, 3):
                        cv.create_line(x + 2, ly, x + 52, ly, fill=rim)
                elif look.get('texture') == 'vscan':
                    for lx in range(x + 4, x + 52, 4):
                        cv.create_line(lx, y + 6, lx, y + 22, fill=rim)
            else:                                 # flat and the textured looks: one color, a rim, a hint of texture
                if look.get('block'):             # the hard shadow block
                    cv.create_rectangle(x + 2, y + 6, x + 56, y + 26, fill='#000000', outline='')
                cv.create_rectangle(x, y + 4, x + 54, y + 24, fill=top, outline=rim,
                                    width=2 if look.get('border', 1) >= 2 else 1)
                if look.get('texture'):
                    for lx in range(x + 4, x + 52, 6):
                        cv.create_line(lx, y + 6, lx, y + 22, fill=bottom)
