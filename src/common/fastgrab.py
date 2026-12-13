"""Faster screen reads through the graphics card's own copy of the desktop (the DXcam library).

A read of the minimap takes about 12 ms the usual way (mss) and well under 1 ms this way, and a whole-window read about
35 ms against a few. It is only used for the first (main) monitor and it checks itself: at start-up, and every 30
seconds, it compares what it reads with the usual way, and as soon as the two disagree it switches itself off for good
and everything goes back to the usual way. A tick box is not needed: put  "fast_capture": false  in
.settings/prefs.json to turn it off."""

import ctypes
import time

import numpy as np

CHECK_EVERY = 30.0          # seconds between the comparisons with the usual way
MAX_DIFF = 30.0             # average difference (0-255) above which the two pictures are not the same picture
_CAMERA = []                # the camera is made once for the whole run


def new_mss():
    """A new mss screen reader. Newer versions of mss renamed mss.mss to mss.MSS, and this works with both."""
    import mss
    return (getattr(mss, 'MSS', None) or mss.mss)()


def _diff(a, b):
    """Average difference between two BGRA pictures of the same size (colors only)."""
    if a is None or b is None or a.shape != b.shape:
        return 255.0
    return float(np.abs(a[:, :, :3].astype(np.int16) - b[:, :, :3].astype(np.int16)).mean())


def _as_array(shot):
    return np.frombuffer(shot.raw, dtype=np.uint8).reshape(shot.height, shot.width, 4)


class FastGrab:
    def __init__(self, enabled=True):
        self.cam = None
        self.why = ''
        self._none_in_a_row = 0
        self._bad_checks = 0
        self.next_check = time.time() + CHECK_EVERY
        if not enabled:
            self.why = 'turned off in .settings/prefs.json'
            return
        try:
            if not _CAMERA:
                import dxcam
                _CAMERA.append(dxcam.create(output_idx=0, output_color='BGRA'))
            self.cam = _CAMERA[0]
            self.size = (ctypes.windll.user32.GetSystemMetrics(0), ctypes.windll.user32.GetSystemMetrics(1))
        except Exception as e:
            self.cam = None
            self.why = f'DXcam is not available ({type(e).__name__}: {e})'

    def grab(self, region):
        """A BGRA picture of REGION (a dict with left, top, width, height on the screen), or None when this way
        cannot be used for it, in which case the caller reads it the usual way."""
        if self.cam is None:
            return None
        left, top, w, h = region['left'], region['top'], region['width'], region['height']
        if left < 0 or top < 0 or w <= 0 or h <= 0 or left + w > self.size[0] or top + h > self.size[1]:
            return None                      # not on the first monitor: only that one is read this way
        try:
            img = self.cam.grab(region=(left, top, left + w, top + h), new_frame_only=False)
        except Exception:
            img = None
        if img is None or img.shape != (h, w, 4):
            self._none_in_a_row += 1
            if self._none_in_a_row >= 20:
                self._stop('it stopped giving pictures')
            return None
        self._none_in_a_row = 0
        return img

    def _stop(self, why):
        self.cam = None
        self.why = why
        print(f'[capture] Fast screen reads switched off ({why}); using the usual way from now on')

    def verify(self, sct, regions):
        """At start-up: True when the fast way sees the same screen as the usual way in every one of REGIONS. The
        screen can change at that very moment (a new map loading), so a mismatch is tried again a few times and only
        counts when it keeps happening."""
        if self.cam is None:
            return False
        worst = 0.0
        for region in regions:
            best = 255.0
            for attempt in range(6):
                mine = self.grab(region)
                if mine is None:
                    time.sleep(0.05)                # the first picture can take a moment to arrive
                    continue
                best = min(best, _diff(mine, _as_array(sct.grab(region))))
                if best < MAX_DIFF:
                    break
                time.sleep(0.15)
            worst = max(worst, best)
        if worst >= MAX_DIFF:
            self._stop(f'its picture differs from the screen by {worst:.0f}')
            return False
        return True

    def check(self, sct, region):
        """Every CHECK_EVERY seconds: three disagreements in a row switch the fast way off."""
        if self.cam is None or time.time() < self.next_check:
            return
        self.next_check = time.time() + CHECK_EVERY
        mine = self.grab(region)
        if mine is None:
            return
        if _diff(mine, _as_array(sct.grab(region))) >= MAX_DIFF:
            self._bad_checks += 1
            if self._bad_checks >= 3:
                self._stop('its picture no longer matches the screen')
        else:
            self._bad_checks = 0
