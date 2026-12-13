"""A module for detecting and notifying the user of dangerous in-game events."""

from src.common import config, utils, sounds
import time
import os
import cv2
import threading
import numpy as np
import keyboard as kb
from src.common.vkeys import press
from src.routine.components import Point


# A rune's symbol on the minimap
RUNE_RANGES = (
    ((141, 148, 245), (146, 158, 255)),
)
rune_filtered = utils.filter_color(cv2.imread('assets/rune_template.png'), RUNE_RANGES)
RUNE_TEMPLATE = cv2.cvtColor(rune_filtered, cv2.COLOR_BGR2GRAY)

# Other players' dots on the minimap, by color: red is a stranger, orange is a party member and pale blue is
# a guild member. Yellow is you, green is an NPC and the pink diamond is a marker, so none of those count.
OTHER_COLORS = {
    'red': (((0, 170, 190), (10, 255, 255)), ((170, 170, 190), (179, 255, 255))),
    'orange': (((11, 170, 190), (21, 255, 255)),),
    'blue': (((110, 70, 200), (130, 255, 255)),),
}
OTHER_SELF_RADIUS = 6                      # px around your own dot that never counts
_other_red = cv2.cvtColor(utils.filter_color(cv2.imread('assets/other_template.png'), OTHER_COLORS['red'][:1]),
                          cv2.COLOR_BGR2GRAY)
OTHER_TEMPLATE = ((_other_red > 0) * 255).astype(np.uint8)    # the dot's shape, whatever its color


def count_other_players(minimap, player_pos=None, colors=None):
    """How many other players' dots are on the minimap, never counting yours. COLORS picks which dots count
    (any of 'red', 'orange', 'blue'); all three when left out."""

    hsv = cv2.cvtColor(minimap, cv2.COLOR_BGR2HSV)
    mask = np.zeros(minimap.shape[:2], np.uint8)
    for name in (colors or OTHER_COLORS):
        for low, high in OTHER_COLORS[name]:
            mask = cv2.bitwise_or(mask, cv2.inRange(hsv, low, high))
    dots = []
    for x, y in utils.multi_match_gray(mask, OTHER_TEMPLATE, threshold=0.5):
        if player_pos is not None:
            px, py = player_pos[0] * minimap.shape[1], player_pos[1] * minimap.shape[0]
            if abs(x - px) <= OTHER_SELF_RADIUS and abs(y - py) <= OTHER_SELF_RADIUS:
                continue
        if all(abs(x - a) > 3 or abs(y - b) > 3 for a, b in dots):     # one dot gives several hits
            dots.append((x, y))
    return len(dots)


# The Elite Boss's warning sign
ELITE_TEMPLATE = cv2.imread('assets/elite_template.jpg', 0)

# Pollo Message
POLLO_TEMPLATE = cv2.imread('assets/pollo_template.png', 0)

# Fritto Message
FRITTO_TEMPLATE = cv2.imread('assets/fritto_template.png', 0)

# Especia Message
ESPECIA_TEMPLATE = cv2.imread('assets/especia_template.png', 0)

# Twentoona Message
TWENTOONA_TEMPLATE = cv2.imread('assets/twentoona_template.png', 0)

# Skull Death left arrow
SKULL_DEATH_LEFT_ARROW_TEMPLATE = cv2.imread('assets/skull_death_left_arrow.png', 0)

# Skull Death right arrow
SKULL_DEATH_RIGHT_ARROW_TEMPLATE = cv2.imread('assets/skull_death_right_arrow.png', 0)

# Skull Death hp bar
SKULL_DEATH_HP_BAR_TEMPLATE = cv2.imread('assets/skull_death_hp_bar.png', 0)

# Skull Death skull
SKULL_DEATH_SKULL_TEMPLATE = cv2.imread('assets/skull_death_skull.png', 0)

# Lie detector
LIE_DETECTOR_TEMPLATE = cv2.imread('assets/lie_detector_template.png', 0)

# Set to True to bring back the siren (it pauses the bot until you press Start/stop).
ENABLE_ALERTS = False

# Seconds between rune checks (0.025 = 40 times a second). The check only looks at the small minimap.
RUNE_CHECK_INTERVAL = 0.025
RUNE_MATCH_THRESHOLD = 0.85        # real runes score 0.92 to 1.0 on the minimap, everything else under 0.2


def get_alert_path(name):
    return os.path.join(Notifier.ALERTS_DIR, f'{name}.mp3')


class Notifier:
    ALERTS_DIR = os.path.join('assets', 'alerts')

    def __init__(self):
        """Initializes this Notifier object's main thread."""
        self._rune_waiting = False          # a rune is on the map but the rune cooldown is still running

        # The sound system takes a moment to load and to open the audio device, and nothing needs it until the first
        # alert, so it starts in the background while the rest of MapleAI starts.
        self._mixer = None
        self._mixer_error = None
        self._mixer_thread = threading.Thread(target=self._init_mixer, daemon=True)
        self._mixer_thread.start()

        self.ready = False
        self.thread = threading.Thread(target=self._main)
        self.thread.daemon = True
        self.rune_thread = threading.Thread(target=self._rune_loop)
        self.rune_thread.daemon = True

        self.room_change_threshold = 0.9
        self.rune_alert_delay = 270         # 4.5 minutes

    def _init_mixer(self):
        import sys
        try:
            # pygame loads a large packaging helper (about 0.2 s) only to find its own data files, which it can do
            # without it, so that helper is told to be unavailable while pygame loads
            blocked = 'pkg_resources' not in sys.modules
            if blocked:
                sys.modules['pkg_resources'] = None
            try:
                import pygame
            finally:
                if blocked and sys.modules.get('pkg_resources', 0) is None:
                    del sys.modules['pkg_resources']
            pygame.mixer.init()
            self._mixer = pygame.mixer.music
        except Exception as e:
            try:
                import pygame
                pygame.mixer.init()
                self._mixer = pygame.mixer.music
            except Exception as e2:
                self._mixer_error = e2 or e

    @property
    def mixer(self):
        self._mixer_thread.join()
        if self._mixer is None:
            raise self._mixer_error or RuntimeError('the sound system could not start')
        return self._mixer

    def start(self):
        """Starts this Notifier's thread."""

        print('\n[~] Started notifier')
        self.thread.start()
        self.rune_thread.start()

    def _main(self):
        self.ready = True
        prev_others = 0
        while True:
            if config.enabled:
                frame = config.capture.frame
                if frame is None:
                    time.sleep(0.05)
                    continue
                height, width, _ = frame.shape
                minimap = config.capture.minimap['minimap']

                # Check for unexpected black screen
                gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
                if np.count_nonzero(gray < 15) / height / width > self.room_change_threshold:
                    time.sleep(40)
                    frame = config.capture.frame
                    height, width, _ = frame.shape
                    minimap = config.capture.minimap['minimap']

                    # Check for unexpected black screen
                    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
                    if np.count_nonzero(gray < 15) / height / width > self.room_change_threshold:
                        self._alert('siren')

                # Copy only the region we need for message/skull/elite checks so we can
                # release the full frame before cv2.matchTemplate (reduces peak memory;
                # avoids OpenCV "Insufficient memory" when many template matches run).
                interrupting_message_frame = frame[height // 4:3 * height // 4, :].copy()
                del frame  # Release full-frame reference before allocating in multi_match
                del gray

                # Convert to grayscale ONCE and reuse for all template matches to avoid
                # allocating a new grayscale array for each multi_match call.
                interrupting_message_gray = cv2.cvtColor(interrupting_message_frame, cv2.COLOR_BGR2GRAY)
                del interrupting_message_frame  # Release color frame; we only need grayscale now

                # Check for Pollo Message
                pollo = utils.multi_match_gray(interrupting_message_gray, POLLO_TEMPLATE, threshold=0.9)
                if len(pollo) > 0:
                    print("Pollo Message Detected")
                    print(pollo)
                    press("esc", 1, down_time=0.1)

                # Check for Fritto Message
                fritto = utils.multi_match_gray(interrupting_message_gray, FRITTO_TEMPLATE, threshold=0.9)
                if len(fritto) > 0:
                    print("Fritto Message Detected")
                    print(fritto)
                    press("esc", 1, down_time=0.1)

                # Check for Especia Message
                especia = utils.multi_match_gray(interrupting_message_gray, ESPECIA_TEMPLATE, threshold=0.9)
                if len(especia) > 0:
                    print("Especia Message Detected")
                    print(especia)
                    press("esc", 1, down_time=0.1)

                # Check for Twentoona Message
                twentoona = utils.multi_match_gray(interrupting_message_gray, TWENTOONA_TEMPLATE, threshold=0.9)
                if len(twentoona) > 0:
                    print("Twentoona Message Detected")
                    print(twentoona)
                    press("esc", 1, down_time=0.1)

                # Check for Lie Detector
                lie_detector = utils.multi_match_gray(interrupting_message_gray, LIE_DETECTOR_TEMPLATE, threshold=0.9)
                if len(lie_detector) > 0:
                    print("Lie Detector detected")
                    self._alert('siren')

                # Check for Skull Death
                skull_death_left_arrow = utils.multi_match_gray(interrupting_message_gray, SKULL_DEATH_LEFT_ARROW_TEMPLATE, threshold=0.9)
                skull_death_right_arrow = utils.multi_match_gray(interrupting_message_gray, SKULL_DEATH_RIGHT_ARROW_TEMPLATE, threshold=0.9)
                skull_death_hp_bar = utils.multi_match_gray(interrupting_message_gray, SKULL_DEATH_HP_BAR_TEMPLATE, threshold=0.9)
                skull_death_skull = utils.multi_match_gray(interrupting_message_gray, SKULL_DEATH_SKULL_TEMPLATE, threshold=0.9)
                if len(skull_death_left_arrow) > 0 or len(skull_death_right_arrow) > 0 or len(skull_death_hp_bar) > 0 or len(skull_death_skull) > 0:
                    print("Skull Death Detected")
                    print(f"Detection: left arrow {skull_death_left_arrow}, right arrow {skull_death_right_arrow}, hp bar {skull_death_hp_bar}, skull {skull_death_skull}")
                    for _ in range(20):
                        press("left", 1, down_time=0.1)
                        press("right", 1, down_time=0.1)
                    print("Skull Death Avoided")

                # Check for elite warning: wait 7s, use Origin, wait 5s, use Ascent (6th job; not in skill rotation)
                elite = utils.multi_match_gray(interrupting_message_gray, ELITE_TEMPLATE, threshold=0.9)
                if len(elite) > 0:
                    print("Elite Boss Detected - using Origin then Ascent.")
                    module = getattr(config.bot.command_book, 'module', None) if getattr(config.bot, 'command_book', None) else None
                    if module and hasattr(module, 'Key'):
                        Key = module.Key
                        if getattr(Key, 'ORIGIN', None) and getattr(Key, 'ASCENT', None):
                            time.sleep(9)
                            press(Key.ASCENT, 3)
                            time.sleep(5)
                            press(Key.ORIGIN, 3)
                            print("Origin and Ascent used.")
                        else:
                            print("Command book has no ORIGIN/ASCENT keys.")
                    else:
                        print("No command book loaded for Origin/Ascent.")

                # Check for other players entering the map
                others = count_other_players(minimap, config.player_pos)
                config.stage_fright = others > 0
                if others != prev_others:
                    if others > prev_others:
                        if not sounds.play('other_player'):        # assets/alerts/other_player.wav
                            self._ping('ding')
                    prev_others = others

                # (The rune check runs in its own fast loop, _rune_loop.)
            time.sleep(0.05)

    def _rune_loop(self):
        """Looks for a rune on the minimap about 40 times a second. It only searches the small minimap
        picture, so it is cheap, and it runs apart from the slower full-screen checks in _main."""

        while True:
            cooldown = getattr(config, 'rune_cooldown', None)
            on_cd = cooldown is not None and cooldown.active
            if config.enabled and config.bot.rune_active and on_cd and not getattr(config.bot, 'rune_claiming', False):
                config.bot.rune_active = False      # the cooldown started or is still running: forget this rune
            if not config.enabled:
                config.rune_looked = False          # the next Start has to look for a rune before anything is cast
            if config.enabled and not config.bot.rune_active:
                minimap = config.capture.minimap.get('minimap') if config.capture.minimap else None
                if minimap is None:
                    self._rune_note('no_minimap', 'The rune check has no minimap picture to look at (the minimap is '
                                    'not found right now)')
                if minimap is not None:
                    # (a rune is looked for even when no points are placed: it must never depend on them)
                    filtered = utils.filter_color(minimap, RUNE_RANGES)
                    matches = utils.multi_match(filtered, RUNE_TEMPLATE, threshold=RUNE_MATCH_THRESHOLD)
                    if matches and cooldown is not None:
                        # A rune is on the map: look at the buff bar right now (not the 0.2 s old snapshot), so a
                        # rune that spawned during the cooldown is skipped without walking to it.
                        try:
                            cooldown.update(config.capture.frame, min_interval=0.15)
                        except Exception:
                            pass
                        on_cd = cooldown.active
                    if matches and on_cd:
                        # Keep watching: the moment the cooldown ends this loop takes the rune (it is still there).
                        if not self._rune_waiting:
                            self._rune_waiting = True
                            print('\n[~] A rune is up, but the rune cooldown is running: waiting for it to end '
                                  'and fighting meanwhile')
                        matches = None
                    elif matches and self._rune_waiting:
                        self._rune_waiting = False
                        print('\n[~] The rune cooldown ended: going for the rune')
                    if not matches and not on_cd:
                        self._rune_waiting = False
                    if not matches and not on_cd:
                        self._rune_near_miss(filtered)
                    if matches:
                        abs_rune_pos = (matches[0][0], matches[0][1])
                        config.bot.rune_pos = config.routine.snap_rune(utils.convert_to_relative(abs_rune_pos, minimap))
                        if config.routine.sequence:
                            distances = list(map(distance_to_rune, config.routine.sequence))
                            index = np.argmin(distances)
                            config.bot.rune_closest_pos = config.routine[index].location
                        else:
                            self._rune_note('no_points', 'A rune was found, but no points are placed on the map yet, '
                                            'so MapleAI can only line up with it from where it stands')
                        config.bot.rune_active = True
                        print(f'\n[rune] A rune was found on the minimap at '
                              f'({config.bot.rune_pos[0]:.3f}, {config.bot.rune_pos[1]:.3f})')
                        self._ping('rune_appeared', volume=0.75)
            if config.enabled and not config.rune_looked and (config.bot.rune_active or config.capture.minimap):
                config.rune_looked = True           # one whole look has been made (a rune found, or none there)
            time.sleep(RUNE_CHECK_INTERVAL)

    def _rune_note(self, key, text, every=20.0):
        """Says something about the rune check in the log, at most once per EVERY seconds for each KEY."""
        notes = self.__dict__.setdefault('_rune_notes', {})
        now = time.time()
        if now - notes.get(key, 0.0) >= every:
            notes[key] = now
            print(f'\n[rune] {text}')

    def _rune_near_miss(self, filtered):
        """A pink marker is on the minimap but it did not match the rune picture: say so (a few times a minute at
        most), so a missed rune is never a silent failure."""
        now = time.time()
        if now - getattr(self, '_near_checked', 0.0) < 2.0:
            return
        self._near_checked = now
        mask = filtered if filtered.ndim == 2 else cv2.cvtColor(filtered, cv2.COLOR_BGR2GRAY)
        if int(np.count_nonzero(mask)) < 8:
            return
        shape = RUNE_TEMPLATE
        if mask.shape[0] < shape.shape[0] or mask.shape[1] < shape.shape[1]:
            return
        score = float(cv2.matchTemplate(mask, shape, cv2.TM_CCOEFF_NORMED).max())
        self._rune_note('near_miss', f'Something rune-colored is on the minimap but it does not look like the '
                        f'rune (match {score:.2f}, needs {RUNE_MATCH_THRESHOLD:.2f})', every=15.0)

    def _alert(self, name, volume=0.75):
        """
        Plays an alert to notify user of a dangerous event. Stops the alert
        once the key bound to 'Start/stop' is pressed.
        """

        if not ENABLE_ALERTS:
            print(f"[notifier] alert '{name}' suppressed (ENABLE_ALERTS = False)")
            return
        config.enabled = False
        config.listener.enabled = False
        self.mixer.load(get_alert_path(name))
        self.mixer.set_volume(volume)
        self.mixer.play(-1)
        while not kb.is_pressed(config.listener.config['Start/stop']):
            time.sleep(0.1)
        self.mixer.stop()
        time.sleep(2)
        config.listener.enabled = True

    def _ping(self, name, volume=0.5):
        """A quick notification for non-dangerous events."""

        self.mixer.load(get_alert_path(name))
        self.mixer.set_volume(volume)
        self.mixer.play()


#################################
#       Helper Functions        #
#################################
def distance_to_rune(point):
    """
    Calculates the distance from POINT to the rune.
    :param point:   The position to check.
    :return:        The distance from POINT to the rune, infinity if it is not a Point object.
    """

    if isinstance(point, Point):
        return utils.distance(config.bot.rune_pos, point.location)
    return float('inf')
