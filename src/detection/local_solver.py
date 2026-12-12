"""Local rune (arrow puzzle) solver. No internet or API needed.

The four rune arrows are bright, saturated shapes painted with a green -> yellow -> orange -> red
gradient, and the arrow points toward the RED end. So the solver:
  1. keeps only saturated pixels in the red-to-green hue range,
  2. picks the four arrow-sized blobs lying in a row, ordered left to right,
  3. for each blob, fits the direction in which the hue changes and points the other way
     (toward red) -> left / right / up / down.
"""

import itertools

import cv2
import numpy as np

# Pixels must be at least this saturated / bright to count as part of an arrow
MIN_SATURATION = 170
MIN_VALUE = 170

# Arrow blob size limits, measured on a 1080p-high frame (scaled with the frame height)
MIN_SIZE = 14
MAX_SIZE = 60
MIN_AREA = 120
# Each arrow blob must have at least this fraction of green and of red pixels
MIN_END_FRACTION = 0.08
# The four arrows are about the same size (the game pulses them, so allow up to this ratio)
MAX_AREA_RATIO = 3.0
# Minimum horizontal gap between neighbouring arrows' centres (1080p px)
MIN_GAP = 40
# The four arrows sit in one row: their vertical centres may differ by at most this much
MAX_ROW_SPREAD = 45
# The strip is searched for in this part of the frame (fractions of width / height)
SEARCH_X = (0.15, 0.85)
SEARCH_Y = (0.04, 0.50)


# The arrows are drawn over whatever is behind them (a pale ghost, a bright sky) and pulse, so on some maps they are
# less vivid than on others and a strict mask breaks them into pieces. The strict setting is tried first (fewest false
# arrows), then looser ones.
THRESHOLDS = ((170, 170), (135, 150), (105, 135))


def _arrow_mask(hsv, sat=MIN_SATURATION, val=MIN_VALUE):
    h, s, v = hsv[..., 0], hsv[..., 1], hsv[..., 2]
    hue_ok = (h <= 60) | (h >= 172)          # red .. orange .. yellow .. green
    m = (hue_ok & (s >= sat) & (v >= val)).astype(np.uint8)
    return cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8))   # join the pieces of a broken arrow


def _direction(hsv, region):
    """Direction an arrow points, from the hue gradient inside the boolean mask REGION."""
    ys, xs = np.nonzero(region)
    if len(xs) < 20:
        return None
    hue = hsv[..., 0][ys, xs].astype(np.float32)
    hue = np.where(hue > 90, hue - 180, hue)      # wrap red (172..180) next to 0
    xs = xs.astype(np.float32) - xs.mean()
    ys = ys.astype(np.float32) - ys.mean()
    hue = hue - hue.mean()
    # Least-squares slope of hue along x and along y (hue grows toward green)
    gx = float((xs * hue).sum() / max(1e-6, (xs * xs).sum()))
    gy = float((ys * hue).sum() / max(1e-6, (ys * ys).sum()))
    # The arrow points toward red = the direction in which hue falls
    dx, dy = -gx * float(xs.std()), -gy * float(ys.std())
    if abs(dx) >= abs(dy):
        return 'right' if dx > 0 else 'left'
    return 'down' if dy > 0 else 'up'


def solve(frame, debug=False):
    """
    Reads the four rune arrows from FRAME (BGR or BGRA, the full game frame).
    :return: A list like ['left', 'up', 'up', 'right'], or None if four arrows weren't found.
    """
    if frame is None or frame.ndim != 3:
        return None
    if frame.shape[2] == 4:
        frame = cv2.cvtColor(frame, cv2.COLOR_BGRA2BGR)
    fh, fw = frame.shape[:2]
    scale = fh / 1080.0
    x0, x1 = int(fw * SEARCH_X[0]), int(fw * SEARCH_X[1])
    y0, y1 = int(fh * SEARCH_Y[0]), int(fh * SEARCH_Y[1])
    roi = frame[y0:y1, x0:x1]
    hsv = cv2.cvtColor(roi, cv2.COLOR_BGR2HSV)
    for sat, val in THRESHOLDS:
        result = _read(hsv, scale, _arrow_mask(hsv, sat, val), debug)
        if result:
            return result
    return None


def _read(hsv, scale, mask, debug):
    n, labels, stats, cents = cv2.connectedComponentsWithStats(mask, connectivity=8)
    hue = hsv[..., 0]
    blobs = []
    for i in range(1, n):
        x, y, w, h, area = stats[i]
        if not (MIN_SIZE * scale <= w <= MAX_SIZE * scale and MIN_SIZE * scale <= h <= MAX_SIZE * scale
                and area >= MIN_AREA * scale * scale):
            continue
        # A rune arrow has both a green end and a red end; this rejects most other sprites
        blob_hue = hue[labels == i]
        green = np.mean((blob_hue >= 28) & (blob_hue <= 60))
        red = np.mean((blob_hue <= 20) | (blob_hue >= 172))      # orange counts: on a bright background the arrow may not reach red
        if green < MIN_END_FRACTION or red < MIN_END_FRACTION:
            continue
        blobs.append((cents[i][0], cents[i][1], i, area))
    if len(blobs) < 4:
        if debug:
            print(f'[local solver] only {len(blobs)} arrow-like blobs found')
        return None

    # The four arrows are the same size and sit in one row: pick the best-matching group of four
    best = None
    for group in itertools.combinations(sorted(blobs), 4):
        ys = [b[1] for b in group]
        areas = [b[3] for b in group]
        spread = max(ys) - min(ys)
        if spread > MAX_ROW_SPREAD * scale or max(areas) > MAX_AREA_RATIO * min(areas):
            continue
        xs = [b[0] for b in group]
        gaps = [xs[k + 1] - xs[k] for k in range(3)]
        if min(gaps) < MIN_GAP * scale:
            continue
        score = spread / scale + 40.0 * (max(areas) / min(areas) - 1.0) + (max(gaps) - min(gaps)) / scale * 0.1
        if best is None or score < best[0]:
            best = (score, group)
    if best is None:
        if debug:
            print('[local solver] no group of four matching arrows in a row')
        return None

    result = []
    for _, _, idx, _ in best[1]:
        d = _direction(hsv, labels == idx)
        if d is None:
            return None
        result.append(d)
    return result
