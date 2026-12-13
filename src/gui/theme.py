"""The MapleAI look: pure black with deep-red ruby-crystal glass.

Everything visual lives here so colors and fonts can be changed in one place. Rounded glass shapes are
drawn with Pillow at 2x size and scaled down, which keeps the edges smooth. Only things that DO something
are drawn as buttons (see CrystalButton); labels and status lights are flat.
"""

import colorsys
import os
import sys
import tkinter as tk
from tkinter import ttk, font as tkfont
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageTk

# ---- palette -------------------------------------------------------------------------------------
# Every color in the window comes from the active theme (see THEMES below and apply_palette()).
# The values here are placeholders; apply_palette() fills them in when this file is loaded.
BG = CARD = INSET = BORDER = RIM = RUBY = RUBY_LIGHT = RUBY_DARK = TEXT = MUTED = '#000000'
WINE = TEXT               # (old name, kept so older code still works)
GREEN = '#2EAD6B'
GREEN_LIGHT = '#6EDDA0'
GREEN_DARK = '#1B7F4E'
AMBER = '#F0A020'
LOG_BG = LOG_FG = '#000000'
SURFACE = SURFACE_HI = SCROLL = FIELD = DEEP = MENU_BG = '#000000'      # raised / sunken extras
TIP_BG = TIP_HOVER = TIP_FG = TIP_BODY = '#000000'
ON_ACCENT = '#FFFFFF'     # text on a selected / accent-colored item
BTN_LABEL = '#FFFFFF'     # text on the headings
TITLE_SHADOW = '#000000'
LOG_WARN = LOG_GOOD = LOG_INFO = LOG_DIM = '#FFFFFF'
HIGHLIGHT = '#E0584C'     # what hover highlights lean toward
GLINT = '#E2544A'         # the color the glass reflections lean toward
GLOW = '#8C0816'          # the soft glow under bright buttons
FRAME = '#000000'         # the border Windows draws around the window
RAINBOW_RIM = False       # themes with a 'neon' list give every panel its own color (rim and title bubble)
NEON = []                 # those colors
TITLE_REDS = [('#000000',) * 3 for _ in range(5)]      # title bubbles: (top, bottom, rim) per panel
FONT = 'Trebuchet MS'     # the one font for all text (Tk falls back to a default if it is missing)
MONO = FONT               # the activity log uses it too
WEIGHT = 'bold'           # weight of ordinary text ('normal' for thinner text)
BTN_FONT = None           # the active theme's own font for buttons, tabs and titles (None: the normal one)
FONT_PX = None            # pixel fonts are drawn at whole multiples of this many pixels (None: scaled by FONT_SCALE)
FONT_SCALE = 1.0
HEADING = None            # (font file, scale, crisp) for the MapleAI title and the panel titles (None: Bubblegum Sans)

S = 2                     # supersampling for the glass images
STYLE = 'glass'           # the material of the active theme: 'glass' (the default) or one of the LOOKS below

# title bubbles: each panel gets its own shade of the theme's accent
TITLE_BY_NAME = {'Minimap': 0, 'Setup': 1, 'Live': 2, 'Attack speed': 3, 'Activity log': 4,
                 'Controls': 0, 'Keybindings': 1, 'Pets': 3, 'Item Buffs': 2}


ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
HEADING_FONT_FILE = os.path.join(ROOT, 'assets', 'fonts', 'BubblegumSans-Regular.ttf')
_pil_fonts = {}


def _heading_font(px):
    path = os.path.join(ROOT, 'assets', 'fonts', HEADING[0]) if HEADING else HEADING_FONT_FILE
    key = (path, px)
    if key not in _pil_fonts:
        try:
            _pil_fonts[key] = ImageFont.truetype(path, px)
        except Exception:                       # font file missing: callers fall back to the normal font
            _pil_fonts[key] = None
    return _pil_fonts[key]


def heading_image(text, size, fill, shadow=None):
    """TEXT drawn in the theme's heading font (Bubblegum Sans unless the theme has its own) as a Tk image
    (None if the font file is not there).

    The letters are drawn with PIL, not Tk, so the font needs no installing and looks the same everywhere. Pixel
    fonts are drawn at whole multiples of 8 pixels with no smoothing, so every dot stays sharp."""
    key = ('h', text, size, fill, shadow, HEADING)
    if key in _images:
        return _images[key]
    scale, crisp = (HEADING[1], HEADING[2]) if HEADING else (1.0, False)
    ss = 1 if crisp else 4
    px = size * scale
    if crisp:
        px = max(8, round(px / 8) * 8)
    font = _heading_font(int(px * ss))
    if font is None:
        return None
    left, top, right, bottom = font.getbbox(text)
    pad = 2 * ss
    w, h = right - left + 2 * pad, bottom - top + 2 * pad
    img = Image.new('RGBA', (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    if shadow:
        draw.text((pad - left + ss, pad - top + ss), text, font=font, fill=_rgb(shadow) + (255,))
    draw.text((pad - left, pad - top), text, font=font, fill=_rgb(fill) + (255,))
    if not crisp:
        img = img.resize((max(1, w // ss), max(1, h // ss)), Image.LANCZOS)
    photo = ImageTk.PhotoImage(img)
    _images[key] = photo
    return photo


def _rgb(hex_color):
    h = {'white': 'ffffff', 'black': '000000'}.get(hex_color, hex_color).lstrip('#')
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def _hex(rgb):
    return '#%02x%02x%02x' % tuple(max(0, min(255, int(v))) for v in rgb)


def mix(a, b, t):
    """Blend color A towards color B by T (0..1)."""
    ra, rb = _rgb(a), _rgb(b)
    return _hex([ra[i] + (rb[i] - ra[i]) * t for i in range(3)])


def tint(c, hue):
    """The same lightness as c, in another hue (0..1 around the color wheel); kept clearly colored but never garish."""
    r, g, b = (v / 255 for v in _rgb(c))
    _, l, sat = colorsys.rgb_to_hls(r, g, b)
    return _hex(tuple(round(v * 255) for v in colorsys.hls_to_rgb(hue, l, min(max(sat, 0.45), 0.75))))


def lighten(c, t=0.2):
    return mix(c, HIGHLIGHT, t)       # towards the theme's highlight color


def darken(c, t=0.2):
    return mix(c, '#000000', t)


# ---- glass images --------------------------------------------------------------------------------
_images = {}


def _edge(v, width):
    return np.clip(v / width, 0, 1)


def _ramp(n, lo=0.10, hi=0.90):
    x = np.linspace(0, 1, n)
    return np.clip(np.minimum((x - lo) / 0.18, (hi - x) / 0.18), 0, 1)


# The materials other than glass. radius: corner size of buttons; panel: corner size of panels; texture: a repeating
# pattern laid over the color (amp = how strong, on buttons; panels get a softer version); flat: one color, no
# gradient; dark: a dark fill with a bright edge; block: a hard shadow block to the bottom right; glow: a soft glow
# of the rim color; bevel95: a raised two-line bevel; stitch: a dashed seam inside the edge; border: the width of the
# edge line.
LOOKS = {
    # the retro looks
    'lcd': dict(radius=2, panel=3, flat=True, texture='dither', amp=14, sharp=True, block=True),       # Game Boy
    'nes': dict(radius=2, panel=2, flat=True, sharp=True, block=True, border=2.0),                     # NES menus
    'rpg': dict(radius=5, panel=8, border=2.0),                                                        # blue RPG window
    'neonpix': dict(radius=3, panel=6, flat=True, texture='scan', amp=22, glow=True, border=1.6),      # arcade cabinet
    'c64': dict(radius=0, panel=0, flat=True, texture='dither', amp=12, sharp=True, border=2.0),       # square, dithered
    'phosphor': dict(radius=4, panel=8, dark=True, texture='scan', amp=44, glow=True),                 # glowing CRT
    'win95': dict(radius=0, panel=0, flat=True, sharp=True, bevel95=True),                             # raised grey-era button
    'vboy': dict(radius=2, panel=4, dark=True, texture='vscan', amp=50, glow=True),                    # red LED lines
    'carbon': dict(radius=7, panel=14, texture='weave', amp=30),
    'brushed': dict(radius=7, panel=14, texture='brushed', amp=26),
    'leather': dict(radius=9, panel=16, texture='grain', amp=24, stitch=True),
    'denim': dict(radius=7, panel=14, texture='weave', amp=22, stitch=True),
    'comic': dict(radius=12, panel=22, texture='dots', amp=34, block=True),
    'hazard': dict(radius=4, panel=8, texture='stripes', amp=28),
}
_tiles = {}


def _tile(kind):
    """One repeating square of a texture, values from -1 to 1 (sizes are in supersampled pixels)."""
    if kind in _tiles:
        return _tiles[kind]
    T = 24 * S
    y, x = np.mgrid[0:T, 0:T]
    if kind == 'weave':                           # carbon fibre: a tiny checkerboard crossed by a fine diagonal
        check = np.where(((x // (2 * S)) + (y // (2 * S))) % 2 == 0, 1.0, -1.0)
        diag = np.where((x + y) % (2 * S) < S, 0.5, -0.5)
        tile = 0.7 * check + 0.3 * diag
    elif kind == 'grid':                          # drafting grid: a light line every 8 pixels
        tile = np.where((x % (8 * S) < S) | (y % (8 * S) < S), 1.0, -0.15)
    elif kind == 'dither':                        # a one-pixel checkerboard (LCD / old computer screens)
        tile = np.where(((x // S) + (y // S)) % 2 == 0, 1.0, -1.0)
    elif kind == 'vscan':                         # vertical lines (red LED displays)
        tile = np.where((x // S) % 2 == 1, -1.0, 0.3)
    elif kind == 'scan':                          # CRT: every other line darker
        tile = np.where((y // S) % 2 == 1, -1.0, 0.3)
    elif kind == 'dots':                          # halftone dots
        d = (x % (4 * S) - 2 * S) ** 2 + (y % (4 * S) - 2 * S) ** 2
        tile = np.where(d < (1.3 * S) ** 2, 0.9, -0.5)
    elif kind == 'bands':                         # gas-giant storm bands: wavy horizontal stripes with a fine ripple
        u = 2 * np.pi * x / T
        wave = np.sin(2 * np.pi * y / (T / 2) + 0.55 * np.sin(u))
        tile = 0.6 * wave + 0.4 * np.sin(2 * np.pi * y / T + 0.9 * np.sin(u) + 1.0)
    elif kind == 'cracks':                        # lightning: thin jagged cyan lines across dark plate
        zig = np.abs(((y // (3 * S)) % 6) - 3) * 1.0 * S
        pos = (x + zig * 1.5) % (12 * S)
        tile = np.where(np.abs(pos - 6 * S) < 0.8 * S, 1.0, -0.35)
    elif kind == 'circuit':                       # glowing circuit traces: right-angle lines with a node at each bend
        cx, cy = (x // (12 * S)), (y // (12 * S))
        gx, gy = x % (12 * S), y % (12 * S)
        horiz = (gy < S) & (gx < 12 * S) & (((cx + cy) % 3) != 1)
        vert = (gx < S) & (((cx * 2 + cy) % 3) == 0)
        node = (gx < 3 * S) & (gy < 3 * S) & (((cx + cy) % 3) == 0)
        tile = np.where(horiz | vert | node, 1.0, -0.4)
    elif kind == 'shatter':                       # cracked black stone: sparse crossing diagonal fractures
        a = ((x + 2 * y) % (22 * S)) < S
        b = ((2 * x - y + 7 * S) % (30 * S)) < S
        gate = ((x // (6 * S)) + (y // (6 * S))) % 3 != 0
        tile = np.where((a | b) & gate, 1.0, -0.3)
    elif kind == 'sparkle':                       # little four-point stars, every other cell shifted
        cx, cy = (x // (12 * S)), (y // (12 * S))
        dx = np.abs(x % (12 * S) - 6 * S)
        dy = np.abs(y % (12 * S) - 6 * S)
        star = ((dx < S) & (dy < 4 * S)) | ((dy < S) & (dx < 4 * S))
        tile = np.where(star & (((cx + cy) % 2) == 0), 1.0, -0.3)
    elif kind == 'clouds':                        # scroll-cloud swirls: rings and half rings, every other row shifted
        row = y // (12 * S)
        xs = (x + 6 * S * (row % 2)) % (12 * S)
        d = np.sqrt((xs - 6 * S) ** 2 + (y % (12 * S) - 6 * S) ** 2)
        ring = (np.abs(d - 4.5 * S) < 0.8 * S) | (np.abs(d - 2 * S) < 0.7 * S)
        tile = np.where(ring, 1.0, -0.3)
    elif kind == 'engrave':                       # engraved curls on white armour: soft crossing sine lines
        u, v = (x + y) / (12 * S) * 2 * np.pi, (x - y) / (16 * S) * 2 * np.pi
        tile = np.where(np.abs(np.sin(u + 1.2 * np.sin(v))) < 0.12, -1.0, 0.25)
    elif kind == 'feather':                       # overlapping feather scallops, rows shifted by half
        row = y // (8 * S)
        xs = (x + 6 * S * (row % 2)) % (12 * S)
        d = np.sqrt((xs - 6 * S) ** 2 + (y % (8 * S) + 2 * S) ** 2)
        tile = np.where(np.abs(d - 7 * S) < 0.8 * S, 1.0, 0.0)
    elif kind == 'vortex':                        # smoky rings around a dark centre, like a black hole
        d = np.sqrt((x - T * S / 2) ** 2 + (y - T * S / 2) ** 2)
        tile = 0.8 * np.sin(d / (1.9 * S)) * np.clip(1.1 - d / (T * S * 0.75), 0.25, 1)
    elif kind == 'flame':                         # flickering flame tongues: pointed wave outlines, two rows
        u = x / (12 * S)
        tongue = np.abs((u % 1.0) - 0.5) * 2              # 0 at the centre of a tongue, 1 at the gap
        top = (12 * S) * (0.25 + 0.55 * (1 - tongue))
        yy = y % (24 * S)
        line1 = np.abs(yy - (12 * S + top)) < 0.9 * S
        line2 = np.abs(yy - top) < 0.9 * S
        tile = np.where(line1 | line2, 1.0, -0.3)
    elif kind == 'slash':                         # curved blade streaks: big arcs centred off the tile corner
        d = np.sqrt((x - 0.0) ** 2 + (y - T * S) ** 2)
        tile = np.where((d % (9 * S)) < 1.1 * S, 1.0, -0.25)
    elif kind == 'ash':                           # torn black smoke: blurred noise cut into ragged blotches
        n = np.random.RandomState(23).standard_normal((T, T))
        acc = np.zeros_like(n)
        for k in range(5 * S):
            acc += np.roll(n, k, axis=1) + np.roll(n, k, axis=0)
        acc /= np.sqrt(10 * S)
        tile = np.where(acc > 0.35, 1.0, -0.7)
    elif kind == 'lightning':                     # forked bolts running down the tile
        img = Image.new('L', (T, T), 0)
        dr = ImageDraw.Draw(img)
        rng = np.random.RandomState(4)
        for x0 in (T * 0.28, T * 0.74):
            pts, x = [], x0
            for k in range(9):
                pts.append((x, k * T / 8.0))
                x += (rng.rand() - 0.5) * 6 * S
            dr.line(pts, fill=255, width=max(1, S))
            bx, by = pts[4]
            dr.line([(bx, by), (bx + 5 * S * (1 if x0 < T / 2 else -1), by + 5 * S), (bx + 8 * S * (1 if x0 < T / 2 else -1), by + 9 * S)],
                    fill=255, width=max(1, S - 1))
        tile = np.where(np.asarray(img) > 0, 1.0, -0.45)
    elif kind == 'swirl':                         # calligraphy scrolls: a spiral in every cell, mirrored in the next
        img = Image.new('L', (T, T), 0)
        dr = ImageDraw.Draw(img)
        for cx, cy, sg in ((T * 0.27, T * 0.5, 1), (T * 0.77, T * 0.5, -1)):
            pts = []
            for k in range(60):
                a = k * 0.22
                r = 0.6 * S + k * 0.17 * S
                pts.append((cx + sg * r * np.cos(a), cy + r * np.sin(a)))
            dr.line(pts, fill=255, width=max(1, S))
        tile = np.where(np.asarray(img) > 0, 1.0, -0.4)
    elif kind == 'stripes':                       # diagonal stripes
        tile = np.where(((x + y) // (3 * S)) % 2 == 0, 1.0, -1.0)
    else:                                         # 'grain' (speckle) and 'brushed' (long fine streaks)
        rng = np.random.RandomState(11)
        n = rng.standard_normal((T * 2, T * 2))
        if kind == 'brushed':
            acc = np.zeros_like(n)
            for k in range(14):
                acc += np.roll(n, k, axis=1)      # blurred sideways only: streaks
            n = acc / np.sqrt(14)
        tile = np.clip(n * 0.55, -1, 1)
    tile = tile.astype(np.float32)
    _tiles[kind] = tile
    return tile


def _textured(rgb, kind, amp):
    """RGB array (h, w, 3) uint8 with the texture laid over it."""
    tile = _tile(kind)
    h, w = rgb.shape[:2]
    full = np.tile(tile, (-(-h // tile.shape[0]), -(-w // tile.shape[1])))[:h, :w]
    return np.clip(rgb.astype(np.int16) + (full * amp).astype(np.int16)[..., None], 0, 255).astype(np.uint8)


def _stitched(img, r, color):
    """A dashed seam just inside the straight parts of the edge (img is a PIL RGBA picture, r the corner radius)."""
    w, h = img.size
    d, dash, gap = 3 * S, 3 * S, 2 * S
    draw = ImageDraw.Draw(img)
    col = _rgb(color) + (200,)
    for x in range(r + d, w - r - d - dash, dash + gap):
        draw.line((x, d, x + dash, d), fill=col, width=max(1, S - 1))
        draw.line((x, h - d - 1, x + dash, h - d - 1), fill=col, width=max(1, S - 1))
    for y in range(r + d, h - r - d - dash, dash + gap):
        draw.line((d, y, d, y + dash), fill=col, width=max(1, S - 1))
        draw.line((w - d - 1, y, w - d - 1, y + dash), fill=col, width=max(1, S - 1))
    return img


def _bevel95(arr, px):
    """A raised two-line bevel: bright top and left, dark bottom and right, each line PX pixels thick."""
    out = arr.astype(np.int16)
    for k, (light, dark) in enumerate(((95, -135), (45, -60))):
        a, b = k * px, (k + 1) * px
        h, w = out.shape[:2]
        out[a:b, a:w - a, :3] += light
        out[a:h - a, a:b, :3] += light
        out[h - b:h - a, a:w - a, :3] += dark
        out[a:h - a, w - b:w - a, :3] += dark
    return np.clip(out, 0, 255).astype(np.uint8)


def crystal_array(w, h, r, top, bottom, rim, sheen=1.0, smoked=False, header=None, ring_width=1.2):
    """RGBA array of a rounded glass shape (w, h in real pixels, already multiplied by S).

    A diagonal color depth, hard-edged reflection streaks, a thin bright rim and glints along the
    middle of the top and bottom edges. With HEADER (pixels) the reflection stays in the top strip, so
    ordinary widgets placed lower in a panel always sit on one flat color."""
    mask = Image.new('L', (w, h), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, w - 1, h - 1), radius=r, fill=255)
    m = np.asarray(mask, dtype=np.float32)
    yy = np.linspace(0, 1, h, dtype=np.float32)[:, None]
    xx = np.linspace(0, 1, w, dtype=np.float32)[None, :]
    t, b = np.array(_rgb(top), np.float32), np.array(_rgb(bottom), np.float32)
    if header is None:
        diag = np.clip((xx * w * 0.55 + yy * h * 1.15) / (w * 0.55 + h * 1.15), 0, 1)
        body = t[None, None, :] * (1 - diag[..., None]) + b[None, None, :] * diag[..., None]
        body = body * (1.0 - 0.22 * (yy ** 3))[..., None]
    else:                                         # panel: one flat body color, a lighter strip at the top
        fade = np.clip(1 - (yy * h) / header, 0, 1)
        body = b[None, None, :] * (1 - fade[..., None]) + t[None, None, :] * fade[..., None]
        body = np.broadcast_to(body, (h, w, 3)).copy()
    dist = xx * w * 0.62 + yy * h * 1.0
    k = 0.30 * w + 0.55 * h
    facet = _edge(k - dist, 1.4 * S) * 0.16
    k2 = 0.40 * w + 0.55 * h
    streak = _edge(dist - k2, 1.4 * S) * _edge(k2 + 0.07 * w + 3 * S - dist, 1.4 * S) * 0.20
    k3 = 0.50 * w + 0.55 * h
    streak2 = _edge(dist - k3, 1.4 * S) * _edge(k3 + 0.02 * w + 1.2 * S - dist, 1.4 * S) * 0.16
    sh = (facet + streak + streak2) * sheen * (1 - 0.5 * yy)
    if smoked:
        sh = sh * 0.55
    if header is not None:
        sh = sh * 0                               # panels are plain: no reflection stripes
    glint_c = np.array(_rgb(GLINT), np.float32)                 # leans toward the theme's own color
    body = body + (glint_c - body) * np.clip(sh, 0, 1)[..., None]
    rim_c = np.array(_rgb(lighten(rim, 0.2)), np.float32)
    rim_l = np.array(_rgb(lighten(rim, 0.8)), np.float32)
    ring_img = Image.new('L', (w, h), 0)
    ImageDraw.Draw(ring_img).rounded_rectangle((0, 0, w - 1, h - 1), radius=r, outline=255,
                                               width=max(2, int(ring_width * S)))
    ring = np.asarray(ring_img, np.float32) / 255.0
    ramp = _ramp(w)[None, :]
    glint = np.clip(np.exp(-(yy * h / (1.8 * S)) ** 2) * ramp
                    + np.exp(-((1 - yy) * h / (1.8 * S)) ** 2) * ramp * 0.85, 0, 1)
    rimcol = rim_c[None, None, :] * (1 - glint[..., None]) + rim_l[None, None, :] * glint[..., None]
    out = body * (1 - ring[..., None]) + rimcol * ring[..., None]
    return np.dstack([np.clip(out, 0, 255), m]).astype(np.uint8)


def crystal_image(w, h, top, bottom, rim, radius=None, sheen=1.0, smoked=False, shadow=True, glow=None,
                  header=None, shape=None):
    """A Tk image of a glass shape, W x H in screen pixels (with room for a soft shadow below it)."""
    style = STYLE if header is None else 'glass'
    key = ('c', w, h, top, bottom, rim, radius, sheen, smoked, shadow, glow, header, style, shape)
    if key in _images:
        return _images[key]
    look = LOOKS.get(style)
    if look:                                      # the other materials: no reflections, no shadow, squarer corners
        radius = min(h / 2 if radius is None else radius, look['radius'])
        sheen, glow = 0.0, None
        if look.get('flat'):
            bottom = top                          # one flat color
        elif look.get('dark'):
            top = bottom                          # a dark fill with a bright edge
    pad = 3 if shadow else 0                      # extra rows at the bottom for the shadow
    W, H = w * S, h * S
    block, glowing = bool(look and look.get('block')), bool(look and look.get('glow'))
    body_w, body_h, ox, oy = W, H - pad * S, 0, 0
    if block:                                     # room for the hard shadow block (2 px) to the bottom right
        body_w, body_h = W - 2 * S, body_h - 2 * S
    elif glowing:                                 # room for the glow (2 px) all around
        body_w, body_h, ox, oy = W - 4 * S, body_h - 4 * S, 2 * S, 2 * S
    r = int((h / 2 if radius is None else radius) * S)
    arr = crystal_array(body_w, body_h, r, top, bottom, rim, sheen, smoked, None if header is None else header * S,
                        look.get('border', 1.2) if look else 1.2)
    if look and look.get('texture'):
        arr[..., :3] = _textured(arr[..., :3], look['texture'], look['amp'] * (1.3 if look.get('bold') else 1))
    if look and look.get('bevel95'):
        arr = _bevel95(arr, S)
    body = Image.fromarray(arr, 'RGBA')
    if look and look.get('shape'):
        body = _shaped(body, shape or look['shape'], rim, look.get('border', 1.2) + (0.5 if look.get('bold') else 0), look.get('orn'), None, bool(look.get('bold')))
    elif look and look.get('stitch'):
        body = _stitched(body, r, lighten(rim, 0.3))
    canvas = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    if shadow and style == 'glass':
        sh = Image.new('RGBA', (W, H), (0, 0, 0, 0))
        col = glow if glow else (0, 0, 0, 70)
        inset = int(2.5 * S)                      # kept inside the outline: the blur must not fill the corners
        ImageDraw.Draw(sh).rounded_rectangle((inset, int(2 * S), W - inset - 1, H - 1), radius=max(2, r - inset // 2),
                                             fill=col)
        canvas.alpha_composite(sh.filter(ImageFilter.GaussianBlur(1.1 * S)))
    elif block:
        sh = Image.new('RGBA', (W, H), (0, 0, 0, 0))
        sh.paste(Image.new('RGBA', body.size, (0, 0, 0, 150)), (2 * S, 2 * S), body.getchannel('A'))
        canvas.alpha_composite(sh)
    elif glowing:
        mask = Image.new('L', (W, H), 0)
        mask.paste(body.getchannel('A'), (ox, oy))
        mask = mask.filter(ImageFilter.GaussianBlur(1.5 * S)).point(lambda v: v * 170 // 255)
        gl = Image.new('RGBA', (W, H), (0, 0, 0, 0))
        gl.paste(_rgb(lighten(rim, 0.2)) + (255,), (0, 0, W, H), mask)
        canvas.alpha_composite(gl)
    canvas.alpha_composite(body, (ox, oy))
    photo = ImageTk.PhotoImage(canvas.resize((w, h), Image.NEAREST if look and look.get('sharp') else Image.LANCZOS))
    _images[key] = photo
    return photo



# ---- boss silhouettes: a theme's look can name a SHAPE, which replaces the rounded rectangle of its buttons and panels ----
def _shape_mask_raw(name, W, H):
    """The outline of a button or panel as an L mask (W x H supersampled pixels). Feature sizes follow the height of
    an ordinary button, so a big panel gets the same teeth and corners and not giant ones."""
    m = Image.new('L', (W, H), 0)
    d = ImageDraw.Draw(m)
    Hb = min(H, 34 * S)
    u = max(2, int(Hb * 0.2))
    big = H > 56 * S
    X, Y = W - 1, H - 1
    c = int(Hb * 0.45)
    poly = lambda pts: d.polygon([(int(a), int(b)) for a, b in pts], fill=255)
    rng = np.random.RandomState(7)
    if name == 'hood':                                  # Black Mage: a pointed hood arching over the top
        t = int(Hb * 0.26)
        poly([(0, t * 1.15), (X * 0.2, t * 0.85), (X * 0.4, t * 0.3), (X * 0.5, 0), (X * 0.6, t * 0.3), (X * 0.8, t * 0.85),
              (X, t * 1.15), (X, Y - c // 3), (X - c // 3, Y), (c // 3, Y), (0, Y - c // 3)])
    elif name == 'blackflame':                            # Damien: a row of black flame tongues along the top
        t = int(Hb * 0.28)
        d.rectangle((0, t, X, Y - c // 2), fill=255)
        poly([(0, Y - c // 2), (X, Y - c // 2), (X - c // 2, Y), (c // 2, Y)])
        x, i = 0, 0
        step = int(u * 1.7)
        while x < X:
            ww = min(step, X - x)
            apex = t * (0.05 + 0.5 * rng.rand()) if i % 2 else t * 0.6 * rng.rand()
            lean = (rng.rand() - 0.35) * step * 0.8
            poly([(x, t + 2), (x + ww * 0.25, t * 0.6), (x + ww * 0.5 + lean, apex), (x + ww * 0.75, t * 0.5),
                  (x + ww, t + 2)])
            x += step
            i += 1
    elif name == 'sun':                                   # Malefic Star: an eight-sided plate with a spike at each end
        a = 0 if big else int(Hb * 0.3)
        c = int(Hb * 0.3)
        poly([(a + c, 0), (X - a - c, 0), (X - a, c), (X - a, Y - c), (X - a - c, Y), (a + c, Y), (a, Y - c), (a, c)])
        if not big:
            poly([(a + 2, Y * 0.18), (0, Y / 2), (a + 2, Y * 0.82)])
            poly([(X - a - 2, Y * 0.18), (X, Y / 2), (X - a - 2, Y * 0.82)])
    elif name == 'wings':                                 # Seren: swept up at both ends like open wings
        p = min(Hb * 0.5, X * 0.22)
        t = int(Hb * 0.2)
        bx = 0 if big else p * 0.5
        poly([(0, 0), (p, t), (X - p, t), (X, 0), (X, Y - c // 3), (X - c // 3, Y), (c // 3, Y), (0, Y - c // 3)])
    elif name == 'steps':                                 # Kalos: the top edge climbs in three blades
        t = int(Hb * 0.24)
        k = X / 3.0
        poly([(0, t), (k * 0.92, t), (k, t * 0.62), (k * 1.92, t * 0.62), (k * 2.0, t * 0.22), (X * 0.96, t * 0.22),
              (X, 0), (X, Y - c // 3), (X - c // 3, Y), (0, Y)])
    elif name == 'scroll':                                # Kaling: the ends curl like a rolled-up cloud scroll
        if big:
            d.rounded_rectangle((0, 0, X, Y), radius=2 * u, fill=255)
            for cx, cy in ((u * 1.2, u * 1.2), (X - u * 1.2, u * 1.2), (u * 1.2, Y - u * 1.2), (X - u * 1.2, Y - u * 1.2)):
                d.ellipse((cx - u * 1.3, cy - u * 1.3, cx + u * 1.3, cy + u * 1.3), fill=255)
        else:
            r = Hb / 2
            d.rounded_rectangle((r, int(u * 0.6), X - r, Y - int(u * 0.6)), radius=u, fill=255)
            d.ellipse((0, 0, 2 * r - 1, Y), fill=255)
            d.ellipse((X - 2 * r + 1, 0, X, Y), fill=255)
    elif name == 'circuit':                               # Limbo: stair-stepped corners like a printed circuit
        a = u * 0.8
        poly([(0, 3 * a), (a, 3 * a), (a, 2 * a), (2 * a, 2 * a), (2 * a, a), (3 * a, a), (3 * a, 0), (X, 0),
              (X, Y - 3 * a), (X - a, Y - 3 * a), (X - a, Y - 2 * a), (X - 2 * a, Y - 2 * a), (X - 2 * a, Y - a),
              (X - 3 * a, Y - a), (X - 3 * a, Y), (0, Y)])
    elif name == 'horns':                                 # Baldix: a horned helm on the left, lightning wing blades on the right
        t = int(Hb * 0.22)
        aw = 0 if big else int(Hb * 0.8)
        poly([(0, t + c // 2), (c // 2, t), (X - aw - c // 2, t), (X - aw, t + c // 2), (X - aw, Y - c // 2),
              (X - aw - c // 2, Y), (c // 2, Y), (0, Y - c // 2)])
        for sx in (1, -1):
            if big or sx == 1:
                x0 = u * 0.8 if sx == 1 else X - aw - u * 0.8
                poly([(x0, t + 2), (x0 + sx * u * 0.2, 0), (x0 + sx * u * 2.2, t + 2)])
                if sx == 1:
                    poly([(x0 + sx * u * 3, t + 2), (x0 + sx * u * 3.6, t * 0.35), (x0 + sx * u * 4.6, t + 2)])
        if not big:
            for k in range(4):                            # four swept feather blades fanning up and out
                by = Y * (0.78 - 0.2 * k)
                tx = X - aw + aw * (0.97 - 0.1 * k)
                ty = max(0, by - Hb * (0.62 - 0.06 * k))
                poly([(X - aw - 2, by + u * 0.5), (X - aw - 2, by - u * 0.5), (tx, ty), (tx - u * 0.2, ty + 2)])
            poly([(X - aw - 2, Y * 0.95), (X - aw - 2, Y * 0.2), (X - aw + u * 0.8, Y * 0.5)])
    elif name == 'fracture':                              # Bellona: a slash through two corners and a notch in the middle
        c = int(Hb * 0.5)
        n = u * 0.4
        poly([(c, 0), (X * 0.44, 0), (X * 0.5, n), (X * 0.56, 0), (X, 0), (X, Y - c), (X - c, Y), (X * 0.56, Y),
              (X * 0.5, Y - n), (X * 0.44, Y), (0, Y), (0, c)])
    elif name == 'wingflame':                             # Malicia: curling flame wings on both sides of a dark body
        def tongue(x0, x1, base, tx, ty, curl):
            pts = []
            for k in range(9):                            # left edge: base to tip, bulging outward
                q = k / 8.0
                px = x0 + (tx - x0) * q + curl * np.sin(q * np.pi) * u * 1.2
                py = base + (ty - base) * q
                pts.append((px, py))
            for k in range(9):                            # right edge: tip back down to the base
                q = k / 8.0
                px = tx + (x1 - tx) * q + curl * np.sin(q * np.pi) * u * 0.5
                py = ty + (base - ty) * (q ** 0.8)
                pts.append((px, py))
            poly(pts)
        t = int(Hb * 0.22)
        if big:
            d.rectangle((0, t, X, Y), fill=255)
            x = 0
            step = int(u * 1.8)
            while x < X:
                tongue(x, x + step, t + 2, x + step * 0.55, t - t * (0.3 + 0.7 * rng.rand()), 0.4)
                x += step
        else:
            a = int(Hb * 0.5)
            d.rectangle((a - 2, t, X - a + 2, Y), fill=255)
            base = Y * 0.78
            for k in range(3):
                w3 = a / 3.0
                tongue(w3 * k, w3 * (k + 1) + 3, base, w3 * k + w3 * 0.1, u * (0.05 + 0.9 * k), -1.0)
                tongue(X - w3 * (k + 1) - 3, X - w3 * k, base, X - w3 * k - w3 * 0.1, u * (0.05 + 0.9 * k), 1.0)
            poly([(0, base - 2), (a, base - 2), (a, Y), (c // 2, Y)])
            poly([(X, base - 2), (X - a, base - 2), (X - a, Y), (X - c // 2, Y)])
    elif name == 'scythe':                                # Verus Hilla: a blade, with a hooked point on the right
        poly([(0, 0), (X - Hb * 0.9, 0), (X - Hb * 0.25, Y * 0.3), (X, Y), (0, Y)])
    elif name == 'tab':                                   # tabs: the top corners cut, the bottom flat
        c = int(Hb * 0.38)
        poly([(0, c), (c, 0), (X - c, 0), (X, c), (X, Y), (0, Y)])
    elif name == 'tag':                                   # a tag pointing to the right
        p = int(Hb * 0.42)
        poly([(0, c // 3), (c // 3, 0), (X - p, 0), (X, Y / 2), (X - p, Y), (c // 3, Y), (0, Y - c // 3)])
    elif name == 'lozenge':                               # pointed at both ends
        c = int(Hb * 0.4)
        poly([(0, Y / 2), (c, 0), (X - c, 0), (X, Y / 2), (X - c, Y), (c, Y)])
    elif name == 'notch':                                 # a plain plate with a small V cut into each end
        n = u * 0.9
        poly([(0, 0), (X, 0), (X, Y * 0.4), (X - n, Y / 2), (X, Y * 0.6), (X, Y), (0, Y), (0, Y * 0.6), (n, Y / 2), (0, Y * 0.4)])
    elif name == 'plain':
        d.rounded_rectangle((0, 0, X, Y), radius=min(3 * S, max(1, Y // 2)), fill=255)
    elif name == 'orbit':                                 # Jupiter: a capsule with two small moons on its edge
        r = int(min((H - 1.6 * u) / 2, 16 * S))
        d.rounded_rectangle((0, int(u * 0.8), X, Y - int(u * 0.8)), radius=r, fill=255)
        mr = u * 1.15
        for cx, cy in ((X * 0.84, mr), (X * 0.16, Y - mr)):
            d.ellipse((cx - mr, cy - mr, cx + mr, cy + mr), fill=255)
    else:
        d.rounded_rectangle((0, 0, X, Y), radius=3 * S, fill=255)
    return m


_MIN_W = {'wingflame': 3.6, 'horns': 3.4, 'sun': 2.8, 'wings': 2.8, 'scythe': 2.8, 'scroll': 2.4, 'circuit': 2.4,
          'steps': 2.4, 'fracture': 2.4, 'blackflame': 2.4, 'hood': 2.4, 'blade': 2.0, 'tag': 2.0, 'lozenge': 2.4,
          'orbit': 2.4, 'tab': 1.6, 'notch': 2.0}


def _shape_mask(name, W, H):
    """_shape_mask_raw, but a button too small for its silhouette (an icon, a narrow chip) gets a plain rounded plate
    instead of an error."""
    Hb = min(H, 34 * S)
    if W < _MIN_W.get(name, 2.0) * Hb or H < 10 * S or W < 12 * S:
        name = 'plain'
    try:
        return _shape_mask_raw(name, W, H)
    except Exception:
        return _shape_mask_raw('plain', W, H)


def _shaped(body, name, rim, border, orn=None, accent=None, pure=False):
    """BODY (RGBA, textured) cut to the named silhouette, with a new edge line along the cut and its ornaments."""
    from PIL import ImageChops
    W, H = body.size
    mask = _shape_mask(name, W, H)
    bw = max(2, int(border * S))
    inner = mask.filter(ImageFilter.MinFilter(2 * bw + 1))
    ring = ImageChops.subtract(mask, inner)
    out = body.convert('RGBA')
    edge = (_rgb(rim) if pure else _rgb(lighten(rim, 0.2))) + (255,)
    out.paste(edge, (0, 0, W, H), ring)
    d = ImageDraw.Draw(out)
    Hb = min(H, 34 * S)
    u = max(2, int(Hb * 0.2))
    gem = _rgb(lighten(accent or rim, 0.55)) + (255,)
    dark = _rgb(darken(rim, 0.6)) + (255,)
    if orn and 'rivet' in orn.split('+'):
        for cx, cy in ((u * 1.3, u * 1.3), (W - u * 1.3, u * 1.3), (u * 1.3, H - u * 1.3), (W - u * 1.3, H - u * 1.3)):
            r = max(2, u * 0.38)
            d.ellipse((cx - r - 1, cy - r - 1, cx + r + 1, cy + r + 1), fill=dark)
            d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=gem)
    if orn and 'chain' in orn.split('+') and H > 56 * S:      # chains hanging from the top corners (behind the widgets)
        link = int(u * 1.9)
        col = _rgb(mix(rim, '#000000', 0.25)) + (255,)
        for cx in (u * 2.6, W - u * 2.6):
            y = 0
            k = 0
            while y < min(H * 0.34, 34 * S):
                if k % 2 == 0:
                    d.ellipse((cx - link * 0.36, y, cx + link * 0.36, y + link * 1.15), outline=col, width=max(2, int(S * 1.5)))
                else:
                    d.rectangle((cx - S * 0.5, y, cx + S * 0.5, y + link * 0.9), fill=col)
                y += int(link * 0.8)
                k += 1
            d.ellipse((cx - link * 0.45, y, cx + link * 0.45, y + link * 0.9), fill=col)
    if orn and 'gem' in orn.split('+'):
        spots = ((u * 1.9, H / 2), (W - u * 1.9, H / 2)) if H <= 56 * S else ((u * 2, u * 2), (W - u * 2, u * 2))
        for cx, cy in spots:
            r = u * 0.9
            d.polygon([(cx, cy - r), (cx + r * 0.7, cy), (cx, cy + r), (cx - r * 0.7, cy)], fill=gem, outline=dark)
    out.putalpha(mask)
    return out


# Each boss theme has a family of silhouettes: the first for the main buttons, the others handed out one to each
# panel, so every section of the window has its own button shape. Tabs and the menu bar always use the tab shape.
SHAPE_SETS = {
    'Black Mage': ['hood', 'blade', 'fracture', 'tag', 'lozenge'],
    'Damien': ['blackflame', 'fracture', 'blade', 'notch', 'tag'],
    'Malefic Star': ['sun', 'lozenge', 'wings', 'tag', 'notch'],
    'Seren': ['wings', 'sun', 'lozenge', 'scroll', 'tag'],
    'Kalos': ['steps', 'blade', 'tag', 'notch', 'lozenge'],
    'Kaling': ['scroll', 'orbit', 'lozenge', 'wings', 'notch'],
    'Limbo': ['circuit', 'steps', 'tag', 'notch', 'blade'],
    'Baldix': ['horns', 'blade', 'fracture', 'tag', 'notch'],
    'Bellona': ['fracture', 'blade', 'blackflame', 'tag', 'lozenge'],
    'Malicia': ['wingflame', 'scroll', 'blade', 'notch', 'lozenge'],
    'Verus Hilla': ['scythe', 'blade', 'tag', 'fracture', 'lozenge'],
    'Jupiter': ['orbit', 'scroll', 'lozenge', 'wings', 'tag'],
}

# Extra width (pixels, both sides together) a silhouette takes away from the middle, so a label always fits the plate.
SHAPE_PAD = {'tab': 4, 'tag': 16, 'lozenge': 16, 'notch': 8, 'wingflame': 40, 'horns': 32, 'sun': 24, 'wings': 24, 'scythe': 26, 'scroll': 16, 'blade': 8, 'hood': 8,
             'orbit': 8, 'circuit': 18, 'steps': 8, 'fracture': 10, 'blackflame': 4}
_centers = {}


def _shape_pad(shape=None):
    look = LOOKS.get(STYLE)
    if not look:
        return 0
    return SHAPE_PAD.get(shape or look.get('shape'), 0)


def _text_center(w, h, shape=None):
    """Where the label of a W x H button goes: the middle of the solid part of its silhouette (wings, horns, flames and
    spikes stick out of it, so the plain middle of the button would not be the middle of the plate)."""
    look = LOOKS.get(STYLE)
    if not look or not look.get('shape'):
        return w / 2, h / 2
    shape = shape or look['shape']
    key = (STYLE, w, h, shape)
    if key in _centers:
        return _centers[key]
    off = 2 if look.get('glow') else 0
    bw, bh = w - 2 * off, h + 3 - 3 - 2 * off
    mask = _shape_mask(shape, bw * S, bh * S)
    m = np.asarray(mask) > 128
    thr = 0.45 if shape in ('wingflame', 'horns') else 0.8
    rows = np.nonzero(m.sum(axis=1) >= thr * m.sum(axis=1).max())[0]       # the rows that are solid across (not just spikes)
    if len(rows) == 0:
        res = (w / 2, h / 2)
    else:
        cols = np.nonzero(m[rows].mean(axis=0) >= 0.7)[0]                  # the columns solid through those rows
        if len(cols) == 0:
            cols = np.nonzero(m.any(axis=0))[0]
        gaps = np.nonzero(np.diff(cols) > 1)[0]                            # keep the widest unbroken run of columns
        runs = np.split(cols, gaps + 1)
        cols = max(runs, key=len)
        mid = np.arange(int(m.shape[1] * 0.35), int(m.shape[1] * 0.65) + 1)       # the label sits on the middle of the plate,
        solid = np.nonzero(m[:, mid].all(axis=1))[0]                            # so its height comes from that band: the same
        if len(solid) > 0:                                                      # on every button of a shape, whatever its width
            rows = solid
        res = (off + (cols.min() + cols.max()) / 2.0 / S, off + round((rows.min() + rows.max()) / 2.0 / S * 2) / 2.0)
    _centers[key] = res
    return res


_PANEL_CACHE_MAX = 40


def panel_image(w, h, radius=20, header=46, tint=None):
    """The smoked-glass panel (flat body, darker header strip, rim). About 5x cheaper than crystal_array."""
    key = ('p', w, h, radius, header, tint, CARD if tint else None)
    if key in _images:
        return _images[key]
    if len([k for k in _images if k[0] == 'p']) >= _PANEL_CACHE_MAX:      # keep the cache bounded
        for k in [k for k in _images if k[0] == 'p'][:10]:
            del _images[k]
    look = LOOKS.get(STYLE)
    if look and 'panel' in look:
        radius = min(radius, look['panel'])
    W, H = w * S, h * S
    body = Image.new('RGBA', (W, H), _rgb(CARD) + (255,))
    top, bot = np.array(_rgb(mix(CARD, tint or RUBY, 0.14 if tint else 0.06)), np.float32), np.array(_rgb(CARD), np.float32)
    n = min(header * S, H)
    f = np.linspace(1, 0, n, dtype=np.float32)[:, None, None]
    column = np.ascontiguousarray((bot * (1 - f) + top * f).astype(np.uint8))        # one pixel wide ...
    body.paste(Image.fromarray(column, 'RGB').resize((W, n), Image.NEAREST), (0, 0))  # ... stretched across
    if look and look.get('texture'):                   # the material shows on the panels too, softer than on buttons
        arr = np.array(body)
        arr[..., :3] = _textured(arr[..., :3], look['texture'], max(3, look['amp'] * (0.5 if look.get('bold') else 0.2)))
        body = Image.fromarray(arr, 'RGBA')
        if look.get('stitch'):
            body = _stitched(body, radius * S, lighten(RIM, 0.3))
    mask = Image.new('L', (W, H), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, W - 1, H - 1), radius=radius * S, fill=255)
    ring = Image.new('L', (W, H), 0)
    ImageDraw.Draw(ring).rounded_rectangle((0, 0, W - 1, H - 1), radius=radius * S, outline=255,
                                           width=max(2, int((look.get('border', 1.2) if look else 1.2) * S)))
    body.paste(_rgb(tint if tint else lighten(RIM, 0.2)) + (255,), (0, 0, W, H), ring)
    # a soft glint along the middle of the top and bottom edges, like the glass buttons. Only the two thin
    # bands that hold it are worked out (the rest of the panel is flat).
    band = min(8 * S, H)
    prof = np.exp(-(np.arange(band, dtype=np.float32) / (1.8 * S)) ** 2)[:, None] * _ramp(W)[None, :]
    from PIL import ImageChops
    glint_color = _rgb(lighten(tint or RIM, 0.7 if tint else 0.8)) + (255,)
    for strength, y0 in ((prof, 0), (prof[::-1] * 0.85, H - band)):
        glint = Image.fromarray((np.clip(strength, 0, 1) * 255).astype(np.uint8), 'L')
        body.paste(glint_color, (0, y0, W, y0 + band), ImageChops.multiply(glint, ring.crop((0, y0, W, y0 + band))))
    if look and look.get('shape'):
        body = _shaped(body, look['shape'], tint if tint else RIM, look.get('border', 1.2) + (0.5 if look.get('bold') else 0), look.get('orn'), None, bool(look.get('bold')))
    else:
        body.putalpha(mask)
    photo = ImageTk.PhotoImage(body.reduce(S))          # an exact S-fold shrink: a box filter is the right one
    _images[key] = photo
    return photo


def rounded_image(w, h, fill, outline=None, radius=None, width=1):
    """A flat rounded rectangle (sunken boxes)."""
    key = ('r', w, h, fill, outline, radius, width)
    if key in _images:
        return _images[key]
    if len([k for k in _images if k[0] == 'r']) >= _PANEL_CACHE_MAX * 3:     # keep the cache bounded while resizing
        for k in [k for k in _images if k[0] == 'r'][:40]:
            del _images[k]
    r = int((h / 2 if radius is None else radius) * S)
    big = Image.new('RGBA', (w * S, h * S), (0, 0, 0, 0))
    draw = ImageDraw.Draw(big)
    box = (0, 0, w * S - 1, h * S - 1)
    if outline is None:
        draw.rounded_rectangle(box, radius=r, fill=_rgb(fill) + (255,))
    else:
        # An outline drawn as a ring (outer shape in the outline color, inner shape in the fill): Pillow's own thick
        # outline leaves small gaps at the rounded corners.
        t = max(1, int(width * S))
        draw.rounded_rectangle(box, radius=r, fill=_rgb(outline) + (255,))
        draw.rounded_rectangle((t, t, w * S - 1 - t, h * S - 1 - t), radius=max(0, r - t), fill=_rgb(fill) + (255,))
    look = LOOKS.get(STYLE)
    if look and look.get('bold') and look.get('texture'):         # the material runs through the sunken boxes too
        arr = np.array(big)
        arr[..., :3] = _textured(arr[..., :3], look['texture'], max(3, look['amp'] * 0.3))
        big = Image.fromarray(arr, 'RGBA')
    photo = ImageTk.PhotoImage(big.resize((w, h), Image.LANCZOS))
    _images[key] = photo
    return photo


def bg_of(widget):
    """The background color of any widget (tk or ttk), falling back to the window color."""
    try:
        return widget.cget('background')
    except Exception:
        pass
    try:
        style = ttk.Style(widget)
        name = widget.cget('style') or widget.winfo_class()
        found = style.lookup(name, 'background')
        if found:
            return found
    except Exception:
        pass
    return BG


_fonts = {}
_btn_fonts = {}


def _nudge():
    """(dx, dy) to add to the middle of anything drawn on a button. A look with a hard shadow block draws its body
    one pixel up and to the left of the picture's middle, so the label moves with it and stays centred on the body."""
    return (-1, -1) if LOOKS.get(STYLE, {}).get('block') else (0, 0)


def _register_fonts():
    """Makes the font files in assets/fonts usable by name inside this program (Windows; nothing is installed)."""
    if os.name != 'nt':
        return
    try:
        import ctypes
        folder = os.path.join(ROOT, 'assets', 'fonts')
        for name in os.listdir(folder):
            if name.lower().endswith('.ttf'):
                ctypes.windll.gdi32.AddFontResourceExW(os.path.join(folder, name), 0x10, 0)    # FR_PRIVATE
    except Exception:
        pass


def _set_btn_font(font, size):
    if BTN_FONT and FONT_PX:
        font.configure(family=BTN_FONT, size=-FONT_PX * (2 if size >= 13 else 1), weight='normal')
    elif BTN_FONT:
        font.configure(family=BTN_FONT, size=max(6, round(size * FONT_SCALE)), weight='normal')
    else:
        font.configure(family=FONT, size=size, weight='bold')


def btn_font(size=10):
    """The font of buttons, tabs and status lights: the theme's own (pixel, comic, ...) or the normal bold one.
    The same font objects are reused, so a theme change restyles every button in place."""
    if size not in _btn_fonts:
        _btn_fonts[size] = tkfont.Font(family=FONT, size=size, weight='bold')
        _set_btn_font(_btn_fonts[size], size)
    return _btn_fonts[size]


_MINOR = {'a', 'an', 'and', 'at', 'for', 'of', 'on', 'the', 'to', 'with'}


def title_case(text):
    """'Activity log' -> 'Activity Log'. Words that already have capitals, digits or symbols are left alone."""
    out = []
    for i, word in enumerate(str(text).split(' ')):
        if not word or not word[0].isalpha() or any(c.isupper() or c.isdigit() for c in word):
            out.append(word)
        elif i and word in _MINOR:
            out.append(word)
        else:
            out.append(word[0].upper() + word[1:])
    return ' '.join(out)


def friendly_name(filename):
    """'thunder_breaker.py' -> 'Thunder Breaker', 'Map_Nostalgic_Drive-in_Theater_1.png' -> 'Nostalgic Drive In Theater 1'."""
    import os, re
    stem = os.path.splitext(os.path.basename(str(filename)))[0]
    stem = re.sub(r'^Map_', '', stem)
    auto = stem.lower().endswith('_auto')           # generated class books that sit next to a community book
    if auto:
        stem = stem[:-5]
    name = title_case(re.sub(r'[\s_\-]+', ' ', stem).strip().lower() if stem.islower() else
                      re.sub(r'[\s_\-]+', ' ', stem).strip())
    return name + ' (Auto)' if auto else name


def bold_font(size=10):
    if size not in _fonts:
        _fonts[size] = tkfont.Font(family=FONT, size=size, weight='bold')
    return _fonts[size]


_icon_cache = {}


def speed_icon(kind, color, px):
    """A small silhouette (turtle, dog or rabbit, all facing right) for the attack speed buttons."""
    key = (kind, color, px)
    img = _icon_cache.get(key)
    if img is not None:
        return img
    N = 256                                   # drawn on a 64-unit grid at 4x, then scaled down smoothly
    k = N / 64
    im = Image.new('RGBA', (N, N), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    c = _rgb(color) + (255,)
    clear = (0, 0, 0, 0)

    def E(x0, y0, x1, y1, fill=c):
        d.ellipse([x0 * k, y0 * k, x1 * k, y1 * k], fill=fill)

    def R(x0, y0, x1, y1, r=2, fill=c):
        d.rounded_rectangle([x0 * k, y0 * k, x1 * k, y1 * k], radius=r * k, fill=fill)

    def P(*pts, fill=c):
        d.polygon([(x * k, y * k) for x, y in pts], fill=fill)

    if kind == 'turtle':                      # slow: a domed shell on short legs
        d.pieslice([6 * k, 14 * k, 50 * k, 62 * k], 180, 360, fill=c)
        R(6, 37, 50, 43, 2)
        E(44, 28, 62, 44)                     # head
        R(41, 34, 50, 42, 2)                  # neck
        R(14, 42, 23, 54, 3)
        R(33, 42, 42, 54, 3)
        P((7, 40), (0, 43), (7, 46))          # tail
        E(53, 32, 57, 36, clear)              # eye
        d.arc([14 * k, 22 * k, 42 * k, 52 * k], 205, 335, fill=clear, width=int(2.4 * k))
    elif kind == 'dog':                       # medium: a trotting dog
        R(10, 24, 42, 40, 7)                  # body
        R(36, 16, 52, 32, 6)                  # head
        R(48, 22, 62, 31, 4)                  # snout
        P((38, 16), (44, 4), (49, 18))        # ear
        R(12, 36, 18, 54, 3)
        R(21, 36, 27, 54, 3)
        R(28, 36, 34, 54, 3)
        R(37, 36, 43, 54, 3)
        d.line([(12 * k, 28 * k), (4 * k, 14 * k)], fill=c, width=int(5 * k))   # tail
        E(46, 20, 50, 24, clear)              # eye
        E(59, 22, 63, 26)                     # nose
    else:                                     # rabbit, fast: long ears and a big hind leg
        E(8, 24, 42, 52)                      # body
        E(34, 22, 56, 42)                     # head
        E(38, 2, 46, 28)                      # ears
        E(46, 4, 54, 28)
        E(8, 36, 30, 58)                      # hind leg
        R(30, 44, 40, 58, 3)                  # front leg
        E(2, 30, 12, 40)                      # tail
        E(47, 28, 51, 32, clear)              # eye
        E(53, 31, 58, 36)                     # nose
    img = ImageTk.PhotoImage(im.resize((px, px), Image.LANCZOS))
    _icon_cache[key] = img
    return img


def attach_tip(widget, text):
    """A small hover tooltip in the theme's style (shows after a short pause)."""
    state = {'job': None, 'win': None}

    def hide(_=None):
        if state['job'] is not None:
            widget.after_cancel(state['job'])
            state['job'] = None
        if state['win'] is not None:
            try:
                state['win'].destroy()
            except tk.TclError:
                pass
            state['win'] = None

    def show():
        state['job'] = None
        if state['win'] is not None:
            return
        win = tk.Toplevel(widget)
        win.withdraw()
        win.overrideredirect(True)
        try:
            win.attributes('-topmost', True)
        except tk.TclError:
            pass
        edge = tk.Frame(win, bg=RUBY_LIGHT)
        edge.pack()
        body = tk.Frame(edge, bg=TIP_BODY)
        body.pack(padx=1, pady=1)
        tk.Label(body, text=text() if callable(text) else text, bg=TIP_BODY, fg=TEXT, font=bold_font(9),
                 padx=10, pady=6).pack()
        win.update_idletasks()
        x = widget.winfo_rootx() + widget.winfo_width() // 2 - win.winfo_reqwidth() // 2
        y = widget.winfo_rooty() + widget.winfo_height() + 6
        win.geometry(f'+{max(0, x)}+{y}')
        win.deiconify()
        state['win'] = win

    widget.bind('<Enter>', lambda e: state.__setitem__('job', widget.after(450, show)), add='+')
    widget.bind('<Leave>', hide, add='+')
    widget.bind('<ButtonPress-1>', hide, add='+')


# ---- widgets -------------------------------------------------------------------------------------
# ---- animated effects of the boss themes ----------------------------------------------------------------------------
# Every effect is a plain function that returns the shapes to draw at time T, so it costs nothing while it is off and
# the same code can be drawn anywhere. Only the main (primary) buttons animate, about 12 times a second, and only while
# visible. The Theme picker has a switch for all of them ("Theme effects").
import math
import time

FX_FPS = 16


def _fr(i, k, seed=0):
    v = math.sin(i * 12.9898 + k * 78.233 + seed * 37.719) * 43758.5453
    return v - math.floor(v)


def _star(cx, cy, r):
    pts = []
    for k in range(8):
        a = k * math.pi / 4
        rr = r if k % 2 == 0 else r * 0.28
        pts += [cx + rr * math.cos(a), cy + rr * math.sin(a)]
    return pts


def _fx_flames(w, h, t, col, edge, n=6, tall=0.8, seed=0):
    out = []
    for i in range(n):
        cx = (i + 0.5) / n * w + 2.5 * math.sin(t * 3 + i * 1.7)
        ht = h * tall * (0.5 + 0.5 * math.sin(t * 5.2 + i * 2.1 + seed) ** 2)
        ww = w / n * 0.95
        lean = ww * 0.35 * math.sin(t * 4 + i)
        out.append(('p', [cx - ww / 2, h - 2, cx - ww * 0.28, h - ht * 0.55, cx + lean, h - ht, cx + ww * 0.3,
                          h - ht * 0.5, cx + ww / 2, h - 2], col))
        out.append(('p', [cx - ww * 0.22, h - 2, cx + lean * 0.5, h - ht * 0.62, cx + ww * 0.22, h - 2], edge))
    return out


def _fx_embers(w, h, t, col, n=8, speed=0.5, size=1.7, seed=0):
    out = []
    for i in range(n):
        ph = (t * speed * (0.6 + 0.8 * _fr(i, 1, seed)) + _fr(i, 2, seed)) % 1
        x = _fr(i, 3, seed) * w + 4 * math.sin(t * 2 + i)
        y = h - 2 - ph * (h - 4)
        r = size * (1 - ph * 0.7)
        out.append(('o', (x - r, y - r, x + r, y + r), col))
    return out


def _fx_wisps(w, h, t, core, rim, n=6, seed=0, tall=1.0):
    """Wisps of smoke rising from the bottom edge: each one a long smooth curve that sways, grows and thins out; black in
    the middle with a dim rim, so the smoke looks alive (Black Mage)."""
    out = []
    for i in range(n):
        x0 = w * (0.06 + 0.88 * (i + 0.5 * _fr(i, 5, seed)) / n) + 0.04 * w * math.sin(t * 0.2 + i * 2.1)
        life = (t * (0.09 + 0.05 * _fr(i, 6, seed)) + _fr(i, 7, seed)) % 1.0
        grow = math.sin(math.pi * life)
        top = h * (0.5 + 0.55 * _fr(i, 8, seed)) * tall * (0.35 + 0.65 * grow)
        pts = []
        for j in range(15):
            p = j / 14.0
            sway = math.sin(t * 0.9 + j * 0.45 + i * 1.7) + 0.5 * math.sin(t * 1.7 + j * 0.8 + i)
            pts += [x0 + (0.05 * w + 2) * p * sway * (0.5 + grow), h - p * top]
        k = 0.4 + 0.6 * grow
        out.append(('l', pts, rim, 4.0 * k))
        out.append(('l', pts, core, 2.4 * k))
    return out


def _fx_sparkle(w, h, t, col, n=8, seed=0):
    out = []
    for i in range(n):
        tw = 0.5 + 0.5 * math.sin(t * 4 + i * 2.3 + seed)
        if tw < 0.3:
            continue
        r = (1.2 + 3.2 * tw) * (0.6 + 0.6 * _fr(i, 4, seed))
        out.append(('p', _star(6 + _fr(i, 1, seed) * (w - 12), 5 + _fr(i, 2, seed) * (h - 10), r), col))
    return out


def _fx_sweep(w, h, t, col, period=2.8):
    x = ((t / period) % 1.7 - 0.35) * w
    sl = h * 0.45
    return [('l', [x, 2, x - sl, h - 2], col, 2.0), ('l', [x + 5, 2, x + 5 - sl, h - 2], col, 1.0)]


def _fx_run(w, h, t, col, n=3, speed=0.3):
    out = []
    per = 2 * (w - 4) + 2 * (h - 4)
    for i in range(n):
        for tail in range(4):
            q = ((t * speed + i / n) % 1 - tail * 0.012) % 1 * per
            if q < w - 4:
                x, y = 2 + q, 2
            elif q < w - 4 + h - 4:
                x, y = w - 2, 2 + q - (w - 4)
            elif q < 2 * (w - 4) + h - 4:
                x, y = w - 2 - (q - (w - 4) - (h - 4)), h - 2
            else:
                x, y = 2, h - 2 - (q - 2 * (w - 4) - (h - 4))
            r = 2.2 - tail * 0.45
            out.append(('o', (x - r, y - r, x + r, y + r), col))
    return out


def _fx_orbit(w, h, t, col, n=5, seed=0):
    out = []
    for i in range(n):
        a = t * (0.8 + 0.6 * _fr(i, 6, seed)) + i * 2.1
        x, y = w / 2 + w * 0.42 * math.cos(a), h / 2 + h * 0.34 * math.sin(a * 1.3)
        out.append(('o', (x - 1.6, y - 1.6, x + 1.6, y + 1.6), col))
    return out


def _fx_flow(w, h, t, col, n=7, seed=0):
    out = []
    for i in range(n):
        y = h * (0.15 + 0.7 * _fr(i, 2, seed))
        x = ((t * 0.18 * (0.6 + 0.9 * _fr(i, 1, seed)) + _fr(i, 3, seed)) % 1.2 - 0.1) * w
        out.append(('l', [x, y, x + 8, y + 1.5 * math.sin(t * 3 + i), x + 15, y], col, 1.6))
    return out


def _fx_pulse(w, h, t, col, dim, seed=0):
    k = 0.5 + 0.5 * math.sin(t * 3.2)
    c = mix(dim, col, k)
    pts1, pts2 = [], []
    for j in range(7):
        pts1 += [w * (0.1 + 0.8 * j / 6.0), h * (0.3 + 0.4 * _fr(j, 1, seed))]
        pts2 += [w * (0.15 + 0.7 * j / 6.0), h * (0.35 + 0.3 * _fr(j, 2, seed))]
    return [('l', pts1, c, 1.4), ('l', pts2, c, 1.0)]


def _fx_rays(w, h, t, col, n=12, speed=0.12):
    out = []
    cx, cy = w / 2, h / 2
    for i in range(n):
        a = (i / n + t * speed) * 2 * math.pi
        r0, r1 = h * 0.28, max(w, h) * 0.62
        out.append(('l', [cx + r0 * math.cos(a) * 1.8, cy + r0 * math.sin(a), cx + r1 * math.cos(a), cy + r1 * math.sin(a) * 0.9],
                    col, 1.0 if i % 2 else 1.8))
    return out


def _fx_ring(w, h, t, col, n=14, speed=0.25):
    out = []
    for i in range(n):
        a = (i / n + t * speed) * 2 * math.pi
        x, y = w / 2 + w * 0.46 * math.cos(a), h / 2 + h * 0.36 * math.sin(a)
        r = 1.2 + 0.8 * math.sin(a * 3 + t * 4) ** 2
        out.append(('o', (x - r, y - r, x + r, y + r), col))
    return out


def _fx_slash(w, h, t, col, period=2.4):
    """A thin crescent cut sweeping across the button now and then."""
    p = (t / period) % 1
    if p > 0.4:
        return []
    cx = (p / 0.4 * 1.5 - 0.25) * w
    pts = []
    for k in range(11):
        a = -1.0 + 2.0 * k / 10.0
        pts += [cx - h * 0.28 * math.cos(a), h / 2 + h * 0.6 * math.sin(a)]
    return [('l', pts, col, 2.6), ('l', pts, '#ffffff', 0.8)]


def _fx_tendrils(w, h, t, col, n=3, seed=0):
    out = []
    for i in range(n):
        pts = []
        for k in range(14):
            x = 3 + k * (w - 6) / 13.0
            pts += [x, h * (0.3 + 0.4 * i / max(1, n - 1)) + h * 0.18 * math.sin(x * 0.07 + t * 2.0 + i * 2.2 + seed)]
        out.append(('l', pts, col, 2.4))
    return out


def _fx_vortex(w, h, t, col, n=10):
    out = []
    for i in range(n):
        ph = (t * 0.35 + i / n) % 1
        a = i * 2.4 + ph * 7
        r = (1 - ph)
        x, y = w / 2 + w * 0.46 * r * math.cos(a), h / 2 + h * 0.42 * r * math.sin(a)
        q = 0.6 + 1.6 * r
        out.append(('o', (x - q, y - q, x + q, y + q), col))
    return out


def _fx_feathers(w, h, t, col, n=6):
    out = []
    for i in range(n):
        ph = (t * 0.22 * (0.7 + 0.6 * _fr(i, 1)) + _fr(i, 2)) % 1
        x = _fr(i, 3) * w + 5 * math.sin(t * 1.5 + i)
        y = 2 + ph * (h - 4)
        out.append(('p', [x, y - 3.2, x + 1.4, y, x, y + 3.2, x - 1.4, y], col))
    return out


def _fx_aura(w, h, t, col, dim):
    k = 0.5 + 0.5 * math.sin(t * 2.6)
    c = mix(dim, col, k)
    return [('l', [3, 3, w - 3, 3, w - 3, h - 3, 3, h - 3, 3, 3], c, 1.0 + 1.6 * k)]


def _fx_glitch(w, h, t, col, n=5):
    out = []
    slot = int(t * 6)
    for i in range(n):
        if _fr(slot, i, 1) < 0.45:
            continue
        x, y = 4 + _fr(slot, i + 9, 2) * (w - 24), 4 + _fr(slot, i + 19, 3) * (h - 10)
        out.append(('p', [x, y, x + 4 + 12 * _fr(slot, i + 29, 4), y, x + 4 + 12 * _fr(slot, i + 29, 4), y + 2.4, x, y + 2.4], col))
    return out


def _fx_spot(w, h, t, col, ring):
    k = 0.5 + 0.5 * math.sin(t * 1.6)
    cx, cy, rx, ry = w * 0.8, h * 0.62, 7 + 2 * k, 4 + 1.2 * k
    return [('o', (cx - rx - 2, cy - ry - 2, cx + rx + 2, cy + ry + 2), ring), ('o', (cx - rx, cy - ry, cx + rx, cy + ry), col)]


def _fx_halo(w, h, t, gold, violet):
    """Malefic Star: a golden halo arc of rune ticks over the top, and a pulsing violet-pink ring."""
    out = []
    k = 0.5 + 0.5 * math.sin(t * 2.2)
    ring = []
    for i in range(41):
        a = i / 40.0 * 2 * math.pi
        ring += [w / 2 + w * 0.47 * math.cos(a), h / 2 + h * 0.42 * math.sin(a)]
    out.append(('l', ring, mix(mix(violet, '#000000', 0.5), violet, k), 1.0 + 1.4 * k))
    arc = []
    for i in range(25):
        a = math.pi * (1.12 + 0.76 * i / 24.0)
        arc += [w / 2 + w * 0.36 * math.cos(a), h * 0.34 + h * 0.34 * math.sin(a)]
    out.append(('l', arc, gold, 1.6))
    for i in range(13):
        a = math.pi * (1.12 + 0.76 * i / 12.0) + 0.04 * math.sin(t * 2 + i)
        x0, y0 = w / 2 + w * 0.36 * math.cos(a), h * 0.34 + h * 0.34 * math.sin(a)
        out.append(('l', [x0, y0, x0 + w * 0.03 * math.cos(a), y0 + h * 0.1 * math.sin(a)], gold, 1.0))
    return out


def _fx_smoke(w, h, t, col, n=6):
    """Black smoke puffs boiling along the top edge."""
    out = []
    for i in range(n):
        x = (i + 0.5) / n * w + 5 * math.sin(t * 0.9 + i * 1.7)
        y = 4 + 3 * math.sin(t * 1.3 + i * 2.1)
        r = 3.2 + 2.0 * math.sin(t * 1.9 + i) ** 2
        out.append(('o', (x - r * 1.5, y - r, x + r * 1.5, y + r), col))
    return out


def _fx_fog(w, h, t, col, n=4):
    out = []
    for i in range(n):
        x = ((t * 0.04 * (1 + i * 0.3) + i / n) % 1.4 - 0.2) * w
        y = h * (0.3 + 0.4 * _fr(i, 2))
        out.append(('o', (x - w * 0.16, y - h * 0.22, x + w * 0.16, y + h * 0.22), col))
    return out


def _fx_streaks(w, h, t, col, n=2):
    out = []
    for i in range(n):
        y = h * (0.72 + 0.12 * i) + 1.5 * math.sin(t * 1.4 + i)
        out.append(('l', [2, y, w * 0.5, y + 1.5 * math.sin(t + i), w - 2, y], col, 2.2))
    return out


def _fx_burst(w, h, t, col, n=16):
    out = []
    cx, cy = w / 2, h / 2
    for i in range(n):
        a = i / n * 2 * math.pi
        r1 = max(w, h) * 0.5 * (0.7 + 0.3 * math.sin(t * 3 + i * 1.7))
        out.append(('l', [cx + h * 0.3 * math.cos(a) * 1.7, cy + h * 0.3 * math.sin(a), cx + r1 * math.cos(a), cy + r1 * math.sin(a) * 0.8],
                    col, 1.0 if i % 2 else 1.6))
    return out


def _fx_halo_ring(w, h, t, col):
    """A bright ring with a small gap at the top (Seren's halo)."""
    k = 0.5 + 0.5 * math.sin(t * 2.0)
    pts = []
    for i in range(36):
        a = -math.pi / 2 + 0.16 + (2 * math.pi - 0.32) * i / 35.0
        pts += [w / 2 + w * 0.46 * math.cos(a), h / 2 + h * 0.4 * math.sin(a)]
    return [('l', pts, col, 1.0 + 1.5 * k)]


def _fx_petals(w, h, t, col, n=6):
    out = []
    for i in range(n):
        ph = (t * 0.2 * (0.7 + 0.6 * _fr(i, 1)) + _fr(i, 2)) % 1
        x = _fr(i, 3) * w + 6 * math.sin(t * 1.2 + i)
        y = 2 + ph * (h - 4)
        a = t * 1.5 + i
        out.append(('p', [x + 3 * math.cos(a), y + 3 * math.sin(a), x + 1.2 * math.cos(a + 1.6), y + 1.2 * math.sin(a + 1.6),
                          x - 3 * math.cos(a), y - 3 * math.sin(a), x - 1.2 * math.cos(a + 1.6), y - 1.2 * math.sin(a + 1.6)], col))
    return out


def _fx_spikes(w, h, t, col, n=8):
    """Crystal / thorn spikes growing in from the top and bottom edges."""
    out = []
    for i in range(n):
        x = (i + 0.5) / n * w
        k = 0.5 + 0.5 * math.sin(t * 3 + i * 1.9)
        d = 2.5 + 4.5 * k
        out.append(('p', [x - 2.5, 3, x + 2.5, 3, x, 3 + d], col))
        out.append(('p', [x - 2.5, h - 3, x + 2.5, h - 3, x + 2, h - 3 - d], col))
    return out


def _fx_drops(w, h, t, col, n=6):
    out = []
    for i in range(n):
        ph = (t * 0.5 * (0.6 + 0.8 * _fr(i, 1)) + _fr(i, 2)) % 1
        x, y = _fr(i, 3) * w, 2 + ph * (h - 4)
        out.append(('o', (x - 1.2, y - 2.2, x + 1.2, y + 1.2), col))
    return out


def _fx_flare(w, h, t, col, core, cx, cy):
    """A star-shaped flare that flickers (Kalos' glowing eye)."""
    k = 0.5 + 0.5 * math.sin(t * 7 + cx)
    r = 3 + 5 * k
    return [('p', _star(cx, cy, r), col), ('o', (cx - 1.5, cy - 1.5, cx + 1.5, cy + 1.5), core)]


def _fx_swoosh(w, h, t, col, dim):
    k = 0.5 + 0.5 * math.sin(t * 3)
    c = mix(dim, col, k)
    out = []
    for sx in (0, 1):
        pts = []
        for i in range(9):
            q = i / 8.0
            x = 3 + q * w * 0.16 if sx == 0 else w - 3 - q * w * 0.16
            pts += [x, h * 0.5 - h * 0.34 * math.sin(q * math.pi) * (1 if sx == 0 else -1) * 0.8 + h * 0.18 * (q - 0.5)]
        out.append(('l', pts, c, 1.4 + 1.2 * k))
    return out


def _fx_flash(w, h, t, a, b, period=2.3):
    """A short colour glitch: the border flashes one colour, then another."""
    ph = t % period
    col = a if ph < 0.14 else b if ph < 0.28 else None
    if col is None:
        return []
    out = []
    for i in range(3):                                           # short glitch bars, never a box around the button
        y = h * (0.28 + 0.22 * i)
        x = w * (0.08 + 0.55 * _fr(int(t / period), i, 4))
        out.append(('l', [x, y, x + w * (0.14 + 0.1 * i), y], col, 2.0))
    return out


def _fx_glint(w, h, t, soft, bright, period=3.2):
    """A slanted band of light sweeping across (Seren). SOFT and BRIGHT are blended from the plate's own colour, so it
    reads as translucent light on the surface, and it never leaves the button."""
    x = ((t / period) % 1.6 - 0.3) * w
    sk, bw = h * 0.5, w * 0.11
    wide = ('p', [x, 0, x + bw * 1.8, 0, x + bw * 1.8 - sk, h, x - sk, h], soft)
    thin = ('p', [x + bw * 0.5, 0, x + bw * 1.1, 0, x + bw * 1.1 - sk, h, x + bw * 0.5 - sk, h], bright)
    return [wide, thin]


def _fx_lightning(w, h, t, col, core, period=2.6, seed=0):
    """A forked bolt that strikes now and then, flickers once and fades: jagged, glowing, with a bright core."""
    k, ph = int(t / period), t % period
    if ph > 0.34 or 0.10 < ph < 0.16:
        return []
    x = w * (0.12 + 0.76 * _fr(k, 1, seed))
    pts, n = [x, 1], 7
    for j in range(1, n + 1):
        x += (_fr(k, j + 10, seed) - 0.5) * w * 0.14
        pts += [min(max(x, 2), w - 2), h * j / n]
    fade = 1.0 if ph < 0.2 else 0.6
    glow = mix(col, '#000000', 0.55)
    out = [('l', pts, glow, 7.0 * fade), ('l', pts, col, 3.4 * fade), ('l', pts, core, 1.3)]
    j = 2 + int(_fr(k, 3, seed) * 3)
    bx, by = pts[2 * j], pts[2 * j + 1]
    sg = 1 if _fr(k, 4, seed) > 0.5 else -1                       # the fork leaves to one side and keeps going down
    fork = [bx, by, min(max(bx + sg * w * 0.07, 2), w - 2), by + h * 0.3, min(max(bx + sg * w * 0.14, 2), w - 2), min(h - 1, by + h * 0.58)]
    out += [('l', fork, glow, 4.0 * fade), ('l', fork, col, 1.8)]
    return out


def _fx_puffs(w, h, t, core, fade, n=10, seed=0):
    """Smoke that rises in soft puffs which swell and fade into the dark as they climb (Black Mage)."""
    out = []
    for i in range(n):
        life = (t * 0.17 * (0.7 + 0.6 * _fr(i, 1, seed)) + _fr(i, 2, seed)) % 1.0
        x = w * (0.04 + 0.92 * _fr(i, 3, seed)) + 0.05 * w * math.sin(t * 0.8 + i * 1.9) * life
        y = h * (1.0 - life * 1.1)
        r = h * (0.10 + 0.3 * life)
        out.append((life, ('o', (x - r * 1.4, y - r, x + r * 1.4, y + r), mix(core, fade, life ** 1.2))))
    return [o for _, o in sorted(out, key=lambda a: -a[0])]


def _fx_cracks(w, h, t, dim, col, n=3, seed=0):
    """Glowing cracks of molten light that pulse slowly (Kalos)."""
    out = []
    for i in range(n):
        x, y = w * (0.08 + 0.84 * _fr(i, 1, seed)), h * (0.25 + 0.5 * _fr(i, 2, seed))
        a = (_fr(i, 3, seed) - 0.5) * 1.6 + (0 if x < w / 2 else math.pi)
        pts = [x, y]
        for j in range(6):
            a += (_fr(i, 10 + j, seed) - 0.5) * 1.4
            x += math.cos(a) * w * 0.07
            y += math.sin(a) * h * 0.22
            pts += [x, y]
        k = 0.5 + 0.5 * math.sin(t * 1.5 + i * 2.2)
        out.append(('l', pts, mix(dim, '#000000', 0.4), 3.4))
        out.append(('l', pts, mix(dim, col, k), 1.4))
    return out


def _fx_mist(w, h, t, col, n=6, seed=0):
    """Black mist drifting slowly along the top and bottom edges (Black Mage)."""
    out = []
    for i in range(n):
        sp = (1 if i % 2 else -1) * (0.15 + 0.1 * _fr(i, 1, seed))
        x = ((t * sp * 0.4 + _fr(i, 2, seed)) % 1.3 - 0.15) * w
        y = h * (0.92 if i % 2 else 0.08) + 1.5 * math.sin(t * 0.8 + i)
        rx, ry = w * (0.12 + 0.08 * _fr(i, 3, seed)), h * (0.16 + 0.08 * _fr(i, 4, seed))
        out.append(('o', (x - rx, y - ry, x + rx, y + ry), col))
    return out


def _fx_haze(w, h, t, dim, col):
    """A dim crimson glow that breathes behind the label, strongest at both ends."""
    c = mix(dim, col, 0.8 * (0.5 + 0.5 * math.sin(t * 1.3)))
    return [('o', (-w * 0.06, h * 0.08, w * 0.24, h * 0.92), c), ('o', (w * 0.76, h * 0.08, w * 1.06, h * 0.92), c)]


def _fx_sigil(w, h, t, col):
    """A faint dashed ring turning slowly around the label, like a dark sigil."""
    out, cx, cy, rx, ry = [], w / 2, h / 2, w * 0.45, h * 0.4
    for seg in range(6):
        a0 = t * 0.6 + seg * math.pi / 3
        pts = []
        for j in range(7):
            a = a0 + j * (math.pi / 3 * 0.55) / 6
            pts += [cx + rx * math.cos(a), cy + ry * math.sin(a)]
        out.append(('l', pts, col, 1.2))
    return out


def _fx_arc(w, h, t, col, core, y=0.5, seed=0, amp=0.28):
    """Electricity crackling between the two ends (Baldix): a jittering arc that is redrawn about nine times a second,
    with a glowing node at each end."""
    step = int(t * 9)
    n = 12
    pts = []
    for j in range(n + 1):
        env = math.sin(math.pi * j / n)
        pts += [w * (0.05 + 0.9 * j / n), h * y + (_fr(step, j, seed) - 0.5) * 2 * h * amp * env]
    glow = mix(col, '#000000', 0.6)
    out = [('l', pts, glow, 5.0), ('l', pts, col, 2.2), ('l', pts, core, 1.0)]
    k = 0.5 + 0.5 * math.sin(t * 7 + seed)
    for x in (w * 0.05, w * 0.95):
        r = 2.2 + 1.6 * k
        out.append(('o', (x - r - 1.5, h * y - r - 1.5, x + r + 1.5, h * y + r + 1.5), glow))
        out.append(('o', (x - r, h * y - r, x + r, h * y + r), core))
    return out


def _fx_candles(w, h, t, col, hot):
    out = []
    for i in range(5):
        x = w * (0.34 + 0.08 * i)
        k = 0.5 + 0.5 * math.sin(t * 6 + i * 1.7)
        hh = 3 + 4 * k
        out.append(('p', [x - 1.8, h - 3, x, h - 3 - hh, x + 1.8, h - 3], col))
        out.append(('p', [x - 0.8, h - 3, x, h - 3 - hh * 0.55, x + 0.8, h - 3], hot))
    return out


def _fx_band(w, h, t, col, n=14, seed=0):
    """A glittering diagonal stream of sparks (Jupiter's gold ribbon)."""
    out = []
    for i in range(n):
        q = ((t * 0.25 + i / n) % 1)
        x = q * (w + 20) - 10
        y = h * 0.85 - q * h * 0.7 + 2.5 * math.sin(q * 20 + seed)
        r = 0.8 + 1.1 * _fr(i, 3, seed)
        out.append(('o', (x - r, y - r, x + r, y + r), col))
    return out


def _fx_ribbons(w, h, t, col, col2):
    """Long cloth ribbons rippling across (Malicia's sleeves)."""
    out = []
    for i, c in enumerate((col, col2)):
        pts = []
        for k in range(16):
            x = 3 + k * (w - 6) / 15.0
            pts += [x, h * (0.34 + 0.32 * i) + h * 0.15 * math.sin(x * 0.07 + t * 2.6 + i * 2.7)]
        out.append(('l', pts, c, 2.6 - i * 0.6))
    return out


def _fx_eyes(w, h, t, col):
    """A pair of slit dragon eyes in the corners that blink now and then."""
    out = []
    shut = (t % 3.1) < 0.14
    for cx in (w * 0.1, w * 0.9):
        cy = h * 0.5
        if shut:
            out.append(('l', [cx - 5, cy, cx + 5, cy], col, 1.4))
        else:
            sg = 1 if cx < w / 2 else -1
            out.append(('p', [cx - 5 * sg, cy + 1.5, cx, cy - 2.2, cx + 5 * sg, cy - 0.5, cx, cy + 2.2], col))
    return out


def _fx_bolt(w, h, t, col, core, seed=0, vertical=False, rate=4):
    slot = int(t * rate)
    if _fr(slot, 5, seed) < 0.45:
        return []
    pts = []
    base = (0.2 + 0.6 * _fr(slot, 6, seed))
    for k in range(8):
        q = 3 + k * ((h if vertical else w) - 6) / 7.0
        jit = (_fr(slot * 9 + k, 7, seed) - 0.5) * (w if vertical else h) * 0.6
        o = min((w if vertical else h) - 3, max(3, base * (w if vertical else h) + jit))
        pts += [o, q] if vertical else [q, o]
    return [('l', pts, col, 2.4), ('l', pts, core, 1.0)]


def _fx_creep(w, h, t, col):
    """Darkness creeping in from the edges, like fingers, and drawing back."""
    out = []
    for i in range(3):
        L = w * (0.1 + 0.07 * math.sin(t * 1.1 + i * 2.0)) + 3
        y = h * (0.2 + 0.3 * i)
        out.append(('p', [0, y - 3, L, y + 1, 0, y + 5], col))
        L2 = w * (0.1 + 0.07 * math.sin(t * 1.3 + i * 2.7)) + 3
        out.append(('p', [w, y - 3, w - L2, y + 1, w, y + 5], col))
    for i in range(5):
        x = w * (0.12 + 0.19 * i)
        H2 = h * (0.2 + 0.12 * math.sin(t * 1.5 + i * 1.3)) + 2
        out.append(('p', [x - 3, h, x + 0.5 * math.sin(t + i), h - H2, x + 3, h], col))
    return out


def _fx_orbits(w, h, t, col, moon):
    """Two tilted orbit paths with a moon running along each (Jupiter)."""
    out = []
    for j, (rx, ry, tilt, sp) in enumerate(((0.46, 0.38, 0.25, 0.5), (0.36, 0.3, -0.35, -0.8))):
        pts = []
        for i in range(37):
            a = i / 36.0 * 2 * math.pi
            x, y = rx * w * math.cos(a), ry * h * math.sin(a)
            pts += [w / 2 + x * math.cos(tilt) - y * math.sin(tilt), h / 2 + x * math.sin(tilt) + y * math.cos(tilt)]
        out.append(('l', pts, col, 1.0))
        a = t * sp
        x, y = rx * w * math.cos(a), ry * h * math.sin(a)
        mx, my = w / 2 + x * math.cos(tilt) - y * math.sin(tilt), h / 2 + x * math.sin(tilt) + y * math.cos(tilt)
        out.append(('o', (mx - 2.4, my - 2.4, mx + 2.4, my + 2.4), moon))
    return out


def _fx_planet(w, h, t):
    """Jupiter: a small banded planet with its red spot, bobbing at the right end of the button."""
    r = min(7.5, h * 0.24)
    cx, cy = w * 0.87, h * 0.5 + 0.7 * math.sin(t * 1.4)
    out = [('o', (cx - r - 1.5, cy - r - 1.5, cx + r + 1.5, cy + r + 1.5), '#2a1608'),
           ('o', (cx - r, cy - r, cx + r, cy + r), '#e2bd8a')]

    def chord(a, b, col):
        pts = []
        for k in range(5):
            y = (a + (b - a) * k / 4.0) * r
            pts += [cx + math.sqrt(max(r * r - y * y, 0)), cy + y]
        for k in range(4, -1, -1):
            y = (a + (b - a) * k / 4.0) * r
            pts += [cx - math.sqrt(max(r * r - y * y, 0)), cy + y]
        out.append(('p', pts, col))
    chord(-0.62, -0.30, '#a8703c')
    chord(-0.02, 0.34, '#9a6234')
    chord(0.62, 0.86, '#b88050')
    out.append(('o', (cx + r * 0.05, cy + r * 0.38, cx + r * 0.62, cy + r * 0.66), '#c0442a'))
    out.append(('o', (cx - r * 0.55, cy - r * 0.62, cx - r * 0.2, cy - r * 0.38), '#f6e6c4'))
    return out


def _fx_bands(w, h, t, cols):
    """Storm bands: rows of dashes sliding in opposite directions."""
    out = []
    for k in range(5):
        y = h * (0.18 + 0.16 * k)
        sp = (1 if k % 2 else -1) * (14 + 6 * k)
        off = (t * sp) % 18
        x = -18 + off
        while x < w:
            out.append(('l', [max(2, x), y, min(w - 2, x + 9), y], cols[k % len(cols)], 1.6))
            x += 18
    return out


def _fx_souls(w, h, t, col, n=5):
    """Green soul-lights rising with a faint trail (Verus Hilla)."""
    out = []
    for i in range(n):
        ph = (t * 0.28 * (0.7 + 0.6 * _fr(i, 1)) + _fr(i, 2)) % 1
        x = w * (0.1 + 0.8 * _fr(i, 3)) + 5 * math.sin(t * 2 + i)
        y = h - 2 - ph * (h - 4)
        r = 1.8 + 1.4 * math.sin(t * 5 + i) ** 2
        out.append(('l', [x, y + 7, x + 1.5 * math.sin(t + i), y + 3, x, y], col, 1.2))
        out.append(('o', (x - r, y - r, x + r, y + r), col))
    return out


def _fx_wheel(w, h, t, col):
    """A turning medallion rim: tick marks that rotate around an ellipse (Kalos)."""
    out = []
    for i in range(24):
        a = i / 24.0 * 2 * math.pi + t * 0.5
        c, sn = math.cos(a), math.sin(a)
        r0, r1 = 0.40 if i % 2 else 0.43, 0.47
        out.append(('l', [w / 2 + w * r0 * c, h / 2 + h * r0 * 0.9 * sn, w / 2 + w * r1 * c, h / 2 + h * r1 * 0.9 * sn], col, 1.0 if i % 2 else 1.8))
    return out


def _fx_shock(w, h, t, col, n=3):
    """Rings of light spreading outward from the middle (Seren's sunburst)."""
    out = []
    for i in range(n):
        ph = (t * 0.4 + i / n) % 1
        pts = []
        for k in range(33):
            a = k / 32.0 * 2 * math.pi
            pts += [w / 2 + w * 0.5 * ph * math.cos(a), h / 2 + h * 0.46 * ph * math.sin(a)]
        out.append(('l', pts, mix(col, '#000000', ph * 0.75), 0.8 + 2.0 * (1 - ph)))
    return out


def _fx_set_for(name, c):
    """The effect functions of a theme, as a list of callables (w, h, t) -> shapes."""
    a, al, rim = c['accent'], c['accent_light'], c['rim']
    table = {
        'Black Mage': lambda w, h, t: _fx_haze(w, h, t, '#2a0610', '#a01830') + _fx_sigil(w, h, t, '#8a1a2c') + _fx_puffs(w, h, t, '#020001', '#4a0c18', 12) + _fx_wisps(w, h, t + 3.1, '#1a0408', '#7a1424', 4, 7, 0.7) + _fx_embers(w, h, t, '#c01a30', 8, 0.5),
        'Damien': lambda w, h, t: _fx_flames(w, h, t, '#c01a48', '#ff5a8a', 6, 0.62, 1) + _fx_flames(w, h, t, '#07020a', mix(rim, '#000000', 0.35), 6, 0.45) + _fx_embers(w, h, t, rim, 7, 0.6),
        'Malefic Star': lambda w, h, t: _fx_ring(w, h, t, '#ffd25a', 18, 0.2) + _fx_halo(w, h, t, '#ffd25a', '#c070ff') + _fx_bolt(w, h, t, '#a060ff', '#f4e4ff', 2, False, 5) + _fx_orbit(w, h, t, '#d8a8ff', 5, 2) + _fx_sparkle(w, h, t, '#f4e4ff', 6),
        'Seren': lambda w, h, t: _fx_burst(w, h, t, '#f4d060', 14) + _fx_glint(w, h, t, '#f2cf62', '#fff0b0') + _fx_sparkle(w, h, t, '#fff6d0', 5, 3),
        'Kalos': lambda w, h, t: _fx_cracks(w, h, t, '#6a2a08', '#ffb040', 4, 1) + _fx_flames(w, h, t, '#a03a0c', '#ff8a28', 9, 0.4, 2) + _fx_flames(w, h, t + 0.7, '#e8801c', '#ffe08a', 12, 0.24, 5) + _fx_embers(w, h, t, '#ffd070', 10, 0.9),
        'Kaling': lambda w, h, t: _fx_smoke(w, h, t, '#0a0414', 5) + _fx_swoosh(w, h, t, '#ff2a6a', '#4a1030') + _fx_petals(w, h, t, '#4a2aa0', 6) + _fx_aura(w, h, t, '#ff3a9a', '#4a1038'),
        'Limbo': lambda w, h, t: _fx_spikes(w, h, t, '#a02ad0', 7) + _fx_run(w, h, t, '#ff5ae0', 3) + _fx_glitch(w, h, t, '#ff3ad8') + _fx_flash(w, h, t, '#ff8ae8', '#5a6af0'),
        'Baldix': lambda w, h, t: _fx_arc(w, h, t, '#2ad8ff', '#e8ffff', 0.17, 0, 0.2) + _fx_arc(w, h, t + 0.05, '#5aa0ff', '#ffffff', 0.83, 1, 0.2),
        'Bellona': lambda w, h, t: _fx_spikes(w, h, t, '#c01a28', 9) + _fx_pulse(w, h, t, '#ff3a4a', '#4a0c14') + _fx_drops(w, h, t, '#ff2a3a', 5) + _fx_lightning(w, h, t, '#7a5af8', '#f0e8ff', 2.7),
        'Malicia': lambda w, h, t: _fx_ribbons(w, h, t, '#f0dcd0', '#d01a1a') + _fx_eyes(w, h, t, '#ffa030') + _fx_tendrils(w, h, t, '#07020a', 2, 5),
        'Verus Hilla': lambda w, h, t: _fx_souls(w, h, t, '#b8f020', 5) + _fx_slash(w, h, t, '#d8ff60', 1.8) + _fx_slash(w, h, t + 0.9, '#8ac81a', 2.6) + _fx_candles(w, h, t, '#ff4a6a', '#ffd0d8'),
        'Jupiter': lambda w, h, t: _fx_bands(w, h, t, ('#46e8a0', '#7a3ff0')) + _fx_orbits(w, h, t, '#8a6a1a', '#ffd25a') + _fx_planet(w, h, t),
    }
    fn = table.get(name)
    return fn


def _fx_card_set(name, c):
    """Three different effect mixes for a theme's panels (each panel takes its own, so no two look alike)."""
    a, rim = c['accent'], c['rim']
    t = {
        'Black Mage': [lambda w, h, t: _fx_haze(w, h, t, '#2a0610', '#a01830') + _fx_puffs(w, h, t, '#020001', '#3a0a14', 14, 1),
                       lambda w, h, t: _fx_sigil(w, h, t, '#8a1a2c') + _fx_wisps(w, h, t, '#0a0204', '#5a1020', 5, 2, 0.8) + _fx_embers(w, h, t, '#c01a30', 6, 0.5),
                       lambda w, h, t: _fx_puffs(w, h, t, '#050102', '#4a0c18', 16, 3) + _fx_wisps(w, h, t, '#020001', '#3a0a14', 5, 3, 1.2) + _fx_embers(w, h, t, '#e02a40', 4, 0.7)],
        'Damien': [lambda w, h, t: _fx_flames(w, h, t, '#c01a48', '#ff5a8a', 6, 0.62, 1),
                   lambda w, h, t: _fx_flames(w, h, t, '#07020a', mix(rim, '#000000', 0.35), 6, 0.5) + _fx_embers(w, h, t, rim, 7, 0.6),
                   lambda w, h, t: _fx_embers(w, h, t, '#ff5a8a', 9, 1.0)],
        'Malefic Star': [lambda w, h, t: _fx_ring(w, h, t, '#ffd25a', 18, 0.2) + _fx_halo(w, h, t, '#ffd25a', '#c070ff'),
                         lambda w, h, t: _fx_bolt(w, h, t, '#a060ff', '#f4e4ff', 2, False, 5) + _fx_sparkle(w, h, t, '#f4e4ff', 6),
                         lambda w, h, t: _fx_orbit(w, h, t, '#d8a8ff', 6, 2) + _fx_sparkle(w, h, t, '#ffd25a', 5)],
        'Seren': [lambda w, h, t: _fx_burst(w, h, t, '#6a5a24', 14) + _fx_glint(w, h, t, '#4a3e1a', '#8a7634', 3.6),
                  lambda w, h, t: _fx_shock(w, h, t, '#8a7634', 3) + _fx_feathers(w, h, t, '#e8dca8', 9),
                  lambda w, h, t: _fx_glint(w, h, t, '#4a3e1a', '#9a8640', 2.8) + _fx_sparkle(w, h, t, '#f4e8b8', 6, 2) + _fx_burst(w, h, t, '#5a4c20', 10)],
        'Kalos': [lambda w, h, t: _fx_flames(w, h, t, '#a03a0c', '#ff8a28', 10, 0.6, 2) + _fx_flames(w, h, t + 0.7, '#e8801c', '#ffe08a', 14, 0.34, 5) + _fx_embers(w, h, t, '#ffd070', 10, 0.8),
                  lambda w, h, t: _fx_cracks(w, h, t, '#6a2a08', '#ffb040', 5, 3) + _fx_embers(w, h, t, '#ff9a30', 9, 0.6),
                  lambda w, h, t: _fx_cracks(w, h, t, '#5a2206', '#ff8a28', 4, 5) + _fx_flames(w, h, t, '#8a2a08', '#ff9a30', 7, 0.45, 4) + _fx_embers(w, h, t, '#ffd070', 6, 1.0)],
        'Kaling': [lambda w, h, t: _fx_smoke(w, h, t, '#0a0414', 5) + _fx_swoosh(w, h, t, '#ff2a6a', '#4a1030'),
                   lambda w, h, t: _fx_petals(w, h, t, '#4a2aa0', 8) + _fx_petals(w, h, t + 1.3, '#ff3a9a', 5),
                   lambda w, h, t: _fx_swoosh(w, h, t, '#ff2a6a', '#4a1030') + _fx_petals(w, h, t, '#6a3ad0', 5)],
        'Limbo': [lambda w, h, t: _fx_spikes(w, h, t, '#a02ad0', 7) + _fx_glitch(w, h, t, '#ff3ad8'),
                  lambda w, h, t: _fx_run(w, h, t, '#ff5ae0', 3) + _fx_flash(w, h, t, '#ff8ae8', '#5a6af0'),
                  lambda w, h, t: _fx_glitch(w, h, t, '#5a6af0') + _fx_run(w, h, t, '#a02ad0', 2)],
        'Baldix': [lambda w, h, t: _fx_arc(w, h, t, '#2ad8ff', '#e8ffff', 0.5, 0, 0.3),
                   lambda w, h, t: _fx_arc(w, h, t, '#5aa0ff', '#ffffff', 0.3, 2, 0.2) + _fx_arc(w, h, t + 0.04, '#2ad8ff', '#e8ffff', 0.72, 3, 0.2),
                   lambda w, h, t: _fx_arc(w, h, t, '#2ad8ff', '#e8ffff', 0.8, 5, 0.14) + _fx_lightning(w, h, t, '#2ad8ff', '#ffffff', 2.4, 4)],
        'Bellona': [lambda w, h, t: _fx_spikes(w, h, t, '#c01a28', 9) + _fx_pulse(w, h, t, '#ff3a4a', '#4a0c14'),
                    lambda w, h, t: _fx_drops(w, h, t, '#ff2a3a', 6) + _fx_lightning(w, h, t, '#7a5af8', '#f0e8ff', 3.1, 2),
                    lambda w, h, t: _fx_lightning(w, h, t, '#7a5af8', '#f0e8ff', 2.2, 5) + _fx_pulse(w, h, t, '#c01a28', '#3a0a10', 4)],
        'Malicia': [lambda w, h, t: _fx_ribbons(w, h, t, '#f0dcd0', '#d01a1a'),
                    lambda w, h, t: _fx_eyes(w, h, t, '#ffa030') + _fx_tendrils(w, h, t, '#07020a', 2, 5),
                    lambda w, h, t: _fx_tendrils(w, h, t, '#07020a', 3, 7) + _fx_ribbons(w, h, t + 1.3, '#ffb060', '#8a1010')],
        'Verus Hilla': [lambda w, h, t: _fx_souls(w, h, t, '#b8f020', 6),
                        lambda w, h, t: _fx_slash(w, h, t, '#d8ff60', 1.8) + _fx_slash(w, h, t + 0.9, '#8ac81a', 2.6),
                        lambda w, h, t: _fx_candles(w, h, t, '#ff4a6a', '#ffd0d8') + _fx_souls(w, h, t, '#b8f020', 3)],
        'Jupiter': [lambda w, h, t: _fx_bands(w, h, t, ('#46e8a0', '#7a3ff0')),
                    lambda w, h, t: _fx_orbits(w, h, t, '#8a6a1a', '#ffd25a'),
                    lambda w, h, t: _fx_planet(w, h, t) + _fx_orbits(w, h, t + 1.0, '#8a6a1a', '#ffd25a')],
    }
    return t.get(name)


_fx_widgets = set()
_fx_job = None
_fx_cache = {}
_fx_card_cache = {}


def _fx_card_functions():
    if not fx_enabled() or current_theme not in BOSS_LOOKS:
        return None
    if current_theme not in _fx_card_cache:
        _fx_card_cache[current_theme] = _fx_card_set(current_theme, build_palette(current_theme))
    return _fx_card_cache[current_theme]


def fx_enabled():
    try:
        from src.common import prefs
        return bool(prefs.get('theme_fx', True))
    except Exception:
        return True


def _fx_function():
    """The effect of the active theme (None when it has none or effects are off)."""
    if not fx_enabled() or current_theme not in BOSS_LOOKS:
        return None
    if current_theme not in _fx_cache:
        _fx_cache[current_theme] = _fx_set_for(current_theme, build_palette(current_theme))
    return _fx_cache[current_theme]


def _fx_tick():
    global _fx_job
    _fx_job = None
    now = time.time()
    for widget in list(_fx_widgets):
        try:
            if not widget.winfo_exists():
                _fx_widgets.discard(widget)
            elif widget.winfo_viewable():
                widget._fx_paint(now)
        except tk.TclError:
            _fx_widgets.discard(widget)
    if _fx_widgets and tk._default_root is not None:
        _fx_job = tk._default_root.after(int(1000 / FX_FPS), _fx_tick)


def _fx_register(widget):
    global _fx_job
    _fx_widgets.add(widget)
    if _fx_job is None and tk._default_root is not None:
        _fx_job = tk._default_root.after(int(1000 / FX_FPS), _fx_tick)


def _fx_unregister(widget):
    if widget in _fx_widgets:
        _fx_widgets.discard(widget)
        try:
            widget.delete('fx')
        except tk.TclError:
            pass


def _clip_segment(x0, y0, x1, y1, cw, ch):
    """Liang-Barsky: the part of a segment inside the box (0, 0, cw, ch), or None."""
    dx, dy = x1 - x0, y1 - y0
    t0, t1 = 0.0, 1.0
    for p, q in ((-dx, x0), (dx, cw - x0), (-dy, y0), (dy, ch - y0)):
        if p == 0:
            if q < 0:
                return None
        else:
            r = q / p
            if p < 0:
                if r > t1:
                    return None
                t0 = max(t0, r)
            else:
                if r < t0:
                    return None
                t1 = min(t1, r)
    return x0 + t0 * dx, y0 + t0 * dy, x0 + t1 * dx, y0 + t1 * dy


def _clip_runs(pts, cw, ch):
    """A polyline cut at the box: the pieces that lie inside it (so a line is trimmed, not bent along the edge)."""
    runs, cur = [], []
    for k in range(0, len(pts) - 2, 2):
        seg = _clip_segment(pts[k], pts[k + 1], pts[k + 2], pts[k + 3], cw, ch)
        if seg is None:
            if len(cur) >= 4:
                runs.append(cur)
            cur = []
            continue
        if cur and (abs(cur[-2] - seg[0]) > 1e-6 or abs(cur[-1] - seg[1]) > 1e-6):
            if len(cur) >= 4:
                runs.append(cur)
            cur = []
        if not cur:
            cur = [seg[0], seg[1]]
        cur += [seg[2], seg[3]]
        if abs(seg[2] - pts[k + 2]) > 1e-6 or abs(seg[3] - pts[k + 3]) > 1e-6:      # it left the box here
            runs.append(cur)
            cur = []
    if len(cur) >= 4:
        runs.append(cur)
    return runs


def _taper(x, y, cw, ch):
    """1 in the middle of a box, easing to 0 at its edges: what makes an effect fade out instead of being cut off."""
    mx, my = min(cw * 0.2, 26.0), min(ch * 0.3, 9.0)
    f = min(1.0, x / mx, (cw - x) / mx, y / my, (ch - y) / my)
    f = max(0.0, f)
    return f * f * (3 - 2 * f)


def _line_pieces(run, cw, ch):
    """A polyline cut into pieces that each have one taper value (1 in the middle, less near the edges). Only the parts near
    an edge are cut finely."""
    pts = [(run[i], run[i + 1]) for i in range(0, len(run), 2)]
    fine = []
    for k in range(len(pts) - 1):
        (x0, y0), (x1, y1) = pts[k], pts[k + 1]
        n = 1
        if min(_taper(x0, y0, cw, ch), _taper(x1, y1, cw, ch)) < 1.0:
            n = max(1, min(6, int(math.hypot(x1 - x0, y1 - y0) / 5)))
        for j in range(n):
            a, b = j / n, (j + 1) / n
            fine.append(((x0 + (x1 - x0) * a, y0 + (y1 - y0) * a), (x0 + (x1 - x0) * b, y0 + (y1 - y0) * b)))
    out, cur = [], None
    for (p0, p1) in fine:
        f = _taper((p0[0] + p1[0]) / 2, (p0[1] + p1[1]) / 2, cw, ch)
        if f >= 0.999:
            if cur is not None and cur[0] == 1.0 and cur[1][-1] == p0:
                cur[1].append(p1)
            else:
                cur = [1.0, [p0, p1]]
                out.append(cur)
        else:
            cur = [f, [p0, p1]]
            out.append(cur)
    return out


def draw_shapes(canvas, shapes, tag='fx', dx=0, dy=0, clip=None, flip=0, fade=None):
    """Draws effect primitives. CLIP = (w, h) keeps everything inside that box. FADE is the colour of the surface behind:
    with it, everything tapers toward the box's edges (thinner and paler) instead of ending in a hard cut.
    FLIP (a width) mirrors the drawing left to right inside that width, for the right-hand half of a symmetrical pair."""
    for sh in shapes:
        kind = sh[0]
        pts = list(sh[1])
        pieces = None
        if clip and kind == 'l':
            pieces = []
            for run in _clip_runs(pts, clip[0], clip[1]):
                if fade:
                    for f, seq in _line_pieces(run, clip[0], clip[1]):
                        pieces.append((f, [v for p in seq for v in p]))
                else:
                    pieces.append((1.0, run))
        else:
            f = 1.0
            if clip:
                pts = [min(max(v, 0), clip[0] if i % 2 == 0 else clip[1]) for i, v in enumerate(pts)]
                if kind == 'o' and (pts[2] - pts[0] < 1 or pts[3] - pts[1] < 1):
                    continue
                if fade:
                    f = _taper(sum(pts[0::2]) / (len(pts) / 2), sum(pts[1::2]) / (len(pts) / 2), clip[0], clip[1])
                    if f < 0.04:
                        continue
            pieces = [(f, pts)]
        for f, run in pieces:
            color = sh[2] if f >= 0.999 or not fade else mix(fade, sh[2], f ** 1.3)
            if flip:
                run = [(flip - v) if i % 2 == 0 else v for i, v in enumerate(run)]
                if kind == 'o' and run[0] > run[2]:
                    run[0], run[2] = run[2], run[0]
            run = [v + (dx if i % 2 == 0 else dy) for i, v in enumerate(run)]
            if kind == 'p':
                canvas.create_polygon(*run, fill=color, outline='', tags=tag)
            elif kind == 'l':
                canvas.create_line(*run, fill=color, width=max(0.8, sh[3] * (0.45 + 0.55 * f)), capstyle='round',
                                   joinstyle='round', tags=tag)
            else:
                canvas.create_oval(*run, fill=color, outline='', tags=tag)


def _margin():
    """Empty room kept around each button of a shaped (boss) look, so neighbours never touch and nothing is cut."""
    look = LOOKS.get(STYLE)
    return 4 if look and look.get('shape') else 0


class CrystalButton(tk.Canvas):
    """A ruby-glass button. Only used for things that do something.

    kinds: primary (bright ruby), dark (deep ruby), soft (smoked glass), success (green)."""

    KINDS = {}                # filled in by apply_palette() from the active theme

    def __init__(self, parent, text='', command=None, kind='primary', width=None, height=34,
                 size=10, icon=None, tip='', hue=None, symbol=None, role=None, **kwargs):
        self._role = role                     # 'tab' for the tabs and the menu bar
        self._bh = height
        self._shape_parent = parent           # known before the widget exists, so the width can use this button's own shape
        self._symbol = symbol                 # 'play' or 'stop': a shape drawn before the text (not a font symbol)
        self._hue = hue                       # its own color (0..1 on the color wheel) instead of the theme's
        self._icon = icon                     # draws a small picture (see speed_icon) instead of text
        self._icon_ref = None
        self._font = btn_font(size)
        self._text = text
        self._kind = kind
        self._command = command
        self._state = 'normal'
        self._hover = False
        self._down = False
        self._auto = not width                # its width follows the text (and the theme's font)
        self._min_w = width or 0              # a given width is a minimum: wide lettering (pixel fonts) widens the button
        w = self._fit(width)
        self._mx = _margin()
        kwargs.setdefault('takefocus', False)
        super().__init__(parent, width=w + 2 * self._mx, height=height + 3, bg=bg_of(parent), bd=0,
                         highlightthickness=0, cursor='hand2', **kwargs)
        self._bw, self._bh = w, height
        self._frame()
        self.bind('<Enter>', lambda e: self._set_hover(True))
        self.bind('<Leave>', lambda e: self._set_hover(False))
        self.bind('<ButtonPress-1>', self._press)
        self.bind('<ButtonRelease-1>', self._release)
        if tip:
            attach_tip(self, tip)
        self._draw()

    def _frame(self):
        """The drawing keeps its own coordinates; the margin is made by showing a region that starts left of 0."""
        mx = self._mx
        tk.Canvas.configure(self, width=self._bw + 2 * mx, scrollregion=(-mx, 0, self._bw + mx, self._bh + 3))

    def _shape(self):
        """The silhouette of this button: the tab shape for tabs, otherwise one of the theme's family, picked by the
        panel the button sits in (so each section has its own)."""
        look = LOOKS.get(STYLE)
        if not look or not look.get('shape'):
            return None
        if self._role == 'tab' or self._bh < 28:          # tabs, and anything too short for a tall silhouette
            return 'tab'
        opts = SHAPE_SETS.get(STYLE) or [look['shape']]
        w = self._shape_parent
        while w is not None:
            if isinstance(w, Card):
                return opts[w._index % len(opts)]
            w = getattr(w, 'master', None)
        return opts[0]

    def _fit(self, width=None):
        """The button's width: the width asked for, or wider when the text (in this theme's font) needs it."""
        if self._icon:
            return width or 40
        need = self._font.measure(self._text) + (34 if not self._min_w else 16) + _shape_pad(self._shape())
        if self._symbol:
            need += 24
        return max(width or 0, need)

    def _colors(self):
        top, bottom, rim, fg, smoked = self.KINDS.get(self._kind, self.KINDS['primary'])
        if self._hue is not None:
            top, bottom, rim = tint(top, self._hue), tint(bottom, self._hue), tint(rim, self._hue)
        if self._state == 'disabled':
            return '#2A2A2A', '#121212', '#3A3A3A', '#7A7A7A', True
        if self._down:
            return darken(top, 0.25), darken(bottom, 0.25), darken(rim, 0.15), fg, smoked
        if self._hover:
            return lighten(top, 0.14), lighten(bottom, 0.10), lighten(rim, 0.15), fg, smoked
        return top, bottom, rim, fg, smoked

    def _draw(self):
        top, bottom, rim, fg, smoked = self._colors()
        self.delete('all')
        glow = None if smoked or self._state == 'disabled' else _rgb(GLOW) + (110,)
        shp = self._shape()
        img = crystal_image(self._bw, self._bh + 3, top, bottom, rim, radius=self._bh / 2,
                            sheen=0.5 if smoked else 1.0, smoked=smoked, shadow=not self._down, glow=glow, shape=shp)
        self.create_image(0, 0, image=img, anchor='nw')
        nx, ny = _nudge()
        tcx, tcy = _text_center(self._bw, self._bh, self._shape())
        y = tcy + (1 if self._down else 0) + ny
        if self._icon:
            px = max(10, int(self._bh * 0.8))
            self._icon_ref = speed_icon(self._icon, fg, px)
            self.create_image(self._bw / 2 + nx, y + 1, image=self._icon_ref)
            return
        x, anchor = tcx + nx, 'center'
        if self._symbol:                      # the shape and the text are centred together as one group
            size = max(8, round(self._bh * 0.34))
            gap = 8
            left = tcx - (size + gap + self._font.measure(self._text)) / 2 + nx
            for dy, color in ((1, darken(bottom, 0.5)), (0, fg)):
                if self._symbol == 'play':
                    self.create_polygon(left, y + dy - size * 0.62, left, y + dy + size * 0.62,
                                        left + size * 0.95, y + dy, fill=color, outline=color, width=1, tags='txt')
                else:
                    self.create_rectangle(left + 1, y + dy - size * 0.5, left + size * 0.95, y + dy + size * 0.5,
                                          fill=color, outline=color, tags='txt')
            x, anchor = left + size + gap, 'w'
        self.create_text(x, y + 1, text=self._text, font=self._font, fill=darken(bottom, 0.5), anchor=anchor, tags='txt')
        self.create_text(x, y, text=self._text, font=self._font, fill=fg, anchor=anchor, tags='txt')
        self._fx_sync()

    def _fx_sync(self):
        """The animated effect of a boss theme lives on the main buttons only."""
        if (self._kind == 'primary' and not self._icon and self._state != 'disabled' and self._bw >= 70
                and _fx_function() is not None):
            _fx_register(self)
        else:
            _fx_unregister(self)

    def _fx_paint(self, now):
        fn = _fx_function()
        self.delete('fx')
        if fn is None or self._state == 'disabled':
            return
        i = 3                                                          # kept inside the button: nothing is cut by its edge
        draw_shapes(self, fn(self._bw - 2 * i, self._bh - 2 * i, now), dx=i, dy=i, clip=(self._bw - 2 * i, self._bh - 2 * i),
                    fade=darken(self._colors()[1], 0.15))
        top, bottom, _, fg, _ = self._colors()
        self._fx_plate(darken(bottom, 0.45) if sum(_rgb(fg)) > 400 else lighten(top, 0.12))   # a plate under the label: the effect stays around it
        if self.find_withtag('txt'):
            self.tag_lower('fx', 'txt')

    def _fx_plate(self, color):
        cx, cy = _text_center(self._bw, self._bh, self._shape())
        half = (self._font.measure(self._text) + (24 if self._symbol else 0)) / 2 + 9
        hh, c = self._bh * 0.29, 5
        x0, x1, y0, y1 = cx - half, cx + half, cy - hh, cy + hh
        self.create_polygon(x0 + c, y0, x1 - c, y0, x1, y0 + c, x1, y1 - c, x1 - c, y1, x0 + c, y1, x0, y1 - c, x0, y0 + c,
                            fill=color, outline='', tags='fx')

    def _set_hover(self, value):
        self._hover = value
        if not value:
            self._down = False
        self._draw()

    def _press(self, _):
        if self._state != 'disabled':
            self._down = True
            self._draw()

    def _release(self, e):
        was_down = self._down
        self._down = False
        self._draw()
        if was_down and self._state != 'disabled' and 0 <= e.x - self._mx <= self._bw and 0 <= e.y <= self._bh:
            if self._command:
                self._command()

    def configure(self, cnf=None, **kwargs):
        cnf = dict(cnf or {}, **kwargs)
        redraw = False
        for key in ('text', 'kind', 'command', 'state', 'symbol'):
            if key in cnf:
                value = cnf.pop(key)
                setattr(self, {'text': '_text', 'kind': '_kind', 'command': '_command',
                               'state': '_state', 'symbol': '_symbol'}[key], value)
                redraw = True
        for key in ('width', 'height', 'font', 'relief', 'bd', 'padx', 'pady', 'fg', 'foreground', 'bg',
                    'background', 'activebackground', 'activeforeground', 'takefocus', 'borderwidth'):
            cnf.pop(key, None)                    # plain-button options that make no sense here
        if cnf:
            super().configure(**cnf)
        if redraw:
            if not self._icon:
                fitted = self._fit(self._min_w)
                if fitted != self._bw:
                    self._bw = fitted
                    self._frame()
            self._draw()

    config = configure

    def invoke(self):
        if self._state != 'disabled' and self._command:
            self._command()

    def retheme(self):
        tk.Canvas.configure(self, bg=bg_of(self.master))
        self._mx = _margin()
        if not self._icon:
            self._bw = self._fit(self._min_w)
        self._frame()
        self._draw()


BubbleButton = CrystalButton          # (old name)


class IconToggle(tk.Canvas):
    """A small round glass button with a drawn icon, for an on / off setting. Deep when on.

    ICON is 'compact': arrows pointing in (click to shrink); while on it shows arrows pointing out (click to
    grow back). TIP is the text shown when the mouse rests on it."""

    def __init__(self, parent, icon='compact', command=None, size=24, tip='', **kwargs):
        self._size = size
        self._icon, self._command, self._tip_text = icon, command, tip
        self._on = False
        self._hover = False
        self._down = False
        self._tip = None
        self._after = None
        super().__init__(parent, width=size, height=size + 3, bg=bg_of(parent), bd=0, highlightthickness=0,
                         cursor='hand2', takefocus=False, **kwargs)
        self.bind('<Enter>', self._enter)
        self.bind('<Leave>', self._leave)
        self.bind('<ButtonPress-1>', lambda e: self._set_down(True))
        self.bind('<ButtonRelease-1>', self._release)
        self._draw()

    def set_on(self, on):
        self._on = bool(on)
        self._draw()

    def retheme(self):
        tk.Canvas.configure(self, bg=bg_of(self.master))
        self._draw()

    def _draw(self):
        top, bottom, rim, fg, smoked = CrystalButton.KINDS['dark' if self._on else 'soft']
        if self._hover:
            top, bottom, rim = lighten(top, 0.14), lighten(bottom, 0.10), lighten(rim, 0.15)
        s = self._size
        self.delete('all')
        self.create_image(0, 0, image=crystal_image(s, s + 3, top, bottom, rim, radius=s / 2,
                                                    sheen=0.5 if smoked else 1.0, smoked=smoked,
                                                    shadow=not self._down), anchor='nw')
        nx, ny = _nudge()
        cx, cy = s / 2 + nx, s / 2 + (1 if self._down else 0) + ny
        out = self._on                           # on: the arrows point outward (grow back)
        for sx, sy in ((-1, -1), (1, -1), (-1, 1), (1, 1)):
            near = (cx + sx * 2.6, cy + sy * 2.6)
            far = (cx + sx * 7.2, cy + sy * 7.2)
            tip, tail = (far, near) if out else (near, far)
            self.create_line(*tail, *tip, fill=fg, width=1.6, capstyle='round')
            self.create_line(tip[0], tip[1], tip[0] - sx * (3.4 if out else -3.4), tip[1], fill=fg, width=1.6,
                             capstyle='round')
            self.create_line(tip[0], tip[1], tip[0], tip[1] - sy * (3.4 if out else -3.4), fill=fg, width=1.6,
                             capstyle='round')

    def _set_down(self, value):
        self._down = value
        self._draw()

    def _release(self, e):
        was = self._down
        self._set_down(False)
        s = self._size
        if was and 0 <= e.x <= s and 0 <= e.y <= s and self._command:
            self._command()

    def _enter(self, _):
        self._hover = True
        self._draw()
        self._after = self.after(450, self._show)

    def _leave(self, _):
        self._hover = False
        self._down = False
        self._draw()
        if self._after is not None:
            self.after_cancel(self._after)
            self._after = None
        self._hide()

    def _show(self):
        self._after = None
        if self._tip is not None or not self._tip_text:
            return
        tip = tk.Toplevel(self)
        tip.withdraw()
        tip.overrideredirect(True)
        try:
            tip.attributes('-topmost', True)
        except tk.TclError:
            pass
        edge = tk.Frame(tip, bg=RUBY_LIGHT)
        edge.pack()
        body = tk.Frame(edge, bg=TIP_BODY)
        body.pack(padx=1, pady=1)
        text = self._tip_text if not self._on else 'Back to full size'
        tk.Label(body, text=text, bg=TIP_BODY, fg=TEXT, font=bold_font(9), padx=10, pady=6).pack()
        tip.update_idletasks()
        x = self.winfo_rootx()
        y = self.winfo_rooty() + self.winfo_height() + 6
        tip.geometry(f'+{x}+{y}')
        tip.deiconify()
        self._tip = tip

    def _hide(self):
        if self._tip is not None:
            self._tip.destroy()
            self._tip = None

    def destroy(self):
        self._hide()
        super().destroy()


class PillLabel(tk.Canvas):
    """The glass title bubble of a panel. A label, not a button."""

    def __init__(self, parent, text, index=None, tint=None, **kwargs):
        if index is None:
            index = TITLE_BY_NAME.get(text, 0)
        self._text, self._index = text, index
        self._tint = tint                                     # a function giving this panel's own color, or None
        top, bottom, rim, fg = self._colors()
        label = heading_image(text, 16, fg, shadow=darken(bottom, 0.5))       # Bubblegum Sans
        font = bold_font(10)
        w, h = (label.width() if label else font.measure(text)) + 54, 28
        super().__init__(parent, width=w, height=h + 3, bg=bg_of(parent), bd=0, highlightthickness=0, **kwargs)
        self._draw()

    def _colors(self):
        color = self._tint() if self._tint else None
        if color:
            top, bottom = lighten(color, 0.04), darken(color, 0.52)
            return top, bottom, lighten(color, 0.4), _readable_on(top, bottom)
        top, bottom, rim = TITLE_REDS[self._index % len(TITLE_REDS)]
        return top, bottom, rim, BTN_LABEL

    def _draw(self):
        text = self._text
        top, bottom, rim, fg = self._colors()
        label = heading_image(text, 16, fg, shadow=darken(bottom, 0.5))
        font = bold_font(10)
        w, h = (label.width() if label else font.measure(text)) + 54, 28
        tk.Canvas.configure(self, width=w, height=h + 3)
        self.delete('all')
        self._label = label                                   # keep a reference so Tk does not drop it
        self.create_image(0, 0, image=crystal_image(w, h + 3, top, bottom, rim, radius=h / 2), anchor='nw')
        nx, ny = _nudge()
        if label:
            self.create_image(w / 2 + nx, h / 2 + 1 + ny, image=label)
        else:
            self.create_text(w / 2 + nx, h / 2 + 1 + ny, text=text, font=font, fill=darken(bottom, 0.5))
            self.create_text(w / 2 + nx, h / 2 + ny, text=text, font=font, fill=fg)

    def retheme(self):
        tk.Canvas.configure(self, bg=bg_of(self.master))
        self._draw()


class StatusChip(tk.Canvas):
    """A small glass light with a label, e.g. RUNNING / STOPPED. A status, not a button."""

    KINDS = {}                # filled in by apply_palette() from the active theme

    def __init__(self, parent, text='', kind='off', width=130, **kwargs):
        self._bw, self._bh = width, 30
        self._font = btn_font(9)
        super().__init__(parent, width=width, height=33, bg=bg_of(parent), bd=0, highlightthickness=0, **kwargs)
        self.set(text, kind)

    def retheme(self):
        tk.Canvas.configure(self, bg=bg_of(self.master))
        self.set(*self._last)

    def set(self, text, kind):
        self._last = (text, kind)
        top, bottom, rim, fg, dot = self.KINDS[kind]
        self.delete('all')
        self.create_image(0, 0, image=crystal_image(self._bw, self._bh + 3, top, bottom, rim, sheen=0.7,
                                                    smoked=kind == 'off',
                                                    shape='lozenge' if LOOKS.get(STYLE, {}).get('shape') else None), anchor='nw')
        nx, ny = _nudge()
        self.create_oval(14 + nx, 11 + ny, 22 + nx, 19 + ny, fill=dot, outline='')
        self.create_text(30 + (self._bw - 30) / 2 - 6 + nx, 15 + ny, text=text, font=self._font, fill=fg)


class Slot(tk.Canvas):
    """A sunken rounded box that shows one value (bound to a StringVar).

    With COMMAND it is clickable: it lights up under the mouse, shows a hand, and calls COMMAND on click."""

    def __init__(self, parent, variable, width=214, height=24, command=None, **kwargs):
        super().__init__(parent, width=width, height=height, bg=bg_of(parent), bd=0, highlightthickness=0,
                         **kwargs)
        self._bw, self._bh = width, height
        self._var = variable
        self._command = command
        self._font = tkfont.Font(family=FONT, size=9, weight=WEIGHT)
        self._img = self.create_image(0, 0, image=rounded_image(width, height, INSET, BORDER), anchor='nw')
        self._text = self.create_text(12, height / 2, text='', font=self._font, fill=TEXT, anchor='w')
        if command is not None:
            cx, cy = width - 16, height / 2          # a small drawn triangle (no font symbol needed)
            self._arrow = self.create_polygon(cx - 4, cy - 2, cx + 4, cy - 2, cx, cy + 3, fill=MUTED, outline='')
            self.configure(cursor='hand2')
            self.bind('<Enter>', lambda e: self._hover(True))
            self.bind('<Leave>', lambda e: self._hover(False))
            self.bind('<ButtonRelease-1>', self._click)
        variable.trace_add('write', lambda *a: self._refresh())
        self._refresh()

    def retheme(self):
        tk.Canvas.configure(self, bg=bg_of(self.master))
        self.itemconfigure(self._img, image=rounded_image(self._bw, self._bh, INSET, BORDER))
        self.itemconfigure(self._text, fill=TEXT)
        if self._command is not None:
            self.itemconfigure(self._arrow, fill=MUTED)

    def _hover(self, on):
        self.itemconfigure(self._img, image=rounded_image(self._bw, self._bh, FIELD if on else INSET,
                                                          RUBY_LIGHT if on else BORDER))
        self.itemconfigure(self._arrow, fill=TEXT if on else MUTED)

    def _click(self, e):
        if 0 <= e.x <= self._bw and 0 <= e.y <= self._bh:
            self._command()

    def _refresh(self):
        text = self._var.get()
        room = self._bw - (40 if self._command is not None else 24)
        if self._font.measure(text) > room:                          # cut with ... instead of overflowing
            while len(text) > 1 and self._font.measure(text + '…') > room:
                text = text[:-1]
            text += '…'
        self.itemconfigure(self._text, text=text)


class PillTabs(tk.Canvas):
    """The small glass strip with the page buttons (View / Routing / Profits / Settings). Each one switches the page."""

    HEIGHT = 34
    EXTRA_HUES = (0.60, 0.50, 0.76)                  # File, Update, Theme: blue, teal, violet
    PAGE_HUES = (0.95, 0.07, 0.13, 0.33)             # View, Edit, Profits, Settings: pink, orange, gold, green
    COLORFUL = True                                  # False: all of them in the one color of the theme's accent

    def _hue(self, own):
        if self.COLORFUL:
            return own
        r, g, b = (v / 255 for v in _rgb(RUBY))
        return colorsys.rgb_to_hls(r, g, b)[0]

    def __init__(self, parent, notebook, extras=(), toggle=None, **kwargs):
        super().__init__(parent, bg=bg_of(parent), bd=0, highlightthickness=0, height=self.HEIGHT, **kwargs)
        self.notebook = notebook
        self.extras = list(extras)        # (label, callback) pairs shown before the pages, e.g. File / Update
        self.toggle = toggle              # (label, callback): an on / off button between the menus and the pages
        self.toggle_on = False
        self.toggle_button = None
        self.buttons = []
        self.extra_buttons = []
        notebook.bind('<<NotebookTabChanged>>', lambda e: self.refresh(), add='+')

    def build(self):
        for b in self.buttons + self.extra_buttons + ([self.toggle_button] if self.toggle_button else []):
            b.destroy()
        self.buttons = []
        self.extra_buttons = []
        self.toggle_button = None
        self.delete('all')
        names = [self.notebook.tab(t, 'text') for t in self.notebook.tabs()]
        font = btn_font(9)
        pad = _shape_pad('tab') + 8 if LOOKS.get(STYLE, {}).get('shape') else 0     # room for the tab shape's cut corners
        widths = [max(66, font.measure(n) + 28 + pad) for n in names]
        extra_widths = [max(66, font.measure(label) + 28 + pad) for label, _ in self.extras]
        gap = 30 if self.extras else 0                 # File / Update sit at the far left, the pages further right
        toggle_w = 24 if self.toggle else 0                  # a round icon button
        if self.toggle:
            gap = 14                                   # a modest space on each side of the toggle
        total = (sum(w + 5 for w in extra_widths) + gap + sum(w + 5 for w in widths)
                 + ((toggle_w + 5 + gap) if self.toggle else 0))
        self.configure(width=total + 1)
        x = 0
        for (label, callback), w, hue in zip(self.extras, extra_widths, self.EXTRA_HUES):
            hue = self._hue(hue)
            b = CrystalButton(self, label, kind='soft', width=w, height=24, size=9, hue=hue, role='tab')
            b.configure(command=lambda b=b, f=callback: f(b))
            self.create_window(x, 4, window=b, anchor='nw')
            x += max(w, b._bw) + 5
            self.extra_buttons.append(b)
        x += gap
        if self.toggle:
            b = IconToggle(self, 'compact', command=self.toggle[1], size=24, tip=self.toggle[0] + ' mode')
            b.set_on(self.toggle_on)
            self.create_window(x, 4, window=b, anchor='nw')
            self.toggle_button = b
            x += toggle_w + 5 + gap
        for i, (name, w) in enumerate(zip(names, widths)):
            b = CrystalButton(self, name, command=lambda i=i: self.notebook.select(i), kind='soft',
                              width=w, height=24, size=9, hue=self._hue(self.PAGE_HUES[i % len(self.PAGE_HUES)]), role='tab')
            self.create_window(x, 4, window=b, anchor='nw')
            x += max(w, b._bw) + 6
            self.buttons.append(b)
        self.configure(width=max(total, x) + 1)
        self.refresh()

    def retheme(self):
        tk.Canvas.configure(self, bg=bg_of(self.master))
        self.build()

    def set_toggle(self, on):
        """Lights the toggle button up (deep ruby) while it is on."""
        self.toggle_on = bool(on)
        if self.toggle_button is not None:
            self.toggle_button.set_on(on)

    def refresh(self):
        try:
            current = self.notebook.index(self.notebook.select())
        except Exception:
            current = 0
        for i, b in enumerate(self.buttons):
            b.configure(kind='primary' if i == current else 'soft')


class Card(ttk.Frame):
    """A smoked-glass panel with a ruby title bubble. Children are laid out inside it as usual."""

    _count = 0
    _uid_count = 0
    _queue = []                # panels waiting for their picture
    _pump_job = None

    def __init__(self, parent, name, **kwargs):
        self._uid = Card._uid_count
        Card._uid_count += 1
        kwargs.setdefault('style', 'Card.TFrame')
        kwargs.setdefault('padding', (14, 46, 14, 16))
        self._pad = tuple(kwargs['padding'])
        super().__init__(parent, **kwargs)
        # ttk measures place() coordinates from inside the padding, so the glass and the bubble are
        # placed with explicit sizes and negative offsets that land them on the panel's real corner.
        self._bg = tk.Canvas(self, bd=0, highlightthickness=0, bg=bg_of(parent))
        self._bg.place(x=-self._pad[0], y=-self._pad[1], width=40, height=60)
        tk.Misc.lower(self._bg)
        self._size = (0, 0)
        self._img = None
        self._pending = None
        self._dirty = False                   # the picture is older than the size
        self._cover = None                    # a flat stand-in drawn while the size is changing
        self._item = self._bg.create_image(0, 0, anchor='nw')
        self._index = TITLE_BY_NAME.get(name)
        if self._index is None:
            self._index = Card._count
            Card._count += 1
        self._title = None
        self.set_title(name)
        self.bind('<Configure>', self._resize, add='+')
        self.bind('<Map>', self._mapped, add='+')

    def add_info(self, text):
        """Puts a small (i) in the top right corner of the panel; hovering over it shows TEXT."""
        if getattr(self, '_info', None) is not None:
            self._info.destroy()
        self._info = InfoTip(self, text)
        self._info.place(relx=1.0, x=self._pad[2] - 12, y=-self._pad[1] + 12, anchor='ne')
        tk.Misc.lift(self._info)

    def set_title(self, name):
        if self._title is not None:
            self._title.destroy()
        self._title = PillLabel(self, name, index=self._index, tint=self._neon)
        self._place_title()

    def _neon(self):
        """This panel's own color in themes that have a neon list (every panel a different one)."""
        return NEON[self._uid % len(NEON)] if RAINBOW_RIM and NEON else None

    def _place_title(self):
        w = self._size[0] or 40
        self._title.place(x=-self._pad[0] + w / 2, y=-self._pad[1] + 9, anchor='n')

    def _resize(self, e):
        size = (max(e.width, 40), max(e.height, 60))
        if size == self._size:
            return
        self._size = size
        self._bg.place_configure(x=-self._pad[0], y=-self._pad[1], width=size[0], height=size[1])
        self._place_title()
        tk.Misc.lift(self._title)
        # Draw at once the first time (so the panel is never blank). While the size is changing, only a flat
        # stand-in is stretched (a few canvas coordinates, instant); the real picture is built once the size has
        # settled, one panel per tick, so dragging an edge never waits for any picture.
        if self._img is None:
            self._draw()
            return
        self._dirty = True
        w, h = size
        if self._cover is None:
            self._cover = self._bg.create_rectangle(0, 0, w - 1, h - 1, width=1)
        else:
            self._bg.coords(self._cover, 0, 0, w - 1, h - 1)
        self._bg.itemconfigure(self._cover, fill=CARD, outline=lighten(RIM, 0.2), state='normal')
        if self._pending is not None:
            self.after_cancel(self._pending)
        self._pending = self.after(90, self._settled)

    def _settled(self):
        self._pending = None
        if not self.winfo_viewable():
            return                            # drawn when the page is shown again (see _mapped)
        Card._queue.append(self)
        if Card._pump_job is None:
            Card._pump_job = self.after(1, Card._pump)

    @classmethod
    def _pump(cls):
        """Builds one waiting panel picture per tick, so the window stays responsive while many redraw."""
        cls._pump_job = None
        last = None
        while cls._queue:
            card = cls._queue.pop(0)
            try:
                if card._dirty:
                    card._draw()
                last = card
            except tk.TclError:
                continue
            break
        if cls._queue and last is not None:
            try:
                cls._pump_job = last.after(1, cls._pump)
            except tk.TclError:
                cls._queue.clear()

    def _mapped(self, e=None):
        if self._dirty and self._pending is None and self not in Card._queue:
            self._settled()

    def _draw(self):
        self._pending = None
        self._dirty = False
        self._img = panel_image(self._size[0], self._size[1], tint=self._neon())
        self._bg.itemconfigure(self._item, image=self._img)
        if self._cover is not None:
            self._bg.itemconfigure(self._cover, state='hidden')
        self._fx_sync()

    def retheme(self):
        self._bg.configure(bg=bg_of(self.master))
        if self._size != (0, 0):
            self._draw()

    def delete(self, tag):
        self._bg.delete(tag)

    def _fx_sync(self):
        if _fx_card_functions() is not None:
            _fx_register(self)
        else:
            _fx_unregister(self)

    def _fx_paint(self, now):
        """The theme's effects on the panel, always in balanced pairs: whatever fills the left fills the right too
        (mirrored, and a little out of step so it never looks stamped). Each panel takes its own mix and layout."""
        fns = _fx_card_functions()
        self._bg.delete('fx')
        W, H = self._size
        if not fns or W < 120 or self._dirty:
            return
        i = self._index
        fn = fns[(i + i // 3) % len(fns)]
        fn2 = fns[(i + 1 + i // 2) % len(fns)]
        place = (i * 2 + i // 3 + 1) % 3
        sp = 0.8 + 0.1 * (i % 4)

        def pair(f, w, h, y, x_left, x_right, phase):
            draw_shapes(self._bg, f(w, h, now * sp + phase), dx=x_left, dy=y, clip=(w, h), fade=CARD)
            draw_shapes(self._bg, f(w, h, now * sp + phase + 1.9), dx=x_right, dy=y, clip=(w, h), flip=w, fade=CARD)

        if place == 0:                                    # a strip along the whole top edge, accents in both bottom corners
            draw_shapes(self._bg, fn(W - 40, 30, now * sp + i * 1.37), dx=20, dy=7, clip=(W - 40, 30), fade=CARD)
            main_bottom = False
        elif place == 1:                                  # a strip along the whole bottom edge, accents beside the title
            draw_shapes(self._bg, fn(W - 40, 30, now * sp + i * 1.37), dx=20, dy=H - 38, clip=(W - 40, 30), fade=CARD)
            main_bottom = True
        else:                                             # both top corners, and both bottom corners
            rw = int(W * 0.34)
            pair(fn, rw, 32, 6, 14, W - 14 - rw, i * 1.37)
            main_bottom = False
        if H > 100:
            cw = int(W * 0.32)
            if main_bottom:
                pair(fn2, cw, 32, 6, 14, W - 14 - cw, i * 2.9 + 4)
            else:
                pair(fn2, cw, 34, H - 42, 14, W - 14 - cw, i * 2.9 + 4)

    def flush(self):
        """Draws a size change that is still waiting, right now."""
        if self._dirty:
            if self._pending is not None:
                self.after_cancel(self._pending)
            if self in Card._queue:
                Card._queue.remove(self)
            self._draw()

    def configure(self, cnf=None, **kwargs):
        cnf = dict(cnf or {}, **kwargs)
        if 'text' in cnf:
            self.set_title(cnf.pop('text'))
        if cnf:
            super().configure(**cnf)

    config = configure


class InfoTip(tk.Canvas):
    """A small (i) circle. Hover over it and a note appears; move away and it goes."""

    def __init__(self, parent, text, size=20, **kwargs):
        super().__init__(parent, width=size, height=size, bg=bg_of(parent), bd=0, highlightthickness=0,
                         cursor='question_arrow', **kwargs)
        self._text = text
        self._tip = None
        self._after = None
        self._circle = self.create_oval(2, 2, size - 2, size - 2, fill=TIP_BG, outline=RUBY_LIGHT, width=1.4)
        self._glyph = self.create_text(size / 2, size / 2 + 0.5, text='i', fill=TIP_FG, font=bold_font(9))
        self.bind('<Enter>', self._enter)
        self.bind('<Leave>', self._leave)

    def retheme(self):
        tk.Canvas.configure(self, bg=bg_of(self.master))
        self.itemconfigure(self._circle, fill=TIP_BG, outline=RUBY_LIGHT)
        self.itemconfigure(self._glyph, fill=TIP_FG)

    def _enter(self, _):
        self.itemconfigure(self._circle, fill=TIP_HOVER)
        self._after = self.after(180, self._show)

    def _leave(self, _):
        self.itemconfigure(self._circle, fill=TIP_BG)
        if self._after is not None:
            self.after_cancel(self._after)
            self._after = None
        self._hide()

    def _show(self):
        self._after = None
        if self._tip is not None:
            return
        tip = tk.Toplevel(self)
        tip.withdraw()
        tip.overrideredirect(True)
        try:
            tip.attributes('-topmost', True)
        except tk.TclError:
            pass
        edge = tk.Frame(tip, bg=RUBY_LIGHT)
        edge.pack()
        body = tk.Frame(edge, bg=TIP_BODY)
        body.pack(padx=1, pady=1)
        tk.Label(body, text=self._text, justify='left', wraplength=300, bg=TIP_BODY, fg=TEXT,
                 font=bold_font(9), padx=12, pady=9).pack()
        tip.update_idletasks()
        w, h = tip.winfo_reqwidth(), tip.winfo_reqheight()
        x = self.winfo_rootx() + self.winfo_width() - w
        y = self.winfo_rooty() + self.winfo_height() + 6
        x = max(0, min(x, self.winfo_screenwidth() - w - 4))
        if y + h > self.winfo_screenheight() - 4:
            y = self.winfo_rooty() - h - 6
        tip.geometry(f'+{x}+{y}')
        tip.deiconify()
        self._tip = tip

    def _hide(self):
        if self._tip is not None:
            self._tip.destroy()
            self._tip = None

    def destroy(self):
        self._hide()
        super().destroy()


class Well(tk.Canvas):
    """A sunken rounded box. Put children into `.body`."""

    def __init__(self, parent, radius=14, pad=7, **kwargs):
        super().__init__(parent, bg=bg_of(parent), bd=0, highlightthickness=0, **kwargs)
        self._radius, self._pad = radius, pad
        self.body = tk.Frame(self, bg=INSET)
        self._img = self.create_image(0, 0, anchor='nw')
        self._win = self.create_window(pad, pad, window=self.body, anchor='nw')
        self._size = (0, 0)
        self._pending = None
        self.bind('<Configure>', self._resize)

    def retheme(self):
        tk.Canvas.configure(self, bg=bg_of(self.master))
        self._draw()

    def _draw(self):
        self._pending = None
        w, h = max(self.winfo_width(), 30), max(self.winfo_height(), 30)
        self.itemconfigure(self._img, image=rounded_image(w, h, INSET, BORDER, radius=self._radius))
        self.tag_lower(self._img)
        if getattr(self, '_cover', None) is not None:
            self.itemconfigure(self._cover, state='hidden')

    def _resize(self, e):
        size = (max(e.width, 30), max(e.height, 30))
        if size == self._size:
            return
        first, self._size = self._size == (0, 0), size
        self.itemconfigure(self._win, width=max(1, size[0] - 2 * self._pad), height=max(1, size[1] - 2 * self._pad))
        if first:
            self._draw()                          # never blank the first time
            return
        w, h = size                               # while the size changes: a flat stand-in, the picture once it settles
        if getattr(self, '_cover', None) is None:
            self._cover = self.create_rectangle(0, 0, w - 1, h - 1)
            self.tag_lower(self._cover, self._win)
        else:
            self.coords(self._cover, 0, 0, w - 1, h - 1)
        self.itemconfigure(self._cover, fill=INSET, outline=BORDER, state='normal')
        if self._pending is not None:
            self.after_cancel(self._pending)
        self._pending = self.after(90, self._draw)


# ---- plain tk buttons become glass buttons -------------------------------------------------------
def _glass_button(parent=None, **kwargs):
    """Used instead of tk.Button, so the Edit and Settings pages get the same look."""
    text = kwargs.get('text', '')
    chars = kwargs.get('width')
    width = None
    if isinstance(chars, int) and chars > 0:
        width = max(34, chars * 9 + 20)
    button = CrystalButton(parent, text=text, command=kwargs.get('command'), kind='soft',
                           width=width or max(40, btn_font(9).measure(text) + 26), height=28, size=9)
    if kwargs.get('state') == 'disabled':
        button.configure(state='disabled')
    return button


# ---- global styling ------------------------------------------------------------------------------
def _dark_title_bar(root):
    """Black title bar on Windows 10/11 (ignored elsewhere)."""
    if sys.platform != 'win32':
        return
    try:
        import ctypes
        root.update_idletasks()
        hwnd = ctypes.windll.user32.GetParent(root.winfo_id()) or root.winfo_id()
        dwm = ctypes.windll.dwmapi.DwmSetWindowAttribute
        # dark mode, caption, border and caption text, all in the theme's colors
        def bgr(c):                                              # colors are 0x00BBGGRR
            r, g, b = _rgb(c)
            return (b << 16) | (g << 8) | r
        for attr, value in ((20, 1), (19, 1), (35, bgr(BG)), (34, bgr(FRAME)), (36, bgr(TEXT))):
            dwm(hwnd, attr, ctypes.byref(ctypes.c_int(value)), 4)
    except Exception:
        pass


def apply_theme(root):
    """Colors and fonts for the whole window. Call once, right after creating the root window,
    before any widgets are built."""
    root.configure(bg=BG)
    for name in ('TkDefaultFont', 'TkTextFont', 'TkMenuFont', 'TkHeadingFont', 'TkCaptionFont'):
        try:
            tkfont.nametofont(name).configure(family=FONT, size=10, weight=WEIGHT)
        except Exception:
            pass
    try:
        tkfont.nametofont('TkFixedFont').configure(family=MONO, size=10, weight=WEIGHT)
    except Exception:
        pass

    tk.Button = _glass_button                  # every plain button elsewhere in the program turns to glass
    tk.Scrollbar = ttk.Scrollbar               # and the scroll bars follow the dark style below

    style = ttk.Style(root)
    try:
        style.theme_use('clam')
    except Exception:
        pass
    style.configure('.', background=BG, foreground=TEXT, bordercolor=BG, lightcolor=BG, darkcolor=BG,
                    troughcolor=INSET, focuscolor=BG)
    style.configure('TFrame', background=BG)
    style.configure('Card.TFrame', background=CARD)
    style.configure('TLabel', background=BG, foreground=TEXT)
    style.configure('TNotebook', background=BG, borderwidth=0, tabmargins=0, padding=0)
    style.layout('TNotebook.Tab', [])                         # the glass buttons replace the tab strip
    style.configure('TCheckbutton', background=CARD, foreground=TEXT, focuscolor=CARD,
                    indicatorbackground=INSET, indicatorforeground=ON_ACCENT, indicatorrelief='flat',
                    bordercolor=RIM, lightcolor=INSET, darkcolor=INSET)
    style.map('TCheckbutton', background=[('active', CARD)], foreground=[('active', RUBY_LIGHT)],
              indicatorbackground=[('selected', RUBY), ('active', SURFACE)])
    style.configure('TRadiobutton', background=CARD, foreground=TEXT, focuscolor=CARD,
                    indicatorbackground=INSET, indicatorforeground=ON_ACCENT)
    style.map('TRadiobutton', background=[('active', CARD)], foreground=[('active', RUBY_LIGHT)],
              indicatorbackground=[('selected', RUBY)])
    style.configure('TCombobox', fieldbackground=INSET, background=SURFACE, foreground=TEXT,
                    arrowcolor=RUBY_LIGHT, bordercolor=RIM, lightcolor=INSET, darkcolor=INSET)
    style.map('TCombobox', fieldbackground=[('readonly', INSET)], foreground=[('readonly', TEXT)],
              selectbackground=[('readonly', INSET)], selectforeground=[('readonly', TEXT)])
    style.configure('TMenubutton', background=SURFACE, foreground=TEXT, arrowcolor=RUBY_LIGHT,
                    bordercolor=RIM, lightcolor=SURFACE, darkcolor=SURFACE, padding=(8, 3))
    style.map('TMenubutton', background=[('active', SURFACE_HI)])
    style.configure('TScrollbar', background=SCROLL, troughcolor=INSET, bordercolor=INSET,
                    arrowcolor=RUBY_LIGHT, lightcolor=SCROLL, darkcolor=SCROLL, gripcount=0)
    style.map('TScrollbar', background=[('active', RUBY_DARK), ('pressed', RUBY)])

    add = root.option_add
    add('*Label.background', CARD)
    add('*Label.foreground', TEXT)
    add('*Frame.background', CARD)
    add('*Canvas.background', CARD)
    for kind in ('Entry', 'Spinbox'):
        add(f'*{kind}.background', INSET)
        add(f'*{kind}.foreground', TEXT)
        add(f'*{kind}.relief', 'flat')
        add(f'*{kind}.highlightThickness', 1)
        add(f'*{kind}.highlightBackground', BORDER)
        add(f'*{kind}.highlightColor', RUBY)
        add(f'*{kind}.insertBackground', RUBY_LIGHT)
        add(f'*{kind}.selectBackground', RUBY)
        add(f'*{kind}.selectForeground', ON_ACCENT)
        add(f'*{kind}.disabledBackground', DEEP)
        add(f'*{kind}.disabledForeground', MUTED)
        add(f'*{kind}.readonlyBackground', DEEP)
    for kind in ('Listbox', 'Text'):
        add(f'*{kind}.background', INSET)
        add(f'*{kind}.foreground', TEXT)
        add(f'*{kind}.relief', 'flat')
        add(f'*{kind}.highlightThickness', 1)
        add(f'*{kind}.highlightBackground', BORDER)
        add(f'*{kind}.highlightColor', RUBY)
        add(f'*{kind}.selectBackground', RUBY)
        add(f'*{kind}.selectForeground', ON_ACCENT)
        add(f'*{kind}.borderWidth', 0)
    for kind in ('Checkbutton', 'Radiobutton'):
        add(f'*{kind}.background', CARD)
        add(f'*{kind}.foreground', TEXT)
        add(f'*{kind}.activeBackground', CARD)
        add(f'*{kind}.activeForeground', RUBY_LIGHT)
        add(f'*{kind}.selectColor', INSET)
        add(f'*{kind}.highlightThickness', 0)
        add(f'*{kind}.borderWidth', 0)
    add('*Menu.background', MENU_BG)
    add('*Menu.foreground', TEXT)
    add('*Menu.activeBackground', RUBY)
    add('*Menu.activeForeground', ON_ACCENT)
    add('*Menu.relief', 'flat')
    add('*Menu.borderWidth', 1)

    _dark_title_bar(root)


# ---- themes --------------------------------------------------------------------------------------
# Each theme is just a handful of colors; everything else (buttons, panel headers, tips, scrollbars...)
# is worked out from them in apply_palette(). To add your own theme, copy one entry and change the colors.
#   bg      the window behind everything          card    panel bodies
#   inset   sunken boxes (values, log, lists)     border  thin outline of sunken boxes
#   rim     glass rim of panels                   accent  button color (mid tone, text sits on it)
#   accent_light  bright accent used for text accents and hover outlines
#   text / muted  normal and dimmed text
THEMES = {
    'Ruby': dict(
        bg='#000000', card='#0C0506', inset='#050203', border='#2B1014', rim='#6B1822',
        accent='#A5111F', accent_light='#D12B39', text='#F2E6E4', muted='#A8918F',
        # the original look, kept exactly
        surface='#240F12', surface_hi='#3A1218', scroll='#3A0D13', field='#1A080B', deep='#0B0405',
        menu_bg='#0E0507', tip_bg='#1D0A10', tip_hover='#3A0F1A', tip_fg='#FFB0BF', tip_body='#17080D',
        btn_label='#FFF1EE', title_shadow='#2A0509', highlight='#E0584C', on_accent='#FFFFFF',
        glint='#E2544A', glow='#8C0816', frame='#000000',
        log_fg='#F3D4D0', log_warn='#FFC857', log_good='#7BE0A4', log_info='#F28B82', log_dim='#A68A88',
        kinds=dict(primary=('#B3162A', '#580811', '#B43B48', 'white', False),
                   dark=('#7C0F1B', '#2C0409', '#8A2230', 'white', False),
                   soft=('#240F12', '#0F0607', '#5A1F27', '#F0D6D2', True)),
        off_fg='#E9CDCA',
        titles=[('#B3182A', '#5E0A14', '#2A0509'), ('#A01323', '#500811', '#240408'),
                ('#C21F30', '#6B0B17', '#300509'), ('#8F1020', '#430710', '#1D0306'),
                ('#7A0D1A', '#380509', '#170205')]),
    'Neon Yellow': dict(
        bg='#000000', card='#0b0b00', inset='#050500', border='#6b6b00', rim='#ffee00',
        accent='#e6d800', accent_light='#ffff33', text='#ffff00', muted='#c2c200',
        surface='#1a1a00', surface_hi='#333300', scroll='#707000', field='#171700', deep='#030300',
        menu_bg='#060600', tip_bg='#1f1f00', tip_hover='#3d3d00', tip_fg='#ffff80', tip_body='#0e0e00',
        btn_label='#020202', title_shadow='#3a3600', highlight='#ffff66', on_accent='#010101',
        glint='#FFFFAA', glow='#8a8000', frame='#000000',
        log_fg='#ffff66', log_warn='#ff9f1c', log_good='#00ff7f', log_info='#00e5ff', log_dim='#b0b000',
        off_fg='#ffff4d',
        kinds=dict(primary=('#fff44f', '#d4c400', '#ffffaa', '#000000', False),
                   dark=('#8a8000', '#3a3500', '#fff200', '#ffff66', False),
                   soft=('#1a1a00', '#050500', '#8a8a00', '#ffff33', True)),
        titles=[('#fff44f', '#d4c400', '#7a7000'), ('#ffe600', '#c9b800', '#6e6600'),
                ('#fffa66', '#dccf00', '#857a00'), ('#ffd400', '#c29f00', '#665300'),
                ('#fff700', '#cfc200', '#757000')]),
    'Neon Green': dict(
        bg='#000000', card='#010d04', inset='#000803', border='#0f6b24', rim='#39ff14',
        accent='#16c93c', accent_light='#39ff14', text='#39ff14', muted='#34b84c',
        surface='#04200b', surface_hi='#0a3a16', scroll='#14702a', field='#031a08', deep='#000502',
        menu_bg='#000a02', tip_bg='#05280e', tip_hover='#0b4a1c', tip_fg='#b6ffbf', tip_body='#02140a',
        btn_label='#020202', title_shadow='#06340f', highlight='#7dff66', on_accent='#010101',
        glint='#B6FFBF', glow='#0b7a1f', frame='#000000',
        log_fg='#7dff66', log_warn='#ffd23f', log_good='#39ff14', log_info='#00f0ff', log_dim='#2e9d44',
        off_fg='#5dff6e',
        kinds=dict(primary=('#5dff6e', '#13b832', '#b6ffbf', '#000000', False),
                   dark=('#0f7a23', '#04300c', '#39ff14', '#c9ffd0', False),
                   soft=('#04200b', '#000803', '#0f6b24', '#39ff14', True)),
        titles=[('#5dff6e', '#16b834', '#0a6b1c'), ('#39ff14', '#12b30b', '#086b10'),
                ('#7dff66', '#2fc84a', '#10781f'), ('#2eea5a', '#0fa83c', '#07631f'),
                ('#4dff88', '#16b85a', '#0a6b32')]),
    'High Contrast': dict(
        bg='#000000', card='#080808', inset='#030303', border='#bfbfbf', rim='#ffffff',
        accent='#ffffff', accent_light='#ffffff', text='#ffffff', muted='#d4d4d4',
        surface='#1c1c1c', surface_hi='#383838', scroll='#8a8a8a', field='#181818', deep='#010101',
        menu_bg='#050505', tip_bg='#202020', tip_hover='#454545', tip_fg='#ffffff', tip_body='#0c0c0c',
        btn_label='#020202', title_shadow='#555555', highlight='#ffffff', on_accent='#010101',
        glint='#FFFFFF', glow='#6a6a6a', frame='#000000',
        log_fg='#ffffff', log_warn='#ffd23f', log_good='#4dff88', log_info='#4dd2ff', log_dim='#c0c0c0',
        off_fg='#ffffff',
        kinds=dict(primary=('#ffffff', '#c4c4c4', '#ffffff', '#000000', False),
                   dark=('#5a5a5a', '#1c1c1c', '#ffffff', '#ffffff', False),
                   soft=('#181818', '#050505', '#9a9a9a', '#ffffff', True)),
        titles=[('#ffffff', '#c4c4c4', '#7a7a7a'), ('#f2f2f2', '#b8b8b8', '#707070'),
                ('#ffffff', '#cfcfcf', '#808080'), ('#ececec', '#b0b0b0', '#686868'),
                ('#fafafa', '#bcbcbc', '#757575')]),
    'Neon Red': dict(
        bg='#000000', card='#0d0103', inset='#080002', border='#7a0a1e', rim='#ff1a3c',
        accent='#f01a3a', accent_light='#ff5c78', text='#ff6078', muted='#e8607a',
        surface='#220309', surface_hi='#400a14', scroll='#7a1426', field='#1a0207', deep='#050001',
        menu_bg='#0a0002', tip_bg='#2a050c', tip_hover='#4d0d1b', tip_fg='#ffb0bd', tip_body='#140005',
        btn_label='#020202', title_shadow='#3a0610', highlight='#ff6680', on_accent='#010101',
        glint='#FFB3BF', glow='#8a0a1e', frame='#000000',
        log_fg='#ff6680', log_warn='#ffb020', log_good='#39ff14', log_info='#00e5ff', log_dim='#b02a3e',
        off_fg='#ff5c75',
        kinds=dict(primary=('#ff4d6a', '#e0183a', '#ffb3bf', '#000000', False),
                   dark=('#8a0a1e', '#38050f', '#ff1a3c', '#ffc2cb', False),
                   soft=('#220309', '#080002', '#7a0a1e', '#ff6078', True)),
        titles=[('#ff4d6a', '#e0183a', '#7a0818'), ('#ff3355', '#e01c3c', '#6b0615'),
                ('#ff6680', '#e8304c', '#85091b'), ('#ff4466', '#e0203f', '#750717'),
                ('#ff3a5a', '#e41c3c', '#660513')]),
    'Neon Blue': dict(
        bg='#000000', card='#01040d', inset='#000208', border='#0a3a8a', rim='#1e90ff',
        accent='#1a7cf0', accent_light='#4db8ff', text='#2fa8ff', muted='#2a7fd0',
        surface='#03102a', surface_hi='#0a2250', scroll='#143f8a', field='#020b1f', deep='#000105',
        menu_bg='#00030a', tip_bg='#051433', tip_hover='#0b2a5c', tip_fg='#b0d8ff', tip_body='#020a1c',
        btn_label='#020202', title_shadow='#061a3a', highlight='#66c2ff', on_accent='#010101',
        glint='#B3DCFF', glow='#0a46c8', frame='#000000',
        log_fg='#66c2ff', log_warn='#ffc857', log_good='#39ff14', log_info='#00f0ff', log_dim='#2a6fc0',
        off_fg='#5cb8ff',
        kinds=dict(primary=('#4db8ff', '#1068c4', '#b3dcff', '#000000', False),
                   dark=('#0a46c8', '#031a4d', '#1e90ff', '#c2e0ff', False),
                   soft=('#03102a', '#000208', '#0a3a8a', '#2fa8ff', True)),
        titles=[('#4db8ff', '#1068c4', '#0a3f7a'), ('#1e90ff', '#0a5ac4', '#063a7a'),
                ('#66c2ff', '#1c82d8', '#0e4d8a'), ('#2fa8ff', '#0e6ccc', '#08407f'),
                ('#2a96ff', '#1a70d8', '#043572')]),
    'Neon Blue Red': dict(
        bg='#04050c', card='#0a0c1a', inset='#06070f', border='#26305a', rim='#1e90ff',
        accent='#ff2447', accent_light='#4db8ff', text='#eaf4ff', muted='#9fb3d8',
        glint='#ff7a90', glow='#0a46c8', neon=['#ff2447', '#1e90ff', '#ff2447', '#1e90ff'],
        kinds=dict(primary=('#ff2e50', '#7d0720', '#ff8da0', 'white', False),
                   dark=('#1a7cf0', '#06236b', '#8fd0ff', 'white', False),
                   soft=('#10142b', '#070913', '#2f6fe0', '#eaf4ff', True))),
    'Gruvbox': dict(
        bg='#1d1a17', card='#2e2a25', inset='#231f1b', border='#4a423a', rim='#d79921',
        accent='#c25a14', accent_light='#fabd2f', text='#f2e5bc', muted='#b3a58a',
        hues=['#c25a14', '#b88a12', '#7d8a1f', '#4f8a70', '#b3472f']),
    'Synthwave': dict(
        bg='#180a2e', card='#2a1250', inset='#200e3c', border='#52288a', rim='#00e5ff',
        accent='#e0218a', accent_light='#ff71ce', text='#fbe9ff', muted='#c4a6ea',
        hues=['#e0218a', '#00a9c4', '#7a3cff', '#e0218a', '#00a9c4']),
    'Ocean': dict(
        bg='#031a2c', card='#0a3250', inset='#052640', border='#14527a', rim='#2ec4e8',
        accent='#0e86b0', accent_light='#5ad7f7', text='#e6f6fd', muted='#9cc4d8',
        hues=['#0e86b0', '#16a39a', '#2a6fc4', '#0b7a8f', '#3a8fd0']),
    'Emerald': dict(
        bg='#06150e', card='#0e2a1c', inset='#0a2015', border='#1f5239', rim='#3ddc97',
        accent='#168a55', accent_light='#6df0b3', text='#e4f8ee', muted='#98c4ac',
        hues=['#1f9d63', '#2f8f9a', '#7fa82a', '#1b8a74', '#4aa84a']),
    'Graphite': dict(
        bg='#101113', card='#202226', inset='#17181b', border='#3a3d44', rim='#8b94a3',
        accent='#59657a', accent_light='#b9c6d8', text='#eceff3', muted='#a0a8b4',
        hues=['#59657a', '#6a6f78', '#4f7080', '#7a6a78', '#5f7a66']),
    'Midnight': dict(
        bg='#05060f', card='#10132a', inset='#0a0c1e', border='#2a3066', rim='#7c8cff',
        accent='#4a58d6', accent_light='#a3adff', text='#e9ebff', muted='#9aa2d6',
        hues=['#4a58d6', '#6a4ad6', '#3a78d6', '#5a4ab0', '#3a9ad0']),
    'Amethyst': dict(
        bg='#0f0817', card='#221136', inset='#180c27', border='#47277a', rim='#c08cff',
        accent='#8a3fd8', accent_light='#d3a8ff', text='#f5ecff', muted='#bda3dc',
        hues=['#8a3fd8', '#b03fc8', '#6a4ad6', '#9a3f9a', '#7a5ad0']),
    'Sakura': dict(
        bg='#1a0b14', card='#2e1423', inset='#220f1a', border='#5a2a44', rim='#ff9fc7',
        accent='#d63d7c', accent_light='#ffb3d4', text='#fff0f6', muted='#d6a3bb',
        hues=['#d63d7c', '#c25aa0', '#e0607a', '#b8487a', '#cc6a90']),
    'Sunset': dict(
        bg='#190a0a', card='#33150f', inset='#260f0b', border='#6a2d1a', rim='#ff9a3c',
        accent='#e8571e', accent_light='#ffc16b', text='#fff1e4', muted='#d9aa8c',
        hues=['#e8571e', '#d63d6a', '#c8741a', '#c2402e', '#d65a9a']),
    'Lava': dict(
        bg='#0b0404', card='#220d08', inset='#180806', border='#5c2210', rim='#ff5a1f',
        accent='#e02a0a', accent_light='#ff9a5a', text='#fff0e8', muted='#d09a86',
        glint='#ff8a5a', glow='#a01a00',
        hues=['#e02a0a', '#e8620a', '#c2200e', '#c87408', '#a8300e']),
    'Crimson Gold': dict(
        bg='#0d0506', card='#241012', inset='#190b0c', border='#5a2328', rim='#e8b33c',
        accent='#b3122c', accent_light='#f0c95a', text='#fff3dc', muted='#c9a98a',
        hues=['#b3122c', '#a8801a', '#c2402e', '#8a6a1a', '#a8123a']),
    'Forest': dict(
        bg='#0a120a', card='#16261a', inset='#101c12', border='#2f4a30', rim='#8fbf5a',
        accent='#4c8a2e', accent_light='#a8e070', text='#eaf5e0', muted='#a3bf94',
        hues=['#4c8a2e', '#6a8a1e', '#2e8a55', '#7a8a2e', '#3a7a3a']),
    'Mint': dict(
        bg='#04130f', card='#0b2a22', inset='#071f19', border='#1b5446', rim='#7fffd4',
        accent='#1fae8c', accent_light='#9dffe3', text='#e6fff7', muted='#93c9bb',
        hues=['#17977a', '#1f8a98', '#2f9a5a', '#16808f', '#2fa088']),
    'Arctic': dict(
        bg='#071018', card='#12263a', inset='#0b1b2b', border='#2c4a68', rim='#bfe6ff',
        accent='#3f8fc4', accent_light='#cfeeff', text='#f0f9ff', muted='#a5c3d8',
        hues=['#3f8fc4', '#4a9aa8', '#5a7ac4', '#3a8aa0', '#6a9ac4']),
    'Cyberpunk': dict(
        bg='#0a0a12', card='#171726', inset='#0f0f1a', border='#3a3a66', rim='#fcee0a',
        accent='#ff2a6d', accent_light='#05d9e8', text='#f2f2ff', muted='#a9a9d6',
        glint='#ff7aa8', glow='#a0123a',
        kinds=dict(primary=('#ff3a7a', '#8a0f3a', '#ffe94a', 'white', False),
                   dark=('#0aa8b8', '#054a52', '#7af2fb', 'white', False),
                   soft=('#1c1c34', '#0c0c18', '#5a5a9a', '#f2f2ff', True)),
        btn_label='#0a0a12', hues=['#ff4a85', '#05c8d8', '#e0d010', '#b060ff', '#ff4a85']),
    'Rainbow': dict(                      # pure red / green / blue neon, with the in-between colors
        bg='#020204', card='#08080f', inset='#040408', border='#2a2a6a', rim='#00ffcc',
        accent='#0a5cff', accent_light='#00ffd5', text='#ffffff', muted='#b8b8ff',
        glint='#ffffff', glow='#2a00ff',
        neon=['#ff0033', '#00ff55', '#0a5cff', '#fff000', '#ff00e6', '#00f0ff', '#ff7a00', '#9a00ff',
              '#39ff14', '#ff1a8c'],
        kinds=dict(primary=('#ff1a4a', '#a00028', '#ffd0dc', 'white', False),
                   dark=('#0a5cff', '#00208a', '#9ad0ff', 'white', False),
                   soft=('#10102a', '#05050e', '#00ff55', '#ffffff', True)),
        btn_label='#050510', hues=['#ff2a4a', '#00f050', '#3a8cff', '#ffe600', '#ff3af0']),
}
THEMES.update({
    # ---- boss looks: palettes and button materials inspired by MapleStory bosses ----
    'Black Mage': dict(
        kinds=dict(primary=('#5c0c18', '#120205', '#c89a4a', 'white', False)),
        style='abyss', font_scale=1.0, heading=('Bungee-Regular.ttf', 0.7, False), bg='#040102', card='#130508',
        inset='#0b0305', border='#5a1420', rim='#b8863a', accent='#a81428', accent_light='#e0607a', text='#f4e6e8',
        muted='#b89aa0', hues=['#a81428', '#b8863a', '#7a1a3a', '#8a8a94', '#c0305a']),
    'Jupiter': dict(
        style='jupiter', font_scale=1.0, heading=('Bungee-Regular.ttf', 0.7, False), bg='#07050f', card='#150f28',
        inset='#0d0919', border='#4a2a8a', rim='#46e8c0', accent='#7a3ff0', accent_light='#8af0d8', text='#efe8ff',
        muted='#a8a0d0', hues=['#7a3ff0', '#2ec8a8', '#b04ad8', '#e0c070', '#4a6ae0']),
    'Baldix': dict(
        kinds=dict(primary=('#0e4a60', '#020a10', '#3af0ff', 'white', False)),
        style='baldix', font_scale=1.0, heading=('Bungee-Regular.ttf', 0.7, False), bg='#04070b', card='#0b1420',
        inset='#070d15', border='#1f4a5e', rim='#3af0ff', accent='#1ab8d8', accent_light='#8af4ff', text='#e4fbff',
        muted='#86aab8', hues=['#1ab8d8', '#4a6af0', '#2a90b8', '#7a5af0', '#1aa8a0']),
    'Limbo': dict(
        kinds=dict(primary=('#3a0c3a', '#0a020c', '#ff3ad8', 'white', False)),
        style='limbo', font_scale=1.0, heading=('Bungee-Regular.ttf', 0.7, False), bg='#050208', card='#12081a',
        inset='#0a0510', border='#5a1a5a', rim='#ff3ad8', accent='#d01aa8', accent_light='#ff8ae8', text='#ffe8fa',
        muted='#c090b8', hues=['#d01aa8', '#8a2ad8', '#ff3a7a', '#a81ad0', '#e04ab8']),
    'Bellona': dict(
        style='bellona', font_scale=1.0, heading=('Bungee-Regular.ttf', 0.7, False), bg='#070405', card='#170b0e',
        inset='#0e0709', border='#5a1a24', rim='#ff2a3a', accent='#c8142a', accent_light='#ff8a96', text='#f6e8ea',
        muted='#b898a0', hues=['#c8142a', '#6a2a8a', '#e04a5a', '#8a1a3a', '#a8a0b0']),
    'Malefic Star': dict(
        style='star', font_scale=1.0, heading=('Bungee-Regular.ttf', 0.7, False), bg='#0b0618', card='#1a1032',
        inset='#110a24', border='#4a3a7a', rim='#ffc83a', accent='#d9a020', accent_light='#ffe08a', text='#fff6dc',
        muted='#c4b4d8', hues=['#d9a020', '#7a4ad8', '#f0d070', '#a870e0', '#c8a8f0']),
    'Kaling': dict(
        style='shadow', font_scale=1.0, heading=('Bungee-Regular.ttf', 0.7, False), bg='#0a0414', card='#1e0a2c',
        inset='#12061c', border='#6a1a5a', rim='#ff4aa8', accent='#d0207a', accent_light='#ff9ac8', text='#fff0f8',
        muted='#c8a0c0', hues=['#d0207a', '#4a2a9a', '#ff4a6a', '#7a3ac0', '#b01a5a']),
    'Kalos': dict(
        kinds=dict(primary=('#a03010', '#1c0804', '#ffa040', 'white', False)),
        style='armor', font_scale=1.0, heading=('Bungee-Regular.ttf', 0.7, False), bg='#120604', card='#2a120a',
        inset='#1a0a06', border='#8a3a1a', rim='#ff7a2a', accent='#e04a14', accent_light='#ffc070', text='#fff0e4',
        muted='#d0a890', hues=['#e04a14', '#ffb040', '#c02a10', '#ff8a30', '#a8a0a0']),
    'Seren': dict(
        kinds=dict(primary=('#fff2c0', '#d8a030', '#fff6d8', '#3a2400', False)),
        style='radiant', font_scale=1.0, heading=('Bungee-Regular.ttf', 0.7, False), bg='#1a1208', card='#3a2c14',
        inset='#261c0c', border='#9a7a38', rim='#fff0b0', accent='#f0b830', accent_light='#fff8d8', text='#fffcf0',
        muted='#e0d0a8', hues=['#f0b830', '#6ab8f0', '#f4d870', '#d8a050', '#a8d8f8']),
    'Malicia': dict(
        kinds=dict(primary=('#6a0c10', '#120204', '#ff7a22', 'white', False)),
        style='flame', font_scale=1.0, heading=('Bungee-Regular.ttf', 0.7, False), bg='#0a0304', card='#220a0d',
        inset='#14060a', border='#7a1a1a', rim='#ff7a22', accent='#d01c1c', accent_light='#ffa060', text='#fff0e8',
        muted='#c89a90', hues=['#d01c1c', '#ff7a22', '#8a1a2a', '#e04a2a', '#a82a3a']),
    'Verus Hilla': dict(
        style='reaper', font_scale=1.0, heading=('Bungee-Regular.ttf', 0.7, False), bg='#07090a', card='#141a18',
        inset='#0c100f', border='#3a4a2a', rim='#b8f020', accent='#8ac81a', accent_light='#e0ff7a', text='#eefae0',
        muted='#a4b498', hues=['#8ac81a', '#c01a4a', '#6a8a5a', '#d84a6a', '#a8c840']),
    'Damien': dict(
        kinds=dict(primary=('#2c0a20', '#060106', '#e0307a', 'white', False)),
        style='smoke', font_scale=1.0, heading=('Bungee-Regular.ttf', 0.7, False), bg='#050205', card='#140a14',
        inset='#0a050a', border='#5a1a48', rim='#e0307a', accent='#c0206a', accent_light='#ff80b8', text='#f8e8f2',
        muted='#b898ac', hues=['#c0206a', '#7a2a8a', '#e04a4a', '#9a2a5a', '#a04ab0']),
})

THEMES.update({
    # ---- materials with a texture: the buttons and panels look made of something ----
    'Carbon Fiber': dict(
        style='carbon', bg='#0b0b0d', card='#17181b', inset='#0f1012', border='#33353b', rim='#8b8f99',
        accent='#e0302b', accent_light='#ff8a80', text='#f0f1f3', muted='#a4a8b0',
        hues=['#e0302b', '#9aa0ab', '#c4302b', '#6d7480', '#d04a3a']),
    'Brushed Steel': dict(
        style='brushed', bg='#12161b', card='#222a33', inset='#171d24', border='#4a5766', rim='#c0cad6',
        accent='#5f86b8', accent_light='#c4dcff', text='#eef3f8', muted='#a8b4c2',
        hues=['#5f86b8', '#7a8ca3', '#4f7aa8', '#8a98ad', '#6a90b8']),
    'Rose Gold': dict(
        style='brushed', bg='#1a1112', card='#2d1d1f', inset='#211416', border='#6b4a4c', rim='#f0b9a8',
        accent='#d98a78', accent_light='#ffd9cc', text='#fff3ee', muted='#cfaea4',
        hues=['#d98a78', '#c47a8a', '#e0a070', '#b8707a', '#d89a88']),
    'Olive Leather': dict(
        style='leather', bg='#12130a', card='#262714', inset='#1a1b0e', border='#505230', rim='#b2b26a',
        accent='#8a9a3a', accent_light='#d6e08a', text='#f2f3e0', muted='#b4b69a',
        hues=['#8a9a3a', '#9a8a3a', '#6a9a4a', '#a08a4a', '#7a9a5a']),
    # ---- retro screens and games ----
    'Gameboy': dict(                                  # the four greens of the original screen, nothing else
        style='lcd', font='Silkscreen', font_px=16, heading=('Silkscreen-Regular.ttf', 1.0, True), bg='#0f380f', card='#306230', inset='#0f380f', border='#8bac0f', rim='#9bbc0f',
        accent='#8bac0f', accent_light='#9bbc0f', text='#9bbc0f', muted='#8bac0f', on_accent='#0f380f',
        kinds=dict(primary=('#8bac0f', '#8bac0f', '#9bbc0f', '#0f380f', False),
                   dark=('#306230', '#306230', '#8bac0f', '#9bbc0f', False),
                   soft=('#0f380f', '#0f380f', '#8bac0f', '#9bbc0f', True)),
        hues=['#8bac0f', '#8bac0f', '#8bac0f', '#8bac0f', '#8bac0f']),
    'Arcade': dict(
        style='neonpix', font='Press Start 2P', font_px=8, heading=('PressStart2P-Regular.ttf', 0.55, True), bg='#080614', card='#17113a', inset='#0e0a26', border='#4b2fb0', rim='#00f0ff',
        accent='#ff2fd0', accent_light='#ffa0ee', text='#f4f0ff', muted='#a9a0d8',
        hues=['#ff2fd0', '#00c8e0', '#ffe030', '#8a4fff', '#30e08a']),
    'Pixel Quest': dict(                              # a blue RPG window with a white frame
        style='rpg', font='Silkscreen', font_px=16, heading=('Silkscreen-Regular.ttf', 1.0, True), bg='#000030', card='#0a1a78', inset='#060f50', border='#a8a8ff', rim='#ffffff',
        accent='#4060f0', accent_light='#c0d0ff', text='#ffffff', muted='#a0b0f0',
        hues=['#4060f0', '#3a8ad0', '#7a5ad8', '#2a9ab8', '#5a70e0']),
    'CRT Amber': dict(
        style='phosphor', font='VT323', font_scale=1.5, heading=('VT323-Regular.ttf', 1.2, False), bg='#050300', card='#120a02', inset='#0a0501', border='#5a3a06', rim='#ffb000',
        accent='#e89a00', accent_light='#ffd470', text='#ffd89a', muted='#b98a3e', btn_label='#0a0501',
        hues=['#e89a00', '#d08000', '#f0b020', '#c07000', '#e0a030']),
    'Vaporwave': dict(                                # raised grey-era buttons in pastel
        style='win95', font='Tahoma', font_scale=1.0, bg='#2a0f4a', card='#4a2a7a', inset='#3a1a62', border='#a06ae0', rim='#ff9ee6',
        accent='#8a5ae8', accent_light='#ffb3f0', text='#ffeefc', muted='#e0b8f0',
        kinds=dict(primary=('#c8a0ff', '#c8a0ff', '#ffffff', '#2a0f4a', False),
                   dark=('#ff9ee6', '#ff9ee6', '#ffffff', '#2a0f4a', False),
                   soft=('#9fe8f0', '#9fe8f0', '#ffffff', '#2a0f4a', False)),
        hues=['#ff71ce', '#01cdfe', '#b967ff', '#05ffa1', '#fffb96']),
    # ---- pop ----
    'Comic Pop': dict(
        style='comic', font='Bangers', font_scale=1.15, heading=('Bangers-Regular.ttf', 1.1, False), bg='#0d1020', card='#1a2040', inset='#12172f', border='#3d4a96', rim='#ffe14d',
        accent='#ee2a35', accent_light='#ffd24d', text='#ffffff', muted='#b9c2f0',
        hues=['#ee2a35', '#2a6ae0', '#e0a800', '#2ab0e0', '#e0602a']),
    'Hazard': dict(
        style='hazard', font='Bungee', font_scale=0.85, heading=('Bungee-Regular.ttf', 0.75, False), bg='#0c0c0c', card='#1b1b1b', inset='#121212', border='#4a4400', rim='#ffd21f',
        accent='#f2c200', accent_light='#fff08a', text='#fff9d6', muted='#c9bf80', btn_label='#111100',
        hues=['#f2c200', '#d0a800', '#e0b020', '#b89400', '#e8c030']),
    'Candy Stripe': dict(
        style='hazard', bg='#1b1226', card='#2c1d3a', inset='#211530', border='#5e4378', rim='#7fffd4',
        accent='#ff6fae', accent_light='#ffc2dd', text='#fff2fa', muted='#c9b0d8',
        hues=['#ff6fae', '#3fd0a8', '#c070e8', '#e08a5a', '#5ab0e8']),
})

THEMES.update({
    # ---- more of each category, so every category has about the same number ----
    'Twilight': dict(
        bg='#0b0d22', card='#161a3c', inset='#0f1230', border='#38428a', rim='#8a94ff',
        accent='#6a72f0', accent_light='#c0c6ff', text='#eef0ff', muted='#a8aedc',
        hues=['#6a72f0', '#8a5ae0', '#4a8ae0', '#a05ad0', '#5a9ad8']),
    'Copper': dict(
        style='brushed', bg='#140c07', card='#2a1a10', inset='#1d1209', border='#6a4228', rim='#e0a070',
        accent='#c8743a', accent_light='#ffc89a', text='#fff1e6', muted='#c8a68a',
        hues=['#c8743a', '#b05a30', '#d89048', '#a8643a', '#c88050']),
    'Denim': dict(
        style='denim', bg='#080f1e', card='#13223f', inset='#0c1730', border='#34508c', rim='#8fb0f0',
        accent='#3f6fd0', accent_light='#b8d0ff', text='#eaf1ff', muted='#9db2d8',
        hues=['#3f6fd0', '#4a8ad0', '#5a62d0', '#3a8aa8', '#6a7ad8']),
    'Saddle Leather': dict(
        style='leather', bg='#150d07', card='#2e1c0f', inset='#201309', border='#6a4526', rim='#d8a468',
        accent='#c07a30', accent_light='#f2c890', text='#faefe0', muted='#c9ae8e',
        hues=['#c07a30', '#a8602a', '#d09040', '#9a6a3a', '#c88a4a']),
    'Oxblood': dict(
        style='leather', bg='#12060a', card='#2a0f16', inset='#1c0a0f', border='#661e30', rim='#d85a70',
        accent='#b0243c', accent_light='#ff9aac', text='#ffeef1', muted='#cfa0aa',
        hues=['#b0243c', '#8a2a4a', '#c0403a', '#9a3a58', '#d04a5a']),
    'NES': dict(
        style='nes', font='Press Start 2P', font_px=8, heading=('PressStart2P-Regular.ttf', 0.55, True), bg='#212121', card='#3c3c3c', inset='#2a2a2a', border='#7c7c7c', rim='#fcfcfc',
        accent='#d82800', accent_light='#fca080', text='#fcfcfc', muted='#bcbcbc',
        hues=['#d82800', '#0058f8', '#00a800', '#f8b800', '#6844fc']),
    'Virtual Boy': dict(
        style='vboy', font='VT323', font_scale=1.5, heading=('VT323-Regular.ttf', 1.2, False), bg='#000000', card='#140000', inset='#0a0000', border='#600000', rim='#ff2020',
        accent='#e00000', accent_light='#ff7070', text='#ff9a9a', muted='#c05050', btn_label='#0a0000',
        hues=['#e00000', '#c00000', '#f02020', '#a00000', '#d03030']),
    'C64': dict(
        style='c64', font='VT323', font_scale=1.5, heading=('VT323-Regular.ttf', 1.2, False), bg='#352879', card='#40318d', inset='#352879', border='#6c5eb5', rim='#70a4b2',
        accent='#70a4b2', accent_light='#b8e8f0', text='#b8b0f0', muted='#9a90e0', on_accent='#352879',
        hues=['#70a4b2', '#6c5eb5', '#9a6759', '#6a7f2e', '#b8c76f']),
    'Pop Art': dict(
        style='comic', font='Bangers', font_scale=1.15, heading=('Bangers-Regular.ttf', 1.1, False), bg='#14061a', card='#2a0f36', inset='#1d0a26', border='#8a2a9a', rim='#00e5ff',
        accent='#ff2ea8', accent_light='#ffa0d8', text='#fff0fa', muted='#d0a0e0',
        hues=['#ff2ea8', '#00b8d8', '#ffd800', '#8a3ad0', '#ff6a2a']),
    'Mint Chip': dict(
        style='comic', font='Bangers', font_scale=1.15, heading=('Bangers-Regular.ttf', 1.1, False), bg='#0e1512', card='#1a2a24', inset='#121e19', border='#3a6a58', rim='#9af0cf',
        accent='#3fcf9a', accent_light='#b8ffe4', text='#eefff7', muted='#9cc4b4',
        hues=['#3fcf9a', '#8a6a4a', '#5ab0a0', '#7a5a3a', '#4acf80']),
    'Circus': dict(
        style='hazard', bg='#0a0f24', card='#141d44', inset='#0e1533', border='#3a4aa0', rim='#ff4a4a',
        accent='#e02a2a', accent_light='#ffa0a0', text='#ffffff', muted='#b4bce8',
        hues=['#e02a2a', '#2a6ae0', '#e0b020', '#e0602a', '#3a9ae0']),
    'Tropical': dict(
        style='hazard', bg='#06161a', card='#0f2c33', inset='#0a2026', border='#1f6a7a', rim='#ffb347',
        accent='#10b8b0', accent_light='#9af0e8', text='#effffd', muted='#8ac4c8',
        hues=['#10b8b0', '#f08a2a', '#2ad08a', '#e05a7a', '#e0c030']),
    'Grape Soda': dict(
        style='comic', font='Bangers', font_scale=1.15, heading=('Bangers-Regular.ttf', 1.1, False), bg='#120820', card='#251444', inset='#1a0c33', border='#5a3a9a', rim='#b6ff3f',
        accent='#8a4ae0', accent_light='#d0b0ff', text='#f6f0ff', muted='#b8a8dc',
        hues=['#8a4ae0', '#a0d830', '#b05ad8', '#6a6ae0', '#c0e04a']),
})

# The Theme menu lists the themes in these groups (any theme not named here goes into the first one).
# Each boss theme has its own look: a silhouette (shape), a material (texture) and ornaments. The animated effects
# are separate (see FX below) and can be switched off; everything here is still there without them.
BOSS_LOOKS = {
    'Black Mage': dict(bold=True, shape='hood', orn='chain', texture='vortex', amp=34, glow=True, radius=3, panel=6, border=1.4),
    'Damien': dict(bold=True, shape='blackflame', orn='chain', texture='ash', amp=34, glow=True, radius=3, panel=6, border=1.4),
    'Malefic Star': dict(bold=True, shape='sun', orn='gem', texture='sparkle', amp=46, glow=True, radius=8, panel=14,
                         border=1.8),
    'Seren': dict(bold=True, shape='wings', texture='feather', amp=24, glow=True, radius=8, panel=14, border=1.8),
    'Kalos': dict(bold=True, shape='steps', orn='rivet+chain', texture='engrave', amp=26, glow=True, radius=6, panel=10, border=2.0),
    'Kaling': dict(bold=True, shape='scroll', orn='chain', texture='clouds', amp=40, glow=True, radius=9, panel=16, border=1.6),
    'Limbo': dict(bold=True, shape='circuit', orn='chain', texture='circuit', amp=38, glow=True, radius=2, panel=4, border=1.4),
    'Baldix': dict(bold=True, shape='horns', orn='chain', texture='lightning', amp=40, glow=True, radius=3, panel=5, border=1.6),
    'Bellona': dict(bold=True, shape='fracture', orn='chain', texture='shatter', amp=44, glow=True, radius=3, panel=6, border=1.8),
    'Malicia': dict(bold=True, shape='wingflame', texture='swirl', amp=38, glow=True, radius=6, panel=12, border=1.8),
    'Verus Hilla': dict(bold=True, shape='scythe', orn='chain', texture='slash', amp=36, glow=True, radius=4, panel=8, border=1.6),
    'Jupiter': dict(bold=True, shape='orbit', texture='bands', amp=34, glow=True, stitch=True, radius=10, panel=18, border=1.8),
}
BOLD = {                     # (main, deep, edge, label): saturated fills, hard bright edges, no glassy pastel
    'Black Mage': ('#9a1020', '#3a0610', '#d4a04a', '#ffffff'),
    'Damien': ('#2a0a1e', '#0a0208', '#ff2a86', '#ffffff'),
    'Malefic Star': ('#8a1ad8', '#220848', '#ffd25a', '#ffffff'),
    'Seren': ('#ffd24a', '#c88a10', '#fff2b0', '#3a2400'),
    'Kalos': ('#e05a10', '#7a1e04', '#ffb040', '#ffffff'),
    'Kaling': ('#c01a78', '#4a0a46', '#ff4aa8', '#ffffff'),
    'Limbo': ('#a010a8', '#1a0420', '#ff3af0', '#ffffff'),
    'Baldix': ('#0a7a98', '#021822', '#30e8ff', '#ffffff'),
    'Bellona': ('#b01020', '#2a0408', '#ff2a3a', '#ffffff'),
    'Malicia': ('#c01c10', '#4a0a08', '#ff8a20', '#ffffff'),
    'Verus Hilla': ('#5a9a10', '#0e2004', '#b8f020', '#ffffff'),
    'Jupiter': ('#6a1ad0', '#1a0a4a', '#2ee8b0', '#ffffff'),
}
for _name, _look in BOSS_LOOKS.items():
    LOOKS[_name] = _look
    THEMES[_name]['style'] = _name
    _m, _d, _e, _f = BOLD[_name]
    THEMES[_name]['kinds'] = dict(
        primary=(_m, _d, _e, _f, False),
        dark=(mix(_d, '#000000', 0.15), mix(_d, '#000000', 0.7), mix(_e, '#000000', 0.3), '#ffffff', False),
        soft=(THEMES[_name]['card'], THEMES[_name]['inset'], THEMES[_name]['border'], THEMES[_name]['text'], True))

THEME_GROUPS = (
    ('Crystal warm', ('Ruby', 'Crimson Gold', 'Lava', 'Sunset', 'Sakura', 'Gruvbox', 'Synthwave', 'Amethyst')),
    ('Crystal cool', ('Midnight', 'Ocean', 'Arctic', 'Mint', 'Emerald', 'Forest', 'Graphite', 'Twilight')),
    ('Neon', ('Neon Red', 'Neon Yellow', 'Neon Green', 'Neon Blue', 'Neon Blue Red', 'Cyberpunk', 'Rainbow',
              'High Contrast')),
    ('Bosses', ('Black Mage', 'Damien', 'Malefic Star', 'Seren', 'Kalos', 'Kaling', 'Limbo', 'Baldix', 'Bellona',
               'Malicia', 'Verus Hilla', 'Jupiter')),
    ('Textured', ('Carbon Fiber', 'Brushed Steel', 'Rose Gold', 'Copper', 'Denim', 'Olive Leather',
                  'Saddle Leather', 'Oxblood')),
    ('Retro', ('Gameboy', 'Arcade', 'Pixel Quest', 'NES', 'C64', 'CRT Amber', 'Vaporwave', 'Virtual Boy')),
    ('Pop', ('Comic Pop', 'Hazard', 'Candy Stripe', 'Pop Art', 'Mint Chip', 'Circus', 'Tropical', 'Grape Soda')),
)


def theme_groups():
    """THEME_GROUPS as (group, [names]), with every theme in exactly one group."""
    placed = set()
    out = []
    for group, names in THEME_GROUPS:
        found = [n for n in names if n in THEMES and n not in placed]
        placed.update(found)
        out.append((group, found))
    rest = [n for n in THEMES if n not in placed]
    if rest:
        out[0] = (out[0][0], out[0][1] + rest)
    return out


DEFAULT_THEME = 'Ruby'
current_theme = DEFAULT_THEME


def _lum(c):
    def f(v):
        v /= 255.0
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
    r, g, b = _rgb(c)
    return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b)


def contrast(a, b):
    """WCAG contrast ratio between two colors (1 = identical, 21 = black on white)."""
    la, lb = _lum(a), _lum(b)
    hi, lo = max(la, lb), min(la, lb)
    return (hi + 0.05) / (lo + 0.05)


def _readable_on(*backgrounds):
    """White or near-black, whichever reads better on the average of these colors."""
    avg = backgrounds[0]
    for i, c in enumerate(backgrounds[1:], 2):
        avg = mix(avg, c, 1.0 / i)
    return '#FFFFFF' if contrast('#FFFFFF', avg) >= contrast('#0B0B10', avg) else '#0B0B10'


def _scaled(c, ratio):
    r, g, b = _rgb(c)
    return _hex([min(255, v * ratio) for v in (r, g, b)])


def build_palette(name):
    """The full set of colors for a theme: the chosen ones plus everything worked out from them."""
    p = THEMES.get(name) or THEMES[DEFAULT_THEME]
    bg, card, inset, border, rim = p['bg'], p['card'], p['inset'], p['border'], p['rim']
    acc, accl, text, muted = p['accent'], p['accent_light'], p['text'], p['muted']
    out = dict(bg=bg, card=card, inset=inset, border=border, rim=rim, accent=acc, accent_light=accl,
               accent_dark=darken(acc, 0.55), text=text, muted=muted)
    d = lambda key, default: p.get(key) or default
    out['surface'] = d('surface', mix(card, acc, 0.18))
    out['surface_hi'] = d('surface_hi', mix(card, acc, 0.30))
    out['scroll'] = d('scroll', mix(card, acc, 0.26))
    out['field'] = d('field', mix(inset, acc, 0.12))
    out['deep'] = d('deep', mix(inset, card, 0.5))
    out['menu_bg'] = d('menu_bg', mix(card, bg, 0.35))
    out['tip_bg'] = d('tip_bg', mix(card, acc, 0.22))
    out['tip_hover'] = d('tip_hover', mix(card, acc, 0.42))
    out['tip_fg'] = d('tip_fg', mix(accl, '#FFFFFF', 0.35))
    out['tip_body'] = d('tip_body', mix(card, bg, 0.3))
    out['highlight'] = d('highlight', mix(accl, '#FFFFFF', 0.3))
    out['glint'] = d('glint', mix(accl, '#FFFFFF', 0.05))
    out['glow'] = d('glow', darken(acc, 0.35))
    out['frame'] = d('frame', '#000000')
    out['neon'] = list(p.get('neon') or [])
    out['style'] = p.get('style', 'glass')
    out['font'], out['font_px'] = p.get('font'), p.get('font_px')
    out['font_scale'], out['heading'] = p.get('font_scale', 1.0), p.get('heading')
    out['rainbow_rim'] = bool(out['neon'])
    out['title_shadow'] = d('title_shadow', darken(acc, 0.85))
    out['log_fg'] = d('log_fg', mix(text, accl, 0.1))
    out['log_warn'] = d('log_warn', '#FFC857')
    out['log_good'] = d('log_good', '#7BE0A4')
    out['log_info'] = d('log_info', mix(accl, '#FFFFFF', 0.2))
    out['log_dim'] = d('log_dim', muted)
    # text on a selected item / on the accent color
    out['on_accent'] = d('on_accent', _readable_on(acc))

    kinds = p.get('kinds', {})
    look = LOOKS.get(out['style'], {})

    def readable(top, bot):
        """The label color for a button drawn from TOP to BOT, judged on the color it really sits on (a dark-fill
        or flat look only shows one of them), darkening the button a little until the label can be read."""
        fills = (bot,) if look.get('dark') else (top,) if look.get('flat') else (top, bot)
        for _ in range(6):
            fg = _readable_on(*fills)
            if min(contrast(fg, f) for f in fills) >= 3.4:
                break
            top, bot = darken(top, 0.1), darken(bot, 0.1)
            fills = (bot,) if look.get('dark') else (top,) if look.get('flat') else (top, bot)
        return top, bot, fg

    ptop, pbot, pfg = readable(mix(acc, '#FFFFFF', 0.07), mix(acc, '#000000', 0.62))
    out['primary'] = kinds.get('primary') or (ptop, pbot, mix(acc, '#FFFFFF', 0.30), pfg, False)
    dtop, dbot, dfg = readable(mix(acc, '#000000', 0.22), mix(acc, '#000000', 0.80))
    out['dark'] = kinds.get('dark') or (dtop, dbot, mix(acc, '#FFFFFF', 0.12), dfg, False)
    stop, sbot = out['surface'], mix(inset, card, 0.5)
    out['soft'] = kinds.get('soft') or (stop, sbot, mix(border, acc, 0.45), mix(text, accl, 0.1), True)
    out['off_fg'] = d('off_fg', mix(text, muted, 0.25))

    ratios = [1.09, 0.97, 1.18, 0.87, 0.74]
    hues = p.get('hues')                      # a few different colors for the panel title bubbles
    titles = p.get('titles') or ([(darken(c, 0.16), darken(c, 0.6), darken(c, 0.82)) for c in hues] if hues else
                                 [(_scaled(acc, r), darken(_scaled(acc, r), 0.54), darken(_scaled(acc, r), 0.8))
                                  for r in ratios])
    out['titles'] = titles
    out['btn_label'] = d('btn_label', _readable_on(*[t[0] for t in titles], *[t[1] for t in titles]))
    return out


def apply_palette(name):
    """Makes `name` the active theme. Must run before any widget is created."""
    global BG, CARD, INSET, BORDER, RIM, RUBY, RUBY_LIGHT, RUBY_DARK, TEXT, WINE, MUTED, LOG_BG, LOG_FG
    global SURFACE, SURFACE_HI, SCROLL, FIELD, DEEP, MENU_BG, TIP_BG, TIP_HOVER, TIP_FG, TIP_BODY
    global ON_ACCENT, BTN_LABEL, TITLE_SHADOW, LOG_WARN, LOG_GOOD, LOG_INFO, LOG_DIM, HIGHLIGHT
    global GLINT, GLOW, FRAME, RAINBOW_RIM, STYLE, BTN_FONT, FONT_PX, FONT_SCALE, HEADING
    global current_theme
    if name not in THEMES:
        name = DEFAULT_THEME
    current_theme = name
    p = build_palette(name)
    BG, CARD, INSET, BORDER, RIM = p['bg'], p['card'], p['inset'], p['border'], p['rim']
    RUBY, RUBY_LIGHT, RUBY_DARK = p['accent'], p['accent_light'], p['accent_dark']
    TEXT = WINE = p['text']
    MUTED = p['muted']
    LOG_BG, LOG_FG = INSET, p['log_fg']
    SURFACE, SURFACE_HI, SCROLL, FIELD, DEEP = p['surface'], p['surface_hi'], p['scroll'], p['field'], p['deep']
    MENU_BG = p['menu_bg']
    TIP_BG, TIP_HOVER, TIP_FG, TIP_BODY = p['tip_bg'], p['tip_hover'], p['tip_fg'], p['tip_body']
    ON_ACCENT, BTN_LABEL, TITLE_SHADOW = p['on_accent'], p['btn_label'], p['title_shadow']
    LOG_WARN, LOG_GOOD, LOG_INFO, LOG_DIM = p['log_warn'], p['log_good'], p['log_info'], p['log_dim']
    HIGHLIGHT = p['highlight']
    GLINT, GLOW, FRAME, RAINBOW_RIM = p['glint'], p['glow'], p['frame'], p['rainbow_rim']
    NEON[:] = p['neon']
    STYLE = p['style']
    BTN_FONT, FONT_PX, FONT_SCALE, HEADING = p['font'], p['font_px'], p['font_scale'], p['heading']
    for size, f in _btn_fonts.items():
        _set_btn_font(f, size)                    # every button in the open window changes font in place
    TITLE_REDS[:] = p['titles']
    _make_roles_distinct()
    CrystalButton.KINDS.clear()
    CrystalButton.KINDS.update(
        primary=p['primary'], dark=p['dark'], soft=p['soft'],
        success=('#6EDDA0', '#2EAD6B', '#1B7F4E', 'white', False))
    StatusChip.KINDS.clear()
    StatusChip.KINDS.update(
        on=('#6EDDA0', '#2EAD6B', '#1B7F4E', 'white', 'white'),
        off=(p['soft'][0], p['soft'][1], p['soft'][2], p['off_fg'], RUBY_LIGHT),
        warn=('#FFD27A', '#F0A020', '#B87500', 'white', 'white'))
    _images.clear()
    _centers.clear()
    _fx_cache.clear(); _fx_card_cache.clear()
    return name


def _saved_theme():
    try:
        from src.common import prefs
        return prefs.get('theme', DEFAULT_THEME)
    except Exception:
        return DEFAULT_THEME




# ---- switching the theme while the window is open --------------------------------------------------
_PALETTE_NAMES = ('BG', 'CARD', 'INSET', 'BORDER', 'RIM', 'RUBY', 'RUBY_LIGHT', 'RUBY_DARK', 'TEXT', 'MUTED',
                  'LOG_BG', 'LOG_FG', 'SURFACE', 'SURFACE_HI', 'SCROLL', 'FIELD', 'DEEP', 'MENU_BG', 'TIP_BG',
                  'TIP_HOVER', 'TIP_FG', 'TIP_BODY', 'ON_ACCENT', 'BTN_LABEL', 'TITLE_SHADOW', 'LOG_WARN',
                  'LOG_GOOD', 'LOG_INFO', 'LOG_DIM', 'HIGHLIGHT', 'GLINT', 'GLOW', 'FRAME')

def _make_roles_distinct():
    """Two roles that ended up with the very same color (white text and a white rim in the high contrast
    themes, say) are told apart by one invisible step in the blue channel, so a theme switch on the open
    window always knows which role a widget's color belongs to."""
    g = globals()
    seen = set()
    for name in _PALETTE_NAMES:
        if name == 'LOG_BG':
            continue                                  # the log shares the sunken-box color on purpose
        value = str(g[name]).lower()
        if len(value) != 7 or not value.startswith('#'):
            continue
        r, gr, b = _rgb(value)
        step = 0
        while value in seen:                          # try b+1, b-1, b+2, b-2 ... until one is free
            step += 1
            nb = b + (step + 1) // 2 * (1 if step % 2 else -1)
            value = _hex((r, gr, min(255, max(0, nb))))
            if step > 600:
                break
        seen.add(value)
        g[name] = value
    g['LOG_BG'] = g['INSET']


# the color options of plain Tk widgets (and of menu entries)
_COLOR_OPTIONS = ('bg', 'background', 'fg', 'foreground', 'activebackground', 'activeforeground',
                  'highlightbackground', 'highlightcolor', 'insertbackground', 'selectbackground',
                  'selectforeground', 'disabledforeground', 'disabledbackground', 'readonlybackground',
                  'troughcolor', 'selectcolor')


def _recolor(widget, mapping):
    """Gives a plain Tk widget the new color for every color option that still has an old palette color."""
    if isinstance(widget, ttk.Widget):
        return                                  # ttk widgets follow their styles
    before = {}
    for option in _COLOR_OPTIONS:                 # read every old color first: 'fg' and 'foreground' are the same
        try:                                      # option, and a color must never be changed twice
            before[option] = str(widget.cget(option)).lower()
        except Exception:
            continue
    for option, current in before.items():
        new = mapping.get(current)
        if new:
            try:
                tk.Misc.configure(widget, **{option: new})
            except Exception:
                pass
    if isinstance(widget, tk.Menu):
        try:
            last = widget.index('end')
        except Exception:
            last = None
        for i in range(0 if last is not None else 1, (last or -1) + 1):
            for option in ('background', 'foreground', 'activebackground', 'activeforeground', 'selectcolor'):
                try:
                    new = mapping.get(str(widget.entrycget(i, option)).lower())
                except Exception:
                    continue
                if new:
                    try:
                        widget.entryconfigure(i, **{option: new})
                    except Exception:
                        pass


_hooks = []                                   # things that are not widgets (the popups) but must follow a new theme


def on_retheme(function):
    """Registers FUNCTION to run, once, after every theme change."""
    if function not in _hooks:
        _hooks.append(function)


def _walk(widget, mapping):
    _recolor(widget, mapping)
    redraw = getattr(widget, 'retheme', None)
    if callable(redraw):
        try:
            redraw()
        except Exception as e:
            print(f'[!] Theme: could not redraw {widget.winfo_class()}: {e}')
    for child in list(widget.winfo_children()):    # after the redraw: it may have made new children
        _walk(child, mapping)


def retheme(root, name):
    """Switches the open window to theme NAME: every color is changed in place, nothing is rebuilt, so the
    lists, the log and the running numbers stay as they are."""
    if name not in THEMES:
        return False
    snapshot = lambda: {n: globals()[n] for n in _PALETTE_NAMES}
    old = snapshot()
    apply_palette(name)
    new = snapshot()
    mapping = {}
    for key, value in old.items():
        if str(value).lower() != str(new[key]).lower():
            mapping.setdefault(str(value).lower(), new[key])
    apply_theme(root)
    _walk(root, mapping)
    stack = [root]                                 # safety net: every panel is redrawn in the new colors, whatever
    while stack:                                   # a subclass's own retheme did (a cached picture makes this cheap)
        widget = stack.pop()
        if isinstance(widget, Card):
            Card.retheme(widget)
        stack.extend(widget.winfo_children())
    for hook in list(_hooks):
        try:
            hook()
        except Exception as e:
            print(f'[!] Theme: {e}')
    root.update_idletasks()
    return True


_register_fonts()
apply_palette(_saved_theme())          # the saved theme is active from the moment this module is imported
