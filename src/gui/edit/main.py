"""Allows the user to edit routines while viewing each Point's location on the minimap."""

from src.common import config
import inspect
import tkinter as tk
from src.routine.components import Point, Command
from src.gui.edit.minimap import Minimap
from src.gui.edit.record import Record
from src.gui.edit.routine import Routine
from src.gui.view.live import Live
from src.gui.interfaces import Tab, Frame, LabelFrame
from src.gui import theme


class Edit(Tab):
    def __init__(self, parent, **kwargs):
        super().__init__(parent, 'Routing', **kwargs)

        # Laid out like the View page: the minimap on top-left, with the routine and the editor under it;
        # the position and the recorded positions in a column on the right.
        self.columnconfigure(0, weight=1)
        self.rowconfigure(0, weight=1)
        body = tk.Frame(self, bg=theme.BG)
        body.grid(row=0, column=0, sticky=tk.NSEW, padx=18, pady=(16, 16))
        body.columnconfigure(0, weight=1)
        body.columnconfigure(1, weight=0)
        body.rowconfigure(0, weight=1)

        self.body = body
        left = tk.Frame(body, bg=theme.BG)
        self.left = left
        left.grid(row=0, column=0, sticky=tk.NSEW, padx=(0, 12))
        left.columnconfigure(0, weight=1)
        left.rowconfigure(1, weight=1)

        self.minimap = Minimap(left)
        self.minimap.grid(row=0, column=0, sticky=tk.EW)

        lower = tk.Frame(left, bg=theme.BG)
        self.lower = lower
        lower.grid(row=1, column=0, sticky=tk.NSEW, pady=(12, 0))
        lower.columnconfigure(0, weight=1, uniform='lower')
        lower.columnconfigure(1, weight=1, uniform='lower')
        lower.rowconfigure(0, weight=1)
        self.routine = Routine(lower)
        self.routine.grid(row=0, column=0, sticky=tk.NSEW, padx=(0, 6))
        self.editor = Editor(lower)
        self.editor.grid(row=0, column=1, sticky=tk.NSEW, padx=(6, 0))

        right = tk.Frame(body, bg=theme.BG)
        self.right = right
        right.grid(row=0, column=1, sticky=tk.NSEW)
        right.columnconfigure(0, weight=1)
        right.rowconfigure(0, weight=2, uniform='side')
        right.rowconfigure(1, weight=3, uniform='side')
        self.live = Live(right, rows=('Position', 'Heading to', 'Rune'), title='Position')
        self.live.grid(row=0, column=0, sticky=tk.NSEW, pady=(0, 12))
        self.record = Record(right)
        self.record.grid(row=1, column=0, sticky=tk.NSEW)

        # The panels look things up through their parent (e.g. self.parent.minimap), so that has to be this page
        for part in (self.minimap, self.routine, self.editor, self.record):
            part.parent = self

        self.after(300, self._tick)

    def set_compact(self, on):
        """Compact: the minimap with the position card and the recorded positions under it (the routine
        and the editor are hidden)."""
        self.minimap.set_compact(on)
        if on:
            self.lower.grid_remove()
            self.left.rowconfigure(1, weight=0)
            self.left.grid_configure(padx=0)
            self.right.rowconfigure(0, weight=0, uniform='')
            self.right.rowconfigure(1, weight=1, uniform='')
            self.live.grid_configure(pady=(12, 12))
            self.right.grid_configure(row=1, column=0, padx=0, pady=0)
            self.body.rowconfigure(0, weight=0)          # the position card sits right under the minimap
            self.body.rowconfigure(1, weight=1)          # and the recorded positions fill what is left
        else:
            self.right.grid_configure(row=0, column=1)
            self.body.rowconfigure(0, weight=1)
            self.body.rowconfigure(1, weight=0)
            self.left.grid_configure(padx=(0, 12))
            self.left.rowconfigure(1, weight=1)
            self.lower.grid()
            self.live.grid_configure(pady=(0, 12))
            self.right.rowconfigure(0, weight=2, uniform='side')
            self.right.rowconfigure(1, weight=3, uniform='side')

    def _tick(self):
        """Keeps the position card current while this page is showing."""
        try:
            if self.winfo_ismapped():
                self.live.refresh()
        except Exception:
            pass
        self.after(300, self._tick)


class Editor(LabelFrame):
    def __init__(self, parent, **kwargs):
        super().__init__(parent, 'Editor', **kwargs)

        self.columnconfigure(0, weight=1, minsize=300)

        self.vars = {}
        self.contents = None
        self.create_default_state()

    def reset(self):
        """Resets the Editor UI to its default state."""

        self.contents.destroy()
        self.create_default_state()

    def create_default_state(self):
        self.vars = {}

        self.contents = Frame(self)
        self.contents.grid(row=0, column=0, sticky=tk.EW, padx=5)

        title = tk.Entry(self.contents, justify=tk.CENTER)
        title.pack(expand=True, fill='x', pady=(5, 2))
        title.insert(0, 'Nothing selected')
        title.config(state=tk.DISABLED)

        self.create_disabled_entry()

    def create_disabled_entry(self):
        row = Frame(self.contents, highlightthickness=0)
        row.pack(expand=True, fill='x')

        label = tk.Entry(row)
        label.pack(side=tk.LEFT, expand=True, fill='x')
        label.config(state=tk.DISABLED)

        entry = tk.Entry(row)
        entry.pack(side=tk.RIGHT, expand=True, fill='x')
        entry.config(state=tk.DISABLED)

    def create_entry(self, key, value):
        """
        Creates an input row for a single Component attribute. KEY is the name
        of the attribute while VALUE is its currently assigned value.
        """

        self.vars[key] = tk.StringVar(value=str(value))

        row = Frame(self.contents, highlightthickness=0)
        row.pack(expand=True, fill='x')

        label = tk.Entry(row)
        label.pack(side=tk.LEFT, expand=True, fill='x')
        label.insert(0, key)
        label.config(state=tk.DISABLED)

        entry = tk.Entry(row, textvariable=self.vars[key])
        entry.pack(side=tk.RIGHT, expand=True, fill='x')

    def create_edit_ui(self, arr, i, func):
        """
        Creates a UI to edit existing routine Components.
        :param arr:     List of Components to choose from.
        :param i:       The index to choose.
        :param func:    When called, creates a function that can be bound to the button.
        :return:        None
        """

        self.contents.destroy()
        self.vars = {}
        self.contents = Frame(self)
        self.contents.grid(row=0, column=0, sticky=tk.EW, padx=5)

        title = tk.Entry(self.contents, justify=tk.CENTER)
        title.pack(expand=True, fill='x', pady=(5, 2))
        title.insert(0, f"Editing {arr[i].__class__.__name__}")
        title.config(state=tk.DISABLED)

        if len(arr[i].kwargs) > 0:
            for key, value in arr[i].kwargs.items():
                self.create_entry(key, value)
            button = tk.Button(self.contents, text='Save', command=func(arr, i, self.vars))
            button.pack(pady=5)
        else:
            self.create_disabled_entry()

    def create_add_ui(self, component, sticky=False, kwargs=None):
        """
        Creates a UI that edits the parameters of a new COMPONENT instance, and allows
        the user to add this newly created Component to the current routine.
        :param component:   The class to create an instance of.
        :param sticky:      If True, prevents other UI elements from overwriting this one.
        :param kwargs:      Custom arguments for the new object.
        :return:            None
        """

        # Prevent Components and Commands from overwriting this UI
        if sticky:
            routine = self.parent.routine
            routine.components.unbind_select()
            routine.commands.unbind_select()

        self.contents.destroy()
        self.vars = {}
        self.contents = Frame(self)
        self.contents.grid(row=0, column=0, sticky=tk.EW, padx=5)

        title = tk.Entry(self.contents, justify=tk.CENTER)
        title.pack(expand=True, fill='x', pady=(5, 2))
        title.insert(0, f"Creating new {component.__name__}")
        title.config(state=tk.DISABLED)

        sig = inspect.getfullargspec(component.__init__)
        if sig.defaults is None:
            diff = len(sig.args)
        else:
            diff = len(sig.args) - len(sig.defaults)

        # Populate args
        if kwargs is None:
            kwargs = {}
        for i in range(diff):
            arg = sig.args[i]
            if arg != 'self' and arg not in kwargs:
                kwargs[sig.args[i]] = ''

        # Populate kwargs
        for i in range(diff, len(sig.args)):
            kwargs[sig.args[i]] = sig.defaults[i-diff]

        if len(kwargs) > 0:
            for key, value in kwargs.items():
                self.create_entry(key, value)
        else:
            self.create_disabled_entry()

        controls = Frame(self.contents)
        controls.pack(expand=True, fill='x')

        add_button = tk.Button(controls, text='Add', command=self.add(component))
        if sticky:          # Only create 'cancel' button if stickied
            add_button.pack(side=tk.RIGHT, pady=5)
            cancel_button = tk.Button(controls, text='Cancel', command=self.cancel, takefocus=False)
            cancel_button.pack(side=tk.LEFT, pady=5)
        else:
            add_button.pack(pady=5)

    def cancel(self):
        """Button callback that exits the current Component creation UI."""

        routine = self.parent.routine
        routine.components.bind_select()
        routine.commands.bind_select()
        self.update_display()

    def add(self, component):
        """Returns a Button callback that appends the current Component to the routine."""

        def f():
            new_kwargs = {k: v.get() for k, v in self.vars.items()}
            selects = self.parent.routine.components.listbox.curselection()

            try:
                obj = component(**new_kwargs)
                if isinstance(obj, Command):
                    if len(selects) > 0:
                        index = int(selects[0])
                        if isinstance(config.routine[index], Point):
                            config.routine.append_command(index, obj)
                            self.parent.routine.commands.update_display()
                            self.cancel()
                        else:
                            print(f"\n[!] Error while adding Command: currently selected Component is not a Point.")
                    else:
                        print(f"\n[!] Error while adding Command: no Point is currently selected.")
                else:
                    config.routine.append_component(obj)
                    self.cancel()
            except (ValueError, TypeError) as e:
                print(f"\n[!] Found invalid arguments for '{component.__name__}':")
                print(f"{' ' * 4} -  {e}")
        return f

    def update_display(self):
        """
        Displays an edit UI for the currently selected Command if there is one, otherwise
        displays an edit UI for the current Component. If nothing is selected, displays the
        default UI.
        """

        routine = self.parent.routine
        components = routine.components.listbox.curselection()
        commands = routine.commands.listbox.curselection()
        if len(components) > 0:
            p_index = int(components[0])
            if len(commands) > 0:
                c_index = int(commands[0])
                self.create_edit_ui(config.routine[p_index].commands, c_index,
                                    routine.commands.update_obj)
            else:
                self.create_edit_ui(config.routine, p_index,
                                    routine.components.update_obj)
        else:
            self.contents.destroy()
            self.create_default_state()
