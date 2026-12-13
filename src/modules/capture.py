"""A module for tracking useful in-game information."""

import time
import gc
import cv2
import threading
import ctypes
import mss
import mss.windows
import numpy as np
from src.common import config, utils, prefs
from src.common.fastgrab import FastGrab, new_mss as _new_mss
from src.modules.runecooldown import RuneCooldown
from ctypes import wintypes
user32 = ctypes.windll.user32
user32.SetProcessDPIAware()


# Titles of the game window, most specific first (case-insensitive). The client here is
# "Swordie Plus"; "MapleStory" is kept for the official client. If none of them is found,
# every monitor is searched in turn for the minimap instead.
GAME_WINDOW_TITLES = ('Swordie Plus', 'MapleStory', 'Swordie')

# Where the inner minimap starts, measured from the top-left of the TL template match
MM_TL_OFFSET = (6, 37)

# Where the inner minimap ends, measured back from the bottom-right of the BR template match
MM_BR_OFFSET = (8, 7)

# The BR corner is only searched for at least this far right of / below the TL corner (px)
MM_MIN_CORNER_GAP = (80, 40)

# Corner matches scoring below this (0-1) are treated as "not found" (e.g. the game is not on
# this screen, or a window covers the minimap). A real minimap scores 1.0, while random desktop
# content scores up to ~0.75, so keep this well above that.
MM_MATCH_THRESHOLD = 0.8

# The corners are matched at several sizes too, so a minimap drawn larger or smaller than the one
# the templates were cut from (UI scale, game resolution) is still found.
MM_MATCH_SCALES = (1.0, 0.9, 1.1, 0.8, 1.2, 0.75, 0.7, 1.3, 0.65, 0.6, 1.5, 1.75, 2.0)

# The player dot is matched at several sizes, so changing the minimap zoom / size does not
# break detection. The dot counts as found when its match score is at least this (0-1).
PLAYER_MATCH_THRESHOLD = 0.8
PLAYER_MATCH_SCALES = (0.75, 0.85, 1.0, 1.15, 1.3, 1.5)
PLAYER_RESCAN_EVERY = 3.0       # seconds between tries of every marker size (in between, the size found is used)
PERF_EVERY = 30.0               # seconds between the speed lines in the log while running

# How often the capture thread grabs the screen. Grabbing the whole game window many times a second
# can make the mouse cursor flicker on Windows, so the whole window is only grabbed now and then
# (the rune solver and alerts just need a recent picture) while the small minimap area, which is
# all the player tracking needs, is grabbed more often. When the bot is stopped everything slows
# down further, since nothing is moving the character.
FULL_FRAME_EVERY = 0.2          # seconds between whole-window grabs (bot running)
MINIMAP_EVERY = 0.025           # seconds between minimap-only grabs (bot running, ~40 fps)
FULL_FRAME_EVERY_IDLE = 0.5     # the same two, while the bot is stopped
MINIMAP_EVERY_IDLE = 0.066      # ~15 fps, which is all the minimap view on screen shows

# Offset in pixels to adjust for windowed mode
WINDOWED_OFFSET_TOP = 36
WINDOWED_OFFSET_LEFT = 10

# The top-left and bottom-right corners of the minimap window
# Only the "-" button of the window's top-left corner is matched: next to it the "+" button is greyed out when the
# minimap shows the map's name, so the whole corner looks different in the two displays while the "-" does not.
MM_TL_TEMPLATE = cv2.imread('assets/minimap_tl_template.png', 0)[:, :30]
MM_BR_TEMPLATE = cv2.imread('assets/minimap_br_template.png', 0)

MMT_HEIGHT = max(MM_TL_TEMPLATE.shape[0], MM_BR_TEMPLATE.shape[0])
MMT_WIDTH = max(MM_TL_TEMPLATE.shape[1], MM_BR_TEMPLATE.shape[1])

# The player's symbol on the minimap
PLAYER_TEMPLATE = cv2.imread('assets/player_template.png', 0)
PT_HEIGHT, PT_WIDTH = PLAYER_TEMPLATE.shape


def _match_corner(frame, template):
    """
    Finds the best match of TEMPLATE in FRAME using normalized correlation, which (unlike
    plain TM_CCOEFF) is not fooled by bright areas of the screen.
    :return: (top_left, bottom_right, score) of the best match
    """

    if frame.ndim == 3:
        code = cv2.COLOR_BGRA2GRAY if frame.shape[2] == 4 else cv2.COLOR_BGR2GRAY
        gray = cv2.cvtColor(frame, code)
    else:
        gray = frame
    result = cv2.matchTemplate(gray, template, cv2.TM_CCOEFF_NORMED)
    _, score, _, top_left = cv2.minMaxLoc(result)
    h, w = template.shape[:2]
    bottom_right = (top_left[0] + w, top_left[1] + h)
    return top_left, bottom_right, score


# The minimap window is never bigger than this (px, at scale 1.0), so the bottom-right corner is only
# searched for that far from the top-left one. Without this limit a rounded corner somewhere else on the
# screen (a button, another window) could be picked instead, and the "minimap" would be far too big.
MM_MAX_SIZE = (340, 330)          # the window with the map name showing is taller (the name strip)

# What a minimap can look like (in the size the game draws it at scale 1.0). Anything else that happens to have two
# matching corners - for example the MapleAI window's own rounded panels, if it is dragged over the game - is not one.
MM_WIDTH_RANGE = (100, 340)
MM_HEIGHT_RANGE = (56, 240)
MM_ASPECT_RANGE = (1.1, 4.5)


def _plausible(size, scale=1.0):
    w, h = size[0] / scale, size[1] / scale
    return (MM_WIDTH_RANGE[0] <= w <= MM_WIDTH_RANGE[1] and MM_HEIGHT_RANGE[0] <= h <= MM_HEIGHT_RANGE[1]
            and MM_ASPECT_RANGE[0] <= w / max(1.0, h) <= MM_ASPECT_RANGE[1])

# Among corner matches that are nearly as good as the best one, the one closest to the top-left corner wins
MM_CORNER_SLACK = 0.10


def _nearest_peak(result, slack):
    """Of the local maxima of RESULT scoring within SLACK of its best value, the one nearest the top-left.
    :return: ((x, y), score)"""

    best = float(result.max())
    if best >= 0.97:                    # an (almost) perfect match is the corner itself: do not look for a nearer one
        slack = 0.0
    peaks = (result >= best - slack) & (result == cv2.dilate(result, np.ones((7, 7), np.uint8)))
    ys, xs = np.nonzero(peaks)
    i = int(np.argmin(xs + ys))
    return (int(xs[i]), int(ys[i])), float(result[ys[i], xs[i]])


# The picture inside the minimap window has a white frame. Where its top and bottom lines are is measured, because
# the window is taller when it shows the map's name (a strip above the picture) than when it does not.
FRAME_BRIGHT = 200                # grey level of the frame's lines
FRAME_FILL = 0.85                 # a frame line is a row at least this much bright across the picture's width
MM_TITLE_MIN = 12                 # px (at scale 1.0): a strip taller than this above the picture holds the map name


def _has_frame(frame, tl, br):
    """True when the box tl..br has the minimap's bright frame lines just above and below its picture. Used when the
    whole screen is searched (the game window was not found), so a browser page or another window with rounded corners
    is not taken for the minimap."""
    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY) if frame.ndim == 3 else frame
    x0, x1 = tl[0] + 6, br[0] - 6
    if x1 <= x0:
        return False

    def line(y0, y1):
        y0, y1 = max(0, y0), min(gray.shape[0], y1)
        return y1 > y0 and float((gray[y0:y1, x0:x1] >= FRAME_BRIGHT).mean(axis=1).max()) >= 0.6
    return line(tl[1] - 8, tl[1] + 1) and line(br[1] - 1, br[1] + 8)


def _frame_rows(gray, x0, x1, y0, y1):
    """Rows y0..y1 whose pixels x0..x1 are (nearly) all bright: the frame's lines."""
    if y1 <= y0 or x1 <= x0 or y0 < 0 or x0 < 0:
        return []
    band = gray[y0:y1, x0:x1]
    if band.size == 0:
        return []
    fill = (band >= FRAME_BRIGHT).mean(axis=1)
    return [y0 + i for i, v in enumerate(fill) if v >= FRAME_FILL]


def _refine_edges(gray, tl, br, s, mm_tl, mm_br):
    """The inner picture's top and bottom, found from the frame's lines (the corner offsets are only a first guess,
    right for the display without the name strip). Returns (mm_tl, mm_br); unchanged where no line is found."""
    x0, x1 = mm_tl[0] + round(10 * s), mm_br[0] - round(10 * s)
    top = _frame_rows(gray, x0, x1, tl[1] + round(18 * s), min(gray.shape[0], tl[1] + round(MM_MAX_SIZE[1] * s)))
    if top:
        first = top[0]
        thickness = 1
        while first + thickness in top:
            thickness += 1
        new_top = first + thickness + 1
        if new_top + PT_HEIGHT < mm_br[1]:
            mm_tl = (mm_tl[0], new_top)
    bottom = _frame_rows(gray, x0, x1, max(mm_tl[1] + PT_HEIGHT, br[1] - round(16 * s)), min(gray.shape[0], br[1] + 2))
    if bottom and bottom[0] > mm_tl[1] + PT_HEIGHT:
        mm_br = (mm_br[0], bottom[0])
    return mm_tl, mm_br



def _minimap_find(frame, scales=None):
    """
    Locates the minimap inside FRAME from its two window corners. The bottom-right corner is
    only searched for below and to the right of the top-left one and no further away than the
    biggest possible minimap, and the nearest good match wins, so it cannot match look-alike
    edges elsewhere on the screen.
    :return: (mm_tl, mm_br, min_score, info) where info = (scale, tl, br, tl_score, br_score) describes
             the corner matches, so they can be checked again later (see _corner_scores)
    """

    if frame.ndim == 3:
        code = cv2.COLOR_BGRA2GRAY if frame.shape[2] == 4 else cv2.COLOR_BGR2GRAY
        frame = cv2.cvtColor(frame, code)

    best = None
    for s in (scales or MM_MATCH_SCALES):
        tl_t, br_t = _scaled(MM_TL_TEMPLATE, s), _scaled(MM_BR_TEMPLATE, s)
        if tl_t.shape[0] > frame.shape[0] or tl_t.shape[1] > frame.shape[1]:
            continue
        tl, _, tl_score = _match_corner(frame, tl_t)
        x0 = tl[0] + round(MM_MIN_CORNER_GAP[0] * s)
        y0 = tl[1] + round(MM_MIN_CORNER_GAP[1] * s)
        sub = frame[y0:y0 + round(MM_MAX_SIZE[1] * s), x0:x0 + round(MM_MAX_SIZE[0] * s)]
        if sub.shape[0] < br_t.shape[0] or sub.shape[1] < br_t.shape[1]:
            continue
        result = cv2.matchTemplate(sub, br_t, cv2.TM_CCOEFF_NORMED)
        (bx, by), br_score = _nearest_peak(result, MM_CORNER_SLACK)
        br = (bx + br_t.shape[1] + x0, by + br_t.shape[0] + y0)
        score = min(tl_score, br_score)
        # the original size is preferred: another scale has to be clearly better to win
        rank = score - 0.03 * abs(np.log2(s))
        if best is None or rank > best[0]:
            best = (rank, score, s, tl, br, tl_score, br_score)

    if best is None:
        return (0, 0), (PT_WIDTH, PT_HEIGHT), 0.0, None
    _, score, s, tl, br, tl_score, br_score = best
    mm_tl = (tl[0] + round(MM_TL_OFFSET[0] * s), tl[1] + round(MM_TL_OFFSET[1] * s))
    mm_br = (
        max(mm_tl[0] + PT_WIDTH, br[0] - round(MM_BR_OFFSET[0] * s)),
        max(mm_tl[1] + PT_HEIGHT, br[1] - round(MM_BR_OFFSET[1] * s))
    )
    mm_tl, mm_br = _refine_edges(frame, tl, br, s, mm_tl, mm_br)
    return mm_tl, mm_br, score, (s, tl, br, tl_score, br_score)


def _same_map_name(a, b):
    """Two readings of a map's name that are the same map ("Passage 5" and "Passage 6" are not)."""
    import difflib
    import re
    if re.findall(r'\d+', a) != re.findall(r'\d+', b):
        return False
    return difflib.SequenceMatcher(None, a.lower(), b.lower()).ratio() >= 0.85


def title_region(info, mm_tl):
    """(x0, y0, x1, y1) of the strip that holds the map's name (above the picture), or None when the minimap is
    showing without it. INFO is the corner description _minimap_find returns."""
    if not info:
        return None
    s, tl, br, _, _ = info
    top = tl[1] + round(MM_TL_OFFSET[1] * s)             # where the picture starts when there is no name strip
    if mm_tl[1] - top < round(MM_TITLE_MIN * s):
        return None
    return tl[0] + round(4 * s), tl[1] + round(20 * s), br[0] - round(4 * s), mm_tl[1] - 3


def _minimap_bounds(frame):
    """(mm_tl, mm_br, min_score) of the minimap in FRAME. See _minimap_find."""
    mm_tl, mm_br, score, _ = _minimap_find(frame)
    return mm_tl, mm_br, score


# How far the corner scores may drop from what they were when the minimap was found, before it counts as
# "the minimap changed" (a different map has a different minimap size), and how often that is checked.
MM_SIZE_JITTER = 6                # px: a re-measured minimap this close in size is the same map
MM_CHECK_EVERY = 1.0
MM_CHECK_DROP = 0.07
MM_CHECK_FLOOR = 0.5
MM_CHECK_FAILS = 2              # in a row, so one odd frame (a tooltip, a flash) is not enough


def _corner_scores(frame, info):
    """Scores of the two window corners at the places where they were found (a tiny search, much cheaper
    than finding them again). If the minimap got bigger or smaller the bottom-right corner is no longer
    there and its score collapses."""
    s, tl, br, _, _ = info
    out = []
    tl_t, br_t = _scaled(MM_TL_TEMPLATE, s), _scaled(MM_BR_TEMPLATE, s)
    for tpl, x, y in ((tl_t, tl[0], tl[1]), (br_t, br[0] - br_t.shape[1], br[1] - br_t.shape[0])):
        h, w = tpl.shape[:2]
        x0, y0 = max(0, x - 3), max(0, y - 3)
        patch = frame[y0:y + h + 3, x0:x + w + 3]
        if patch.shape[0] < h or patch.shape[1] < w:
            out.append(0.0)
            continue
        if patch.ndim == 3:
            patch = cv2.cvtColor(patch, cv2.COLOR_BGRA2GRAY if patch.shape[2] == 4 else cv2.COLOR_BGR2GRAY)
        out.append(float(cv2.matchTemplate(patch, tpl, cv2.TM_CCOEFF_NORMED).max()))
    return out


def _live_path():
    """The line the GUI draws: always from the player's current position to where the bot is heading
    (the active rune, otherwise the current waypoint), so it follows the character."""
    pos = config.player_pos
    target = None
    try:
        bot = getattr(config, 'bot', None)
        if bot is not None and bot.rune_active:
            target = bot.rune_pos
        else:
            routine = getattr(config, 'routine', None)
            target = getattr(routine.sequence[routine.index], 'location', None)
    except Exception:
        target = None
    path = config.path
    if target is None:
        return path
    if path and len(path) > 2 and utils.distance(path[-1], target) < 0.02:
        return [pos] + list(path[1:])         # keep the real route's corners, start from the player
    return [pos, target]


def _scaled(template, s):
    """Returns TEMPLATE resized by the factor S (never smaller than 3x3)."""

    if s == 1.0:
        return template
    h, w = template.shape[:2]
    interp = cv2.INTER_AREA if s < 1 else cv2.INTER_LINEAR
    return cv2.resize(template, (max(3, round(w * s)), max(3, round(h * s))),
                      interpolation=interp)


# A private copy of user32 so the argument types set below cannot affect other modules
_u32 = ctypes.WinDLL('user32', use_last_error=True)
_EnumWindowsProc = ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)
_u32.EnumWindows.argtypes = [_EnumWindowsProc, wintypes.LPARAM]
_u32.IsWindowVisible.argtypes = [wintypes.HWND]
_u32.GetWindowTextLengthW.argtypes = [wintypes.HWND]
_u32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
_u32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]


def _find_game_window():
    """
    Finds the game window by title (case-insensitive). A title that is exactly one of
    GAME_WINDOW_TITLES wins over one that merely starts with it; ties go to the largest window.
    :return: The window handle, or 0 if there is no such window.
    """

    wanted = [t.lower() for t in GAME_WINDOW_TITLES]
    exact, prefix = [], []

    def visit(hwnd, _):
        try:
            if _u32.IsWindowVisible(hwnd):
                length = _u32.GetWindowTextLengthW(hwnd)
                if length:
                    buf = ctypes.create_unicode_buffer(length + 1)
                    _u32.GetWindowTextW(hwnd, buf, length + 1)
                    title = buf.value.strip().lower()
                    rect = wintypes.RECT()
                    _u32.GetWindowRect(hwnd, ctypes.byref(rect))
                    area = (rect.right - rect.left) * (rect.bottom - rect.top)
                    if title in wanted:
                        exact.append((area, hwnd))
                    elif any(title.startswith(w) for w in wanted):
                        prefix.append((area, hwnd))
        except Exception:
            pass
        return True

    _u32.EnumWindows(_EnumWindowsProc(visit), 0)
    for group in (exact, prefix):
        if group:
            return max(group)[1]
    return 0


class Capture:
    """
    A class that tracks player position and various in-game events. It constantly updates
    the config module with information regarding these events. It also annotates and
    displays the minimap in a pop-up window.
    """

    def __init__(self):
        """Initializes this Capture object's main thread."""

        config.capture = self

        self.frame = None
        self.minimap = {}
        self.minimap_ratio = 1
        self.minimap_sample = None
        self.title_box = None            # where the map name is in the frame (see title_strip)
        self.sct = None
        self.window = {
            'left': 0,
            'top': 0,
            'width': 1366,
            'height': 768
        }

        self.ready = False
        self.status = 'Starting...'            # what the start-up window shows while it waits
        self.calibrated = False
        self.stable_since = None               # when the minimap was found and has been checking out fine since
        self.search_rect = None                # the part of the screen where the minimap corners are looked for
        self._suspect = False                  # the corners did not check out on the last look
        if getattr(config, 'rune_cooldown', None) is None:
            config.rune_cooldown = RuneCooldown()      # watches the rune cooldown icon in the buff bar
        self.thread = threading.Thread(target=self._main)
        self.thread.daemon = True
        # Reuse a single buffer for screenshots to avoid allocating 4+ MiB every ~1 ms (ArrayMemoryError).
        self._frame_buffer = None
        self._gc_counter = 0  # Counter for periodic garbage collection

    def trusted(self, age=3.0):
        """True when the minimap has been found, still checks out, and has been that way for AGE seconds. Alerts that
        read the minimap (other players, NPCs) wait for this, so a crop that is wrong while the minimap is being
        measured again can never trigger them."""
        since = self.stable_since
        return bool(self.calibrated and not self._suspect and since is not None and time.time() - since >= age)

    def start(self):
        """Starts this Capture's thread."""

        print('\n[~] Started video capture')
        self.thread.start()

    def _main(self):
        """Constantly monitors the player's position and in-game events."""

        mss.windows.CAPTUREBLT = 0
        while True:
            # Calibrate screen capture
            handle = _find_game_window()
            rect = wintypes.RECT()
            user32.GetWindowRect(handle, ctypes.pointer(rect))
            rect = (rect.left, rect.top, rect.right, rect.bottom)
            rect = tuple(max(0, x) for x in rect)

            use_monitor = (not handle
                           or rect[2] - rect[0] < MMT_WIDTH
                           or rect[3] - rect[1] < MMT_HEIGHT)
            if use_monitor:
                # Game window not found: look for the minimap on each monitor in turn
                with _new_mss() as monitor_sct:
                    monitors = monitor_sct.monitors[1:] or [monitor_sct.monitors[0]]
                idx = getattr(self, '_monitor_index', 0) % len(monitors)
                mon = monitors[idx]
                self.window['left'] = mon['left']
                self.window['top'] = mon['top']
                self.window['width'] = mon['width']
                self.window['height'] = mon['height']
                self.status = 'The game window was not found, so the whole screen is searched for the minimap.'
                if not getattr(self, '_warned_no_window', False):
                    print(f"\n[!] No window titled {' / '.join(GAME_WINDOW_TITLES)} found - "
                          f'searching all {len(monitors)} monitor(s) for the minimap instead')
                    self._warned_no_window = True
            else:
                if not getattr(self, '_announced_window', False):
                    print(f'\n[~] Found the game window at {rect[0]}, {rect[1]} '
                          f'({rect[2] - rect[0]}x{rect[3] - rect[1]})')
                    self._announced_window = True
                self.window['left'] = rect[0]
                self.window['top'] = rect[1]
                self.window['width'] = max(rect[2] - rect[0], MMT_WIDTH)
                self.window['height'] = max(rect[3] - rect[1], MMT_HEIGHT)

            # Calibrate by finding the top-left and bottom-right corners of the minimap
            with _new_mss() as self.sct:
                self.frame = self.screenshot()
            if self.frame is None:
                continue

            # Search only in the top-left of the frame (minimap is always there), but never
            # in an area smaller than the templates themselves.
            h_frame, w_frame = self.frame.shape[:2]
            if use_monitor:
                # The game may not fill the monitor, so search the whole screen
                roi_h, roi_w = h_frame, w_frame
            else:
                roi_h = min(h_frame, max(int(h_frame * 0.6), 220))      # room for the biggest minimaps
                roi_w = min(w_frame, max(int(w_frame * 0.5), 340))
            temp_frame = self.frame[0:roi_h, 0:roi_w]
            self.search_rect = (self.window['left'], self.window['top'],
                                self.window['left'] + roi_w, self.window['top'] + roi_h)
            if temp_frame.shape[0] < MMT_HEIGHT or temp_frame.shape[1] < MMT_WIDTH:
                print('\n[!] Capture area is too small - is the MapleStory window visible and '
                      "titled exactly 'MapleStory'? Retrying in 1 second")
                time.sleep(1)
                continue

            known = getattr(self, '_mm_scale', None)          # the game's size on screen does not change while it runs
            if known and getattr(self, '_lost_at', None) and time.time() - self._lost_at > 8:
                known = self._mm_scale = None                 # ... unless it was lost for a long time: look at every size
            mm_tl, mm_br, score, info = _minimap_find(temp_frame, (known,) if known else None)
            if use_monitor and score >= MM_MATCH_THRESHOLD and not _has_frame(temp_frame, mm_tl, mm_br):
                score = 0.0                  # rounded corners of some other window, not the minimap's frame
            if score >= MM_MATCH_THRESHOLD and info is not None and not _plausible(
                    (mm_br[0] - mm_tl[0], mm_br[1] - mm_tl[1]), info[0]):
                if not getattr(self, '_odd_announced', False):
                    self._odd_announced = True
                    print(f'\n[!] Found two corners {mm_br[0] - mm_tl[0]}x{mm_br[1] - mm_tl[1]} px apart, which is '
                          'not the size of a minimap (another window over the game?). Ignoring them and searching again')
                score = 0.0
            if score < MM_MATCH_THRESHOLD:
                self.stable_since = None
                # Save what MapleAI sees (once per screen position) so a failure can be inspected
                dumped = getattr(self, '_dumped', set())
                dump_key = (self.window['left'], self.window['top'])
                if dump_key not in dumped:
                    dumped.add(dump_key)
                    self._dumped = dumped
                    dump_path = f'debug_capture_{dump_key[0]}_{dump_key[1]}.png'
                    try:
                        small = temp_frame[0:540, 0:960]
                        cv2.imwrite(dump_path, cv2.cvtColor(small, cv2.COLOR_BGRA2BGR))
                        print(f'\n[~] Saved what MapleAI sees to {dump_path}')
                    except Exception as e:
                        print(f'\n[!] Could not save {dump_path}: {e}')
                if use_monitor and len(monitors) > 1:
                    # Not on this monitor - try the next one right away, pause after a full lap
                    self._monitor_index = idx + 1
                    self._monitor_misses = getattr(self, '_monitor_misses', 0) + 1
                    if self._monitor_misses % len(monitors):
                        continue
                if getattr(self, '_had_minimap', False):
                    if not getattr(self, '_lost_announced', False):
                        self._lost_announced = True
                        self._lost_at = time.time()
                        print('\n[~] The minimap is gone for the moment (a loading screen, or something is '
                              'covering it). Searching again until it is back')
                else:
                    self.status = (f'Looking for the minimap (best match {score:.2f}, needs '
                                   f'{MM_MATCH_THRESHOLD:.2f}). Is the game on a map, not the login screen?')
                    print('\n[!] Could not find the minimap (best corner match '
                          f'{score:.2f}, need {MM_MATCH_THRESHOLD:.2f}). Be logged in on a map '
                          '(not the login screen), and make sure nothing covers the top-left of '
                          'the game, including the MapleAI window. Retrying in 1 second')
                time.sleep(1)
                continue
            if use_monitor:
                self._monitor_index = idx
                self._monitor_misses = 0
                print(f'\n[~] Found the minimap on monitor {idx + 1}')

            size = (mm_br[0] - mm_tl[0], mm_br[1] - mm_tl[1])
            map_changed = False
            old_size = getattr(self, '_mm_size', None)
            if old_size != size:
                if old_size is not None or getattr(self, '_had_minimap', False):
                    # A different map has a clearly different minimap. A few pixels either way is only the corners
                    # being found a little differently (a tooltip, the cursor, a glow): the same map, so the points
                    # placed for it must stay.
                    if old_size is not None and abs(size[0] - old_size[0]) <= MM_SIZE_JITTER \
                            and abs(size[1] - old_size[1]) <= MM_SIZE_JITTER:
                        print(f'\n[~] Minimap measured again: {size[0]}x{size[1]} px (the same map, your points stay)')
                    else:
                        print(f'\n[~] Minimap found again: {size[0]}x{size[1]} px (the map changed it)')
                        map_changed = True
                else:
                    print(f'\n[~] Minimap found: {size[0]}x{size[1]} px')
                self._mm_size = size
            elif getattr(self, '_lost_announced', False):
                print('\n[~] Minimap is back')
                # It vanished and came back: after a loading screen (a couple of seconds) that is a new map, but a
                # window that covered it for a moment is not
                map_changed = time.time() - getattr(self, '_lost_at', 0) >= 2.0
            self._had_minimap, self._lost_announced = True, False
            if map_changed:
                try:
                    config.routine.minimap_changed()
                except Exception as e:
                    print(f'[!] Could not reset the points for the new map: {e}')
            self.minimap_ratio = (mm_br[0] - mm_tl[0]) / (mm_br[1] - mm_tl[1])
            self.minimap_sample = self.frame[mm_tl[1]:mm_br[1], mm_tl[0]:mm_br[0]]
            self.calibrated = True
            self.stable_since, self._suspect, self._odd_announced = time.time(), False, False
            self._mm_scale = info[0] if info else None
            self.title_box = title_region(info, mm_tl)       # where the map's name is (None: the minimap has no name strip)

            mm_region = {
                'left': self.window['left'] + mm_tl[0],
                'top': self.window['top'] + mm_tl[1],
                'width': mm_br[0] - mm_tl[0],
                'height': mm_br[1] - mm_tl[1],
            }
            baseline = (info[3], info[4]) if info else None
            next_check, check_fails = time.time() + MM_CHECK_EVERY, 0
            with _new_mss() as self.sct:
                self.fast = FastGrab(bool(prefs.get('fast_capture', True)))
                if self.fast.cam is not None:
                    window_box = {k: self.window[k] for k in ('left', 'top', 'width', 'height')}
                    if self.fast.verify(self.sct, (mm_region, window_box)):
                        print('[capture] Fast screen reads are on (the minimap is read about 20 times quicker)')
                else:
                    print(f'[capture] Fast screen reads are off: {self.fast.why}')
                next_full = 0.0
                cd_was = None      # was the rune cooldown showing at the last look? (None: not looked yet)
                scale_seen, rescan_at = None, 0.0
                spent, looks, perf_at = 0.0, 0, time.time() + PERF_EVERY
                full_t = small_t = 0.0
                fulls = smalls = 0
                next_look = time.perf_counter()
                while True:
                    if not self.calibrated:
                        break

                    running = bool(config.enabled)
                    now = time.time()
                    if now >= next_full:
                        # Whole game window (rune solver, alerts), then crop the minimap out of it
                        t_grab = time.perf_counter()
                        self.frame = self.screenshot()
                        if self.frame is None:
                            continue
                        full_t += time.perf_counter() - t_grab
                        fulls += 1
                        next_full = now + (FULL_FRAME_EVERY if running else FULL_FRAME_EVERY_IDLE)
                        try:
                            config.rune_cooldown.update(self.frame, min_interval=0.4)     # is the rune cooldown icon showing?
                            now_cd = bool(config.rune_cooldown.active)
                            if now_cd and cd_was is False and running \
                                    and time.time() - getattr(config, 'cooldown_sound_at', 0) > 4:
                                # The cooldown buff just appeared (a rune was taken, by us or any other way):
                                # same sound as the start notice, whatever caused it.
                                from src.common import sounds
                                config.cooldown_sound_at = time.time()
                                sounds.play('rune_cooldown', volume=0.8)
                                print('[~] Rune cooldown started.')
                            cd_was = now_cd
                        except Exception:
                            pass
                        self._watch_title()
                        if baseline and now >= next_check:
                            # Are the minimap's corners still where they were? A map with a different
                            # minimap size moves them: then it is found again from scratch.
                            next_check = now + MM_CHECK_EVERY
                            scores = _corner_scores(self.frame, info)
                            if any(sc < max(MM_CHECK_FLOOR, base - MM_CHECK_DROP) for sc, base in zip(scores, baseline)):
                                check_fails += 1
                                self._suspect = True
                                if check_fails >= MM_CHECK_FAILS:
                                    print('\n[~] The minimap changed (corner match '
                                          f'{scores[0]:.2f} / {scores[1]:.2f}), measuring it again')
                                    self.calibrated = False
                                    self.stable_since = None
                                    break
                            else:
                                check_fails = 0
                                self._suspect = False
                        # copy so the GUI thread does not hold a reference to the full frame
                        minimap = self.frame[mm_tl[1]:mm_br[1], mm_tl[0]:mm_br[0]].copy()
                    else:
                        # Only the minimap area: a small fraction of the pixels
                        t_grab = time.perf_counter()
                        minimap = self._grab_minimap(mm_region)
                        if minimap is None:
                            continue
                        small_t += time.perf_counter() - t_grab
                        smalls += 1

                    # Determine the player's position
                    # The marker's size does not change while the minimap stays the same, so after it has been found only
                    # that size is tried (a sixth of the work); every few seconds, or when it is lost, all sizes again
                    t0 = time.perf_counter()
                    known = scale_seen if (scale_seen and now < rescan_at) else None
                    seen = {}
                    player = utils.multi_match_multiscale(
                        minimap, PLAYER_TEMPLATE, threshold=PLAYER_MATCH_THRESHOLD,
                        scales=(known,) if known else PLAYER_MATCH_SCALES, info=seen)
                    if not player and known:
                        player = utils.multi_match_multiscale(
                            minimap, PLAYER_TEMPLATE, threshold=PLAYER_MATCH_THRESHOLD,
                            scales=PLAYER_MATCH_SCALES, info=seen)
                    if not player:
                        player = utils.find_yellow_marker(minimap, PT_WIDTH)     # e.g. cut off at the minimap's edge
                    if not known:
                        rescan_at = now + PLAYER_RESCAN_EVERY
                    scale_seen = seen.get('scale') if player else None
                    spent += time.perf_counter() - t0
                    looks += 1
                    if player:
                        config.player_pos = utils.convert_to_relative(player[0], minimap)

                    # Package display information to be polled by GUI
                    self.minimap = {
                        'minimap': minimap,
                        'time': time.time(),             # when this look was taken: Safety does not read an old one
                        'rune_active': config.bot.rune_active,
                        'rune_pos': config.bot.rune_pos,
                        'path': _live_path(),
                        'player_pos': config.player_pos
                    }

                    if not self.ready:
                        self.ready = True

                    # Periodic garbage collection (every ~7s) to help free memory when the system is
                    # under pressure. A full collection can pause for a moment, so it is not done often.
                    self._gc_counter += 1
                    if self._gc_counter >= 300:
                        gc.collect()
                        self._gc_counter = 0

                    if running and time.time() >= perf_at:
                        if looks:
                            print(f'[perf] {looks / PERF_EVERY:.0f} looks/s; character {spent / looks * 1000:.1f} ms, '
                                  f'whole-window grab {full_t / max(1, fulls) * 1000:.1f} ms ({fulls / PERF_EVERY:.1f}/s), '
                                  f'minimap grab {small_t / max(1, smalls) * 1000:.1f} ms ({smalls / PERF_EVERY:.0f}/s)')
                        spent, looks, perf_at = 0.0, 0, time.time() + PERF_EVERY
                        full_t = small_t = 0.0
                        fulls = smalls = 0
                    elif not running:
                        spent, looks, perf_at = 0.0, 0, time.time() + PERF_EVERY
                        full_t = small_t = 0.0
                        fulls = smalls = 0
                    # Paced to a fixed rhythm: the wait is what is left of the period after the grab, so the screen is
                    # read about 40 times a second (a sleep of the full period after every grab gave about 22).
                    self.fast.check(self.sct, mm_region)         # now and then: still the same picture as the usual way?
                    next_look += MINIMAP_EVERY if running else MINIMAP_EVERY_IDLE
                    wait = next_look - time.perf_counter()
                    if wait > 0:
                        time.sleep(wait)
                    else:
                        next_look = time.perf_counter()          # behind (a whole-window grab): no catching up

    def _grab_minimap(self, region):
        """Grabs only the minimap area. Returns a BGRA array like a crop of the full frame, or None."""
        fast = getattr(self, 'fast', None)
        if fast is not None and fast.cam is not None:
            img = fast.grab(region)
            if img is not None:
                return np.ascontiguousarray(img)
        try:
            shot = self.sct.grab(region)
            return np.frombuffer(shot.raw, dtype=np.uint8).reshape(shot.height, shot.width, 4).copy()
        except (mss.exception.ScreenShotError, MemoryError, ValueError):
            time.sleep(0.2)
            return None

    def _watch_title(self):
        """Reads the map's name from the name strip whenever the strip's picture changes (a new map), in a thread of
        its own because reading takes about a second, and puts it in config.map_name for the window and the logs."""
        strip = self.title_strip(self.frame)
        if strip is None or getattr(self, '_title_busy', False):
            return
        last = getattr(self, '_title_last', None)
        if last is not None and last.shape == strip.shape and float(cv2.absdiff(last, strip).mean()) <= 6.0:
            return
        self._title_last, self._title_busy = strip, True

        def read():
            try:
                from src.map import mapdb
                found = mapdb.read_title(strip)
                if found:
                    old = getattr(config, 'map_name', '') or ''
                    if old and not _same_map_name(old, found[1]):
                        # A new name: read it once more from a fresh picture (so a misread letter cannot wipe the zones
                        # in the middle of a run), then the zones of the old map are cleared at once
                        time.sleep(0.4)
                        again = self.title_strip(self.frame)
                        second = mapdb.read_title(again) if again is not None else None
                        if second and _same_map_name(found[1], second[1]):
                            config.routine.minimap_changed()
                        else:
                            return
                    config.map_name = found[1]
                    ids = mapdb.ids_for_name(found[1]) if mapdb.available() else []
                    config.map_id = ids[0] if len(ids) == 1 else getattr(config, 'map_id', '')
            except Exception:
                pass
            finally:
                self._title_busy = False
        threading.Thread(target=read, daemon=True).start()

    def title_strip(self, frame=None):
        """The strip of the minimap window that holds the map's name, cut from FRAME (the latest whole-window picture
        by default), or None when the minimap is showing without the name. Only for reading the name: the program
        itself only ever shows the minimap picture."""
        box = getattr(self, 'title_box', None)
        frame = self.frame if frame is None else frame
        if not box or frame is None:
            return None
        x0, y0, x1, y1 = box
        strip = frame[max(0, y0):y1, max(0, x0):x1]
        if strip.size == 0:
            return None
        return cv2.cvtColor(strip, cv2.COLOR_BGRA2BGR) if strip.ndim == 3 and strip.shape[2] == 4 else strip.copy()

    def get_minimap_and_title(self, frame):
        """(minimap picture, name strip or None) cut from a whole-window FRAME, found from scratch (see
        get_minimap_from_frame). (None, None) when the minimap is not found."""
        if frame is None or frame.size == 0:
            return None, None
        if frame.ndim == 3 and frame.shape[2] == 4:
            frame = cv2.cvtColor(frame, cv2.COLOR_BGRA2BGR)
        h, w = frame.shape[:2]
        if (MM_TL_TEMPLATE.shape[0] > h or MM_TL_TEMPLATE.shape[1] > w or
                MM_BR_TEMPLATE.shape[0] > h or MM_BR_TEMPLATE.shape[1] > w):
            return None, None
        mm_tl, mm_br, score, info = _minimap_find(frame)
        if score < MM_MATCH_THRESHOLD or mm_br[0] <= mm_tl[0] or mm_br[1] <= mm_tl[1]:
            return None, None
        if mm_tl[0] < 0 or mm_tl[1] < 0 or mm_br[0] > w or mm_br[1] > h:
            return None, None
        box = title_region(info, mm_tl)
        strip = frame[max(0, box[1]):box[3], max(0, box[0]):box[2]].copy() if box else None
        return frame[mm_tl[1]:mm_br[1], mm_tl[0]:mm_br[0]], strip

    def get_minimap_from_frame(self, frame):
        """
        Find the minimap by searching the entire frame for TL/BR corners (no ROI).
        Use this when the pre-cropped minimap might be wrong (e.g. for auto routine resolution).
        Converts BGRA (mss) to BGR so matching matches test_minimap_finder / cv2.imread.
        :param frame: Full game window image (e.g. self.frame), BGR or BGRA
        :return: Minimap crop as numpy array, or None if not found
        """
        if frame is None or frame.size == 0:
            return None
        # Normalise to BGR so matching is same as test script (saved frame loaded as BGR)
        if frame.ndim == 3 and frame.shape[2] == 4:
            frame = cv2.cvtColor(frame, cv2.COLOR_BGRA2BGR)
        h, w = frame.shape[:2]
        if (MM_TL_TEMPLATE.shape[0] > h or MM_TL_TEMPLATE.shape[1] > w or
                MM_BR_TEMPLATE.shape[0] > h or MM_BR_TEMPLATE.shape[1] > w):
            return None
        mm_tl, mm_br, score = _minimap_bounds(frame)
        if score < MM_MATCH_THRESHOLD:
            return None
        # Bounds check so we never return invalid crop
        if mm_br[0] <= mm_tl[0] or mm_br[1] <= mm_tl[1]:
            return None
        if mm_tl[0] < 0 or mm_tl[1] < 0 or mm_br[0] > w or mm_br[1] > h:
            return None
        return frame[mm_tl[1]:mm_br[1], mm_tl[0]:mm_br[0]]

    def screenshot(self, delay=1):
        fast = getattr(self, 'fast', None)
        if fast is not None and fast.cam is not None:
            img = fast.grab(self.window)
            if img is not None:
                if self._frame_buffer is None or self._frame_buffer.shape != img.shape:
                    self._frame_buffer = np.empty(img.shape, dtype=np.uint8)
                np.copyto(self._frame_buffer, img)
                return self._frame_buffer
        try:
            shot = self.sct.grab(self.window)
            h, w = shot.height, shot.width
            need_shape = (h, w, 4)
            if self._frame_buffer is None or self._frame_buffer.shape != need_shape:
                self._frame_buffer = np.empty(need_shape, dtype=np.uint8)
            np.copyto(
                self._frame_buffer,
                np.frombuffer(shot.raw, dtype=np.uint8).reshape(need_shape),
            )
            return self._frame_buffer
        except MemoryError:
            # mss allocates a bytearray inside grab(); when system is low on memory
            # that can fail. Force GC and pause, then retry so the loop can continue.
            print('\n[!] Capture: memory error in screenshot, forcing GC then retrying...')
            gc.collect()
            time.sleep(2)
            return None
        except mss.exception.ScreenShotError:
            print(f'\n[!] Error while taking screenshot, retrying in {delay} second'
                  + ('s' if delay != 1 else ''))
            time.sleep(delay)
