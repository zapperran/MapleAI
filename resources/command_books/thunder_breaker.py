"""A collection of all commands that a Thunder Breaker can use to interact with the game.

Only active damage-dealing skills that are bound to a key are included. Buffs, passives, boosts
and skills that are not on your keyboard are left out.
"""

from src.common import config, settings, utils
import os
import sys
import json
import time
import random
import collections
import threading
from src.routine.components import Command
from src.common import chain as chainrules
from src.common.vkeys import press, key_down, key_up

BUILD = 'chain-v23 (distance-scaled taps, no drop after a climb)'
print(f'[thunder_breaker] build loaded: {BUILD}  + chain rules, flash jump in the chain, checked level changes (update 68)')


def _clear_stale_saved_keys():
    """The bot saves key bindings per command book and those saved values override the Key class below.
    Older versions of this file used placeholder keys (1, 2, 4, 5 open chat in-game), so once per build
    the old saved file is deleted. After that, keys you change in the Settings tab are kept as usual."""
    import os
    folder = os.path.join('resources', 'keybindings')
    saved = os.path.join(folder, 'thunder_breaker')
    marker = os.path.join(folder, 'thunder_breaker.build')
    try:
        current = open(marker).read().strip() if os.path.isfile(marker) else None
        if current != BUILD:
            if os.path.isfile(saved):
                os.remove(saved)
                print('[thunder_breaker] removed old saved key bindings; using the keys in this file')
            os.makedirs(folder, exist_ok=True)
            with open(marker, 'w') as f:
                f.write(BUILD)
    except Exception as e:
        print(f'[thunder_breaker] could not clear old saved keys ({e}); delete {saved} by hand')


_clear_stale_saved_keys()
# Prints every movement step with the player position, to diagnose movement problems. Set to False once it works.
DEBUG = True
_announced = set()
_T0 = time.time()


def _announce(what):
    """Prints a line the first time each part of this file actually runs, to show which build is active."""
    if what not in _announced:
        _announced.add(what)
        print(f'[thunder_breaker] {what} running ({BUILD})')


# Cooldowns for SkillRotation (Key attribute name -> sec). 0 = no cooldown (spam).
# Uses Key attribute names so user rebinds are respected.
# NOTE: every non-zero cooldown below is an ESTIMATE - set it to the value your skill tooltip shows.
SKILL_COOLDOWNS = {
    'TIDAL_CRASH': 0,
    'THUNDERBOLT': 0,
    'ASCENSION': 0,
    'SHARK_SWEEP': 0,
    'TYPHOON': 12,
    'DEEP_RISING': 45,
    'THUNDER_WALL_SEA_WAVE': 360,
    'ANNIHILATING_RUSH': 60,
    'ERDA_NOVA': 7,
    'ERDA_SHOWER': 40,           # 40 s, 2 s shorter for every enemy it hits
    'TRUE_ARACHNID_REFLECTION': 230,
    'SHARK_TORPEDO': 8,          # uses 2 Lightning Charges
    'LIGHTNING_SPEAR_MULTISTRIKE': 120,
}


# List of key mappings (read from your in-game Keyboard Shortcuts screen)
class Key:
    # Movement
    JUMP = 'space'
    ROPE_LIFT = 'v'

    # Attacks. Skills you have upgraded use the upgraded version's key (HEXA Typhoon, HEXA Thunderbolt,
    # HEXA Deep Rising). Annihilate (single target) is intentionally not used.
    THUNDERBOLT = 'shift'                  # HEXA Thunderbolt
    ASCENSION = 'x'
    SHARK_SWEEP = 'ctrl'
    TIDAL_CRASH = 'c'
    TYPHOON = 'd'                          # HEXA Typhoon
    DEEP_RISING = 'r'                      # HEXA Deep Rising
    THUNDER_WALL_SEA_WAVE = 'z'
    ANNIHILATING_RUSH = 'a'

    # 5th job (V) skills
    ERDA_NOVA = 'y'
    ERDA_SHOWER = '6'                      # 60 sec
    TRUE_ARACHNID_REFLECTION = '7'         # 250 sec
    SHARK_TORPEDO = 'e'
    LIGHTNING_SPEAR_MULTISTRIKE = 'q'      # "Lightning God Multistrike"


# Skills used back to back to travel AND deal damage. Names are Key attributes, left to right.
MOVE_CHAIN = ('TIDAL_CRASH', 'THUNDERBOLT')
# Skills chained while fighting at a waypoint (SkillRotation's attack phase)
ATTACK_CHAIN = ('TIDAL_CRASH', 'THUNDERBOLT')

# The skills shown in Settings > Skills when nothing has been saved yet. After that, whatever is saved
# in the Settings tab wins (see src/common/skills.py). Edit the keys and cooldowns there, not here.
DEFAULT_FREQUENT = 'ctrl'     # pressed over and over for attacking only if no chain skill is switched on


# Skills that can be cast several times before their cooldown starts (Lightning God Multistrike: 12 charges).
# The number is how many presses to make each time it is ready: a few more than the charges, because not every
# press goes through. Presses past the last charge only land on the cooldown, which does nothing.
SKILL_CASTS = {'LIGHTNING_SPEAR_MULTISTRIKE': 17}

def _default_skill(sid, name, role, enabled=True):
    return {'id': sid, 'name': name, 'key': getattr(Key, sid), 'cooldown': SKILL_COOLDOWNS.get(sid, 0),
            'role': role, 'enabled': enabled, 'casts': SKILL_CASTS.get(sid, 1)}


DEFAULT_SKILLS = [
    _default_skill('TIDAL_CRASH', 'Tidal Crash', 'Chain'),
    _default_skill('THUNDERBOLT', 'Thunderbolt', 'Chain'),
    _default_skill('ASCENSION', 'Ascension', 'Chain', enabled=False),
    _default_skill('SHARK_SWEEP', 'Shark Sweep', 'Chain', enabled=False),
    _default_skill('TYPHOON', 'Typhoon', 'Cooldown skill'),
    _default_skill('DEEP_RISING', 'Deep Rising', 'Cooldown skill'),
    _default_skill('THUNDER_WALL_SEA_WAVE', 'Thunder Wall Sea Wave', 'Cooldown skill'),
    _default_skill('ANNIHILATING_RUSH', 'Annihilating Rush', 'Cooldown skill'),
    _default_skill('ERDA_NOVA', 'Erda Nova', 'Cooldown skill'),
    _default_skill('ERDA_SHOWER', 'Erda Shower', 'Cooldown skill'),
    _default_skill('TRUE_ARACHNID_REFLECTION', 'True Arachnid Reflection', 'Cooldown skill'),
    _default_skill('SHARK_TORPEDO', 'Shark Torpedo', 'Cooldown skill'),
    _default_skill('LIGHTNING_SPEAR_MULTISTRIKE', 'Lightning Spear Multistrike', 'Cooldown skill'),
    _default_skill('ROPE_LIFT', 'Rope Lift', 'Movement'),
    _default_skill('JUMP', 'Jump', 'Movement'),
]

# --- Speed / "human" timing knobs (seconds). Every press picks a random value inside its range, so the
# rhythm is never the same twice. Raise the numbers to slow down, lower them to speed up.
KEY_HOLD = (0.04, 0.07)      # how long each skill key is held down (min, max)
CHAIN_GAP = (0.05, 0.12)     # pause between two chained skills (min, max)
PAUSE_CHANCE = 0.06          # chance, after a skill, of a short extra "human" pause
PAUSE_TIME = (0.15, 0.40)    # how long that extra pause lasts (min, max)
MAX_INPUTS_PER_SEC = 7       # hard cap on skill key presses per second, however the numbers above add up

# ---- attack speed presets (the window's Careful / Balanced / Fast buttons change these live) ----------
SPEED_PRESETS = {
    'Careful':  dict(KEY_HOLD=(0.05, 0.09),  CHAIN_GAP=(0.08, 0.16),  PAUSE_CHANCE=0.10, MAX_INPUTS_PER_SEC=6),
    'Balanced': dict(KEY_HOLD=(0.04, 0.07),  CHAIN_GAP=(0.05, 0.12),  PAUSE_CHANCE=0.06, MAX_INPUTS_PER_SEC=7),
    'Fast':     dict(KEY_HOLD=(0.03, 0.055), CHAIN_GAP=(0.035, 0.08), PAUSE_CHANCE=0.03, MAX_INPUTS_PER_SEC=9),
}
SPEED_NAME = 'Balanced'
CHAIN_WHILE_MOVING = True    # False: no chaining while the bot travels between points (it only chains while fighting)
_SPEED_FILE = os.path.join('resources', 'combat.json')


def _modules():
    """Every loaded copy of this command book (the bot can load it more than once)."""
    found = [m for n, m in list(sys.modules.items())
             if m is not None and n.split('.')[-1] == 'thunder_breaker' and hasattr(m, 'SPEED_PRESETS')]
    return found or [sys.modules[__name__]]


def _save_combat():
    try:
        with open(_SPEED_FILE, 'w') as f:
            json.dump({'speed': SPEED_NAME, 'chain_while_moving': CHAIN_WHILE_MOVING}, f)
    except Exception:
        pass


def apply_speed(name, save=True):
    """Switch to one of the presets above. Applies to every loaded copy of this command book."""
    global SPEED_NAME
    preset = SPEED_PRESETS.get(name)
    if preset is None:
        return
    for module in _modules():
        for key, value in preset.items():
            setattr(module, key, value)
        module.SPEED_NAME = name
    SPEED_NAME = name
    if save:
        _save_combat()
    print(f"[thunder_breaker] attack speed: {name} (max {preset['MAX_INPUTS_PER_SEC']} presses/s)")


def set_chain_while_moving(on, save=True):
    """Turns chaining Tidal Crash / Thunderbolt while the bot travels between points on or off."""
    global CHAIN_WHILE_MOVING
    for module in _modules():
        module.CHAIN_WHILE_MOVING = bool(on)
    CHAIN_WHILE_MOVING = bool(on)
    if save:
        _save_combat()
    print(f"[thunder_breaker] chain while moving: {'on' if on else 'off (chains only while fighting)'}")


try:
    with open(_SPEED_FILE) as _f:
        _saved_combat = json.load(_f)
    if _saved_combat.get('speed') in SPEED_PRESETS:
        apply_speed(_saved_combat['speed'], save=False)
    if 'chain_while_moving' in _saved_combat:
        CHAIN_WHILE_MOVING = bool(_saved_combat['chain_while_moving'])
except Exception:
    pass
ROAM_WIDE = 0.30             # on a wide platform the character roams this far from the waypoint (never past the platform's ends)
PLATFORM_END_MARGIN = 0.03   # ... and stays this far in from the end of the platform
ROAM_RANGE = 0.07            # while fighting, turn around after drifting this far from the waypoint (0-1 minimap units)
TURN_TIME = (0.7, 1.6)       # also turn around at random every this many seconds (min, max), so it isn't predictable
ROPE_WAIT = (1.2, 2.2)       # longest wait after Rope Lift (it normally returns sooner, once the character stops)

# Extra presses for skills that sometimes fail to cast on the first press (default 1)
SKILL_PRESS_COUNTS = {
    'ERDA_SHOWER': 2,
    'TRUE_ARACHNID_REFLECTION': 2,
    'ANNIHILATING_RUSH': 2,
}


#########################
#       Commands        #
#########################
_recent_inputs = collections.deque()
_input_lock = threading.Lock()


def _hold():
    return random.uniform(*KEY_HOLD)


def _gap():
    return random.uniform(*CHAIN_GAP)


def _throttle(wait=True):
    """Waits if more than MAX_INPUTS_PER_SEC skill presses happened in the last second.
    With WAIT=False the press is only counted (the second jump of a flash jump must not be delayed).
    The waiting happens outside the lock, so one thread's pause never holds up another thread's press."""
    while True:
        with _input_lock:
            now = time.time()
            while _recent_inputs and now - _recent_inputs[0] > 1.0:
                _recent_inputs.popleft()
            if not wait or len(_recent_inputs) < MAX_INPUTS_PER_SEC:
                _recent_inputs.append(now)
                return
            delay = max(0.0, 1.0 - (now - _recent_inputs[0])) + random.uniform(0.0, 0.03)
        time.sleep(delay)


_last_press = [0.0]              # when a skill key was last pressed (the game ignores keys while a skill animates)


def _cast(name):
    """Presses the skill whose Key attribute is NAME, with human-like random timing.
    While a rune is up nothing is cast at all: the bot is busy getting to the rune."""
    if _precise():
        return
    if name == 'JUMP':                      # "Jump" switched to a Chain skill in Settings: it chains as a flash jump
        _throttle()
        _flash_jump()
        _last_press[0] = _last_flash[0] = time.time()
        return
    _throttle()
    press(getattr(Key, name), 1, down_time=_hold(), up_time=_gap())
    _last_press[0] = time.time()
    _count('cast', name)
    if random.random() < PAUSE_CHANCE:
        time.sleep(random.uniform(*PAUSE_TIME))


def _chain(names):
    for name in names:
        _cast(name)


# --- Flash jump: the jump key pressed twice in quick succession. While travelling it covers a lot of ground;
# with Up held it jumps high, which is the backup when Rope Lift does nothing.
FLASH_GAP = (0.06, 0.11)      # pause between the two jump presses (min, max)
FLASH_CHANCE = 0.4            # how often a travel step adds a flash jump (no rune)
FLASH_MIN_DIST = 0.10         # only flash jump when the target is at least this far away (minimap fraction)
RUNE_TAP_DIST = 0.11          # with a rune up, closer than this the character stops running and finishes with taps
RUNE_WALK_DIST = 0.16         # with a rune up, closer than this to it the character only walks (no flash jumps)
FLASH_UP_WAIT = (0.5, 0.9)    # how long to wait for a flash jump upwards to finish


PORTAL_NEAR_PX = 8.0          # the Up key is never pressed this close (minimap px, sideways) to a portal's green ring
_portals = {'key': None, 'pts': {}}     # the rings seen on this map: a ring the character stands on is half hidden


def _near_portal():
    """Is the character at (or next to) a portal? Up would take it, which is never wanted. The portals are the
    minimap's green rings; the ones seen on this map are remembered, because the character's own dot can hide one."""
    try:
        from src.modules.deathwatch import find_portals
        minimap = config.capture.minimap.get('minimap')
        h, w = minimap.shape[:2]
        key = (getattr(config, 'map_id', ''), w, h)
        if _portals['key'] != key:
            _portals['key'], _portals['pts'] = key, {}
        for x, y in find_portals(minimap):
            _portals['pts'][(round(x), round(y))] = (x, y)
        px, py = config.player_pos[0] * w, config.player_pos[1] * h
        return any(abs(x - px) <= PORTAL_NEAR_PX and abs(y - py) <= PORTAL_NEAR_PX * 1.5
                   for x, y in _portals['pts'].values())
    except Exception:
        return False


def _flash_jump(up=False):
    """Presses the jump key twice in quick succession (a flash jump). With UP, the Up key is held as well, which
    jumps high into the air. The left/right key is not touched: whoever is moving the character already holds it.
    Next to a portal Up is left out (a plain flash jump), so no portal is ever taken by accident."""
    if up and _near_portal():
        up = False
        if DEBUG:
            print('[thunder_breaker] next to a portal: no Up key, plain jump')
    if up:
        key_down('up')
        time.sleep(random.uniform(0.03, 0.06))
    try:
        _throttle()
        if getattr(config, 'tb_air', 0):    # already in the air (a drop, a lift): one press is the flash jump
            press(Key.JUMP, 1, down_time=_hold(), up_time=0.03)
        else:
            press(Key.JUMP, 1, down_time=_hold(), up_time=random.uniform(*FLASH_GAP))
            _throttle(wait=False)       # the second press has to follow right away, or it is no flash jump
            press(Key.JUMP, 1, down_time=_hold(), up_time=0.03)
    finally:
        if up:
            key_up('up')
    _planner.note_flash()


FLASH_GAP_MIN = 1.5           # at least this many seconds between two flash jumps of the chain
FLASH_DIST = 0.11             # about how far (minimap fraction) one flash jump carries the character sideways
EDGE_NEAR = 0.05              # "at the edge" of a platform: this close to its end (minimap fraction)
_last_flash = [0.0]
CHAIN_RULES = []              # set by the Settings > Skills > Chain order window (see src/common/chain.py)
_planner = chainrules.Planner()


def _direction_held():
    """True while the character is being walked in a direction (the bot holds the key; a flash jump needs it)."""
    return bool(config.enabled and time.time() - config.tb_facing[1] < 1.2)


_flash_note = [0.0]


def _flash_block_reason():
    """Why a flash jump from the chain cannot be made right now (None when it can)."""
    if not _direction_held():
        return 'no direction key is being held'
    if time.time() - _last_flash[0] < FLASH_GAP_MIN:
        return 'the last flash jump was too recent'
    d = config.tb_facing[0]
    x, y = config.player_pos
    w = _walls()
    end = x + (FLASH_DIST if d == 'right' else -FLASH_DIST)
    if end > w['R'] - 0.02 or end < w['L'] + 0.02:
        return 'it would run into the wall'
    span = _platform_span((x, y))
    if span is not None and not (span[0] + 0.02 <= end <= span[1] - 0.02):
        return 'it would carry the character off the platform'
    return None


def _flash_possible():
    """A flash jump from the chain: only while walking in a direction, not into a wall and not off the platform.
    When one is chosen but cannot be made, the reason is printed (at most every 5 seconds)."""
    reason = _flash_block_reason()
    if reason is not None and DEBUG and time.time() - _flash_note[0] > 5:
        _flash_note[0] = time.time()
        print(f'[thunder_breaker] flash jump skipped: {reason}')
    return reason is None


def _chain_entries():
    """The chain items in the player's order. Skills that are in the chain but have no rule yet follow, and when
    the chain is only the Frequent key it is the single item."""
    rules = [dict(e) for e in CHAIN_RULES if e['id'] == chainrules.FLASH_JUMP or e['id'] in ATTACK_CHAIN]
    have = {e['id'] for e in rules}
    return rules + [{'id': n, 'use': 'Always', 'after': [], 'unless': []} for n in ATTACK_CHAIN if n not in have]


def _flash_off_edge(target):
    """Travelling to a point on another level, right at the end of the platform in the direction of travel: a flash
    jump (with Up held when the point is higher) carries the character off the edge and clear of platforms above."""
    if time.time() - _last_flash[0] < 0.8:
        return False
    x, y = config.player_pos
    dy = target[1] - y
    if abs(dy) < 0.06:
        return False
    span = _platform_span((x, y))
    if span is None:
        return False
    toward = 1 if target[0] > x else -1
    edge = span[1] if toward > 0 else span[0]
    if abs(edge - x) > EDGE_NEAR or (target[0] - x) * toward < 0.03:
        return False
    _flash_jump(up=dy < 0)
    _last_flash[0] = _last_press[0] = time.time()
    return True


def _rune_interrupt():
    """True from the moment a rune is spotted until the bot starts claiming it (see components.rune_interrupt)."""
    bot = getattr(config, 'bot', None)
    return bool(bot is not None and getattr(bot, 'rune_active', False) and not getattr(bot, 'rune_claiming', False))


def _precise():
    """True only while a rune is active. Then the bot moves carefully (waits to land, lines up exactly).
    Otherwise it just keeps chaining and lets the chain carry it around the map."""
    bot = getattr(config, 'bot', None)
    return bool(bot is not None and getattr(bot, 'rune_active', False))


class _NoAttack:
    """Pauses the background attack chain while the code inside needs the keyboard to itself
    (Rope Lift, drops, fine alignment, cooldown skills)."""

    def __enter__(self):
        first = not getattr(config, 'tb_pause', 0)
        config.tb_pause = getattr(config, 'tb_pause', 0) + 1
        if first:
            time.sleep(0.08)        # let a cast that is already in progress finish

    def __exit__(self, *exc):
        config.tb_pause = max(0, getattr(config, 'tb_pause', 1) - 1)
        return False


GROUND_ONLY = ('TIDAL_CRASH',)    # skills that need the character to touch the ground (everything else works in the air)


class _AirOnly:
    """Inside a _NoAttack block: lets the background chain carry on while the character is in the air (a drop, a rope
    lift), minus the skills that need the ground. The pause comes back when the block ends."""

    def __enter__(self):
        self.armed = getattr(config, 'tb_pause', 0) > 0
        if self.armed:
            config.tb_pause -= 1
            config.tb_air = getattr(config, 'tb_air', 0) + 1
        return self

    def __exit__(self, *exc):
        if self.armed:
            config.tb_air = max(0, getattr(config, 'tb_air', 1) - 1)
            config.tb_pause = getattr(config, 'tb_pause', 0) + 1
        return False


def _moving_pause():
    """True while the bot is travelling and "chain while moving" is switched off."""
    return bool(not CHAIN_WHILE_MOVING and getattr(config, 'moving', False))


def _unlooked():
    """True right after Start until the rune check has looked at the minimap once: a rune that is already on the map
    must be known before anything is cast."""
    return not getattr(config, 'rune_looked', True)


def _attack_active():
    """True while the background attacker is running and not paused."""
    t = getattr(config, 'tb_thread', None)
    return bool(t and t.is_alive() and config.enabled and not _precise() and not _moving_pause() and not _unlooked()
                and not getattr(config, 'tb_pause', 0) and not getattr(config, 'attack_paused', False))


COOLDOWNS_PER_PASS = 1          # at most this many ready cooldown skills are cast between two chain passes
COOLDOWN_SPACING = 1.6          # and at least this long (seconds) of chaining between two of them
_last_cooldown = [0.0]


def _cooldown_tracker():
    """The tracker that remembers when each cooldown skill was last cast. It is shared with SkillRotation, so a
    skill cast here is not cast again there (and the other way round)."""
    from src.routine.cooldown_tracker import CooldownTracker
    bot = getattr(config, 'bot', None)
    if bot is None:
        return None
    tracker = getattr(bot, 'cooldown_tracker', None)
    if tracker is None or getattr(tracker, '_cooldowns_ref', None) is not SKILL_COOLDOWNS:
        tracker = CooldownTracker(SKILL_COOLDOWNS)
        tracker._cooldowns_ref = SKILL_COOLDOWNS
        setattr(bot, 'cooldown_tracker', tracker)
    return tracker


def _stop_casting():
    return (not config.enabled or getattr(config, 'tb_pause', 0) or getattr(config, 'attack_paused', False)
            or _precise() or _moving_pause() or _unlooked())


# --- Casting cooldown skills reliably. The game ignores a skill key pressed while the previous skill is still
# animating, and the minimap shows nothing when that happens, so a cast cannot be checked. Instead each cooldown
# skill waits a moment for the chain to finish, is held a little longer, keeps everything else quiet while it
# animates, and the long ones are pressed again a few seconds later in case the first press was lost.
CAST_LEAD = (0.20, 0.32)            # wait before the key, so the chain skill before it has finished
CHAIN_LEAD = (0.10, 0.18)           # the same wait before the first press of a chained multi-cast skill
CAST_HOLD = (0.07, 0.11)            # how long the key is held
CAST_ANIMATION_DEFAULT = 0.45       # seconds nothing else is pressed after a cooldown skill ...
CAST_ANIMATION = {                  # ... or longer for the skills with a long animation (by Key name)
    'LIGHTNING_SPEAR_MULTISTRIKE': 1.2, 'SHARK_TORPEDO': 0.9, 'THUNDER_WALL_SEA_WAVE': 1.4,
    'TRUE_ARACHNID_REFLECTION': 1.0, 'ERDA_SHOWER': 0.7, 'ERDA_NOVA': 0.6,
}
CHARGE_GAP = (0.28, 0.40)           # seconds between two presses of a skill that is cast several times in a row
RECAST_MIN_COOLDOWN = 30            # skills with at least this cooldown get the extra presses ...
RECAST_AFTER = 3.5                  # ... this many seconds after the first press ...
RECAST_TRIES = 2                    # ... this many times (a press on a skill that is cooling down does nothing)
_recasts = {}                       # skill name -> [time of the next extra press, presses left]
_casts_left = {}                    # multi-cast skill name -> presses still to make in the current round
CHARGES_PER_PASS = (3, 6)           # a multi-cast skill is spent a few presses at a time, between the chain's own
                                    # skills, so the character keeps moving and attacking while the charges are used


def _press_cooldown_skill(name, extra=False, repeat=False, chained=False):
    """One careful press of a cooldown skill. Returns False if it was cut short by a pause or a rune.
    An extra press (see RECAST_AFTER) is mostly on a skill that is already cooling down, so it does not wait
    for an animation. A repeat is the 2nd, 3rd ... press of a skill that is cast several times in a row."""
    time.sleep(random.uniform(0.05, 0.12) if (repeat and not chained) else random.uniform(*(CHAIN_LEAD if chained else CAST_LEAD)) * (0.6 if extra else 1.0))
    if _stop_casting():
        return False
    _throttle()
    press(getattr(Key, name), SKILL_PRESS_COUNTS.get(name, 1), down_time=random.uniform(*CAST_HOLD), up_time=_gap())
    _last_press[0] = time.time()
    if repeat or chained:
        time.sleep(random.uniform(*CHARGE_GAP))
    else:
        time.sleep(0.25 if extra else CAST_ANIMATION.get(name, CAST_ANIMATION_DEFAULT) + random.uniform(0.0, 0.2))
    return True


def _run_casts(name):
    """Spends some of a multi-cast skill's SKILL_CASTS presses (3 to 6 per call), then returns so the chain can
    carry on: the skill is chained with the character's other attacks instead of standing still for all of it.
    Returns True once every press is done, None while some are left for the next pass, and False if a rune or
    a pause interrupted it. The cooldown only starts counting once the last press is done."""
    left = _casts_left.get(name, 0)
    total = SKILL_CASTS.get(name, 1)
    this_pass = random.randint(*CHARGES_PER_PASS)
    first = True
    while left > 0 and this_pass > 0:
        if _stop_casting():
            _casts_left[name] = left
            return False
        if not _press_cooldown_skill(name, repeat=not first, chained=first):
            _casts_left[name] = left
            return False
        first = False
        left -= 1
        this_pass -= 1
        _casts_left[name] = left
    if left > 0:
        return None                                        # the rest is cast on the next passes of the chain
    _casts_left.pop(name, None)
    tracker = _cooldown_tracker()
    if tracker is not None:
        tracker.record_used(name)           # the game's cooldown starts after the last cast
    if SKILL_COOLDOWNS.get(name, 0) >= RECAST_MIN_COOLDOWN:
        _recasts[name] = [time.time() + RECAST_AFTER, 1]            # one more press later, in case charges are left
    print(f'[thunder_breaker] cast {name} x{total}')
    return True


def _cast_ready_cooldowns():
    """Casts the cooldown skills that are ready (and have a key). The chain stops for each one and carries on
    right after, so the skills are used as soon as they come back, wherever the character is."""
    tracker = _cooldown_tracker()
    if tracker is None:
        return
    for name in list(_casts_left):                            # a multi-cast skill that was interrupted: finish it first
        if _stop_casting():
            return
        if not getattr(Key, name, '') or SKILL_CASTS.get(name, 1) <= 1:
            _casts_left.pop(name, None)
        elif _run_casts(name) is False:
            return
    for name, (due, left) in list(_recasts.items()):          # extra presses for skills whose first press may have been lost
        if not getattr(Key, name, '') or left <= 0:
            _recasts.pop(name, None)
        elif time.time() >= due:
            if _stop_casting():
                return
            _recasts[name] = [time.time() + RECAST_AFTER, left - 1]
            if _press_cooldown_skill(name, extra=True):
                print(f'[thunder_breaker] pressed {name} again (in case the first press was lost)')
    if time.time() - _last_cooldown[0] < COOLDOWN_SPACING:
        return                                  # the chain gets its time first; the skills that are ready wait a moment
    ready = [k for k in tracker.get_available() if SKILL_COOLDOWNS.get(k, 0) > 0 and getattr(Key, k, '')]
    random.shuffle(ready)
    for name in ready[:COOLDOWNS_PER_PASS]:
        if _stop_casting():
            return
        tracker.record_used(name)           # claimed first, so SkillRotation does not cast it a second time
        _last_cooldown[0] = time.time()
        if SKILL_CASTS.get(name, 1) > 1:
            _casts_left[name] = SKILL_CASTS[name]
            if _run_casts(name) is False:
                return
            continue
        if _press_cooldown_skill(name):
            print(f'[thunder_breaker] cast {name}')
            if SKILL_COOLDOWNS.get(name, 0) >= RECAST_MIN_COOLDOWN:
                _recasts[name] = [time.time() + RECAST_AFTER, RECAST_TRIES]


def _attacker_chain():
    """One pass of the background loop: the cooldown skills that are ready, then one pass of the chain as the player
    set it up (order, how often, after what), stopping between casts if a pause was requested."""
    _cast_ready_cooldowns()
    if not ATTACK_CHAIN:            # every chain skill was removed or switched off: nothing to chain, just wait
        time.sleep(0.1)
        return
    plan = _planner.plan(_chain_entries(), set(ATTACK_CHAIN) | {chainrules.FLASH_JUMP},
                         can=lambda sid: sid != chainrules.FLASH_JUMP or _flash_possible())
    if not plan:
        time.sleep(0.05)
        return
    for name in plan:
        if (not config.enabled or getattr(config, 'tb_pause', 0)
                or getattr(config, 'attack_paused', False) or _precise() or _moving_pause()):
            return
        if getattr(config, 'tb_air', 0) and name in GROUND_ONLY:
            continue                            # in the air: Tidal Crash needs the ground (everything else, flash jump included, is fine)
        if name == chainrules.FLASH_JUMP:
            _throttle()
            if DEBUG:
                print('[thunder_breaker] flash jump (chain)')
            _flash_jump()
            _last_flash[0] = _last_press[0] = time.time()
        else:
            _cast(name)


STUCK_AFTER = 3.5       # seconds without any movement (while attacking) before it counts as stuck on a rope
config.tb_watch = getattr(config, 'tb_watch', None) or {'pos': (0.0, 0.0), 't': time.time()}


def _watch_stuck():
    """Runs from the attack loop. While the bot is chaining and moving around, the minimap position
    changes all the time. If it stays put for STUCK_AFTER seconds the character is hanging on a rope
    or ladder (skills do not work there), so jump off sideways."""
    w = config.tb_watch
    now = time.time()
    pos = config.player_pos
    idle_ok = (not config.enabled or getattr(config, 'tb_pause', 0) or getattr(config, 'attack_paused', False)
               or _precise())
    if idle_ok or abs(pos[0] - w['pos'][0]) > 0.004 or abs(pos[1] - w['pos'][1]) > 0.004:
        w['pos'], w['t'] = pos, now
        return
    if now - w['t'] > STUCK_AFTER:
        print('[thunder_breaker] not moving - jumping off a rope/ladder')
        w['t'] = now
        _jump_off(pos[0] + random.choice((-0.05, 0.05)))


# ---- map walls: near an edge, fight facing the middle of the map instead of into the wall -------------
EDGE_MARGIN = 0.07            # within this much of a wall (minimap fraction), turn around and face the middle
WALL_DEFAULT = {'L': 0.03, 'R': 0.97}    # used until the real walls of the map are learned
WALL_STILL = 0.7              # seconds of not moving while chaining towards an edge = we hit the wall
_WALL_FILE = os.path.join('resources', 'walls.json')
_rope_fails = [0]             # failed Rope Lifts in a row (no wall learning while that is happening)
if not hasattr(config, 'tb_wall'):
    config.tb_wall = {'map': None, 'L': WALL_DEFAULT['L'], 'R': WALL_DEFAULT['R'],
                      'learned': {'L': False, 'R': False}, 'cand': {'L': [], 'R': []}, 'still': None}
if not hasattr(config, 'tb_facing'):
    config.tb_facing = ('right', 0.0)      # (direction the character faces, when it was last set)


def _face(direction):
    """Remember which way the character is facing (the last left/right key the bot held)."""
    if direction in ('left', 'right'):
        config.tb_facing = (direction, time.time())


def _walls():
    """The wall positions for the loaded minimap (learned ones are saved in resources\\walls.json)."""
    w = config.tb_wall
    path = getattr(config, 'selected_minimap_path', None)
    name = os.path.basename(path) if path else 'default'
    if w['map'] != name:
        w['map'] = name
        w['L'], w['R'] = WALL_DEFAULT['L'], WALL_DEFAULT['R']
        w['learned'] = {'L': False, 'R': False}
        w['cand'] = {'L': [], 'R': []}
        w['still'] = None
        try:
            with open(_WALL_FILE) as f:
                saved = json.load(f).get(name) or {}
            for side in ('L', 'R'):
                if side in saved:
                    w[side], w['learned'][side] = saved[side], True
        except Exception:
            pass
    return w


def _save_walls():
    w = config.tb_wall
    try:
        data = {}
        try:
            with open(_WALL_FILE) as f:
                data = json.load(f)
        except Exception:
            pass
        data[w['map']] = {side: w[side] for side in ('L', 'R') if w['learned'][side]}
        with open(_WALL_FILE, 'w') as f:
            json.dump(data, f)
    except Exception:
        pass


def _learn_walls():
    """Runs from the attack loop. Tidal Crash always dashes, so if the character is chaining towards an
    outer edge and does not move at all, it is pushing against the map's wall. Two sightings at the same
    spot confirm it (so a one-off snag on something else does not count)."""
    w = _walls()
    now = time.time()
    x, y = config.player_pos
    if x > w['R'] + 0.03:                     # standing beyond a "wall": the estimate was wrong, start again
        w['R'], w['learned']['R'] = WALL_DEFAULT['R'], False
    if x < w['L'] - 0.03:
        w['L'], w['learned']['L'] = WALL_DEFAULT['L'], False
    direction, t_face = config.tb_facing
    busy = (not config.enabled or getattr(config, 'tb_pause', 0) or getattr(config, 'attack_paused', False)
            or _precise() or now - t_face > 1.5 or _rope_fails[0] > 0)
    still = w['still']
    if busy or still is None or abs(x - still[0][0]) > 0.003 or abs(y - still[0][1]) > 0.01:
        w['still'] = None if busy else ((x, y), now)
        return
    if now - still[1] < WALL_STILL:
        return
    w['still'] = ((x, y), now + 3)            # do not count the same bump again straight away
    side = 'R' if direction == 'right' else 'L'
    if (side == 'R' and x < 0.7) or (side == 'L' and x > 0.3):
        return                                # only the outer parts of the map can hold the map's walls
    seen = w['cand'][side]
    if any(abs(c - x) < 0.02 for c in seen):
        better = (not w['learned'][side]) or (x > w['R'] if side == 'R' else x < w['L'])
        if better:
            w[side], w['learned'][side] = x, True
            print(f"[thunder_breaker] learned the {'right' if side == 'R' else 'left'} wall at x={x:.3f}")
            _save_walls()
    else:
        seen.append(x)
        del seen[:-8]


def _roam_limits(anchor):
    """Left and right limits for roaming around ANCHOR, kept clear of the walls."""
    w = _walls()
    min_x, max_x = w['L'] + EDGE_MARGIN, w['R'] - EDGE_MARGIN
    lo, hi = max(anchor - ROAM_RANGE, min_x), min(anchor + ROAM_RANGE, max_x)
    if hi - lo < 0.04:                        # a waypoint right at the wall: roam in a small spot just inside it
        mid = min(max((lo + hi) / 2, min_x + 0.02), max_x - 0.02)
        lo, hi = mid - 0.02, mid + 0.02
    return lo, hi


_stats = {'t': time.time(), 'cast': {}, 'idle': {}}


def _count(kind, what):
    d = _stats[kind]
    d[what] = d.get(what, 0) + 1


def _report_stats():
    """Every 6 s while running: how many chain casts were made and why the chain was held back (for the log)."""
    if time.time() - _stats['t'] < 6.0:
        return
    casts, idle = _stats['cast'], _stats['idle']
    if config.enabled and DEBUG and (casts or idle):
        print('[thunder_breaker] chain 6s: ' + (', '.join(f'{k} x{v}' for k, v in sorted(casts.items())) or 'no casts')
              + ' | held back: ' + (', '.join(f'{k} {v * 0.05:.1f}s' for k, v in sorted(idle.items())) or 'never'))
    _stats.update(t=time.time(), cast={}, idle={})


def _attacker():
    """Background loop: chains ATTACK_CHAIN whenever the bot is enabled, so the character is hitting
    (and dashing with Tidal Crash) all the time instead of only when it stands on a waypoint."""
    while True:
        try:
            _watch_stuck()
            _learn_walls()
            _report_stats()
            if not config.enabled:
                config.attack_paused = False
                time.sleep(0.1)
                continue
            module = getattr(getattr(getattr(config, 'bot', None), 'command_book', None), 'module', None)
            fn = getattr(config, 'tb_attack_fn', None)
            if (module is None or not hasattr(module, 'BUILD') or fn is None or _precise() or _moving_pause()
                    or getattr(config, 'tb_pause', 0) or getattr(config, 'attack_paused', False)):
                _count('idle', 'rune' if _precise() else 'level change/aim' if getattr(config, 'tb_pause', 0)
                       else 'paused' if getattr(config, 'attack_paused', False) else 'other')
                time.sleep(0.05)
                continue
            fn()
        except Exception as e:
            print(f'[thunder_breaker] attack loop error: {e}')
            time.sleep(1)


# The bot loads this file more than once; only one attack thread is ever started, and it always
# calls the newest copy of the chain.
config.tb_attack_fn = lambda: _attacker_chain()
if not (getattr(config, 'tb_thread', None) and config.tb_thread.is_alive()):
    config.tb_thread = threading.Thread(target=_attacker, daemon=True)
    config.tb_thread.start()


# Rope Lift only works when you are under the platform, so line up with the target first
ROPE_ALIGN_TOL = 0.02


def _settle(min_wait=0.1, max_wait=1.0, eps=0.007, stable=2, force=False):
    """Waits until the player stops moving on the minimap (or MAX_WAIT passes), so the next step
    starts from where the character really is instead of a stale position."""
    if not _precise() and not force:
        time.sleep(min(min_wait, 0.1))      # no rune: do not wait around, keep chaining
        return
    t0 = time.time()
    time.sleep(min_wait)
    prev = config.player_pos
    calm = 0
    while config.enabled and time.time() - t0 < max_wait:
        time.sleep(0.03)
        cur = config.player_pos
        if abs(cur[0] - prev[0]) <= eps and abs(cur[1] - prev[1]) <= eps:
            calm += 1
            if calm >= stable:
                break
        else:
            calm = 0
        prev = cur


def _walk_to_x(target_x, tol=ROPE_ALIGN_TOL, timeout=1.5):
    """Walks left or right until the player is within TOL of TARGET_X on the minimap."""
    if not _precise():
        return _walk_to_x_inner(target_x, max(tol, 0.03), min(timeout, 1.2))   # no rune: the chain keeps going
    with _NoAttack():
        return _walk_to_x_inner(target_x, tol, timeout)


def _walk_to_x_inner(target_x, tol, timeout):
    end = time.time() + timeout
    while config.enabled and time.time() < end:
        dx = target_x - config.player_pos[0]
        if abs(dx) <= tol:
            break
        d = 'right' if dx > 0 else 'left'
        key_down(d)
        try:
            while config.enabled and time.time() < end:
                dx = target_x - config.player_pos[0]
                if (d == 'right' and dx <= tol * 0.5) or (d == 'left' and dx >= -tol * 0.5):
                    break
                time.sleep(0.02)
        finally:
            key_up(d)
        time.sleep(0.08)
    return abs(target_x - config.player_pos[0]) <= tol


def _jump_off(toward_x):
    """Jumps sideways to let go of a ladder or rope."""
    d = 'right' if toward_x > config.player_pos[0] else 'left'
    if abs(toward_x - config.player_pos[0]) < 0.02:
        d = random.choice(('left', 'right'))
    with _NoAttack():
        key_down(d)
        time.sleep(0.05)
        press(Key.JUMP, 1, down_time=0.08, up_time=0.1)
        key_up(d)
        _settle(0.3, 1.0)


_rope_try = {'key': None, 'n': 0}      # failed Rope Lifts towards the current target
ROPE_SIDE_STEP = 0.012                 # how far to the side each retry lines up (minimap fraction)


def _rope_aim(target):
    """Where to line up for Rope Lift. It goes straight up, so a rune on the very edge of a platform is
    missed by a hair when the character lines up exactly with it: he rises beside the platform and drops
    back. After each failed lift the next try lines up a little further to one side, then the other
    (the middle of the map first, since the platform more likely extends that way)."""
    key = (round(target[0], 2), round(target[1], 2))
    if _rope_try['key'] != key:
        _rope_try['key'], _rope_try['n'] = key, 0
    n = _rope_try['n']
    if n == 0:
        return target[0], 0
    n = (n - 1) % 8 + 1                                  # up to four steps out on each side, then start over
    first = 1 if target[0] < 0.5 else -1
    side = first if n % 2 == 1 else -first
    return target[0] + side * ROPE_SIDE_STEP * ((n + 1) // 2), n


LEVEL_TOL = 0.05              # within this of the rune's height counts as being on its platform


DROP_EDGE_MARGIN = 0.02       # a drop aims at least this far in from the edge of the platform it should land on
_span_cache = {}


def _platform_span(target):
    """(left, right) edge, as minimap fractions, of the platform the rune stands on, read from the live minimap; None
    when it cannot be told. The rune sits a few pixels above the surface it stands on. Platforms already looked at
    are remembered for 30 s, so a character walking along one is not measured again at every step."""
    now = time.time()
    tx, ty = target
    for (cx, cy), (span, t0) in list(_span_cache.items()):
        if now - t0 < 30 and span is not None and abs(cy - ty) < 0.02 and span[0] - 0.01 <= tx <= span[1] + 0.01:
            return span
    key = (round(tx, 2), round(ty, 2))
    hit = _span_cache.get(key)
    if hit is not None and now - hit[1] < 3:             # a place with no platform found: do not look again at once
        return hit[0]
    span = None
    try:
        import cv2
        from src.map.waypoints_from_map import _find_surfaces
        live = getattr(config.capture, 'minimap', None)
        mm = live.get('minimap') if isinstance(live, dict) else None
        if mm is None:
            mm = config.capture.get_minimap_from_frame(config.capture.frame)
        if mm is not None and mm.ndim == 3 and mm.shape[2] == 4:
            mm = cv2.cvtColor(mm, cv2.COLOR_BGRA2BGR)
        if mm is not None and mm.shape[0] >= 20 and mm.shape[1] >= 40:
            h, w = mm.shape[:2]
            py, px = ty * h, tx * w
            best, best_d = None, 1e9
            for p in _find_surfaces(mm):
                if not (py - 3 <= p['top'] <= py + 14):
                    continue
                if p['x0'] - 3 > px or p['x1'] + 3 < px:
                    continue
                d = abs(p['top'] - (py + 4))
                if d < best_d:
                    best, best_d = p, d
            if best is not None:
                span = (best['x0'] / w, (best['x1'] + 1) / w)
    except Exception as e:
        if DEBUG:
            print(f'[thunder_breaker] could not read the rune platform: {e}')
    if len(_span_cache) > 24:
        _span_cache.clear()
    _span_cache[key] = (span, now)
    return span


_drop_said = {}


def _data_drop_aim(target):
    """Where to stand for the drop, from the game's own map data: the middle of the stretch where the platform the
    character is on lies straight above the one below. None when the map is not recognised or the two do not overlap
    (the older way of aiming is used then)."""
    try:
        hit = getattr(config.routine, '_hit', None)
        if not hit:
            return None
        from src.map import mapdb
        x, text = mapdb.drop_x(hit, config.player_pos, target)
        _drop_said['blocked'] = x is None and 'overlap' in text
        if text != _drop_said.get('text'):
            _drop_said['text'] = text
            print(f'[thunder_breaker] drop: {text}')
        return x
    except Exception:
        return None


def _drop_aim(target, tries=0):
    """Where to stand for a drop onto the rune's platform: the rune's x, pulled in from the platform's edge (a drop
    that starts beside the platform falls past it, to the level below). The last bit is walked after landing."""
    found = _data_drop_aim(target)
    if found is not None:
        return found
    span = _platform_span(target)
    if span is None:
        return target[0]
    margin = DROP_EDGE_MARGIN * (1 + min(tries, 3))
    lo, hi = span[0] + margin, span[1] - margin
    if lo >= hi:
        return (span[0] + span[1]) / 2
    return min(max(target[0], lo), hi)


def _line_up_for_vertical(target, down=False):
    """Before a Rope Lift or a drop towards a rune: line up with it, or after a miss a little to the side."""
    aim, tries = _rope_aim(target)
    if down and _precise():
        ax = _drop_aim(target, tries)
        if abs(ax - config.player_pos[0]) > 0.012:
            _walk_to_x(ax, tol=0.01)
        _settle(0.05, 0.5)                              # stand still before dropping
        return
    if tries == 0:
        if abs(target[0] - config.player_pos[0]) > ROPE_ALIGN_TOL:
            _walk_to_x(target[0])
    else:
        print(f'[thunder_breaker] missed the rune\'s platform - lining up to the side (try {tries})')
        _nudge_x_inner(aim, 0.006, 6)


def _note_level(target, moved):
    """After a move up or down towards a rune: on its platform -> start over; went past its height (a lift
    that ended above it, or a drop that fell below it, because the rune sits on the very edge) -> count a
    miss, so the next lift or drop lines up a little further to the side."""
    y, ty = config.player_pos[1], target[1]
    if abs(y - ty) <= LEVEL_TOL:
        _rope_try['n'] = 0
    elif (moved == 'up' and y < ty - LEVEL_TOL) or (moved == 'down' and y > ty + LEVEL_TOL):
        _rope_try['n'] += 1


LIFT_EDGE_MARGIN = 0.015      # a Rope Lift is aimed at least this far in from the edge of the platform above
TRANSITION_TRIES = 4          # a level change is tried this many times (each a bit differently) before giving up
LEVEL_STEP_MIN = 0.11          # a level change is only made when the target is at least this far above / below once standing still
FALL_MIN = 0.012              # the character has started to fall once it is this much lower than before


def _quiet(wait=0.3):
    """Waits for the skill that was cast last to finish animating (a key pressed during it is ignored by the game)."""
    gap = time.time() - _last_press[0]
    if gap < wait:
        time.sleep(min(wait, wait - gap))


def _lift_aim(target, attempt):
    """Where to stand for a Rope Lift: right under the part of the platform above that is closest to the target.
    Each retry shifts a little to one side, then the other, so a lift that missed the platform's edge or a gap in
    it tries somewhere else."""
    span = _platform_span(target)
    x = target[0]
    if span is not None:
        lo, hi = span[0] + LIFT_EDGE_MARGIN, span[1] - LIFT_EDGE_MARGIN
        x = (span[0] + span[1]) / 2 if lo >= hi else min(max(x, lo), hi)
        if attempt:
            x += (1 if attempt % 2 else -1) * 0.03 * ((attempt + 1) // 2)
            if lo < hi:
                x = min(max(x, lo), hi)
    elif attempt:
        x += (1 if attempt % 2 else -1) * ROPE_SIDE_STEP * ((attempt + 1) // 2)
    return x


def _await_lift_window(target, attempt, timeout=2.5):
    """Instead of stopping to line up for a Rope Lift, lets the chain carry on (with the direction key held towards the
    platform above) and picks the moment the character is already under it: True once it is, False after TIMEOUT
    seconds (then the usual lining up takes over). Nothing is paused until the lift itself."""
    span = _platform_span(target)
    ax = _lift_aim(target, attempt)
    lo, hi = ((span[0] + LIFT_EDGE_MARGIN, span[1] - LIFT_EDGE_MARGIN) if span is not None and not attempt
              else (ax - 0.02, ax + 0.02))
    if lo >= hi:
        lo, hi = ax - 0.02, ax + 0.02
    t0, held = time.time(), None
    try:
        while config.enabled and time.time() - t0 < timeout and not _rune_interrupt_for_travel():
            x = config.player_pos[0]
            if lo <= x <= hi:
                return True
            want = 'right' if x < lo else 'left'
            if want != held:
                if held:
                    key_up(held)
                key_down(want)
                held = want
            time.sleep(0.03)
    finally:
        if held:
            key_up(held)
    return False


_lift_cap = [0.34]          # the highest rise (0-1 of the minimap) one Rope Lift is trusted with; learned from failures
_lift_said = {'text': None}


def _lift_stage(target):
    """When the target is higher than one Rope Lift reaches, a platform in between to lift onto first (from the map
    data). None when one lift is enough or the map is not known."""
    try:
        if config.player_pos[1] - target[1] <= _lift_cap[0]:
            return None
        hit = getattr(config.routine, '_hit', None)
        if not hit:
            return None
        from src.map import mapdb
        stage = mapdb.lift_stage(hit, config.player_pos, target, _lift_cap[0] - 0.02)
        text = (f'the target is too high for one Rope Lift, going up via the platform at '
                f'({stage[0]:.3f}, {stage[1]:.3f})' if stage else 'the target is too high for one Rope Lift and no '
                'platform in between was found')
        if text != _lift_said['text']:
            _lift_said['text'] = text
            print(f'[thunder_breaker] {text}')
        return stage
    except Exception:
        return None


def _lift_known_too_high(target):
    """True when the map is known, the target is higher than one lift reaches and no platform in between leads to it."""
    return (config.player_pos[1] - target[1] > _lift_cap[0] and getattr(config.routine, '_hit', None) is not None
            and 'no platform in between' in (_lift_said['text'] or ''))


def _go_up(target):
    """Gets up to the platform above. Waits for the last skill to finish, lines up under the platform, Rope Lifts and
    checks that the character really rose; if not, tries a flash jump upwards, then a different spot, then jumps
    off whatever it is hanging on. Returns True once it is higher than it was."""
    y_start = config.player_pos[1]
    for attempt in range(TRANSITION_TRIES):
        if not config.enabled or _rune_interrupt_for_travel():
            return False
        inside = _await_lift_window(target, attempt)     # the chain keeps going until the character is under the platform
        with _NoAttack():
            _quiet(0.12 if inside else 0.3)
            ax = _lift_aim(target, attempt)
            if not inside and abs(ax - config.player_pos[0]) > ROPE_ALIGN_TOL * 0.75:
                key_up('down')
                _walk_to_x(ax, tol=ROPE_ALIGN_TOL * 0.75, timeout=2.0)
                _settle(0.05, 0.5, force=True)
            y_before = config.player_pos[1]
            press(Key.ROPE_LIFT, 1)
            _air_until(target, falling=False)   # rising: the chain carries on while far below the aimed level
            _settle(0.5, ROPE_WAIT[1], force=True)
            if y_before - config.player_pos[1] < 0.02 and attempt < 2:
                # Rope Lift did nothing (it was eaten by an animation, or this is not under a platform)
                _flash_jump(up=True)
                _settle(0.4, FLASH_UP_WAIT[1], force=True)
            if y_before - config.player_pos[1] >= 0.02:
                _rope_fails[0] = 0
                if _precise():
                    _note_level(target, 'up')
                return True
            if attempt >= 2:
                _jump_off(target[0])                    # most likely hanging on a rope or ladder
    _rope_fails[0] += 1
    if y_start - target[1] > 0.28 and config.player_pos[1] >= y_start - 0.02:
        _lift_cap[0] = max(0.25, min(_lift_cap[0], y_start - target[1] - 0.04))
        print(f'[thunder_breaker] Rope Lift did not reach {y_start - target[1]:.2f} up: from now on a rise over '
              f'{_lift_cap[0]:.2f} goes via a platform in between')
    return False


def _rune_interrupt_for_travel():
    """A rune appeared while travelling: stop the level change (the rune has its own, careful movement)."""
    return _rune_interrupt()


def _drop_once(target):
    """One drop through the platform the character stands on: aimed inside the platform below, Down held only while
    the jump key is pressed, pressed again only if the character has not started to fall. True if it fell."""
    key_up('down')
    _quiet(0.3)
    ax = _drop_aim(target, 0 if not _rope_try['n'] else _rope_try['n'])
    if abs(ax - config.player_pos[0]) > 0.012:
        _walk_to_x(ax, tol=0.01, timeout=2.0)
    _settle(0.05, 0.5, force=True)
    if target[1] - config.player_pos[1] <= LEVEL_STEP_MIN:
        return None                         # it is no longer above the target (it fell, or landed lower): no Down at all
    y0 = config.player_pos[1]
    fell = False
    try:
        for _ in range(3):
            key_down('down')                    # Down is held only around the jump press: held longer it lays the
            time.sleep(0.03)                    # character flat on the platform
            press(Key.JUMP, 1, down_time=0.08, up_time=0.0)
            t_press = time.time()
            while time.time() - t_press < 0.25:
                time.sleep(0.03)
                if config.player_pos[1] - y0 > FALL_MIN:
                    fell = True
                    break
            key_up('down')
            if fell:
                break
            time.sleep(0.25)                    # stand up again before the next try
    finally:
        key_up('down')
    return fell


DWELL_BASE = 2.0              # seconds a platform is worth before moving to another one, plus ...
DWELL_PER_WIDTH = 10.0        # ... this many per full minimap width of platform (bigger platform = more monsters)


def dwell_time(pos):
    """How long to keep fighting on the platform at POS before the routine moves on to another level (the routine
    asks). The width of the platform stands for how many monsters spawn on it; a little randomness so the rhythm
    is never the same. The whole bottom of a map is worth about 8 to 11 seconds, a small platform 3 or 4."""
    span = _platform_span(pos)
    width = (span[1] - span[0]) if span else 0.3
    return (DWELL_BASE + DWELL_PER_WIDTH * max(0.0, min(width, 1.0))) * random.uniform(0.75, 1.0)


AIR_CLEAR = 0.15                 # chain in the air only while at least this far (minimap fraction) from the aimed level


def _air_until(target, falling, limit=1.4):
    """During a drop or a lift: the chain (minus Tidal Crash) runs while the character is still far from the level it
    is aiming at; near that level it is quiet, so nothing carries the character sideways past the platform."""
    t0 = time.time()
    with _AirOnly():
        while config.enabled and time.time() - t0 < limit:
            dy = target[1] - config.player_pos[1]
            if (dy if falling else -dy) < AIR_CLEAR:
                break
            time.sleep(0.03)


_no_drop = {}                    # level (rounded height) -> until when drops from it are left alone
_walk_off = {}                   # level -> until when the way down from it is to walk off the platform's edge
NO_DROP_TIME = 90.0


def _go_down(target):
    """Drops to the platform below, trying again (with a different footing) if the first drop did not happen.
    A level where the drops did not work (solid floor) is left alone for a while instead of pressing Down over and over."""
    level = round(config.player_pos[1], 2)
    if time.time() < _no_drop.get(level, 0.0):
        if time.time() < _walk_off.get(level, 0.0) and config.enabled:
            _walk_to_x(target[0], tol=0.02, timeout=1.5)         # still on its way off the edge towards the target
        return False
    if target[1] - config.player_pos[1] <= LEVEL_STEP_MIN:
        return False                        # already level with the target or below it: there is nothing to drop to
    _data_drop_aim(target)
    if _drop_said.get('blocked'):
        # The map data says the platform below is not under this one: a drop from here cannot land on it, so Down is not
        # pressed at all (the same as a failed drop, without the failing)
        _no_drop[level] = time.time() + NO_DROP_TIME
        _walk_off[level] = _no_drop[level]
        print(f'[thunder_breaker] no drop from this level (y={level:.2f}): the target is not under it, so the character walks '
              f'off the edge towards it instead')
        if config.enabled:
            _walk_to_x(target[0], tol=0.02, timeout=1.5)
        return False
    for attempt in range(2 if not _precise() else TRANSITION_TRIES):
        if not config.enabled or _rune_interrupt_for_travel():
            return False
        with _NoAttack():
            if attempt:
                _rope_try['n'] = attempt
            fell = _drop_once(target)
            if fell is None:
                print('[thunder_breaker] no drop: the character is no longer above the target, so Down is not pressed')
                return False
            if fell:
                _air_until(target, falling=True)    # the chain carries on while far above the aimed level
            _settle(0.3, 1.4, force=True)
        if fell:
            if _precise():
                _note_level(target, 'down')
            return True
    _no_drop[level] = time.time() + NO_DROP_TIME
    print(f'[thunder_breaker] could not drop from this level (y={level}): not trying again for {NO_DROP_TIME:.0f}s')
    return False


def step(direction, target):
    """
    Performs one movement step in the given DIRECTION towards TARGET.
    Left / right: Tidal Crash and Thunderbolt chained (they move AND damage), with the direction
    key already held by the bot. Up: line up under the platform above, then Rope Lift. Down: line up inside the
    platform below, drop through, and wait until the character has landed. The level changes are checked and
    retried (they never leave the character chaining on the same platform for ever).
    """
    _announce('step()')
    if DEBUG:
        print(f'[thunder_breaker] t+{time.time() - _T0:6.2f}s step {direction:5} '
              f'player=({config.player_pos[0]:.3f}, {config.player_pos[1]:.3f}) '
              f'target=({target[0]:.3f}, {target[1]:.3f})')
    if direction in ('up', 'down'):
        # The height may have been read in mid-air (a jump, a flash jump, a skill hop): wait until the character
        # stands still, then check again that a level change is really needed (otherwise Down would just lay it flat).
        key_up('down')
        _settle(0.12, 0.9, force=True)
        y1 = config.player_pos[1]
        time.sleep(0.18)
        if abs(config.player_pos[1] - y1) > 0.005:
            if DEBUG:
                print('[thunder_breaker] level step skipped: still in the air (the chain lifts the character)')
            return                              # not standing on anything: a drop or lift now would only waste time
        dy = target[1] - config.player_pos[1]
        if (direction == 'down' and dy <= LEVEL_STEP_MIN) or (direction == 'up' and dy >= -LEVEL_STEP_MIN):
            if DEBUG:
                print('[thunder_breaker] level step skipped: only a small height difference (a ledge or a jump), walking on')
            return
        if direction == 'up':
            stage = _lift_stage(target)
            if stage is not None:
                target = stage
            elif _lift_known_too_high(target):
                return                          # no way up from here by lifting: the move gives this target up
        (_go_up if direction == 'up' else _go_down)(target)
        return
    _face(direction)
    gap = abs(target[0] - config.player_pos[0])
    if _precise() and gap < RUNE_TAP_DIST:
        # Close to the rune: let go of the key now (the character slides a bit) and finish with short taps
        # whose length follows the distance left, so it does not run past the rune.
        key_up(direction)
        _nudge_x(target[0], tol=0.012, max_taps=8)
        return
    if not _precise() and _flash_off_edge(target):
        return
    far = gap >= (RUNE_WALK_DIST if _precise() else FLASH_MIN_DIST)
    # Far from the target, a flash jump first covers more ground (always while rushing to a rune; near the
    # rune the bot slows down and walks, so no flash jumps there)
    if far and (_precise() or random.random() < FLASH_CHANCE):
        _flash_jump()
    if _precise() or not CHAIN_WHILE_MOVING:
        time.sleep(0.15)        # a rune is up, or chaining while moving is off: just walk (the direction key is held)
    elif _attack_active():
        time.sleep(0.15)        # the background attacker is already chaining Tidal Crash + Thunderbolt
    else:
        _chain(MOVE_CHAIN)


def skill_rotation_main_attack(main_key, duration):
    """
    Used by the bot's SkillRotation instead of its slow "hold one key" attack. For DURATION seconds
    it chains ATTACK_CHAIN as fast as possible while moving left and right around the waypoint, so
    the character stays mobile and keeps damaging. Cooldown skills (Shark Torpedo, Lightning Spear
    Multistrike, ...) are cast by SkillRotation between these bursts.
    """
    _announce('skill_rotation_main_attack()')
    if DEBUG:
        print(f'[thunder_breaker] fighting for {duration:.1f}s at x={config.player_pos[0]:.3f}')
    end = time.time() + duration
    anchor = config.player_pos[0]
    lo, hi = _roam_limits(anchor)
    span = _platform_span((anchor, config.player_pos[1]))
    if span is not None and ROAM_WIDE > ROAM_RANGE:
        # Roam over the whole platform (it is where the monsters are), kept clear of its ends and of the walls
        w = _walls()
        wlo, whi = max(span[0] + PLATFORM_END_MARGIN, w['L'] + EDGE_MARGIN), min(span[1] - PLATFORM_END_MARGIN, w['R'] - EDGE_MARGIN)
        wlo, whi = max(wlo, anchor - ROAM_WIDE), min(whi, anchor + ROAM_WIDE)
        if whi - wlo >= 0.04:
            lo, hi = min(lo, wlo), max(hi, whi)
            lo, hi = max(lo, span[0] + PLATFORM_END_MARGIN), min(hi, span[1] - PLATFORM_END_MARGIN)
            if hi - lo < 0.04:
                lo, hi = (span[0] + span[1]) / 2 - 0.02, (span[0] + span[1]) / 2 + 0.02
    x = config.player_pos[0]
    # Start by facing the middle of the map if we are close to a wall
    direction = 'left' if x > hi else 'right' if x < lo else random.choice(('left', 'right'))
    next_turn = time.time() + random.uniform(*TURN_TIME)
    key_down(direction)
    try:
        while config.enabled and time.time() < end and not _rune_interrupt():
            x = config.player_pos[0]
            want = direction
            if x > hi:
                want = 'left'                 # near the right wall: turn and fight back towards the middle
            elif x < lo:
                want = 'right'                # near the left wall: same
            elif time.time() >= next_turn:
                want = 'left' if direction == 'right' else 'right'
            if want != direction:
                key_up(direction)
                direction = want
                key_down(direction)
                next_turn = time.time() + random.uniform(*TURN_TIME)
            _face(direction)
            if _attack_active():
                time.sleep(0.05)     # the background attacker does the chaining; this loop only steers
            elif ATTACK_CHAIN:
                _chain(ATTACK_CHAIN)
            else:
                time.sleep(0.05)     # no chain skill: only steer (the cooldown skills are cast by the rotation)
    finally:
        key_up(direction)


# Adjust (the bot's fine alignment, used for runes) works in small taps and re-measures after each one,
# because the character keeps sliding a little after a key is released.
ADJUST_X_TOL = 0.009          # about 1.5 minimap pixels
ADJUST_UP_Y = 0.06           # the rune this much higher than the character: go up
ADJUST_DROP_Y = 0.09         # the character this much higher than the rune: drop down
_walk_speed = [0.45]          # minimap fraction per second of key hold; learned while running
ASCENT_GRACE = 4.0            # seconds after going up during which the character is never sent back down
_last_ascent = [0.0]


def _need_level_change(d_y):
    """d_y = rune y minus player y (negative: the rune is higher). The dot and the rune marker never sit on
    exactly the same pixel row, so there is a dead band: rising needs the rune clearly above, dropping
    needs the character clearly above it (and more so right after going up, so it never undoes a climb)."""
    if d_y < -ADJUST_UP_Y:
        return True
    drop = ADJUST_DROP_Y + (0.06 if time.time() - _last_ascent[0] < ASCENT_GRACE else 0.0)
    return d_y > drop


def _nudge_x(target_x, tol=ADJUST_X_TOL, max_taps=14):
    """Moves to within TOL of TARGET_X with short taps, learning how far one second of walking goes."""
    with _NoAttack():
        _nudge_x_inner(target_x, tol, max_taps)


NUDGE_MIN_HOLD = 0.025        # the shortest tap: almost an instant press when the character is nearly there
NUDGE_MAX_HOLD = 0.22         # the longest single press while aligning (the character slides on after it)
_walk_gain = [0.7]            # how much of the remaining distance one press covers; learned (lower after overshooting)


def _nudge_x_inner(target_x, tol, max_taps):
    fails = 0
    jumps = 0
    for _ in range(max_taps):
        if not config.enabled:
            return
        before = config.player_pos[0]
        dx = target_x - before
        if abs(dx) <= tol:
            return
        sign = 1 if dx > 0 else -1
        d = 'right' if sign > 0 else 'left'
        # The press is as long as the distance left: far away = a real step, nearly there = an instant tap.
        hold = max(NUDGE_MIN_HOLD, _walk_gain[0] * abs(dx) / _walk_speed[0])
        hold = min(NUDGE_MAX_HOLD, hold) * (1.7 ** fails)       # longer if the last tap did nothing
        hold = min(0.35, hold)
        key_down(d)
        time.sleep(hold)
        key_up(d)
        _settle(0.03, 0.3, eps=0.002, stable=3)          # short: the position is checked again right after every tap
        moved = (config.player_pos[0] - before) * sign
        left = (target_x - config.player_pos[0]) * sign  # still to go (negative = went past it)
        if moved > 0.002:
            fails = 0
            if hold >= 0.06:
                _walk_speed[0] = min(2.0, max(0.1, 0.5 * _walk_speed[0] + 0.5 * moved / hold))
            if left < -tol:
                _walk_gain[0] = max(0.3, _walk_gain[0] * 0.65)   # went past the target: press less next time
            elif left > tol and moved < 0.8 * abs(dx):
                _walk_gain[0] = min(1.0, _walk_gain[0] * 1.1)    # fell short: press a bit more
        else:
            fails += 1
            if fails >= 3 and abs(dx) > 0.03:     # (a tiny tap that moves nothing near the target is no sign of a rope)
                # Three taps and not a pixel of movement: hanging on a rope or ladder. Jump off, then go on.
                print('[thunder_breaker] stuck while aligning - jumping off')
                _jump_off(target_x)
                fails = 0
                jumps += 1
                if jumps >= 2:
                    return
        if DEBUG:
            print(f'[thunder_breaker] nudge {d:5} hold={hold:.3f}s x {before:.3f} -> {config.player_pos[0]:.3f} '
                  f'(target {target_x:.3f})')


class Adjust(Command):
    """Fine-tunes player position using small movements."""

    def __init__(self, x, y, max_steps=5):
        super().__init__(locals())
        self.target = (float(x), float(y))
        self.max_steps = settings.validate_nonnegative_int(max_steps)

    def _is_rune(self):
        bot = getattr(config, 'bot', None)
        return bool(bot is not None and getattr(bot, 'rune_active', False)
                    and utils.distance(self.target, bot.rune_pos) < 0.06)

    def main(self):
        # Only the rune needs exact alignment. Waypoints do not: the character roams around them while
        # attacking anyway, so skip the slow adjusting and keep chaining.
        if not self._is_rune():
            return
        with _NoAttack():
            self._adjust()

    def _adjust(self):
        counter = self.max_steps
        toggle = True
        while config.enabled and counter > 0:
            d_x = self.target[0] - config.player_pos[0]
            d_y = self.target[1] - config.player_pos[1]
            if abs(d_x) <= ADJUST_X_TOL and not _need_level_change(d_y):
                break
            need_x = abs(d_x) > ADJUST_X_TOL
            need_y = _need_level_change(d_y)
            if need_x and not need_y:
                _nudge_x(self.target[0])            # same level as the rune: only ever walk, nothing else
            # (on another level the height comes first: no left/right nudging while above or below the rune)
            elif need_y:
                _line_up_for_vertical(self.target, down=d_y > 0)
                if d_y < 0:
                    y_before = config.player_pos[1]
                    press(Key.ROPE_LIFT, 1)
                    _settle(0.5, ROPE_WAIT[1])
                    if y_before - config.player_pos[1] < 0.02:
                        _flash_jump(up=True)          # backup for the rope
                        _settle(0.4, FLASH_UP_WAIT[1])
                    _note_level(self.target, 'up')
                    _last_ascent[0] = time.time()
                else:
                    _settle(0.1, 0.4)                 # look again before dropping: the height may have settled
                    if not _need_level_change(self.target[1] - config.player_pos[1]):
                        counter -= 1
                        continue
                    # One drop at a time. Press again only while the character has not started to fall, and let go
                    # of Down as soon as it has: pressing three times with Down held drops through the next platform
                    # as well when the platform below is close.
                    y0 = config.player_pos[1]
                    key_down('down')
                    try:
                        time.sleep(0.05)
                        for _ in range(3):
                            press(Key.JUMP, 1, down_time=0.1)
                            t_press = time.time()
                            fell = False
                            while time.time() - t_press < 0.3:
                                time.sleep(0.03)
                                if config.player_pos[1] - y0 > 0.012:
                                    fell = True
                                    break
                            if fell:
                                break
                    finally:
                        key_up('down')
                    _settle(0.3, 1.4)
                    _note_level(self.target, 'down')
            counter -= 1
            toggle = not toggle


class Buff(Command):
    """Intentionally empty: no buffs are used. Kept because the bot expects a Buff command."""

    def __init__(self):
        super().__init__(locals())

    def main(self):
        pass


class FlashJump(Command):
    """Flash jumps in the given direction, then chains Tidal Crash / Thunderbolt. For up: Rope Lift, with a
    flash jump straight up as the backup."""

    def __init__(self, direction):
        super().__init__(locals())
        self.direction = settings.validate_arrows(direction)

    def main(self):
        if self.direction == 'up':
            y_before = config.player_pos[1]
            press(Key.ROPE_LIFT, 1)
            time.sleep(ROPE_WAIT[0])
            if y_before - config.player_pos[1] < 0.02:
                _flash_jump(up=True)
                time.sleep(random.uniform(*FLASH_UP_WAIT))
            return
        key_down(self.direction)
        time.sleep(0.05)
        _flash_jump()
        _chain(MOVE_CHAIN)
        key_up(self.direction)


class Thunderbolt(Command):
    """Uses (HEXA) Thunderbolt in a given direction."""

    def __init__(self, direction, attacks=2, repetitions=1):
        super().__init__(locals())
        self.direction = settings.validate_horizontal_arrows(direction)
        self.attacks = int(attacks)
        self.repetitions = int(repetitions)

    def main(self):
        time.sleep(0.05)
        key_down(self.direction)
        time.sleep(0.05)
        for _ in range(self.repetitions):
            press(Key.THUNDERBOLT, self.attacks, down_time=_hold(), up_time=_gap())
        key_up(self.direction)
        time.sleep(0.08)


class Ascension(Command):
    """Uses Ascension in a given direction. 0 cd."""

    def __init__(self, direction, attacks=2, repetitions=1):
        super().__init__(locals())
        self.direction = settings.validate_horizontal_arrows(direction)
        self.attacks = int(attacks)
        self.repetitions = int(repetitions)

    def main(self):
        time.sleep(0.05)
        key_down(self.direction)
        time.sleep(0.05)
        for _ in range(self.repetitions):
            press(Key.ASCENSION, self.attacks, down_time=_hold(), up_time=_gap())
        key_up(self.direction)
        time.sleep(0.08)


class SharkSweep(Command):
    """Uses Shark Sweep in a given direction. 0 cd."""

    def __init__(self, direction, attacks=2, repetitions=1):
        super().__init__(locals())
        self.direction = settings.validate_horizontal_arrows(direction)
        self.attacks = int(attacks)
        self.repetitions = int(repetitions)

    def main(self):
        time.sleep(0.05)
        key_down(self.direction)
        time.sleep(0.05)
        for _ in range(self.repetitions):
            press(Key.SHARK_SWEEP, self.attacks, down_time=_hold(), up_time=_gap())
        key_up(self.direction)
        time.sleep(0.08)


class TidalCrash(Command):
    """Uses Tidal Crash in a given direction. 0 cd."""

    def __init__(self, direction, attacks=2, repetitions=1):
        super().__init__(locals())
        self.direction = settings.validate_horizontal_arrows(direction)
        self.attacks = int(attacks)
        self.repetitions = int(repetitions)

    def main(self):
        time.sleep(0.05)
        key_down(self.direction)
        time.sleep(0.05)
        for _ in range(self.repetitions):
            press(Key.TIDAL_CRASH, self.attacks, down_time=_hold(), up_time=_gap())
        key_up(self.direction)
        time.sleep(0.08)


class DeepRising(Command):
    """Uses (HEXA) Deep Rising in a given direction."""

    def __init__(self, direction, attacks=2, repetitions=1):
        super().__init__(locals())
        self.direction = settings.validate_horizontal_arrows(direction)
        self.attacks = int(attacks)
        self.repetitions = int(repetitions)

    def main(self):
        time.sleep(0.05)
        key_down(self.direction)
        time.sleep(0.05)
        for _ in range(self.repetitions):
            press(Key.DEEP_RISING, self.attacks, down_time=_hold(), up_time=_gap())
        key_up(self.direction)
        time.sleep(0.08)


class ThunderWallSeaWave(Command):
    """Uses Thunder Wall Sea Wave in a given direction."""

    def __init__(self, direction, attacks=2, repetitions=1):
        super().__init__(locals())
        self.direction = settings.validate_horizontal_arrows(direction)
        self.attacks = int(attacks)
        self.repetitions = int(repetitions)

    def main(self):
        time.sleep(0.05)
        key_down(self.direction)
        time.sleep(0.05)
        for _ in range(self.repetitions):
            press(Key.THUNDER_WALL_SEA_WAVE, self.attacks, down_time=_hold(), up_time=_gap())
        key_up(self.direction)
        time.sleep(0.08)


class AnnihilatingRush(Command):
    """Uses Annihilating Rush (6th job) in a given direction."""

    def __init__(self, direction, attacks=2, repetitions=1):
        super().__init__(locals())
        self.direction = settings.validate_horizontal_arrows(direction)
        self.attacks = int(attacks)
        self.repetitions = int(repetitions)

    def main(self):
        time.sleep(0.05)
        key_down(self.direction)
        time.sleep(0.05)
        for _ in range(self.repetitions):
            press(Key.ANNIHILATING_RUSH, self.attacks, down_time=_hold(), up_time=_gap())
        key_up(self.direction)
        time.sleep(0.08)


class Typhoon(Command):
    """Uses (HEXA) Typhoon once."""

    def main(self):
        press(Key.TYPHOON, 3)


class ErdaNova(Command):
    """Uses Erda Nova once."""

    def main(self):
        press(Key.ERDA_NOVA, 3)


class SharkTorpedo(Command):
    """Uses Shark Torpedo (5th job) once, facing a direction or toward map center."""

    def __init__(self, direction=None):
        super().__init__(locals())
        if direction is None:
            self.direction = direction
        else:
            self.direction = settings.validate_horizontal_arrows(direction)

    def main(self):
        if self.direction:
            press(self.direction, 1, down_time=0.1, up_time=0.05)
        else:
            if config.player_pos[0] > 0.5:
                press('left', 1, down_time=0.1, up_time=0.05)
            else:
                press('right', 1, down_time=0.1, up_time=0.05)
        press(Key.SHARK_TORPEDO, 3)


class LightningSpearMultistrike(Command):
    """Uses Lightning Spear Multistrike (5th job, also called Lightning God Multistrike) once."""

    def main(self):
        press(Key.LIGHTNING_SPEAR_MULTISTRIKE, 3)


# Old name, so routines that use it keep working
LightningGodMultistrike = LightningSpearMultistrike


class ErdaShower(Command):
    """Uses Erda Shower once (60 sec cd, shared)."""

    def main(self):
        press(Key.ERDA_SHOWER, 3)


class TrueArachnidReflection(Command):
    """Uses True Arachnid Reflection once (250 sec cd, shared)."""

    def main(self):
        press(Key.TRUE_ARACHNID_REFLECTION, 3)


class Arachnid(TrueArachnidReflection):
    """Alias for routines that use the short name."""


def _pause_attacks_during(cls):
    """Makes the command CLS pause the background attack chain while it casts."""
    original = cls.main

    def main(self, *args, **kwargs):
        if _precise():
            return              # a rune is being claimed: no skills until it is solved
        with _NoAttack():
            return original(self, *args, **kwargs)
    cls.main = main


for _cls in {id(c): c for c in (Typhoon, ErdaNova, SharkTorpedo, LightningSpearMultistrike, ErdaShower,
                                TrueArachnidReflection, DeepRising, ThunderWallSeaWave,
                                AnnihilatingRush) if c is not None}.values():
    _pause_attacks_during(_cls)
