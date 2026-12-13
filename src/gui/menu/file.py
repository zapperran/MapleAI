import os
import tkinter as tk
from src.common import config, utils
from src.common import session
from src.gui.interfaces import MenuBarItem
from tkinter.filedialog import askopenfilename, asksaveasfilename
from tkinter.messagebox import askyesno


class File(MenuBarItem):
    def __init__(self, parent, **kwargs):
        super().__init__(parent, 'File', **kwargs)
        # parent.add_cascade(label='File', menu=self)

        self.add_command(
            label='New Routine',
            command=utils.async_callback(self, File._new_routine),
            state=tk.DISABLED
        )
        self.add_command(
            label='Save Routine',
            command=utils.async_callback(self, File._save_routine),
            state=tk.DISABLED
        )
        self.add_separator()
        self.add_command(label='Load Command Book', command=utils.async_callback(self, File._load_commands))
        self.add_command(label='Reset Zones (use map data)', command=utils.async_callback(self, File._reset_zones))
        self.add_command(
            label='Load Routine',
            command=utils.async_callback(self, File._load_routine),
            state=tk.DISABLED
        )

    def enable_routine_state(self):
        self.entryconfig('New Routine', state=tk.NORMAL)
        self.entryconfig('Save Routine', state=tk.NORMAL)
        self.entryconfig('Load Routine', state=tk.NORMAL)

    @staticmethod
    @utils.run_if_disabled('\n[!] Cannot create a new routine while MapleAI is enabled')
    def _new_routine():
        if config.routine.dirty:
            if not askyesno(title='New Routine',
                            message='The current routine has unsaved changes. '
                                    'Would you like to proceed anyways?',
                            icon='warning'):
                return
        config.routine.clear()

    @staticmethod
    @utils.run_if_disabled('\n[!] Cannot reset the zones while MapleAI is enabled')
    def _reset_zones():
        """Forgets the points saved for the map on screen, so the next Start places fresh zones on the map's real
        platforms (from the map data) instead of loading the old ones."""
        from src.common import mapcache
        key = mapcache.live_key()
        if key and mapcache.exists(key):
            if not askyesno(title='Reset Zones',
                            message='Delete the points saved for this map? The next Start places new zones on the '
                                    "map's real platforms (from the map data).",
                            icon='warning'):
                return
            try:
                os.remove(mapcache.path(key))
            except OSError as e:
                print(f'\n[!] Could not delete the saved points: {e}')
                return
            print('\n[~] The saved points for this map were deleted.')
        else:
            print('\n[~] No saved points for this map, so nothing to delete.')
        config.routine.minimap_changed()          # clears the points now; the next Start places them again

    @staticmethod
    @utils.run_if_disabled('\n[!] Cannot save routines while MapleAI is enabled')
    def _save_routine():
        file_path = asksaveasfilename(initialdir=get_routines_dir(),
                                      title='Save routine',
                                      filetypes=[('*.csv', '*.csv')],
                                      defaultextension='*.csv')
        if file_path:
            config.routine.save(file_path)

    @staticmethod
    @utils.run_if_disabled('\n[!] Cannot load routines while MapleAI is enabled')
    def _load_routine():
        if config.routine.dirty:
            if not askyesno(title='Load Routine',
                            message='The current routine has unsaved changes. '
                                    'Would you like to proceed anyways?',
                            icon='warning'):
                return
        file_path = askopenfilename(initialdir=get_routines_dir(),
                                    title='Select a routine',
                                    filetypes=[('*.csv', '*.csv')])
        if file_path:
            config.routine.load(file_path)
            session.save(routine_path=file_path)

    @staticmethod
    @utils.run_if_disabled('\n[!] Cannot load command books while MapleAI is enabled')
    def _load_commands(file_path=None):
        if config.routine.dirty:
            if not askyesno(title='Load Command Book',
                            message='Loading a new command book will discard the current routine, '
                                    'which has unsaved changes. Would you like to proceed anyways?',
                            icon='warning'):
                return
        if not file_path:
            file_path = askopenfilename(initialdir=os.path.join(config.RESOURCES_DIR, 'command_books'),
                                        title='Select a command book',
                                        filetypes=[('*.py', '*.py')])
        if file_path:
            config.bot.load_commands(file_path)
            if config.bot.command_book is not None:
                session.save(command_book_path=file_path)


def get_routines_dir():
    target = os.path.join(config.RESOURCES_DIR, 'routines', config.bot.command_book.name)
    if not os.path.exists(target):
        os.makedirs(target)
    return target
