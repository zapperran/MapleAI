"""The game's own map data (made once on this PC with the MapleAI map exporter, kept in the map_data folder).

For a map it holds the real platforms ("footholds") and the minimap picture. With it the program can
  - recognise which map the live minimap is showing (by its picture, no reading of the map name needed), and
  - put the zones on the real platforms instead of guessing them from the minimap's pixels.

Nothing here is needed to run: when map_data is missing, or a map is not recognised, the older picture-based
methods are used as before.

Coordinates: a game coordinate (x, y) lands on the map's minimap picture at ((x + centerX) / 2^mag, (y + centerY) / 2^mag).
The live minimap is that picture, shifted by a pixel or two (the game's own border), which is measured on each match."""
import glob
import json
import os
import threading
import zipfile

import cv2
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DIR = os.path.join(ROOT, 'map_data')                       # the exporter's own folder: used first when it is there
PACKS = os.path.join(ROOT, 'assets', 'mapdata')              # the packed copy that is pushed with the program (*.zip)

SIZE_SLACK = 6                  # px: a picture this close in size to the live minimap is a candidate at scale 1
ASPECT_SLACK = 0.03             # ... or this close in shape, when the game has scaled a big minimap down
MAX_CANDIDATES = 300
PAD = 5                         # px added around a picture so the live minimap can be shifted over it
MIN_SCORE = 0.42                # a match must reach this (0-1) ...
MIN_MARGIN = 0.10               # ... and beat the next different map by this much
FEATURE_BLUR = 3.0              # structure = brightness minus its blur: platforms and walls, not the background wall
MIN_SURFACE_COLS = 4            # a floor shorter than this many minimap px is not a platform
RUN_BREAK_STEP = 2.0            # a floor's height may change this much between neighbouring columns ...
RUN_BREAK_DRIFT = 3.5           # ... and this much from where its piece began (a slope is cut into flat pieces)

_index = None
_pics = {}                      # id -> grey picture (a small cache; a match loads a hundred at most)
_records = {}


def _path(*parts):
    return os.path.join(DIR, *parts)


_packed = None                  # name inside the packs -> the zip that holds it
_pack_lock = threading.Lock()


def _pack_index():
    global _packed
    with _pack_lock:
        if _packed is None:
            _packed = {}
            for path in sorted(glob.glob(os.path.join(PACKS, '*.zip'))):
                try:
                    z = zipfile.ZipFile(path)
                except (OSError, zipfile.BadZipFile):
                    continue
                for name in z.namelist():
                    _packed[name] = z
    return _packed


def _read(rel):
    """The bytes of a map file ('index.json', 'maps/<id>.json', 'minimaps/<id>.png'): from the map_data folder when it is
    there, otherwise from the packed copy in assets/mapdata. None when neither has it."""
    path = _path(*rel.split('/'))
    if os.path.isfile(path):
        try:
            with open(path, 'rb') as f:
                return f.read()
        except OSError:
            return None
    z = _pack_index().get(rel)
    if z is None:
        return None
    try:
        with _pack_lock:                       # one reader at a time: the safety watch and the routine both look maps up
            return z.read(rel)
    except (KeyError, OSError, zipfile.BadZipFile):
        return None


def available():
    return os.path.isfile(_path('index.json')) or 'index.json' in _pack_index()


def _pic_size(mm):
    div = 2 ** int(mm.get('mag', 4))
    return -(-int(mm['w']) // div), -(-int(mm['h']) // div)


def _prune(data):
    """Keeps only the maps that have a minimap picture (the rest cannot be recognised or placed on) and deletes the
    files of the others. Done once; the index remembers it."""
    keep, drop = {}, []
    for k, v in data.get('maps', {}).items():
        mm = v.get('mm')
        if mm and mm.get('w', 0) > 0 and mm.get('h', 0) > 0 and v.get('img'):
            keep[k] = v
        else:
            drop.append(k)
    for k in drop:
        try:
            os.remove(_path('maps', f'{k}.json'))
        except OSError:
            pass
    data['maps'], data['pruned'] = keep, True
    try:
        with open(_path('index.json'), 'w', encoding='utf-8') as f:
            json.dump(data, f, separators=(',', ':'), ensure_ascii=False)
    except OSError:
        pass
    return data


def _load_index():
    global _index
    if _index is not None:
        return _index
    _index = {'ids': [], 'size': np.zeros((0, 2), np.int32), 'info': {}}
    try:
        raw = _read('index.json')
        data = json.loads(raw.decode('utf-8')) if raw else {}
        if not data.get('pruned') and os.path.isfile(_path('index.json')):
            data = _prune(data)                               # the exporter's folder: the maps without a picture go
        maps = data.get('maps', {})
        ids = list(maps)
        _index = {'ids': ids, 'size': np.array([_pic_size(maps[k]['mm']) for k in ids], np.int32).reshape(-1, 2),
                  'info': maps}
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        pass
    return _index


def _feature(gray):
    g = gray.astype(np.float32)
    return g - cv2.GaussianBlur(g, (0, 0), FEATURE_BLUR)


def _picture(map_id):
    """The exported minimap picture as grey levels on black (what the game shows where the picture is empty)."""
    if map_id in _pics:
        return _pics[map_id]
    raw = _read(f'minimaps/{map_id}.png')
    img = cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_UNCHANGED) if raw else None
    if img is None:
        return None
    if img.ndim == 3 and img.shape[2] == 4:
        gray = cv2.cvtColor(img[:, :, :3], cv2.COLOR_BGR2GRAY)
        gray = (gray.astype(np.uint16) * img[:, :, 3] // 255).astype(np.uint8)
    elif img.ndim == 3:
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    else:
        gray = img                                            # the packed copy is already grey on black
    if len(_pics) > 600:
        _pics.clear()
    _pics[map_id] = gray
    return gray


def _candidates(lw, lh, named=None):
    """[(map id, 1.0 when the picture is at the live minimap's own scale, 0.0 when the game scaled the live one down)].
    A small map is drawn inside a bigger minimap window (the game keeps a minimum width), so a picture narrower than the
    live minimap is a candidate too. NAMED (the ids of the maps called what the name strip says) narrows the choice."""
    idx = _load_index()
    size = idx['size']
    if not len(size):
        return []
    aspect = size[:, 0] / np.maximum(1, size[:, 1])
    want = lw / max(1.0, lh)
    shrunk = (np.abs(aspect - want) <= ASPECT_SLACK * want) & (size[:, 0] >= lw)      # the game only scales down
    inside = (size[:, 0] <= lw + SIZE_SLACK) & (size[:, 1] <= lh + SIZE_SLACK)       # fits in the live window as it is
    if named:
        rows = {i: n for n, i in enumerate(idx['ids'])}
        mine = [rows[i] for i in named if i in rows]
        out = [(idx['ids'][n], 1.0) for n in mine if inside[n]] + [(idx['ids'][n], 0.0) for n in mine if not inside[n] and shrunk[n]]
        if out:
            return out
    near = (np.abs(size[:, 0] - lw) <= SIZE_SLACK) & (np.abs(size[:, 1] - lh) <= SIZE_SLACK)
    padded = (size[:, 1] >= lh - SIZE_SLACK) & (size[:, 1] <= lh + SIZE_SLACK) & (size[:, 0] < lw - SIZE_SLACK) \
        & (size[:, 0] >= lw * 0.6)
    found = np.flatnonzero(near)
    wide = np.flatnonzero(padded)
    if len(found) or len(wide):
        wide = wide[np.argsort(-size[wide, 0])]
        return [(idx['ids'][i], 1.0) for i in list(found[:MAX_CANDIDATES]) + list(wide[:MAX_CANDIDATES])]
    found = np.flatnonzero(shrunk)
    order = found[np.argsort(np.abs(size[found, 0] - lw))][:MAX_CANDIDATES]
    return [(idx['ids'][i], 0.0) for i in order]


def _match(pic, scaled, live_feat):
    """(score, (dx, dy)) of the live minimap over a picture: dx, dy is where the live minimap's corner lies on the
    picture (before any scaling)."""
    lh, lw = live_feat.shape
    if scaled:
        pic = cv2.resize(pic, (lw, lh), interpolation=cv2.INTER_AREA)
    ph, pw = pic.shape
    pad = PAD + max(0, lw - pw, lh - ph)          # a small map sits inside a bigger minimap window: room for its margins
    canvas = np.zeros((max(ph, lh) + 2 * pad, max(pw, lw) + 2 * pad), np.uint8)
    canvas[pad:pad + ph, pad:pad + pw] = pic
    result = cv2.matchTemplate(_feature(canvas), live_feat, cv2.TM_CCOEFF_NORMED)
    _, score, _, loc = cv2.minMaxLoc(result)
    return float(score), (loc[0] - pad, loc[1] - pad)


_ocr = None
_names = None


def _name_index():
    """{lower-case map name: [ids]} for every map that has a minimap picture."""
    global _names
    if _names is None:
        _names = {}
        idx = _load_index()
        for k in idx['ids']:
            n = (idx['info'][k].get('n') or '').strip().lower()
            if n:
                _names.setdefault(n, []).append(k)
    return _names


def read_title(strip_bgr):
    """(area, map name) read from the minimap's name strip, e.g. ('Arteria', 'Bottom Deck Passage 6'), or None when
    it cannot be read (no OCR engine, nothing readable). Costs about a second: only done when the strip changed."""
    global _ocr
    if strip_bgr is None or strip_bgr.size == 0:
        return None
    try:
        if _ocr is None:
            from rapidocr_onnxruntime import RapidOCR
            _ocr = RapidOCR()
        big = cv2.resize(strip_bgr, None, fx=3, fy=3, interpolation=cv2.INTER_CUBIC)
        found, _ = _ocr(big)
    except Exception:
        return None
    lines = sorted(((box[0][1], text.strip()) for box, text, conf in (found or []) if text.strip() and float(conf) >= 0.5))
    if not lines:
        return None
    return (lines[0][1] if len(lines) > 1 else ''), lines[-1][1]


def ids_for_name(name):
    """The ids of the maps called NAME (a close spelling counts: the text was read from a small picture)."""
    import difflib
    names = _name_index()
    key = (name or '').strip().lower()
    if not key:
        return []
    if key in names:
        return list(names[key])
    close = difflib.get_close_matches(key, list(names), n=1, cutoff=0.88)
    return list(names[close[0]]) if close else []


def identify(live_bgr, title=None):
    """Which map is the live minimap showing?  TITLE is the (area, map name) read from the minimap's name strip when it
    is showing: the name narrows the choice to the maps called that, and the picture then only has to agree.
    Returns {'id', 'name', 'score', 'off', 'sx', 'sy'} or None.
    'off' is where the live minimap's corner lies on the exported picture and sx, sy how much bigger the live one is
    than the picture (1.0 unless the game scaled a big map down)."""
    if live_bgr is None or live_bgr.size == 0:
        return None
    gray = cv2.cvtColor(live_bgr[:, :, :3], cv2.COLOR_BGR2GRAY) if live_bgr.ndim == 3 else live_bgr
    lh, lw = gray.shape
    live_feat = _feature(gray)
    idx = _load_index()
    scored = []
    named = set(ids_for_name(title[1])) if title else set()      # the map name, when it could be read
    candidates = _candidates(lw, lh, named)
    for map_id, exact in candidates:
        pic = _picture(map_id)
        if pic is None:
            continue
        score, off = _match(pic, not exact, live_feat)
        scored.append((score, map_id, off))
    if not scored:
        return None
    scored.sort(reverse=True)
    best = scored[0]
    info = idx['info'][best[1]]
    if best[0] < (MIN_SCORE * 0.7 if named and best[1] in named else MIN_SCORE):
        return None
    for other in ([] if named and best[1] in named else scored[1:]):
        o = idx['info'][other[1]]
        twin = o['mm'] == info['mm'] and o['fh'] == info['fh']       # the same map under another id: either is right
        if not twin:
            if best[0] - other[0] < MIN_MARGIN:
                return None
            break
    pw, ph = _pic_size(info['mm'])
    exact = pw <= lw + SIZE_SLACK and ph <= lh + SIZE_SLACK            # as drawn, or sitting inside a bigger window
    sx, sy = (1.0, 1.0) if exact else (lw / pw, lh / ph)
    return {'id': best[1], 'name': info.get('n') or best[1], 'score': best[0], 'off': best[2], 'sx': sx, 'sy': sy,
            'size': (lw, lh)}


def record(map_id):
    if map_id not in _records:
        raw = _read(f'maps/{map_id}.json')
        try:
            _records[map_id] = json.loads(raw.decode('utf-8')) if raw else None
        except ValueError:
            _records[map_id] = None
    return _records[map_id]


def surfaces(rec, hit):
    """The map's floors as the zone finder wants them, in live-minimap pixels:
    [{'x0', 'x1', 'top', 'cols'}], highest first. A floor is a foothold that runs left to right (the others are the
    undersides of floors and walls)."""
    mm = rec['minimap']
    div = 2.0 ** int(mm.get('mag', 4))
    lw, lh = hit['size']
    dx, dy = hit['off']
    sx, sy = hit['sx'], hit['sy']

    def to_live(x, y):
        return ((x + mm['cx']) / div) * sx - dx, ((y + mm['cy']) / div) * sy - dy

    floors = [f for f in rec['fh'] if f[2] > f[0]]
    parent = {f[6]: f[6] for f in floors}

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for f in floors:                                 # footholds that continue each other make one chain (one platform)
        for other in (f[7], f[8]):
            if other in parent:
                parent[find(f[6])] = find(other)
    groups = {}
    for x1, y1, x2, y2, _layer, _platform, fid, _prev, _next in floors:
        ax, ay = to_live(x1, y1)
        bx, by = to_live(x2, y2)
        if bx < 0 or ax > lw - 1:
            continue
        cols = groups.setdefault(find(fid), {})
        for c in range(max(0, int(round(ax))), min(lw - 1, int(round(bx))) + 1):
            t = 0.0 if bx == ax else (c - ax) / (bx - ax)
            y = ay + (by - ay) * min(1.0, max(0.0, t))
            if 0 <= y <= lh - 1:
                cols[c] = y
    out = []
    for cols in groups.values():
        run = []
        for c in sorted(cols):
            if run and (c - run[-1][0] > 2 or abs(cols[c] - run[-1][1]) > RUN_BREAK_STEP
                        or abs(cols[c] - run[0][1]) > RUN_BREAK_DRIFT):
                out += _piece(run)
                run = []
            run.append((c, cols[c]))
        out += _piece(run)
    return sorted(out, key=lambda p: p['top'])


def _piece(run):
    if len(run) < MIN_SURFACE_COLS:
        return []
    xs = [c for c, _ in run]
    return [{'x0': xs[0], 'x1': xs[-1], 'top': float(np.mean([y for _, y in run])), 'cols': xs}]


def waypoints(hit, player_y=None):
    """(waypoints, info) for an identified map, or None when its data cannot be used (the caller then falls back to
    the picture-based method)."""
    from src.map.waypoints_from_map import zones_from_surfaces
    rec = record(hit['id'])
    if not rec or not rec.get('minimap') or not rec.get('fh'):
        return None
    surf = surfaces(rec, hit)
    if len(surf) < 1:
        return None
    lw, lh = hit['size']
    found = zones_from_surfaces(surf, lw, lh, player_y, exact=True)
    return found


RUNE_BELOW_PX = 12.0            # the platform a rune stands on lies at most this far (minimap px) below its marker
RUNE_SIDE_PX = 2.0              # ... and its ends may be this far from the marker sideways


def stand_under(hit, rx, ry):
    """Where the character's marker sits when it stands on the platform a rune is on, from the map data: the platform
    just below the rune's marker. (rx, ry) is the rune's position on the minimap (0-1). Returns (x, y) in the same
    units (x unchanged, y the standing height) or None when no platform is under it."""
    from src.map.waypoints_from_map import SURFACE_STAND
    rec = record(hit['id'])
    if not rec or not rec.get('fh'):
        return None
    lw, lh = hit['size']
    x, y = rx * lw, ry * lh
    best = None
    for p in surfaces(rec, hit):
        if p['x0'] - RUNE_SIDE_PX <= x <= p['x1'] + RUNE_SIDE_PX and -1.0 <= p['top'] - y <= RUNE_BELOW_PX:
            if best is None or p['top'] < best['top']:
                best = p
    if best is None:
        return None
    return rx, max(0.02, min(0.98, (best['top'] - SURFACE_STAND) / lh))


STAND_TOL_PX = 6.0              # a marker this close (px) to the standing height of a platform is on it
DROP_MARGIN_PX = 2.0            # a drop is aimed at least this far in from the ends of the overlap


def _surfaces_of(hit):
    """The map's floors for this hit, worked out once and kept on the hit."""
    if '_surf' not in hit:
        rec = record(hit['id'])
        hit['_surf'] = surfaces(rec, hit) if rec and rec.get('fh') else []
    return hit['_surf']


def platform_at(hit, x, y):
    """The floor (as {'x0','x1','top'} in live-minimap px) the marker at (x, y) (0-1) stands on, or None."""
    from src.map.waypoints_from_map import SURFACE_STAND
    lw, lh = hit['size']
    px, py = x * lw, y * lh
    best, best_d = None, STAND_TOL_PX
    for p in _surfaces_of(hit):
        if p['x0'] - 2.0 <= px <= p['x1'] + 2.0:
            d = abs(p['top'] - SURFACE_STAND - py)
            if d <= best_d:
                best, best_d = p, d
    return best


def portal_marks(hit):
    """Where the map's visible portals are on the live minimap, [(x, y)] in px. Their green rings are on the minimap
    all the time (or hidden under the character's marker), so Safety must not take them for a new NPC."""
    rec = record(hit['id'])
    if not rec:
        return []
    mm = rec['minimap']
    div = 2.0 ** int(mm.get('mag', 4))
    dx, dy = hit['off']
    out = []
    for name, kind, x, y, target in rec.get('portals') or []:
        if kind == 2 and name != 'sp':
            out.append((((x + mm['cx']) / div) * hit['sx'] - dx, ((y + mm['cy']) / div) * hit['sy'] - dy))
    return out


def lift_stage(hit, player, target, max_rise):
    """A platform to Rope Lift onto first when TARGET is higher above the character than one lift reaches: a platform
    the character's own platform lies under (so it can stand beneath it), at most MAX_RISE (0-1) higher, that gets
    closest to the target (the one that leaves the shortest way over, then the nearest sideways). Returns the point
    (x, y) in 0-1 to aim at, or None when the map is not known or no such platform exists."""
    from src.map.waypoints_from_map import SURFACE_STAND
    lw, lh = hit['size']
    cur, goal = platform_at(hit, *player), platform_at(hit, *target)
    if cur is None:
        return None
    best, best_score = None, None
    for p in _surfaces_of(hit):
        if goal is not None and min(p['x1'], goal['x1']) - max(p['x0'], goal['x0']) < 6.0:
            continue                                   # the target platform must lie straight above it (the next lift)
        rise = (cur['top'] - p['top']) / lh
        if rise < 0.05 or rise > max_rise:
            continue                                   # not higher, or higher than one lift reaches
        lo, hi = max(cur['x0'], p['x0']), min(cur['x1'], p['x1'])
        if hi - lo < 6.0:
            continue                                   # the character cannot stand under it
        left = max(0.0, (p['top'] - SURFACE_STAND) / lh - target[1] - max_rise)      # the climb still left after it
        side = max(0.0, p['x0'] / lw - target[0], target[0] - p['x1'] / lw)
        score = left * 10 + side
        if best_score is None or score < best_score:
            want = min(max(target[0] * lw, lo + 3.0), hi - 3.0)
            best, best_score = ((want + 0.5) / lw, (p['top'] - SURFACE_STAND) / lh), score
    return best


def drop_x(hit, player, target):
    """Where to stand (0-1) to drop from the platform the player is on onto the one at TARGET: the middle of the stretch
    where one lies straight above the other, so Down + Jump cannot miss an edge. (x, info text); x is None when the two
    platforms do not overlap (a drop from here lands somewhere else) or one of them is not found."""
    lw, _ = hit['size']
    cur, low = platform_at(hit, *player), platform_at(hit, *target)
    if cur is None or low is None:
        return None, 'a platform was not found'
    if cur['top'] >= low['top'] - 3.0:
        return None, 'the target platform is not below the one the character is on'
    lo, hi = max(cur['x0'], low['x0']), min(cur['x1'], low['x1'])
    text = f"standing on x {cur['x0']:.0f}-{cur['x1']:.0f}, the platform below x {low['x0']:.0f}-{low['x1']:.0f}"
    if hi - lo < 2 * DROP_MARGIN_PX:
        return None, text + ': they do not overlap'
    want = target[0] * lw
    x = min(max(want, lo + DROP_MARGIN_PX), hi - DROP_MARGIN_PX)
    return (x + 0.5) / lw, text + f', dropping at x {x:.0f}'
