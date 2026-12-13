"""
Waypoints from map images: platform-centroid logic (same as mark_platform_centers.py).
Used by auto routine to derive waypoints from the matched minimap PNG.

If waypoints appear shifted (e.g. 50px too low), the map image may have a border the
in-game minimap doesn't. Use crop_top/crop_bottom/crop_left/crop_right (pixels), or
generate corrected waypoints with graph_waypoints.py and save as *_waypoints.json.
"""
import json
import os
import re
import cv2
import numpy as np

try:
    import pytesseract
    _PYTESSERACT_IMPORTED = True
except ImportError:
    pytesseract = None
    _PYTESSERACT_IMPORTED = False

def load_map_image_for_match(path, background_bgr=(0, 0, 0)):
    """
    Load a map PNG and composite onto a solid background so transparent (checkered) areas
    match the game minimap's solid black. Game minimap has black background; assets often have alpha.
    """
    img = cv2.imread(path, cv2.IMREAD_UNCHANGED)
    if img is None:
        return None
    if img.ndim == 2:
        return img
    if img.ndim == 3 and img.shape[2] == 3:
        return img
    if img.ndim == 3 and img.shape[2] == 4:
        # Composite onto solid background: transparent -> background color
        b, g, r, a = cv2.split(img)
        a = a.astype(np.float32) / 255.0
        bg = np.array(background_bgr, dtype=np.float32)
        out = np.zeros_like(img[:, :, :3], dtype=np.float32)
        for c in range(3):
            out[:, :, c] = a * img[:, :, c].astype(np.float32) + (1 - a) * bg[c]
        return out.astype(np.uint8)
    return img


# Same constants as mark_platform_centers.py
BG_THRESHOLD = 15  # Increased from 5 to catch darker platforms
ERODE_SIZE = 2  # Reduced from 3 to preserve platform detection
MIN_PLATFORM_AREA = 30
MIN_ASPECT_RATIO = 2.0  # Platforms must be at least 2x wider than tall
PLATFORM_SHIFT_UP = 10  # Shift the lowest 3 waypoints up by this many pixels


def waypoints_from_map_image(
    img,
    crop_top=0,
    crop_bottom=0,
    crop_left=0,
    crop_right=0,
):
    """
    Compute platform centers from a map image (BGR or BGRA), return as relative (0-1) waypoints.
    Filters platforms by aspect ratio to exclude non-platform blobs.
    For the bottom-most platform, generates 3 waypoints at 1/4, 1/2, and 3/4 of its width.
    Only the lowest 3 waypoints (by y) are shifted up by PLATFORM_SHIFT_UP pixels.
    Coordinates are normalized by the content region after cropping (so crop compensates for
    borders that would otherwise shift points).
    :param img: numpy array (H, W, 3 or 4) from cv2.imread
    :param crop_top: pixels to exclude from top (use e.g. 50 if map has top border)
    :param crop_bottom: pixels to exclude from bottom
    :param crop_left: pixels to exclude from left
    :param crop_right: pixels to exclude from right
    :return: list of {"x": float, "y": float} in 0-1
    """
    if img is None:
        return []
    if img.ndim == 3 and img.shape[2] == 4:
        img = img[:, :, :3]
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    _, binary = cv2.threshold(gray, BG_THRESHOLD, 255, cv2.THRESH_BINARY)
    kernel = np.ones((ERODE_SIZE, ERODE_SIZE), np.uint8)
    eroded = cv2.erode(binary, kernel)
    num_labels, labels, stats, centroids = cv2.connectedComponentsWithStats(eroded)
    h_img, w_img = gray.shape[:2]
    
    # Content region after crop (same as game minimap if borders match)
    w_content = w_img - crop_left - crop_right
    h_content = h_img - crop_top - crop_bottom
    if w_content <= 0 or h_content <= 0:
        w_content, h_content = w_img, h_img
        crop_left = crop_right = crop_top = crop_bottom = 0
    
    # First pass: collect all valid platforms with aspect ratio filtering
    valid_platforms = []
    for i in range(1, num_labels):
        area = stats[i, cv2.CC_STAT_AREA]
        width = stats[i, cv2.CC_STAT_WIDTH]
        height = stats[i, cv2.CC_STAT_HEIGHT]
        x = stats[i, cv2.CC_STAT_LEFT]
        y = stats[i, cv2.CC_STAT_TOP]
        
        # Filter by area
        if area < MIN_PLATFORM_AREA:
            continue
        
        # Calculate aspect ratio and filter
        aspect_ratio = width / height if height > 0 else 0
        if aspect_ratio < MIN_ASPECT_RATIO:
            continue
        
        cx, cy = centroids[i]
        valid_platforms.append({
            'index': i,
            'cx': cx,
            'cy': cy,
            'x': x,
            'y': y,
            'width': width,
            'height': height,
            'area': area,
        })
    
    # Find the bottom-most platform (highest y-coordinate)
    bottom_platform_index = None
    if valid_platforms:
        bottom_platform = max(valid_platforms, key=lambda p: p['cy'])
        bottom_platform_index = bottom_platform['index']
    
    # Second pass: generate waypoints (unshifted); we'll shift only the lowest 3
    waypoints_raw = []
    for platform in valid_platforms:
        i = platform['index']
        cx = platform['cx']
        cy = platform['cy']
        x = platform['x']
        width = platform['width']
        
        if i == bottom_platform_index:
            # Bottom platform: 3 points at 1/4, 1/2, and 3/4 of width
            positions = [0.25, 0.5, 0.75]
            for pos_fraction in positions:
                px = x + width * pos_fraction
                py = cy
                waypoints_raw.append({
                    "px": px, "py": py,
                    "is_bottom_platform": True
                })
        else:
            # Regular platform: single center point
            px = cx
            py = cy
            waypoints_raw.append({
                "px": px, "py": py,
                "is_bottom_platform": False
            })
    
    # Find indices of the 3 waypoints with highest y (lowest on map); only those get shifted up
    indices_to_shift = sorted(
        range(len(waypoints_raw)),
        key=lambda idx: waypoints_raw[idx]["py"],
        reverse=True
    )[:3]
    for idx in indices_to_shift:
        waypoints_raw[idx]["py"] -= PLATFORM_SHIFT_UP
    
    # Normalize to 0-1 relative to content region (preserve original waypoint order)
    waypoints = []
    for w in waypoints_raw:
        x_rel = (w["px"] - crop_left) / w_content
        y_rel = (w["py"] - crop_top) / h_content
        waypoints.append({
            "x": round(x_rel, 4),
            "y": round(y_rel, 4),
            "is_bottom_platform": w["is_bottom_platform"]
        })
    return waypoints


# ---------------------------------------------------------------------------------------------
# Waypoints in the LIVE minimap's own coordinates
#
# The stored map pictures and the game's minimap are not the same space:
#   * the game draws the picture scaled to fit the minimap's height and centred sideways, so a
#     picture's 0-1 x/y are not the minimap's 0-1 x/y, and
#   * the player's marker sits a little above a platform when standing on it, not on its centre.
# Both are corrected here, so the points land where the marker really is when standing there.
# ---------------------------------------------------------------------------------------------

# How far above a platform's centre the player marker sits when standing on it (map-picture px).
# Measured from real runs: 7.2 px above the centre on a minimap drawn at 0.97x.
STAND_OFFSET = 7.5


def _platforms(img):
    """Platform blobs of a map picture (same filters as waypoints_from_map_image)."""
    if img is None:
        return []
    if img.ndim == 3 and img.shape[2] == 4:
        img = img[:, :, :3]
    gray = img if img.ndim == 2 else cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    _, binary = cv2.threshold(gray, BG_THRESHOLD, 255, cv2.THRESH_BINARY)
    eroded = cv2.erode(binary, np.ones((ERODE_SIZE, ERODE_SIZE), np.uint8))
    num, _, stats, centroids = cv2.connectedComponentsWithStats(eroded)
    found = []
    for i in range(1, num):
        area = stats[i, cv2.CC_STAT_AREA]
        width = stats[i, cv2.CC_STAT_WIDTH]
        height = stats[i, cv2.CC_STAT_HEIGHT]
        if area < MIN_PLATFORM_AREA or height <= 0 or width / height < MIN_ASPECT_RATIO:
            continue
        found.append({
            'cx': float(centroids[i][0]), 'cy': float(centroids[i][1]),
            'x': float(stats[i, cv2.CC_STAT_LEFT]), 'y': float(stats[i, cv2.CC_STAT_TOP]),
            'width': float(width), 'height': float(height),
        })
    return found


def _marker_mask(img):
    """Where the dots on a minimap are (the player, other players, a rune, the start mark) and their white rings: small
    compact blobs of strong colour or of white. They sit on the surface the character stands on and break it in two."""
    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
    sat, val = hsv[..., 1], hsv[..., 2]
    m = (((sat > 120) & (val > 120)) | ((val > 200) & (sat < 60))).astype(np.uint8)
    n, lab, st, _ = cv2.connectedComponentsWithStats(m)
    out = np.zeros_like(m)
    for i in range(1, n):
        w, h, a = st[i, 2], st[i, 3], st[i, 4]
        if 5 <= w <= 22 and 5 <= h <= 22 and a >= 14:
            out[lab == i] = 1
    return cv2.dilate(cv2.morphologyEx(out, cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8)), np.ones((5, 5), np.uint8))


SKY_FRAC = 0.15            # a surface this near the top of the minimap needs a second look (a beam, a cloud, the ceiling)


def _prepare(img):
    """The live minimap for the platform finder: (the dots painted over from their surroundings, the same brightened).
    A dim map (a night scene) is brightened so its platforms are as clear as on a bright one."""
    if img.ndim == 2:
        img = cv2.cvtColor(img, cv2.COLOR_GRAY2BGR)
    img = img[:, :, :3]
    mask = _marker_mask(img)
    clean = cv2.inpaint(img, mask * 255, 4, cv2.INPAINT_TELEA) if mask.any() else img
    top = float(np.percentile(cv2.cvtColor(clean, cv2.COLOR_BGR2GRAY), 99.0))
    k = min(4.0, max(1.0, 140.0 / max(top, 1.0)))
    bright = np.clip(clean.astype(np.float32) * k, 0, 255).astype(np.uint8) if k > 1.05 else clean
    return clean, bright


def _floor_line(bright):
    """The ground line of a live minimap, found on its own: in the lowest part of the picture, the row where the
    picture changes along most of the width (the floor runs almost from edge to edge, nothing else does). Returns
    (row, columns) or None when no row stands out."""
    gray = cv2.cvtColor(bright, cv2.COLOR_BGR2GRAY).astype(np.int16)
    h, w = gray.shape
    if h < 30 or w < 60:
        return None
    d = np.abs(gray[3:] - gray[:-3]) >= 14                 # d[y]: a change between row y and row y + 3
    share = d.mean(axis=1)
    lo = int(h * 0.7)
    rows = np.arange(lo, min(h - 4, d.shape[0]))
    if not len(rows):
        return None
    best = rows[int(np.argmax(share[rows]))]
    if share[best] < 0.6:
        return None
    first = best
    while first - 1 >= lo and share[first - 1] >= 0.75 * share[best] and best - first < 6:
        first -= 1
    row = first + 1                                        # the surface row, as the platform finder counts it
    cols = np.flatnonzero(d[max(0, first - 1):first + 3].any(axis=0)).tolist()
    return row, cols


def _same_platform(a, b):
    """Two finds of one platform: it overlaps and its top edge is at (nearly) the same height. A thick platform has a
    top edge and a lower edge a few pixels apart, so those count as one too."""
    ov = min(a['x1'], b['x1']) - max(a['x0'], b['x0'])
    return ov >= 0.6 * min(a['x1'] - a['x0'], b['x1'] - b['x0']) and abs(a['top'] - b['top']) <= 7


def _merge_surfaces(first, second, height):
    """All the surfaces of two finders, each platform once (the higher edge, which is the one you stand on, except at
    the very bottom, where the ground line is taken as it was found)."""
    merged = []
    for p in list(first) + list(second):
        twin = next((m for m in merged if _same_platform(m, p)), None)
        if twin is None:
            merged.append({'x0': p['x0'], 'x1': p['x1'], 'top': p['top'], 'cols': list(p['cols'])})
            continue
        if p['top'] < twin['top'] and twin['top'] < height * 0.8:
            twin['top'] = p['top']
        twin['x0'], twin['x1'] = min(twin['x0'], p['x0']), max(twin['x1'], p['x1'])
        twin['cols'] = sorted(set(twin['cols']) | set(p['cols']))
    return sorted(merged, key=lambda p: p['top'])


def _bar_colour(clean, p):
    """How colourful the platform strip under a surface is (mean saturation of its first rows)."""
    hsv = cv2.cvtColor(clean, cv2.COLOR_BGR2HSV)
    y = int(round(p['top']))
    cols = [c for c in p['cols'] if 0 <= c < clean.shape[1]] or list(range(p['x0'], p['x1'] + 1))
    return float(hsv[min(clean.shape[0] - 1, y + 1):min(clean.shape[0], y + 5)][:, cols][..., 1].mean())


def _drop_colourless(surf, plain, clean):
    """A surface only the brightened picture shows, in the upper part of the map, and far less colourful than the
    platforms the plain picture is sure of, is the edge of a grey beam or a pillar, not a platform."""
    allc = [_bar_colour(clean, p) for p in plain]
    if not allc:
        return surf
    sure = [_bar_colour(clean, p) for p in plain if p['top'] < clean.shape[0] * 0.8]      # the ground is far more colourful
    if len(sure) >= 3:
        floor_ref, factor = float(np.median(sure)), 0.5
    else:                                           # too little to compare with: only the clearly colourless go
        floor_ref, factor = float(max(allc)), 0.3
    keep = []
    for p in surf:
        weak = (p['top'] < clean.shape[0] * 0.5 and not any(_same_platform(p, q) for q in plain)
                and _bar_colour(clean, p) < factor * floor_ref)
        if not weak:
            keep.append(p)
    return keep


def _drop_echoes(surf, plain):
    """A surface only the brightened picture shows, a few pixels above a platform the plain picture is sure of, is the
    foliage or a sprite standing on that platform, not another platform."""
    keep = []
    for p in surf:
        if any(_same_platform(p, q) for q in plain):
            keep.append(p)
            continue
        width = p['x1'] - p['x0']
        echo = any(0 < q['top'] - p['top'] <= 12 and
                   min(p['x1'], q['x1']) - max(p['x0'], q['x0']) >= 0.5 * min(width, q['x1'] - q['x0']) for q in plain)
        if not echo:
            keep.append(p)
    return keep


def _drop_pale_sky(surf, clean):
    """A pale edge in the top fifth (a cloud, a light beam) whose colour is far weaker than the real platforms'."""
    h = clean.shape[0]
    low = max([p['top'] for p in surf] or [0])
    ref = [_bar_colour(clean, p) for p in surf if p['top'] >= h * 0.2 and p['top'] < low - 6]
    if len(ref) < 3:
        return surf
    med = float(np.median(ref))
    return [p for p in surf if p['top'] >= h * 0.2 or _bar_colour(clean, p) >= 0.7 * med]


def _colour_bars(img):
    """Thin warm-coloured bars (a wooden beam on a blue sky) that have too little brightness contrast for the edge finder:
    two or more rows in a row that are clearly redder than the rows above and below."""
    if img.ndim != 3:
        return []
    h, w = img.shape[:2]
    rb = img[..., 2].astype(np.int16) - img[..., 0].astype(np.int16)
    out = []
    for y in range(max(3, int(h * 0.15)), h - 8):
        here = rb[y:y + 2].min(0)
        above = rb[max(0, y - 4):y - 1].max(0)
        e = ((here >= 20) & (here - above >= 25)).astype(np.uint8)
        e = cv2.morphologyEx(e[None], cv2.MORPH_CLOSE, np.ones((1, 5), np.uint8))[0]
        for yy, a, b in _edge_runs(e[None], 36):
            if (b - a + 1) <= 70:
                out.append({'x0': a, 'x1': b, 'top': float(y), 'cols': list(range(a, b + 1))})
    return out


def _add_dim_pieces(surf, img, clean):
    """A short dim platform (a dark one under a tree) that only shows on the untouched picture: take it in when it
    does not lie on anything already found."""
    h, w = clean.shape[:2]
    try:
        raw = _surface_platforms(img) + _surface_platforms(img, weak=True)
    except Exception:
        return surf
    floor_top = max([p['top'] for p in surf] or [h])
    out = list(surf)
    try:
        raw = raw + _colour_bars(img)
    except Exception:
        pass
    for p in raw:
        wd = p['x1'] - p['x0'] + 1
        if wd > 60 or wd < 10 or p['top'] < h * 0.2 or p['top'] > floor_top - 12:
            continue
        if any(min(p['x1'], q['x1']) - max(p['x0'], q['x0']) > 0 and abs(p['top'] - q['top']) <= 9 for q in out):
            continue
        out.append(p)
    return out


def _find_surfaces(img):
    """The platforms of a live minimap, found on the brightened picture and on the plain one and merged. What lies in
    the top rows (a ceiling, a beam, a cloud) is only believed when the plain picture shows it too."""
    clean, bright = _prepare(img)
    h = clean.shape[0]
    plain = _surface_platforms(clean)
    found = _surface_platforms(bright) if bright is not clean else plain
    surf = _merge_surfaces(found, plain, h)
    if len(surf) < 3:                                    # a very dim map: try other ways of seeing it, keep the richest
        tries = [surf]
        tries.append(_surface_platforms(clean, boost=True))
        gray = cv2.cvtColor(clean, cv2.COLOR_BGR2GRAY)
        eq = cv2.createCLAHE(clipLimit=3.0, tileGridSize=(2, 4)).apply(gray)
        tries.append(_surface_platforms(cv2.cvtColor(eq, cv2.COLOR_GRAY2BGR)))
        surf = max(tries, key=len)
    surf = [p for p in surf if p['top'] >= h * SKY_FRAC or any(_same_platform(p, q) for q in plain)]
    surf = _drop_echoes(_drop_colourless(surf, plain, clean), plain)
    surf = _drop_pale_sky(surf, clean)
    surf = _add_dim_pieces(surf, img, clean)
    pass
    floor = _floor_line(bright)                            # the ground is always there: if the finders lost it, put it back
    if floor is not None:
        row, cols = floor
        if not any(abs(p['top'] - row) <= 4 and p['x1'] - p['x0'] >= 0.5 * clean.shape[1] for p in surf) \
                and not any(p['top'] > row + 4 for p in surf):
            surf.append({'x0': min(cols), 'x1': max(cols), 'top': float(row), 'cols': cols})
    return sorted(surf, key=lambda p: p['top'])


# ---- platforms of the LIVE minimap: where the surface really is ------------------------------------
# The blob method above works on clean map pictures. A live minimap is noisy (glow, mobs, rope), and a blob's
# centre then lands in empty air: points "float" above platforms or sit between two of them. So for the live
# minimap the platforms are found by their TOP SURFACE: a lit row of pixels right under dark ones. The point is
# put on the surface itself (the player's marker sits a few pixels above it) and nowhere else.
BOTTOM_BELOW_PX = 14          # the dot may be this many minimap px below the lowest surface line and still be on the ground
BOTTOM_NARROW_PX = 10         # within this far above the ground line the dot's own height is used for the ground zones
BOTTOM_WIDE_PX = 30           # ...and within this far (or this fraction of the minimap's height, if more) the character
BOTTOM_WIDE_FRAC = 0.30       # still counts as being on the bottom level, with the detected ground height used
SURFACE_STAND = 4.0         # live-minimap px from the surface up to the marker's centre when standing on it


def _edge_runs(edge, min_w):
    """Horizontal runs (row, x0, x1) of at least MIN_W set pixels in a 0/1 image."""
    out = []
    for y in range(edge.shape[0]):
        xs = np.flatnonzero(edge[y])
        if xs.size == 0:
            continue
        starts = np.concatenate(([xs[0]], xs[np.flatnonzero(np.diff(xs) > 1) + 1]))
        ends = np.concatenate((xs[np.flatnonzero(np.diff(xs) > 1)], [xs[-1]]))
        for a, b in zip(starts, ends):
            if b - a + 1 >= min_w:
                out.append([y, int(a), int(b)])
    return out


def _follow_surface(diff, h_img, w_img, sign, min_len):
    """Long, gently wavy surfaces (a bumpy ground strip) that a row-by-row search would break into pieces: look for
    5-row windows where most columns have an edge somewhere inside, and follow the surface through the window."""
    top, bot = int(h_img * 0.72), h_img - 5          # only the ground is followed like this
    if bot - top < 6:
        return []
    edge = ((diff * sign) >= 16)
    cover = np.array([edge[max(0, r - 2):r + 3].any(axis=0).sum() if top <= r < bot else 0 for r in range(h_img)])
    out, used = [], np.zeros(h_img, bool)
    for r in np.argsort(-cover):
        if cover[r] < 0.7 * w_img:
            break
        if used[max(0, r - 6):r + 7].any():
            continue
        used[r] = True
        win = edge[max(0, r - 2):r + 3]
        cols = win.any(axis=0).astype(np.uint8)[None, :]
        cols = cv2.morphologyEx(cols, cv2.MORPH_CLOSE, np.ones((1, 9), np.uint8))
        cols = cv2.morphologyEx(cols, cv2.MORPH_OPEN, np.ones((1, 9), np.uint8))[0]
        for y, a, b in _edge_runs(cols[None, :], min_len):
            sub = win[:, a:b + 1]
            have = sub.any(axis=0)
            if have.mean() < 0.7:
                continue
            first = sub[:, have].argmax(axis=0)
            strength = np.abs(diff[max(0, r - 2):r + 3, a:b + 1]).max(axis=0)
            if strength.mean() < 22:
                continue
            surf = int(max(0, r - 2) + np.median(first))
            if surf >= top:                                  # the surface itself must lie in the lower part
                out.append((surf, int(a), int(b), sign))
    return out


def _line_thickness(gray, y, a, b):
    """How many rows the bright (or dark) band around row Y is thick, over the columns A..B. A platform is a thin line
    (1-4 rows); a snowy treetop or a bit of cloud is a thick blob (6 or more)."""
    rows = range(max(0, y - 6), min(gray.shape[0], y + 10))
    prof = np.array([gray[r, a:b + 1].mean() for r in rows], np.float32)
    dev = np.abs(prof - np.median(prof))
    peak = float(dev.max())
    if peak < 1:
        return 99
    k = int(dev.argmax())
    lo = hi = k
    while lo > 0 and dev[lo - 1] >= 0.4 * peak:
        lo -= 1
    while hi < len(dev) - 1 and dev[hi + 1] >= 0.4 * peak:
        hi += 1
    return hi - lo + 1


def _surface_platforms(img, min_width=None, boost=False, weak=False):
    """Top surfaces of the platforms in a live minimap image: [{'x0', 'x1', 'top', 'cols'}] in the image's pixels
    ('cols' are the columns where the surface really is, so a gap between two pieces is not stood on).
    A platform is a long horizontal edge: its surface is lighter than what is above it (a lit platform on a dark
    map) or darker (a dark platform on a bright sky), so both are looked for. The two edges of a thin platform
    count as one, and short or weak edges (sprites, clouds, vegetation) are ignored."""
    if img is None:
        return []
    if img.ndim == 3 and img.shape[2] == 4:
        img = img[:, :, :3]
    gray = img if img.ndim == 2 else cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    if boost:                                          # a dim map (dark platforms on black): stretch the contrast first
        top = float(np.percentile(gray, 99.5))
        if 20 < top < 150:
            gray = np.clip(gray.astype(np.float32) * min(3.0, 190.0 / top), 0, 255).astype(np.uint8)
    h_img, w_img = gray.shape[:2]
    wide_w = min_width or max(24, int(w_img * 0.15))
    narrow_w = max(10, wide_w // 2)                      # short platforms count when their edge is very clear
    g = gray.astype(np.int16)
    up = np.zeros_like(g)
    up[2:] = g[:-2]
    down = np.zeros_like(g)
    down[:-1] = g[1:]
    diff = down - up                                   # > 0: lighter below, < 0: darker below

    found = []                                         # (row, x0, x1, sign, followed)
    for sign in (1, -1):
        e = ((diff * sign) >= (8 if weak else 14)).astype(np.uint8)
        e = cv2.morphologyEx(e, cv2.MORPH_CLOSE, np.ones((1, 5), np.uint8))     # bridge a mob or the marker
        e = cv2.morphologyEx(e, cv2.MORPH_OPEN, np.ones((1, 5), np.uint8))
        for y, a, b in _edge_runs(e, narrow_w):
            if y < max(3, int(h_img * 0.09)) or y > h_img - 5:       # nothing stands on the very top rows: ceiling, a beam up there
                continue
            d = diff[y, a:b + 1] * sign
            short = b - a + 1 < wide_w
            if not short:
                if weak:
                    if b - a + 1 < 36 or d.mean() < 10 or (d >= 8).mean() < 0.8:
                        continue
                elif d.mean() < 18 or (d >= 20).mean() < 0.55:          # a real platform edge is strong all along
                    continue
            elif weak or d.mean() < 34 or (d >= 20).mean() < 0.85:    # a short one has to be very clear
                continue
            elif _line_thickness(gray, y, a, b) >= 6:                 # ... and a thin line, not a treetop or a cloud
                continue
            found.append((y, a, b, sign, False, short))
        for y, a, b, sg in _follow_surface(diff, h_img, w_img, sign, max(33, int(w_img * 0.2))):
            found.append((y, a, b, sg, True, False))

    def overlap(r, s):
        return max(0, min(r[2], s[2]) - max(r[1], s[1])) / max(1, min(r[2] - r[1], s[2] - s[1]))

    drop, paired = set(), set()
    for i, r in enumerate(found):                       # a thin platform: the bottom edge is the opposite sign
        for j, s in enumerate(found):
            if i == j or s[3] != -r[3] or overlap(r, s) < 0.6:
                continue
            if r[4] or s[4]:                                # a followed strip pairs only with its own lower edge
                ok = r[4] and s[4] and 2 <= s[0] - r[0] <= max(4, int(h_img * 0.05))
            else:
                ok = 2 <= s[0] - r[0] <= 9
            if ok:
                drop.add(j)
                paired.add(i)

    def solid(r):
        """A thick platform: the rows under its surface stay the same (a cloud's soft edge keeps changing)."""
        y, a, b, sign = r[:4]
        rows = g[y + 2:min(h_img, y + 10), a:b + 1].astype(np.float32).mean(axis=1)
        if len(rows) < 6:
            return False
        above = g[max(0, y - 3):y - 1, a:b + 1].mean()
        return abs(rows - rows[0]).max() < 9 and (rows[0] - above) * sign >= 14

    def block(r):
        """The edge of a big even area, not of a platform: the ceiling above a lit wall, the rim of a cloud. A platform
        is thin (the picture changes again a few pixels under its surface); an even area stays the same for a long way."""
        y, a, b, sign = r[:4]
        if y > h_img * 0.2 or b - a + 1 < w_img * 0.3:   # only a wide edge up near the top of the map: a ceiling
            return False
        rows = g[y + 2:min(h_img, y + 2 + max(14, int(h_img * 0.2))), a:b + 1].astype(np.float32).mean(axis=1)
        if len(rows) < 12:
            return False
        return bool(abs(rows - rows[0]).max() < 12)

    kept = [r for i, r in enumerate(found) if i not in drop and (i in paired or (not r[5] and (r[4] or solid(r))))
            and (i in paired or r[4] or not block(r))]
    out = []
    for r in kept:
        n = r[2] - r[1]
        beaten = any(s is not r and abs(s[0] - r[0]) <= 4 and overlap(r, s) > 0.5
                     and ((s[2] - s[1]) > n or ((s[2] - s[1]) == n and s[0] < r[0])) for s in kept)
        if not beaten:
            y, a, b, sign = r[:4]
            lo, hi = max(0, y - 2), min(h_img, y + 3)
            raw = ((diff[lo:hi, a:b + 1] * sign) >= 14).any(axis=0)
            out.append({'x0': r[1], 'x1': r[2], 'top': float(r[0]), 'cols': (np.flatnonzero(raw) + a).tolist()})
    return sorted(out, key=lambda p: p['top'])


# How many zones a map gets at most, by the size of its minimap (width x height in px): small, medium, large.
MAX_ZONES = ((9000, 8), (16500, 10), (24000, 12), (float('inf'), 14))
ZONE_RADIUS = 11.0              # live-minimap px: the radius of the circle a zone covers
OVERLAP_FRAC = 0.72             # two zones closer than this share of a circle's width are the same place
MIN_GAIN = 6                    # a zone that would add fewer surface columns than this is not worth placing


def _zone_budget(w, h):
    for limit, n in MAX_ZONES:
        if w * h < limit:
            return n
    return MAX_ZONES[-1][1]


GROUND_BAND_PX = 9              # a surface this close above the ground line is part of the ground: the ground zones reach it


def _ground_band(surf, lowest):
    """Indexes of the surfaces that count as the ground: the lowest one, the pieces of it that a gap splits off, and
    rails or steps just above it (a ground circle is wider than that, so they need no zones of their own)."""
    return {i for i, p in enumerate(surf) if p is lowest or p['top'] >= lowest['top'] - GROUND_BAND_PX}


def _pick_zones(surf, lowest, budget):
    """Which (surface, column) pairs get a zone. Every platform has to be close to one, so: two or three on the ground
    (the ground and what hugs it count as one level), then one on every other platform, the widest first, each put
    where it crowds the other zones least, and then, if the budget allows, further zones where they cover the most
    surface that is still uncovered. A map with many platforms may go a little over the usual budget."""
    band = _ground_band(surf, lowest)
    level = [lowest['top'] if i in band else p['top'] for i, p in enumerate(surf)]      # the height a zone on it stands at
    cells = np.array([(x, level[i]) for i, p in enumerate(surf) for x in p['cols']], np.float32)   # one per surface column
    cands = [(i, x) for i, p in enumerate(surf) for x in p['cols'][::2]]                   # where a zone could stand
    if not len(cells) or not cands:
        return []
    cx = np.array([x for _, x in cands], np.float32)
    cy = np.array([level[i] for i, _ in cands], np.float32)
    # a zone covers the surface under it, and what lies at nearly the same height next to it, not the floors above
    covers = (np.abs(cx[:, None] - cells[None, :, 0]) <= ZONE_RADIUS - 1) & (np.abs(cy[:, None] - cells[None, :, 1]) <= 4)
    owner = np.array([i for i, _ in cands])
    left = np.ones(len(cells), bool)
    chosen = []

    def crowd(js):
        """For each candidate in JS: how far it is from the nearest zone placed so far (capped at two radii)."""
        if not chosen:
            return np.full(len(js), 2 * ZONE_RADIUS, np.float32)
        d = np.min([np.hypot(cx[js] - cx[c], cy[js] - cy[c]) for c in chosen], axis=0)
        return np.minimum(d, 2 * ZONE_RADIUS)

    def take(mask, centre=None, apart=0.0):
        gain = (covers & left[None, :]).sum(axis=1) * mask
        best = gain.max()
        if best < MIN_GAIN:
            return False
        ok = np.flatnonzero(gain >= 0.9 * best)
        if apart:                                      # an extra zone is only worth having clear of the others
            ok = ok[crowd(ok) >= apart]
            if not len(ok):
                return False
        room = crowd(ok)
        if centre is not None:                         # a platform: near its middle, but not on top of another zone
            score = room - 0.25 * np.abs(cx[ok] - centre)
        else:
            score = room
        k = ok[int(np.argmax(score))]
        chosen.append(int(k))
        left[covers[k]] = False
        return True

    wide = []                                      # the platforms that need a zone of their own (a lookalike beside one does not)
    for i in sorted((i for i in range(len(surf)) if i not in band and surf[i]['x1'] - surf[i]['x0'] >= 12),
                    key=lambda i: surf[i]['top']):
        if not any(abs(surf[j]['top'] - surf[i]['top']) <= 4 and
                   min(surf[i]['x1'], surf[j]['x1']) - max(surf[i]['x0'], surf[j]['x0']) > 0.5 * min(
                       surf[i]['x1'] - surf[i]['x0'], surf[j]['x1'] - surf[j]['x0']) for j in wide):
            wide.append(i)
    # The ground is where most time is spent, but not every few pixels of it needs a circle: three to five zones,
    # spread evenly over the columns it really has, a circle's width and a half apart at the least.
    gcols = sorted(x for i in band for x in surf[i]['cols'])
    span = (gcols[-1] - gcols[0]) if gcols else 0
    n_ground = int(min(5, max(3, round(span / 48.0)))) if gcols else 0
    budget = min(budget + 3, max(budget, len(wide) + n_ground))   # every platform gets its zone, even if that is a few over
    n_ground = min(n_ground, max(2, budget - len(wide)))          # two on the ground when the platforms need the room
    ground_cands = [k for k in range(len(cands)) if owner[k] in band]
    for q in range(n_ground):
        if not ground_cands:
            break
        target = gcols[0] + span * (q + 0.5) / n_ground
        k = min(ground_cands, key=lambda k: abs(cx[k] - target))
        if any(abs(cx[k] - cx[c]) < 1.5 * ZONE_RADIUS and abs(cy[k] - cy[c]) < 3 for c in chosen):
            continue
        chosen.append(int(k))
        left[covers[k]] = False
    for i in sorted((i for i in range(len(surf)) if i not in band), key=lambda i: -(surf[i]['x1'] - surf[i]['x0'])):
        if len(chosen) >= budget:
            break
        take(owner == i, centre=(surf[i]['x0'] + surf[i]['x1']) / 2)
    away = np.array([i not in band for i in owner])                 # further zones only on platforms, never piled up on the ground
    while len(chosen) < budget and take(away, apart=1.9 * ZONE_RADIUS):
        pass
    # two circles that overlap are one place to a viewer and almost one to the character: keep the one that covers
    # more surface (the ground zones always stay)
    kept = []
    for k in sorted(chosen, key=lambda k: (owner[k] not in band, -int(covers[k].sum()))):
        if owner[k] not in band and any(np.hypot(cx[k] - cx[c], cy[k] - cy[c]) < OVERLAP_FRAC * 2 * ZONE_RADIUS
                                        for c in kept):
            continue
        kept.append(k)
    return [cands[k] for k in kept]


def _ground_only(img, player_y):
    """When no platform can be found at all: a few zones spread along the ground, at the character's own height (or at a
    usual ground height), which is always better than points scattered on whatever the older method made of a dim map."""
    h, w = img.shape[:2]
    y = player_y if player_y is not None and 0.5 <= player_y <= 0.98 else 0.86
    out = [{'x': x, 'y': round(y, 4), 'is_bottom_platform': True} for x in (0.16, 0.38, 0.62, 0.84)]
    return out, {'anchored': player_y is not None, 'near': False, 'span': None}


SPLIT_GAP = 5                   # a gap this wide (px) in a platform's columns means two platforms, not one
SPLIT_MIN_RUN = 8               # ... and a piece shorter than this is too small to stand on


def _split_gaps(surf, band):
    """A 'platform' whose columns have gaps is really several platforms at nearly the same height (the edges of
    neighbouring ones were joined). Each piece becomes a platform of its own, so no zone is ever put in a gap
    between two of them. The ground (BAND) is left alone."""
    out = []
    for i, p in enumerate(surf):
        cols = sorted(p['cols'])
        if i in band or len(cols) < 2:
            out.append(p)
            continue
        runs, run = [], [cols[0]]
        for x in cols[1:]:
            if x - run[-1] > SPLIT_GAP:
                runs.append(run)
                run = []
            run.append(x)
        runs.append(run)
        if len(runs) == 1:
            out.append(p)
            continue
        for r in runs:
            if len(r) >= SPLIT_MIN_RUN:
                out.append({'x0': r[0], 'x1': r[-1], 'top': p['top'], 'cols': r})
    return sorted(out, key=lambda q: q['top'])


def _is_background_step(img, p):
    """A short piece high up on the map that is a one-sided step (a cloud's edge, the rim of a big shape), not a
    platform. A platform is a LINE: its row stands out from the rows above and below it in the same direction
    (lighter than both, or bluer than both). A step changes once: the surface row lies between the two sides, so
    there is nothing that stands out from both. Only short, high, clearly stepped pieces are dropped."""
    h, w = img.shape[:2]
    if img.ndim != 3:
        return False
    y, a, b = int(p['top']), p['x0'], p['x1']
    if y > h * 0.45 or (b - a + 1) >= w * 0.3 or y < 5 or y > h - 7:
        return False
    rows = img[:, a:b + 1].astype(np.float32)
    line = rows[y - 1:y + 2].mean(axis=(0, 1))                       # the surface itself (three rows)
    above = rows[y - 4:y - 2].mean(axis=(0, 1))
    below = rows[y + 3:y + 6].mean(axis=(0, 1))
    da, db = line - above, line - below
    stands_out = np.where(np.sign(da) == np.sign(db), np.minimum(np.abs(da), np.abs(db)), 0.0).sum()
    return stands_out < 3.0 and abs(float(above.mean() - below.mean())) >= 20.0


def _live_surface_waypoints(img, player_y):
    """Waypoints on the live minimap's platform surfaces (0-1 positions)."""
    surf = _find_surfaces(img)
    if len(surf) < 3:
        return None
    ah, aw = img.shape[:2]
    wide = [p for p in surf if p['x1'] - p['x0'] >= 0.4 * aw]
    lowest = max(wide or surf, key=lambda p: p['top'])   # the ground: the lowest long surface on the minimap (a short piece far down is a ledge)
    band0 = _ground_band(surf, lowest)
    surf = [p for i, p in enumerate(surf) if i in band0 or not _is_background_step(img, p)]
    band0 = _ground_band(surf, lowest)
    surf = _split_gaps(surf, band0)
    if len(surf) < 3:
        return None
    return zones_from_surfaces(surf, aw, ah, player_y, lowest=lowest)


def zones_from_surfaces(surf, aw, ah, player_y, lowest=None, exact=False):
    """Zones (0-1 positions on a minimap aw x ah px) for a list of surfaces. EXACT: the surfaces come from the game's own
    map data, so nothing has to be guessed about the ground (no 'believable ground' test, no feet-as-ground fix)."""
    if lowest is None:
        wide = [p for p in surf if p['x1'] - p['x0'] >= 0.4 * aw]
        lowest = max(wide or surf, key=lambda p: p['top'])
    scale_y = (lambda v: min(0.98, max(0.02, v / ah)))
    scale_x = (lambda v: (v + 0.5) / aw)
    if not exact and player_y is not None and player_y * ah > lowest['top'] + BOTTOM_BELOW_PX and player_y * ah < ah - 3:
        # The character stands well below the lowest surface found, so the real ground was missed (a dim map, a dot
        # on it). Nothing can be lower than the ground: the character's own feet are the ground line.
        feet = min(ah - 4.0, player_y * ah + SURFACE_STAND)
        lowest = {'x0': 0, 'x1': aw - 1, 'top': feet, 'cols': list(range(aw))}
        surf = surf + [lowest]
    if not exact and (lowest['top'] < ah * 0.62 or lowest['x1'] - lowest['x0'] < aw * 0.2):
        return None                          # no believable ground found
    stand = lowest['top'] - SURFACE_STAND
    # "On the bottom level" is generous: the yellow dot can sit a few pixels above or below the ground line the
    # picture shows (uneven ground, a ledge on it). Inside the narrow band the dot's own height is used for the
    # ground zones; higher up, but still in the lower part of the map, the detected ground height is used and
    # nothing is said. Only a character clearly up on another platform gets the warning.
    info = {'anchored': False, 'near': False,
            'span': (scale_y(stand - max(BOTTOM_WIDE_PX, BOTTOM_WIDE_FRAC * ah)), scale_y(lowest['top'] + BOTTOM_BELOW_PX))}
    bottom_y = scale_y(stand)
    if player_y is not None:
        if scale_y(stand - BOTTOM_NARROW_PX) <= player_y <= info['span'][1]:
            bottom_y, info['anchored'] = player_y, True
        elif info['span'][0] <= player_y <= info['span'][1]:
            info['near'] = True
    band = _ground_band(surf, lowest)
    out = []
    for i, x in _pick_zones(surf, lowest, _zone_budget(aw, ah)):
        p = surf[i]
        is_ground = i in band
        out.append({'x': round(scale_x(x), 4), 'y': round(bottom_y if is_ground else scale_y(p['top'] - SURFACE_STAND), 4),
                    'is_bottom_platform': is_ground})
    return out, info


def live_waypoints(img, live_w, live_h, player_y=None, same_space=False,
                   crop_top=0, crop_bottom=0, crop_left=0, crop_right=0):
    """
    Waypoints for a map picture, as 0-1 positions on the live minimap (live_w x live_h px).
    Zones: placed where the marker really stands (just above a surface) and only on columns where the surface
    really is. The ground gets three first; every other zone goes where it covers the most surface that is not
    covered yet, up to a budget that grows with the minimap's size. Their height on the ground is PLAYER_Y (where
    the player stood when the program started) when that is inside the platform, otherwise just above the surface.
    :param same_space: True when IMG is already the live minimap (no scaling/centring needed)
    :return: (waypoints, info) where info has 'anchored' (bool) and 'span' (lowest platform's
             vertical range, 0-1, or None)
    """
    if img is not None and (crop_top or crop_bottom or crop_left or crop_right):
        h0, w0 = img.shape[:2]
        img = img[crop_top:h0 - crop_bottom, crop_left:w0 - crop_right]
    if same_space and img is not None:
        try:
            found = _live_surface_waypoints(img, player_y)   # the live minimap: points sit on the real surface
        except Exception as e:                               # whatever happens, a run never starts without points
            print(f'[!] Auto routine: platform detection failed ({e}); placing the points along the ground.')
            found = None
        if found is None:
            found = _ground_only(img, player_y)               # never the blob method here: on a live minimap it is noise
        return found
    plats = _platforms(img)
    info = {'anchored': False, 'near': False, 'span': None}
    if not plats:
        return [], info
    ah, aw = img.shape[:2]
    if same_space:
        s, ox, oy, live_w, live_h = 1.0, 0.0, 0.0, aw, ah
    else:
        s = min(live_w / aw, live_h / ah)           # the game fits the picture to the minimap
        ox, oy = (live_w - aw * s) / 2, (live_h - ah * s) / 2
    scale_y = (lambda v: min(0.98, max(0.02, (oy + v * s) / live_h)))
    scale_x = (lambda v: (ox + v * s) / live_w)

    lowest = max(plats, key=lambda p: p['cy'])
    low_top = scale_y(lowest['y'] - STAND_OFFSET)
    low_bottom = scale_y(lowest['y'] + lowest['height'])
    info['span'] = (low_top, low_bottom)

    wide = max(BOTTOM_WIDE_PX, BOTTOM_WIDE_FRAC * live_h) / live_h
    if player_y is not None and low_top - 0.01 <= player_y <= low_bottom + BOTTOM_BELOW_PX / live_h:
        bottom_y, info['anchored'] = player_y, True
    else:
        bottom_y = scale_y(lowest['cy'] - 10)
        if player_y is not None and low_top - wide <= player_y <= low_bottom + BOTTOM_BELOW_PX / live_h:
            info['near'] = True

    out = []
    for p in plats:
        if p is lowest:
            for frac in (0.25, 0.5, 0.75):
                out.append({'x': round(scale_x(p['x'] + p['width'] * frac), 4),
                            'y': round(bottom_y, 4), 'is_bottom_platform': True})
        else:
            out.append({'x': round(scale_x(p['cx']), 4),
                        'y': round(scale_y(p['cy'] - STAND_OFFSET), 4),
                        'is_bottom_platform': False})
    return out, info


def live_waypoints_from_map_path(map_path, live_w, live_h, player_y=None):
    """Like waypoints_from_map_path, but in live-minimap coordinates (see live_waypoints).
    A hand-made *_waypoints.json next to the map still wins and is used as it is."""
    base, _ = os.path.splitext(map_path)
    json_path = base + "_waypoints.json"
    if os.path.exists(json_path):
        with open(json_path, "r") as f:
            return json.load(f), {'anchored': False, 'span': None}
    crop = {}
    crop_path = base + "_crop.json"
    if os.path.exists(crop_path):
        with open(crop_path, "r") as f:
            crop = json.load(f)
    img = load_map_image_for_match(map_path)
    if img is None:
        img = cv2.imread(map_path)
    if img is not None and img.ndim == 2:
        img = cv2.cvtColor(img, cv2.COLOR_GRAY2BGR)
    return live_waypoints(
        img, live_w, live_h, player_y,
        crop_top=crop.get("crop_top", 0), crop_bottom=crop.get("crop_bottom", 0),
        crop_left=crop.get("crop_left", 0), crop_right=crop.get("crop_right", 0),
    )


def waypoints_from_map_path(map_path):
    """
    Load map image from path and return waypoints. If a *_waypoints.json exists
    alongside the map (same base name), load that instead of recomputing.
    If a *_crop.json exists with e.g. {"crop_top": 50}, those pixels are excluded
    when computing waypoints (so borders don't shift points).
    :param map_path: path to map PNG
    :return: list of {"x": float, "y": float} in 0-1
    """
    base, _ = os.path.splitext(map_path)
    json_path = base + "_waypoints.json"
    if os.path.exists(json_path):
        with open(json_path, "r") as f:
            return json.load(f)
    crop = {}
    crop_path = base + "_crop.json"
    if os.path.exists(crop_path):
        with open(crop_path, "r") as f:
            crop = json.load(f)
    # Composite transparent PNGs onto black so platform detection matches game minimap
    img = load_map_image_for_match(map_path)
    if img is None:
        img = cv2.imread(map_path)
    if img is not None and img.ndim == 2:
        img = cv2.cvtColor(img, cv2.COLOR_GRAY2BGR)
    return waypoints_from_map_image(
        img,
        crop_top=crop.get("crop_top", 0),
        crop_bottom=crop.get("crop_bottom", 0),
        crop_left=crop.get("crop_left", 0),
        crop_right=crop.get("crop_right", 0),
    )


# OCR: region where map name appears (top 20% height, left 40% width)
_OCR_ROI_WIDTH_FRAC = 0.40
_OCR_ROI_HEIGHT_FRAC = 0.20
_OCR_MATCH_MIN_SCORE = 0.5  # minimum score to accept OCR match (word overlap / containment)
# Default Windows Tesseract path when not on PATH (fail gracefully if missing)
_TESSERACT_CMD_WINDOWS = r"C:\Program Files\Tesseract-OCR\tesseract.exe"


def _is_ocr_available():
    """True if pytesseract is installed and Tesseract executable is usable. Fails gracefully."""
    if not _PYTESSERACT_IMPORTED:
        return False
    try:
        if os.name == "nt" and os.path.isfile(_TESSERACT_CMD_WINDOWS):
            pytesseract.pytesseract.tesseract_cmd = _TESSERACT_CMD_WINDOWS
        pytesseract.get_tesseract_version()
        return True
    except Exception:
        return False


def _asset_filename_to_map_name(filename):
    """Map_Laboratory_Behind_Locked_Door_4.png -> Laboratory Behind Locked Door 4"""
    name = os.path.splitext(filename)[0]
    if name.lower().startswith("map_"):
        name = name[4:]
    return name.replace("_", " ").strip()


def _normalize_for_match(text):
    """Lowercase, collapse spaces, remove non-alphanumeric for fuzzy match."""
    if not text:
        return ""
    text = text.lower().strip()
    text = re.sub(r"[^a-z0-9\s]", "", text)
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def _read_text_from_roi_ocr(image, roi_rect):
    """Run OCR on cropped region (x, y, w, h). Returns extracted text or '' on failure."""
    try:
        x, y, w, h = roi_rect
        img = image[y : y + h, x : x + w]
        if img.size == 0:
            return ""
        if len(img.shape) == 3:
            img = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        return pytesseract.image_to_string(img).strip()
    except Exception:
        return ""


def _best_matching_asset_ocr(ocr_text, minimaps_dir):
    """
    Compare OCR text to each asset's derived map name; return (best_path, best_score).
    Returns (None, 0.0) if no OCR text or no assets.
    """
    norm_ocr = _normalize_for_match(ocr_text)
    if not norm_ocr or not os.path.isdir(minimaps_dir):
        return None, 0.0
    best_path = None
    best_score = 0.0
    for name in sorted(os.listdir(minimaps_dir)):
        if not name.lower().endswith(".png"):
            continue
        path = os.path.join(minimaps_dir, name)
        map_name = _asset_filename_to_map_name(name)
        norm_map = _normalize_for_match(map_name)
        if not norm_map:
            continue
        if norm_map in norm_ocr:
            score = 1.0
        elif norm_ocr in norm_map:
            score = 0.95
        else:
            ocr_words = set(norm_ocr.split())
            map_words = set(norm_map.split())
            if not map_words:
                continue
            overlap = len(ocr_words & map_words) / len(map_words)
            score = overlap if overlap >= 0.5 else overlap * 0.5
        if score > best_score:
            best_score = score
            best_path = path
    return best_path, best_score


def find_matching_map(game_minimap_or_frame, minimaps_dir, threshold=0.7, scales=(0.25, 0.35, 0.5, 0.7, 0.85, 1.0, 1.2)):
    """
    Find which map asset matches the game by reading the map name with OCR from the
    top-left area (20% height, 40% width) and matching to asset names. If Tesseract
    is not installed or the path is missing, returns None without raising.
    :param game_minimap_or_frame: BGR numpy array (full game frame; we use top-left ROI for OCR)
    :param minimaps_dir: path to folder containing map PNGs (e.g. assets/minimaps)
    :param threshold: unused (kept for API compatibility)
    :param scales: unused (kept for API compatibility)
    :return: path to first matching PNG, or None
    """
    if game_minimap_or_frame is None or game_minimap_or_frame.size == 0:
        return None
    h, w = game_minimap_or_frame.shape[:2]
    if min(h, w) < 50:
        return None
    if not os.path.isdir(minimaps_dir):
        return None
    if min(h, w) <= 400:
        return None  # Need full frame for OCR region
    if not _is_ocr_available():
        return None
    roi_w = int(w * _OCR_ROI_WIDTH_FRAC)
    roi_h = int(h * _OCR_ROI_HEIGHT_FRAC)
    roi_rect = (0, 0, roi_w, roi_h)
    ocr_text = _read_text_from_roi_ocr(game_minimap_or_frame, roi_rect)
    best_path, best_score = _best_matching_asset_ocr(ocr_text, minimaps_dir)
    if best_path is not None and best_score >= _OCR_MATCH_MIN_SCORE:
        return best_path
    return None
