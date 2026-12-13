"""Two things that mean the character is no longer where MapleAI left it:
  * the revive window ("Click OK or use the Interact/Harvest key to revive") shows when the character dies;
  * an NPC marker (a green dot with a white rim) on the minimap that was not there when MapleAI started usually
    means the character was moved to another map (after dying, or teleported).
The Safety watch (src/modules/safety.py) uses both and decides what to do about them."""
import os

import cv2
import numpy as np

TOP_FILE = os.path.join('assets', 'revive_top.png')      # the gravestone and the two lines of text, grey
OK_FILE = os.path.join('assets', 'revive_ok.png')        # the green OK button, grey
OK_OFFSET = (150, 162)          # where the OK button sits from the top-left of the first picture
SCALES = (1.0, 0.9, 1.1)        # the window is drawn at a fixed size, so the first one nearly always matches
TOP_THRESHOLD = 0.80
OK_THRESHOLD = 0.70


class ReviveFinder:
    def __init__(self):
        self.top = cv2.imread(TOP_FILE, cv2.IMREAD_GRAYSCALE)
        self.ok = cv2.imread(OK_FILE, cv2.IMREAD_GRAYSCALE)
        self.scale = SCALES[0]              # the scale that worked last time is tried first

    @property
    def loaded(self):
        return self.top is not None and self.ok is not None

    @staticmethod
    def _match(roi, template, scale):
        t = template if scale == 1.0 else cv2.resize(template, None, fx=scale, fy=scale,
                                                     interpolation=cv2.INTER_AREA if scale < 1 else cv2.INTER_LINEAR)
        if roi.shape[0] < t.shape[0] or roi.shape[1] < t.shape[1]:
            return 0.0, (0, 0)
        _, score, _, loc = cv2.minMaxLoc(cv2.matchTemplate(roi, t, cv2.TM_CCOEFF_NORMED))
        return score, loc

    def found(self, frame):
        """True when the revive window is on the game FRAME (BGR or BGRA). It is drawn in the middle of the screen."""
        if frame is None or not self.loaded:
            return False
        h, w = frame.shape[:2]
        roi = frame[int(h * 0.08):int(h * 0.85), int(w * 0.15):int(w * 0.85)]
        roi = cv2.cvtColor(roi, cv2.COLOR_BGRA2GRAY if roi.shape[2] == 4 else cv2.COLOR_BGR2GRAY)
        self._looks = getattr(self, '_looks', 0) + 1
        order = [self.scale] + [s for s in SCALES if s != self.scale]
        if self._looks % 4:
            order = order[:1]               # the other sizes are only tried now and then, to keep this cheap
        for s in order:
            score, (x, y) = self._match(roi, self.top, s)
            if score < TOP_THRESHOLD:
                continue
            ex, ey = int(x + OK_OFFSET[0] * s), int(y + OK_OFFSET[1] * s)       # the button must be where it should be
            pad = 10
            sub = roi[max(0, ey - pad):ey + int(self.ok.shape[0] * s) + pad, max(0, ex - pad):ex + int(self.ok.shape[1] * s) + pad]
            ok_score, _ = self._match(sub, self.ok, s)
            if ok_score >= OK_THRESHOLD:
                self.scale = s
                return True
        return False


#################################
#          NPC markers          #
#################################
def _marks(minimap):
    """(green rings, cyan capsules) on MINIMAP as lists of (x, y) centres in minimap px. The green rings are portals;
    the cyan capsule (with a white rim) is what a quest NPC gets."""
    empty = ([], [])
    if minimap is None or minimap.size == 0 or minimap.ndim != 3:
        return empty
    hsv = cv2.cvtColor(np.ascontiguousarray(minimap[:, :, :3]), cv2.COLOR_BGR2HSV)
    white = (hsv[:, :, 1] < 80) & (hsv[:, :, 2] > 100)          # the rim can look grey on a dark map
    green = ((hsv[:, :, 0] >= 36) & (hsv[:, :, 0] <= 60) & (hsv[:, :, 1] >= 150) & (hsv[:, :, 2] >= 110)).astype(np.uint8)
    cyan = ((hsv[:, :, 0] >= 86) & (hsv[:, :, 0] <= 104) & (hsv[:, :, 1] >= 120) & (hsv[:, :, 2] >= 190)).astype(np.uint8)
    found = []
    for mask, max_w, max_h, lo, hi, min_h in ((green, 16, 16, 8, 120, 3), (cyan, 10, 14, 10, 90, 4)):
        n, labels, stats, centroids = cv2.connectedComponentsWithStats(mask, connectivity=8)
        out = []
        for i in range(1, n):
            x, y, w, h, area = stats[i]
            if not (3 <= w <= max_w and min_h <= h <= max_h and lo <= area <= hi) or area < 0.35 * w * h:
                continue
            x0, y0, x1, y1 = max(0, x - 3), max(0, y - 3), min(mask.shape[1], x + w + 3), min(mask.shape[0], y + h + 3)
            rim = white[y0:y1, x0:x1] & (labels[y0:y1, x0:x1] != i)
            if rim.sum() >= 0.15 * (w + h):                   # the white rim round the marker
                out.append((float(centroids[i][0]), float(centroids[i][1])))
        found.append(out)
    return found[0], found[1]


def find_portals(minimap):
    """Centres (x, y in minimap px) of the portals' green rings on MINIMAP."""
    return _marks(minimap)[0]


def count_npcs(minimap, ignore=()):
    """Number of green NPC markers on MINIMAP (the baseline the 'new marker' check compares with). The rings at the
    places in IGNORE (x, y in minimap px: the map's own portals, when the map is known) are not counted."""
    return sum(1 for x, y in _marks(minimap)[0]
               if not any(abs(x - px) <= 9 and abs(y - py) <= 16 for px, py in ignore))


def count_quest_npcs(minimap):
    """Number of light-blue quest NPC capsules on MINIMAP. None belong on a training map."""
    return len(_marks(minimap)[1])
