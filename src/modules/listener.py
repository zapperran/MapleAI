"""A keyboard listener to track user inputs."""

import time
import threading
import winsound
import keyboard as kb
from src.common.interfaces import Configurable
from src.common import config, utils, settings, sounds
from datetime import datetime


class Listener(Configurable):
    DEFAULT_CONFIG = {
        'Start/stop': 'insert',
        'Record position': 'f7',
        'Compact mode': 'f6',           # shows / hides the small window; works while the game is in front
        'New routine': 'f8',            # the same as File > New Routine, without the menu (empty = no key)
        'Log popup': 'f9',              # the Activity log as its own small window, on / off (empty = no key)
        'Hide window': 'f10',           # hides / shows the MapleAI window (empty = no key)
        'Profit popup': 'f11'           # the run's profits as a small window, on / off (empty = no key)
    }
    BLOCK_DELAY = 1         # Delay after blocking restricted button press

    def __init__(self):
        """Initializes this Listener object's main thread."""

        super().__init__('controls')
        config.listener = self

        self.enabled = False
        self.ready = False
        self.block_time = 0
        self._held = {}                 # hotkey name -> is it down right now (one press = one action)
        self.thread = threading.Thread(target=self._main)
        self.thread.daemon = True

    def start(self):
        """
        Starts listening to user inputs.
        :return:    None
        """

        print('\n[~] Started keyboard listener')
        self.thread.start()

    def _main(self):
        """
        Constantly listens for user inputs and updates variables in config accordingly.
        :return:    None
        """

        self.ready = True
        while True:
            try:
                if self.enabled:
                    if self._once('Compact mode'):                  # one press = one switch (holding it does nothing more)
                        Listener.toggle_compact()
                    if self._once('New routine'):
                        if config.enabled:
                            print("\n[!] Cannot use 'New routine' while MapleAI is enabled")
                        else:
                            Listener.new_routine()
                    # these only show or hide windows, so they work during a run too
                    if self._once('Log popup'):
                        Listener.post_to_window('toggle_log_popup')
                    if self._once('Hide window'):
                        Listener.post_to_window('toggle_hide_window')
                    if self._once('Profit popup'):
                        Listener.post_to_window('toggle_profit_popup')
                    if kb.is_pressed(self.config['Start/stop']):
                        Listener.toggle_enabled()
                    elif self.restricted_pressed('Record position'):
                        Listener.record_position()
                time.sleep(0.01)
            except OSError as e:
                # WinError 1450 "Insufficient system resources" can occur when the
                # system is under heavy memory/handle pressure; log and continue.
                if getattr(e, 'winerror', None) != 1450:
                    raise
                print('\n[!] Listener: system resource hiccup (1450), continuing...')
                time.sleep(0.5)

    def _once(self, name):
        """True once when the key bound to NAME goes down (not again until it has been let go). No key = never."""
        key = self.config.get(name)
        down = bool(key) and kb.is_pressed(key)
        fired = down and not self._held.get(name, False)
        self._held[name] = down
        return fired

    @staticmethod
    def post_to_window(method):
        """Asks the window to run its METHOD (it does it on its own thread: Tk must not be driven from here)."""
        gui = getattr(config, 'gui', None)
        if gui is not None:
            gui.post(getattr(gui, method))

    def restricted_pressed(self, action):
        """Returns whether the key bound to ACTION is pressed only if the bot is disabled."""

        if kb.is_pressed(self.config[action]):
            if not config.enabled:
                return True
            now = time.time()
            if now - self.block_time > Listener.BLOCK_DELAY:
                print(f"\n[!] Cannot use '{action}' while MapleAI is enabled")
                self.block_time = now
        return False

    @staticmethod
    def toggle_enabled():
        """Resumes or pauses the current routine. Plays a sound to notify the user."""

        tracker = getattr(config, 'tracker', None)
        if tracker is not None:
            if tracker.cancel_hold():                       # paused for the Inventory window: this key cancels the run
                sounds.play('stop')
                return
            if not config.enabled and not tracker.can_start():
                gui = getattr(config, 'gui', None)
                if gui is not None:
                    gui.show_toast('Open the Inventory window', 'MapleAI only starts while the Inventory window is '
                                   'showing, so your earnings can be tracked. (Turn this off on the Profits page.)', 5)
                return

        config.bot.rune_active = False

        if not config.enabled:
            Listener.recalibrate_minimap()      # Recalibrate only when being enabled.

        config.enabled = not config.enabled
        utils.print_state()
        if config.enabled:
            Listener._announce_rune_cooldown()

        # Start and stop have their own sounds (assets/alerts/start.wav and stop.wav). They play in the
        # background; if they can't play, fall back to the old beeps.
        if config.enabled:
            if not sounds.play('start'):
                winsound.Beep(784, 333)     # G5
        else:
            if not sounds.play('stop'):
                winsound.Beep(523, 333)     # C5
        time.sleep(0.267)

    @staticmethod
    def _announce_rune_cooldown():
        """Started while the rune cooldown is running: a sound and a short popup say so, so nobody wonders why
        a rune that is on the map is being left alone."""
        def watch():
            end = time.time() + 2.5           # the buff bar is looked at a few times a second
            while time.time() < end and config.enabled:
                cooldown = getattr(config, 'rune_cooldown', None)
                if cooldown is not None and cooldown.active:
                    config.cooldown_sound_at = time.time()      # (the capture loop skips its own sound for a moment)
                    sounds.play('rune_cooldown', volume=0.8)
                    gui = getattr(config, 'gui', None)
                    if gui is not None:
                        gui.show_toast('Rune cooldown detected',
                                       'A rune cooldown is running. MapleAI keeps farming and will go for the next '
                                       'rune automatically as soon as the cooldown is over.', 6)
                    print('[~] Rune cooldown detected at start - the next rune is taken when it ends.')
                    return
                time.sleep(0.1)
        threading.Thread(target=watch, daemon=True).start()

    @staticmethod
    def toggle_compact():
        """Asks the window to switch compact mode (the window does it on its own thread)."""
        gui = getattr(config, 'gui', None)
        if gui is not None:
            gui.request_compact_toggle()

    @staticmethod
    def new_routine():
        """The 'New routine' key: File > New Routine without the menu. The window does it on its own thread."""
        gui = getattr(config, 'gui', None)
        if gui is not None:
            gui.post(gui.new_routine_hotkey)

    @staticmethod
    def recalibrate_minimap():
        config.capture.calibrated = False
        while not config.capture.calibrated:
            time.sleep(0.01)
        config.gui.edit.minimap.redraw()

    @staticmethod
    def record_position():
        pos = tuple('{:.3f}'.format(round(i, 3)) for i in config.player_pos)
        now = datetime.now().strftime('%I:%M:%S %p')
        config.gui.edit.record.add_entry(now, pos)
        print(f'\n[~] Recorded position ({pos[0]}, {pos[1]}) at {now}')
        if config.gui.edit.record.adds_points():
            Listener._add_recorded_point(pos)
        time.sleep(0.6)

    @staticmethod
    def _add_recorded_point(pos):
        """Adds the recorded position to the routine as a Point that fights with the skill rotation, so it
        works at once without going to the Edit tab."""
        from src.routine.components import Point, SkillRotation
        if float(pos[0]) == 0 and float(pos[1]) == 0:
            print('[!] Not added to the routine: the player was not detected (position 0.000, 0.000)')
            return
        point = Point(*pos)
        point.commands = [SkillRotation(duration=settings.skill_rotation_duration)]
        config.routine.auto_source = None          # these are the user's own points now: never rebuilt from the minimap
        config.routine.append_component(point)
        print(f'[~] Added to the routine as point {len(config.routine.sequence)}')
