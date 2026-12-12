"""Reads the numbers MapleAI tracks off the game screen: meso, NX and experience %.

The Inventory window is found on screen by its two little icons (the gold meso coin and the NX "P"), so it can sit
anywhere on the right side of the game. The meso and NX lines are read from there. The experience % is read from the
center of the bottom of the game window.
Text is read by a small offline reader (rapidocr), loaded the first time. A number is only returned when it was read
the same way at two different sizes; otherwise it is None (unreadable), never a guess."""

import os
import re
import cv2

PILLS_TEMPLATE = os.path.join('assets', 'profit_pills.png')      # the meso coin and the NX "P" icons, stacked
MATCH_MIN = 0.80

# relative to the pills template's top-left corner (the template is 20 x 44 px)
MESO_NX_BOX = (-4, 50, 0, 206)                   # top, bottom, left, right of the picture handed to the text reader
EXP_BOX = (13, 0, -90, 90)                       # from the bottom of the window and its horizontal center

_engine = None
_failed = None          # the reason the text reader could not start, for the Profits page to show
_templates = {}
NUMBER = re.compile(r'^\d{1,3}(,\d{3})*$')


def _template(path):
    if path not in _templates:
        _templates[path] = cv2.imread(path)
    return _templates[path]


def _search(frame, template, minimum):
    """Where TEMPLATE is on the right side of the game window: its top-left (x, y) or None."""
    if template is None or frame is None:
        return None
    h, w = frame.shape[:2]
    x0, y0 = int(w * 0.55), int(h * 0.20)
    region = frame[y0:h, x0:w]
    if region.shape[2] == 4:
        region = cv2.cvtColor(region, cv2.COLOR_BGRA2BGR)
    if region.shape[0] < template.shape[0] or region.shape[1] < template.shape[1]:
        return None
    result = cv2.matchTemplate(region, template, cv2.TM_CCOEFF_NORMED)
    _, best, _, loc = cv2.minMaxLoc(result)
    return (loc[0] + x0, loc[1] + y0) if best >= minimum else None


def locate_inventory(frame):
    """The top-left of the Inventory window's meso/NX icons, or None when the window is not showing."""
    return _search(frame, _template(PILLS_TEMPLATE), MATCH_MIN)


def inventory_visible(frame):
    return locate_inventory(frame) is not None


def available():
    """True when the text reader can be used. Otherwise `why()` says what to install."""
    return _load() is not None


def why():
    return _failed


def _load():
    global _engine, _failed
    if _engine is not None:
        return _engine
    if _failed:
        return None
    try:
        from rapidocr_onnxruntime import RapidOCR
        _engine = RapidOCR()
    except Exception as e:
        _failed = ('The text reader is not installed. Run this once, then restart MapleAI:  '
                   f'pip install rapidocr-onnxruntime   ({type(e).__name__})')
    return _engine


def _text(engine, img):
    """The text the reader sees in one picture (a line), and how sure it is."""
    try:
        result, _ = engine(img, use_det=False, use_cls=False, use_rec=True)
    except Exception:
        return None, 0.0
    if not result:
        return None, 0.0
    first = result[0]
    if isinstance(first, (list, tuple)) and len(first) >= 2 and isinstance(first[0], str):
        return first[0], float(first[1])
    if isinstance(first, (list, tuple)) and len(first) >= 3:            # detection format: [box, text, score]
        return first[1], float(first[2])
    return None, 0.0


def parse_number(text, max_digits=13):
    """'4,510,102,829' -> 4510102829. None when it does not look like a number."""
    if not text:
        return None
    digits = re.sub(r'[^0-9]', '', text)
    if not digits or len(digits) > max_digits:
        return None
    return int(digits)


def parse_exp(text):
    """'1,094.501,212,948 [2.957%]' -> 2.957. None when there is no percentage."""
    if not text:
        return None
    m = re.search(r'(\d{1,3}(?:[.,]\d{1,3}))\s*%', text.replace(' ', ''))
    if not m:
        return None
    try:
        value = float(m.group(1).replace(',', '.'))
    except ValueError:
        return None
    return value if 0.0 <= value < 100.0 else None


def _bgr(img):
    return cv2.cvtColor(img, cv2.COLOR_BGRA2BGR) if img.shape[2] == 4 else img


def _lines(engine, img):
    """Every line of text the reader finds in IMG: [(text, confidence, vertical center)]."""
    try:
        result, _ = engine(img, use_det=True, use_cls=False, use_rec=True)
    except Exception:
        return []
    out = []
    for item in result or []:
        try:
            box, text, conf = item[0], item[1], float(item[2])
            out.append((text, conf, sum(p[1] for p in box) / 4.0))
        except Exception:
            continue
    return out


def _agree(values):
    """The value, if every read gave the same one; otherwise None."""
    values = [v for v in values]
    return values[0] if values and all(v is not None and v == values[0] for v in values) else None


def _money(text):
    if not text:
        return None
    text = text.replace(' ', '').replace('.', ',')
    return int(text.replace(',', '')) if NUMBER.match(text) and len(text) <= 17 else None


def _read_money(engine, frame, loc):
    """Meso and NX: both lines are in one picture, read at two sizes, and must agree."""
    px, py = loc
    top, bottom, left, right = MESO_NX_BOX
    h, w = frame.shape[:2]
    crop = _bgr(frame[max(0, py + top):min(h, py + bottom), px + left:min(w, px + right)])
    reads = {'meso': [], 'nx': []}
    for scale in (3, 4):
        img = cv2.resize(crop, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)
        got = {'meso': None, 'nx': None}
        for text, conf, y in _lines(engine, img):
            if conf < 0.6:
                continue
            y /= scale
            name = 'meso' if abs(y - (14 - top - 0)) < 12 and y < 26 - top else ('nx' if y >= 26 - top else None)
            if name and got[name] is None:
                got[name] = _money(text)
        for name in reads:
            reads[name].append(got[name])
    return {name: _agree(values) for name, values in reads.items()}


def _exp_channel(crop):
    """The experience text is white with a dark outline, but the bar behind it is yellow where it is filled. In color
    the yellow washes the text out and it is not read; yellow has almost no blue in it, so the darkest of the three
    colors at each pixel keeps the text bright against yellow, grey and dark alike."""
    return cv2.cvtColor(crop.min(axis=2), cv2.COLOR_GRAY2BGR)


def _read_exp_from(engine, crop):
    values = []
    for scale in (3, 4):
        img = cv2.copyMakeBorder(cv2.resize(crop, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC),
                                 12, 12, 12, 12, cv2.BORDER_REPLICATE)
        text, conf = _text(engine, img)
        values.append(parse_exp(text) if conf >= 0.5 else None)
    return _agree(values)


def _read_exp(engine, frame):
    top, bottom, left, right = EXP_BOX
    h, w = frame.shape[:2]
    crop = _bgr(frame[max(0, h - top):h - bottom or h, max(0, w // 2 + left):w // 2 + right])
    # First the version that ignores the bar's yellow fill, then the plain colors as a second chance.
    value = _read_exp_from(engine, _exp_channel(crop))
    if value is None:
        value = _read_exp_from(engine, crop)
    return value


def read_all(frame, only=None):
    """Reads each wanted value. Returns {'meso': int|None, 'nx': int|None, 'exp': float|None}. Everything
    in the Inventory window is None while that window is not showing."""
    names = only or ('meso', 'nx', 'exp')
    out = {name: None for name in names}
    engine = _load()
    if engine is None or frame is None:
        return out
    if 'meso' in names or 'nx' in names:
        loc = locate_inventory(frame)
        if loc is not None:
            money = _read_money(engine, frame, loc)
            for name in ('meso', 'nx'):
                if name in out:
                    out[name] = money[name]
    if 'exp' in names:
        out['exp'] = _read_exp(engine, frame)
    return out
