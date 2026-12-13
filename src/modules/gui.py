"""User friendly GUI to interact with MapleAI."""

import os
import time
import threading
import tkinter as tk
from tkinter import ttk
from src.common import config, settings, session, prefs, winicon
from src.gui import Menu, View, Edit, Settings, Profits, theme


def _laps():
    """Returns a function that prints how long each step of building the window took (start-up diagnostics)."""
    last = [time.time()]

    def lap(what):
        now = time.time()
        print(f'[start]   {what}: {now - last[0]:.2f} s')
        last[0] = now
    return lap


class GUI:
    DISPLAY_FRAME_RATE = 15        # the minimap image is updated in place (no leak), so this can be higher
    SIZE = (1400, 880)             # the starting size of every page; the window can be made bigger
    COMPACT_SIZE = (680, 740)      # the window in compact mode (the width grows if the button strip needs it)

    def __init__(self):
        config.gui = self
        lap = _laps()

        self.root = tk.Tk()
        self.root.attributes('-alpha', 0.0)   # invisible until every page is built, so the window appears once
        self.root.title('MapleAI')
        icon = tk.PhotoImage(file='assets/icon.png')
        self.root.iconphoto(True, icon)        # True: every other window of the program gets it too
        winicon.apply(self.root)               # and the taskbar button gets it directly
        self._icon = icon                      # kept so the report window can show it too
        # Never taller or wider than the screen, but never below what the layout needs.
        width = min(GUI.SIZE[0], self.root.winfo_screenwidth() - 20)
        height = min(GUI.SIZE[1], self.root.winfo_screenheight() - 80)
        self.root.geometry(f'{width}x{height}')
        self._compact = False                  # which layout is showing; it follows the window size
        self._hidden = False                   # the window is hidden (by the Hide window key or by a run starting)
        self._hidden_by_run = False
        self._compact_request = False
        self.capture_guard = bool(prefs.get('hide_from_capture', True))      # keep MapleAI out of screenshots near the minimap
        self._notices = []                     # (title, text) pairs waiting to be shown
        self._toasts = []                      # (title, text, seconds) small popups that close by themselves
        self._calls = []                       # (function, args) other threads want run on this thread
        self._sync_job = None
        self._revealed = False                 # False while the pages are built: the window stays invisible until then
        self._full_size = (width, height)      # the size to come back to when the Compact button is pressed again
        self._full_min = (width, height)       # at least this big (or maximized): the full layout, otherwise compact
        self.root.resizable(True, True)
        theme.apply_theme(self.root)
        self.root.configure(bg=theme.BG)

        # Initialize GUI variables
        self.routine_var = tk.StringVar()

        # Build the GUI. The File / Update / Theme menus open from glass buttons (no white Windows menu bar).
        lap('window and theme')
        self.menu = Menu(self.root)
        lap('menus')

        top = tk.Frame(self.root, bg=theme.BG)
        top.pack(side=tk.TOP, fill=tk.X, padx=14, pady=(8, 0))
        self.navigation = ttk.Notebook(self.root)
        self.tabs = theme.PillTabs(top, self.navigation, extras=[
            ('File', lambda b: self._open_menu(b, self.menu.file)),
            ('System', lambda b: self._open_menu(b, self.menu.system)),
        ], toggle=('Compact', self._toggle_compact))
        self.tabs.pack(side=tk.LEFT)

        self.view = View(self.navigation)
        lap('View page')
        self.edit = Edit(self.navigation)
        lap('Edit page')
        self.profits = Profits(self.navigation)
        lap('Profits page')
        self.settings = Settings(self.navigation)         # last: the page you open least often
        lap('Settings page')

        self.tabs.build()
        self.root.minsize(*self._compact_min())
        self.navigation.pack(expand=True, fill='both')
        self.navigation.bind('<<NotebookTabChanged>>', self._resize_window)
        self.root.focus()
        if prefs.get('compact', False):
            self.set_compact(True, save=False)       # start small, so the window only ever appears once

        # Build every page now, while the window is still invisible, then show it (once)
        self._prewarm()
        lap('pages drawn')
        self.root.bind('<Configure>', self._on_configure)      # the layout follows the window size from now on

    def _toggle_compact(self):
        self.set_compact(not self._compact)

    def new_routine_hotkey(self):
        """The 'New routine' key (on the window's own thread). A routine with unsaved changes is only cleared by a
        second press within a few seconds, so a slip of the finger cannot throw away points you placed by hand."""
        import time
        routine = config.routine
        if config.enabled or routine is None or getattr(config.bot, 'command_book', None) is None:
            return
        now = time.time()
        if routine.dirty and now - getattr(self, '_new_asked', 0) > 4:
            self._new_asked = now
            self.show_toast('Unsaved changes', 'Press the New routine key again to clear this routine anyway.', 4)
            return
        self._new_asked = 0
        routine.clear()
        self.show_toast('New routine', 'The routine is cleared. Fresh points are placed on the map when you press Start.', 4)
        print('[~] New routine (hotkey)')

    def toggle_log_popup(self):
        """The 'Activity log popup' key (on the window's own thread): the log as its own small window, on or off."""
        popup = self._log_popup()
        if popup is not None:
            popup.toggle()

    def _log_popup(self):
        if getattr(self, 'log_popup', None) is None:
            from src.gui.log_popup import LogPopup
            try:
                self.log_popup = LogPopup(self)
            except Exception as e:
                # a half-built window must never be left on the screen
                print(f'[!] Could not open the activity log popup: {e}')
                for child in self.root.winfo_children():
                    if child.winfo_class() == 'Toplevel' and child.title() == 'MapleAI Activity Log':
                        child.destroy()
                return None
        return self.log_popup

    def toggle_profit_popup(self):
        """The 'Profit popup' key (on the window's own thread): the run's numbers as a small window, on or off."""
        self._profit_popup().toggle()

    def _profit_popup(self):
        if getattr(self, 'profit_popup', None) is None:
            from src.gui.profit_popup import ProfitPopup
            self.profit_popup = ProfitPopup(self)
        return self.profit_popup

    def toggle_hide_window(self):
        """The 'Hide window' key: hides MapleAI's window (less to draw) or brings it back. With no key set there would
        be no way back, so it does not hide then."""
        if self._hidden:
            self._show_window()
        elif (getattr(config.listener, 'config', {}) or {}).get('Hide window'):
            self._hide_window()

    def _hide_window(self):
        self._hidden = True
        self.root.withdraw()

    def _show_window(self):
        self._hidden = False
        self.root.deiconify()
        self.root.lift()

    def request_compact_toggle(self):
        """Called from the keyboard thread: Tk must only be touched on its own thread, so the request is
        picked up by the window a moment later."""
        self._compact_request = True

    def show_notice(self, title, text):
        """Called from other threads: shows a message box on the window's own thread."""
        self._notices.append((title, text))

    def show_toast(self, title, text, seconds=5):
        """Called from other threads: a small popup that closes by itself after SECONDS (a click closes it sooner).
        It never takes the keyboard from the game, so it is safe to show while playing."""
        self._toasts.append((title, text, seconds))

    def _make_toast(self, title, text, seconds):
        import tkinter as tk
        shown = self.__dict__.setdefault('_toast_wins', {})
        old = shown.pop(title, None)                     # one popup per message: a new one replaces the old one
        if old is not None:
            try:
                old.destroy()
            except Exception:
                pass
        win = tk.Toplevel(self.root)
        shown[title] = win
        win.overrideredirect(True)                       # no title bar and no focus: the game keeps the keyboard
        win.attributes('-topmost', True)
        win.configure(bg=theme.BORDER)
        body = tk.Frame(win, bg=theme.CARD)
        body.pack(padx=2, pady=2)
        tk.Label(body, text=title, bg=theme.CARD, fg=theme.RUBY_LIGHT, font=(theme.FONT, 12, 'bold')).pack(
            padx=18, pady=(12, 2))
        tk.Label(body, text=text, bg=theme.CARD, fg=theme.TEXT, font=(theme.FONT, 10, 'bold'), justify='center',
                 wraplength=360).pack(padx=18, pady=(0, 8))
        bar = tk.Canvas(body, height=4, width=364, bg=theme.INSET, highlightthickness=0)
        bar.pack(padx=18, pady=(0, 12))
        fill = bar.create_rectangle(0, 0, 364, 4, fill=theme.RUBY, width=0)
        win.update_idletasks()
        w, h = win.winfo_reqwidth(), win.winfo_reqheight()
        win.geometry(f'{w}x{h}+{(win.winfo_screenwidth() - w) // 2}+{max(20, win.winfo_screenheight() // 8)}')
        start = time.time()

        def tick():
            left = 1.0 - (time.time() - start) / max(0.5, seconds)
            if left <= 0:
                close()
                return
            bar.coords(fill, 0, 0, int(364 * left), 4)
            win.after(50, tick)

        def close(_e=None):
            if shown.get(title) is win:
                del shown[title]
            try:
                win.destroy()
            except Exception:
                pass

        for widget in (win, body) + tuple(body.winfo_children()):
            widget.bind('<Button-1>', close)
        tick()

    # ---- a run starting and ending (called through post() from the tracker) ----

    def session_started(self):
        """Start was pressed: show the Profits page and bring this window in front of everything, without taking the
        keyboard from the game."""
        root = self.root
        if prefs.get('hide_on_run', False):
            # "Hide this window while running": nothing is drawn and nothing covers the game (the profit popup
            # key shows the numbers when you want them)
            self._hidden_by_run = True
            self._hide_window()
            return
        try:
            self.navigation.select(self.profits)
            if root.state() == 'iconic':
                root.deiconify()
            root.attributes('-topmost', True)
            root.lift()
        except Exception as e:
            print(f'[!] Could not bring the window forward: {e}')

    def session_stopped(self):
        """Stop was pressed (posted at once, before the final numbers are read): the window comes back if the run hid
        it, and stops staying on top. The page that is showing is left alone. Safe to run twice."""
        if self._hidden_by_run:
            self._hidden_by_run = False
            self._show_window()
        try:
            self.root.attributes('-topmost', False)
        except Exception as e:
            print(f'[!] Could not stop staying on top: {e}')

    def session_ended(self, data):
        """The run's numbers are final: show the report (a run too short to report has none)."""
        self.session_stopped()
        if data is not None:
            self.show_report(data)

    def show_report(self, data):
        """The finished run as its own window (frozen, unlike the Profits page). Close it whenever you like."""
        from src.gui.profits.table import ProfitTable
        try:
            if getattr(self, '_report_win', None) is not None:        # one report at a time
                self._report_win.destroy()
        except Exception:
            pass
        win = tk.Toplevel(self.root)
        self._report_win = win
        win.title('MapleAI Run Report')
        win.configure(bg=theme.BG)
        try:
            win.iconphoto(False, self._icon)
        except Exception:
            pass
        table = ProfitTable(win, title='Run Report')
        table.pack(fill=tk.BOTH, expand=True, padx=18, pady=(18, 8))
        table.render(data)
        bar = tk.Frame(win, bg=theme.BG)
        bar.pack(fill=tk.X, padx=18, pady=(0, 16))
        theme.CrystalButton(bar, 'Close', command=win.destroy, kind='primary', width=120).pack(side=tk.RIGHT)
        entry = data.get('entry') if isinstance(data, dict) else None
        if entry is not None:                    # runs shorter than a minute are never saved, so there is nothing to choose
            self._log_choice(bar, entry)
        win.update_idletasks()
        w, h = max(win.winfo_reqwidth(), 820), win.winfo_reqheight()
        x = self.root.winfo_rootx() + max(0, (self.root.winfo_width() - w) // 2)
        y = self.root.winfo_rooty() + 60
        win.geometry(f'{w}x{h}+{x}+{y}')
        win.attributes('-topmost', True)
        win.after(600, lambda: win.attributes('-topmost', False))
        self._reports = [w for w in getattr(self, '_reports', []) if w.winfo_exists()] + [win]
        self._guard_capture()

    def _log_choice(self, bar, entry):
        """The report's Log / Don't log button: a run is saved when it ends, this takes it back out (or puts it back)."""
        from src.common import profits
        holder = tk.Frame(bar, bg=theme.BG)
        holder.pack(side=tk.LEFT)
        state = {'button': None}

        status = tk.Label(holder, bg=theme.BG, fg=theme.MUTED, font=theme.bold_font(10))
        status.pack(side=tk.LEFT, padx=(0, 12))

        def draw():
            logged = profits.has_run(entry)
            status.configure(text='Saved to your run history' if logged else 'Not saved to your run history',
                             fg=theme.TEXT if logged else theme.MUTED)
            if state['button'] is not None:
                state['button'].destroy()
            label = "Don't log this run" if logged else 'Log this run'
            state['button'] = theme.CrystalButton(holder, label, command=press, kind='soft', width=170)
            state['button'].pack(side=tk.LEFT)

        def press():
            tracker = getattr(config, 'tracker', None)
            if tracker is not None:
                tracker.set_logged(entry, not profits.has_run(entry))
            draw()

        draw()

    def post(self, function, *args):
        """Called from other threads: runs FUNCTION(*ARGS) on the window's own thread a moment later."""
        self._calls.append((function, args))

    def _poll_requests(self):
        while self._calls:
            function, args = self._calls.pop(0)
            try:
                function(*args)
            except Exception as e:
                print(f'[!] Window: {e}')
        while self._toasts:
            title, text, seconds = self._toasts.pop(0)
            try:
                self._make_toast(title, text, seconds)
            except Exception as e:
                print(f'[!] Could not show the popup: {e}')
        if self._compact_request:
            self._compact_request = False
            self.set_compact(not self._compact)
        self.root.after(60, self._poll_requests)         # scheduled first: the message box below waits for you
        while self._notices:
            title, text = self._notices.pop(0)
            try:
                from tkinter import messagebox
                self.root.deiconify()
                self._hidden = False                        # a message needs the window
                messagebox.showwarning(title, text, parent=self.root)
            except Exception as e:
                print(f'[!] Could not show the message: {e}')

    def _compact_min(self):
        """The smallest the window can be made: the button strip has to fit."""
        self.root.update_idletasks()
        need = self.tabs.winfo_reqwidth() + 44
        return (min(need, self.root.winfo_screenwidth() - 20), min(600, self.root.winfo_screenheight() - 80))

    def set_compact(self, on, save=True):
        """The Compact button / hotkey: resizes the window to the small size (or back to the size it had).
        The layout itself follows the window size, so dragging the edges or maximizing works the same way."""
        on = bool(on)
        if on == self._compact:
            return
        root = self.root
        shown = root.winfo_ismapped()
        if shown and root.state() == 'zoomed':
            root.state('normal')
        w, h = root.winfo_width(), root.winfo_height()
        if on:
            if shown and w >= self._full_min[0] and h >= self._full_min[1]:
                self._full_size = (w, h)
            size = (min(max(GUI.COMPACT_SIZE[0], self._compact_min()[0]), root.winfo_screenwidth() - 20),
                    min(GUI.COMPACT_SIZE[1], root.winfo_screenheight() - 80))
        else:
            size = (max(self._full_size[0], self._full_min[0]), max(self._full_size[1], self._full_min[1]))
        root.geometry(f'{size[0]}x{size[1]}')
        self._apply_layout(on)                    # no waiting for the resize event: one repaint, already finished
        if save:
            prefs.set('compact', on)

    def _on_configure(self, event):
        """Only a change of SIZE matters: moving the window (dragging it by the title bar) sends the same event for
        every pixel, and none of it needs any work."""
        if event.widget is not self.root or self._sync_job is not None:
            return
        size = (event.width, event.height)
        if size == getattr(self, '_last_size', None):
            return
        self._last_size = size
        self._sync_job = self.root.after(30, self._sync_layout)

    def _sync_layout(self):
        """Full layout when the window is big enough (or maximized), compact layout when it is smaller."""
        self._sync_job = None
        root = self.root
        if not root.winfo_ismapped():
            return
        w, h = root.winfo_width(), root.winfo_height()
        zoomed = root.state() == 'zoomed'
        want = (not zoomed) and (w < self._full_min[0] or h < self._full_min[1])
        if want != self._compact:
            self._apply_layout(want)
            prefs.set('compact', want)
        if not want and not zoomed:
            self._full_size = (w, h)              # remembers the size the person chose

    def _apply_layout(self, on):
        """Switches every page between the full and the compact layout. The window is kept invisible while the pages
        rearrange and shown once, finished, so the switch is one repaint with no half-built frames in between."""
        self._compact = on
        root = self.root
        hide = self._revealed and root.winfo_ismapped()
        if hide:
            root.attributes('-alpha', 0.0)
        try:
            for page in (self.view, self.edit, self.settings, self.profits):
                try:
                    page.set_compact(on)
                except Exception as e:
                    print(f'[!] Compact mode: {e}')
            self.tabs.set_toggle(on)
            root.update_idletasks()
            for card in self._cards():
                card.flush()                      # panels drawn at their final size before the window is shown
        finally:
            if hide:
                root.attributes('-alpha', 1.0)

    def _cards(self):
        """Every glass panel and sunken box in the window."""
        found, stack = [], [self.root]
        while stack:
            widget = stack.pop()
            if isinstance(widget, theme.Card):
                found.append(widget)
            stack.extend(widget.winfo_children())
        return found
        self._finish_draw(self.root)

    def _finish_draw(self, widget):
        """Draws every panel that is still waiting for its resize delay, and the two minimaps."""
        stack = [widget]
        while stack:
            w = stack.pop()
            if isinstance(w, theme.Card):
                w.flush()
            stack.extend(w.winfo_children())
        for page in (self.view, self.edit, self.profits):
            try:
                if page.winfo_ismapped():
                    page.minimap.display_minimap()
            except Exception:
                pass
        widget.update_idletasks()

    def _prewarm(self):
        """Visits every page once while the window is invisible, so the panel images are already built
        and switching tabs later is instant. Ends by making the window visible."""
        lap = _laps()
        try:
            self._restore_session()              # the saved command book and routine load before anything is seen
        except Exception as e:
            print(f'[!] Could not restore the last session: {e}')
        lap('  last session (command book, routine)')
        try:
            for tab in self.navigation.tabs():
                self.navigation.select(tab)
                self.root.update()
                lap(f'  drawing page {self.navigation.index(tab) + 1}')
            # (the layout that is not showing is no longer built here: that took about 1.7 s of every start, and the
            # Compact button builds it itself the first time it is pressed)
            self.navigation.select(self.navigation.tabs()[0])
            self.root.update()
        except Exception:
            pass
        from src.gui import popup
        for make in (self._profit_popup, self._log_popup):       # the two small windows are built now, not at Start
            try:
                made = make()
                if made is not None:
                    popup.prewarm(made.win)
                lap('  popup')
            except Exception as e:
                print(f'[!] Could not prepare a popup: {e}')
        try:
            pass
        finally:
            self._revealed = True
            try:
                self.root.attributes('-alpha', 1.0)
            except Exception:
                pass
            winicon.apply(self.root)

    def _warm_other_layout(self):
        """Builds the panel pictures of the layout that is NOT showing (still invisible), so the first press of
        the Compact button is as quick as every later one."""
        root = self.root
        was = self._compact
        old = root.winfo_geometry()
        if was:
            size = (max(self._full_size[0], self._full_min[0]), max(self._full_size[1], self._full_min[1]))
        else:
            size = (min(max(GUI.COMPACT_SIZE[0], self._compact_min()[0]), root.winfo_screenwidth() - 20),
                    min(GUI.COMPACT_SIZE[1], root.winfo_screenheight() - 80))
        root.geometry(f'{size[0]}x{size[1]}')
        self._apply_layout(not was)
        for tab in self.navigation.tabs():
            self.navigation.select(tab)
            root.update()
        root.geometry(old.split('+')[0])
        self._apply_layout(was)
        root.update()

    def _open_menu(self, button, menu):
        """Pops a menu up just under the glass button that was clicked."""
        try:
            menu.origin = (button.winfo_rootx(), button.winfo_rooty() + button.winfo_height() + 2)
            menu.tk_popup(*menu.origin)
        finally:
            menu.grab_release()

    def _restore_session(self):
        """Load command book, routine, and minimap from last session."""
        data = session.load()
        if not data:
            return
        cb_path = data.get('command_book', '')
        routine_path = data.get('routine', '')
        if cb_path and os.path.isfile(cb_path):
            try:
                config.bot.load_commands(cb_path)
            except Exception:
                pass
        # auto.csv was only a placeholder from the days a routine file was needed: the points of each map
        # are saved on their own now, so only a routine file the user really made is loaded again.
        has_file = bool(routine_path and os.path.isfile(routine_path)
                        and os.path.basename(routine_path).lower() != 'auto.csv'
                        and config.bot.command_book is not None)
        if has_file:
            try:
                config.routine.load(routine_path)
            except Exception:
                has_file = False
        # (the points of the map on screen are loaded when MapleAI starts, see Routine.load_saved_for_map)

    def set_routine(self, arr):
        self.routine_var.set(arr)

    def clear_routine_info(self):
        """
        Clears information in various GUI elements regarding the current routine.
        Does not clear Listboxes containing routine Components, as that is handled by Routine.
        """

        self.view.status.set_routine('')

        self.edit.minimap.redraw()
        self.edit.routine.commands.clear_contents()
        self.edit.routine.commands.update_display()
        self.edit.editor.reset()

    def _resize_window(self, e):
        """Every page shares one window size now, so a tab change only needs to refocus and relight."""

        nav = e.widget
        nav.nametowidget(nav.select()).focus()      # Focus the current Tab
        self.tabs.refresh()
        if getattr(self, 'log_popup', None) is not None:
            self.log_popup.sync()                   # the View page has the log itself: the popup steps aside there

    def start(self):
        """Starts the GUI as well as any scheduled functions."""

        self.root.after(300, self._tick_minimap)
        self.root.after(200, self._poll_requests)

        layout_thread = threading.Thread(target=self._save_layout)
        layout_thread.daemon = True
        layout_thread.start()

        self.root.mainloop()

    def _guard_capture(self):
        """MapleAI reads the minimap from the screen, so a MapleAI window dragged over the game's minimap would be
        read instead of it (its own panels have the same rounded corners). While this window overlaps the part of the
        screen where the minimap is looked for, Windows is asked to leave it out of screen captures (the game shows
        through, and the window looks the same to you). It is back in screenshots as soon as it is moved away."""
        if os.name != 'nt':
            return
        rect = getattr(getattr(config, 'capture', None), 'search_rect', None)
        root = self.root
        self._guard_reports(rect)
        if not self.capture_guard:
            overlap = False             # switched off (Settings > Controls): the window can be screenshotted
        elif config.enabled:
            overlap = True              # during a run this window can sit over the game (it is brought to the front),
                                        # so it is left out of screen captures: the numbers under it can still be read
        elif rect is None:
            return
        else:
            left, top = root.winfo_rootx() - 12, root.winfo_rooty() - 40
            right, bottom = left + root.winfo_width() + 24, top + root.winfo_height() + 52
            overlap = left < rect[2] and right > rect[0] and top < rect[3] and bottom > rect[1]
        if overlap == getattr(self, '_hidden_from_capture', None):
            return
        try:
            import ctypes
            hwnd = ctypes.windll.user32.GetParent(root.winfo_id()) or root.winfo_id()
            ctypes.windll.user32.SetWindowDisplayAffinity(hwnd, 0x11 if overlap else 0)   # WDA_EXCLUDEFROMCAPTURE / none
            self._hidden_from_capture = overlap
        except Exception:
            self._hidden_from_capture = overlap

    def set_capture_guard(self, on):
        """The 'Keep out of screenshots' box: off lets every MapleAI window be screenshotted, even over the minimap."""
        self.capture_guard = bool(on)
        prefs.set('hide_from_capture', self.capture_guard)
        self._guard_capture()

    def _guard_reports(self, rect):
        """The Run Report window opens near the top-left of the game, right where the minimap is read from. Like the
        main window it is left out of screen captures while it overlaps that area (or while a run is going), so it
        can never be read in place of the minimap."""
        import ctypes
        alive = []
        for win in getattr(self, '_reports', []):
            try:
                if not win.winfo_exists():
                    continue
                alive.append(win)
                if not self.capture_guard:
                    overlap = False
                elif config.enabled:
                    overlap = True
                elif rect is None:
                    overlap = False
                else:
                    left, top = win.winfo_rootx() - 12, win.winfo_rooty() - 40
                    right, bottom = left + win.winfo_width() + 24, top + win.winfo_height() + 52
                    overlap = left < rect[2] and right > rect[0] and top < rect[3] and bottom > rect[1]
                if overlap == getattr(win, '_hidden_from_capture', None):
                    continue
                hwnd = ctypes.windll.user32.GetParent(win.winfo_id()) or win.winfo_id()
                ctypes.windll.user32.SetWindowDisplayAffinity(hwnd, 0x11 if overlap else 0)
                win._hidden_from_capture = overlap
            except Exception:
                pass
        self._reports = alive

    def _tick_minimap(self):
        """Draws the minimap on the window's own thread (Tk is not meant to be driven from another one).
        It skips the work while another page is showing."""
        started = time.perf_counter()
        now = time.time()
        if now - getattr(self, '_guard_at', 0) >= 0.5:
            self._guard_at = now
            try:
                self._guard_capture()
            except Exception:
                pass
        try:
            for page in (self.view, self.profits):          # the minimap is drawn on whichever of these is showing
                if page.minimap.canvas.winfo_ismapped():
                    page.minimap.display_minimap()
        except Exception:
            pass
        wait = int(1000 / GUI.DISPLAY_FRAME_RATE - (time.perf_counter() - started) * 1000)
        self.root.after(max(1, wait), self._tick_minimap)

    def _save_layout(self):
        """Periodically saves the current Layout object."""

        while True:
            if config.layout is not None and settings.record_layout:
                config.layout.save()
            time.sleep(5)


if __name__ == '__main__':
    gui = GUI()
    gui.start()
