"""A collection of classes used to execute a Routine."""

import math
import random
import time
from src.common import config, settings, utils
from src.common.vkeys import key_down, key_up, press


def rune_interrupt():
    """True from the moment a rune is spotted until the bot starts claiming it. Whatever the bot is
    doing meanwhile (travelling to a waypoint, fighting) stops at once, so it can go straight to the
    rune. While it is claiming the rune this is False, so the movement used for that still works."""
    b = getattr(config, 'bot', None)
    return bool(b is not None and getattr(b, 'rune_active', False) and not getattr(b, 'rune_claiming', False))


LEVEL_SLACK = 0.15          # a point counts as reached when the character is within this much of its height
MISSED_FIGHT = 3.0          # seconds of fighting at a point whose level was not reached (instead of the full rotation)
ZONE_TIME = 3.0             # auto routine: how long one zone is fought at while sweeping a platform (seconds)
SMALL_LEVEL = 0.11          # auto routine: a height difference below this is no level change (ledges, hops)
NEAR_ENOUGH = 0.12         # auto routine: on the point's level and this close counts as there (the fight roams anyway)
BLOCK_AFTER = 5             # missed this many times in a row: skip the point for a while ...
BLOCK_TIME = 45.0           # ... this many seconds


#################################
#       Routine Components      #
#################################
class Component:
    id = 'Routine Component'
    PRIMITIVES = {int, str, bool, float}

    def __init__(self, *args, **kwargs):
        if len(args) > 1:
            raise TypeError('Component superclass __init__ only accepts 1 (optional) argument: LOCALS')
        if len(kwargs) != 0:
            raise TypeError('Component superclass __init__ does not accept any keyword arguments')
        if len(args) == 0:
            self.kwargs = {}
        elif type(args[0]) != dict:
            raise TypeError("Component superclass __init__ only accepts arguments of type 'dict'.")
        else:
            self.kwargs = args[0].copy()
            self.kwargs.pop('__class__')
            self.kwargs.pop('self')

    @utils.run_if_enabled
    def execute(self):
        self.main()

    def main(self):
        pass

    def update(self, *args, **kwargs):
        """Updates this Component's constructor arguments with new arguments."""

        self.__class__(*args, **kwargs)     # Validate arguments before actually updating values
        self.__init__(*args, **kwargs)

    def info(self):
        """Returns a dictionary of useful information about this Component."""

        return {
            'name': self.__class__.__name__,
            'vars': self.kwargs.copy()
        }

    def encode(self):
        """Encodes an object using its ID and its __init__ arguments."""

        arr = [self.id]
        for key, value in self.kwargs.items():
            if key != 'id' and type(self.kwargs[key]) in Component.PRIMITIVES:
                arr.append(f'{key}={value}')
        return ', '.join(arr)


def _near(location):
    """Auto routine only: already on the point's level and close enough to it, so no travelling (the fight roams
    around here anyway). A hand-made routine keeps its exact positions."""
    return bool(settings.skill_rotation_mode
                and abs(config.player_pos[1] - location[1]) <= LEVEL_SLACK
                and abs(config.player_pos[0] - location[0]) <= NEAR_ENOUGH)


class Point(Component):
    """Represents a location in a user-defined routine."""

    id = '*'

    def __init__(self, x, y, frequency=1, skip='False', adjust='False'):
        super().__init__(locals())
        self.x = float(x)
        self.y = float(y)
        self.location = (self.x, self.y)
        self.frequency = settings.validate_nonnegative_int(frequency)
        self.counter = int(settings.validate_boolean(skip))
        self.adjust = settings.validate_boolean(adjust)
        if not hasattr(self, 'commands'):       # Updating Point should not clear commands
            self.commands = []

    def main(self):
        """Executes the set of actions associated with this Point."""

        if self.counter == 0 and self._blocked():
            pass                        # could not be reached the last few times: left alone for a while
        elif self.counter == 0 and not rune_interrupt() and self._stay_here():
            # Still worth fighting on this platform: sweep to its next zone (the one not visited for the longest)
            # and fight there briefly, instead of pacing back and forth around one spot
            spot = self._next_zone_here()
            if spot is not None and not _near(spot.location):
                config.bot.command_book['move'](*spot.location).execute()
            if not rune_interrupt():
                SkillRotation(duration=min(settings.skill_rotation_duration, ZONE_TIME)).execute()
        elif self.counter == 0:
            if not _near(self.location):
                move = config.bot.command_book['move']
                move(*self.location).execute()
            on_level = abs(config.player_pos[1] - self.y) <= LEVEL_SLACK
            if config.enabled and not rune_interrupt():
                self._note_arrival(on_level)
            self.visited_at = time.time()
            if rune_interrupt():
                pass                    # a rune appeared: skip the rest of this point and go to the rune
            elif self.adjust:
                adjust = config.bot.command_book['adjust']      # TODO: adjust using step('up')?
                adjust(*self.location).execute()
            if rune_interrupt():
                pass
            elif settings.skill_rotation_mode:
                # Not on this point's level (the climb or drop did not work): only a short fight here, then on
                SkillRotation(duration=settings.skill_rotation_duration if on_level
                              else min(settings.skill_rotation_duration, MISSED_FIGHT)).execute()
            else:
                for command in self.commands:
                    if rune_interrupt():
                        break
                    command.execute()
        self._increment_counter()

    def _next_zone_here(self):
        """Another point on the level the character is on, the one visited the longest ago (never-visited first, a
        little random among equals). Points right where the character stands only if there is no other."""
        x, y = config.player_pos
        points = [c for c in (getattr(config.routine, 'sequence', None) or [])
                  if isinstance(c, Point) and c is not self and abs(c.y - y) <= LEVEL_SLACK and not c._blocked()]
        if not points:
            return None
        far = [c for c in points if abs(c.x - x) > 0.08] or points
        spot = min(far, key=lambda c: (getattr(c, 'visited_at', 0.0), random.random()))
        spot.visited_at = time.time()
        return spot

    def _stay_here(self):
        """Auto routine: a point on another level is not travelled to straight away. The command book says how long
        the current platform is worth (dwell_time: bigger platform, more monsters); until that time is used up the
        character keeps fighting here, and the point is visited afterwards."""
        if not settings.skill_rotation_mode or abs(config.player_pos[1] - self.y) <= LEVEL_SLACK:
            return False
        fn = getattr(getattr(getattr(config.bot, 'command_book', None), 'module', None), 'dwell_time', None)
        if fn is None:
            return False
        now = time.time()
        key = round(config.player_pos[1] / 0.1)
        d = config.__dict__.setdefault('dwell', {})
        if d.get('key') != key:
            d.update(key=key, since=now, budget=float(fn(config.player_pos)))
            print(f'[routine] staying on this platform for about {d["budget"]:.0f}s before moving on')
        return now - d['since'] < d['budget']

    def _blocked(self):
        """True while this point is being left alone because the character could not get to its level several times
        in a row. Never when every point is blocked (then there is nothing better to do than keep trying)."""
        if time.time() >= getattr(self, 'blocked_until', 0.0):
            return False
        points = [c for c in (getattr(config.routine, 'sequence', None) or []) if isinstance(c, Point)]
        return any(time.time() >= getattr(p, 'blocked_until', 0.0) for p in points if p is not self)

    def _note_arrival(self, on_level):
        """Counts how many times in a row the character did not reach this point's level; after BLOCK_AFTER misses
        the point is skipped for BLOCK_TIME seconds, so MapleAI does not keep fighting on the wrong platform."""
        if on_level:
            self.misses = 0
            return
        self.misses = getattr(self, 'misses', 0) + 1
        print(f'[routine] did not reach the height of {self.location} (character at y={config.player_pos[1]:.3f}), '
              f'miss {self.misses} of {BLOCK_AFTER}')
        if self.misses >= BLOCK_AFTER:
            self.blocked_until = time.time() + BLOCK_TIME
            self.misses = 0
            print(f'[routine] could not reach {self.location} {BLOCK_AFTER} times: skipping it for {BLOCK_TIME:.0f}s')

    @utils.run_if_enabled
    def _increment_counter(self):
        """Increments this Point's counter, wrapping back to 0 at the upper bound."""

        self.counter = (self.counter + 1) % self.frequency

    def info(self):
        curr = super().info()
        curr['vars'].pop('location', None)
        curr['vars']['commands'] = ', '.join([c.id for c in self.commands])
        return curr

    def __str__(self):
        return f'  * {self.location}'


class Label(Component):
    id = '@'

    def __init__(self, label):
        super().__init__(locals())
        self.label = str(label)
        if self.label in config.routine.labels:
            raise ValueError
        self.links = set()
        self.index = None

    def set_index(self, i):
        self.index = i

    def encode(self):
        return '\n' + super().encode()

    def info(self):
        curr = super().info()
        curr['vars']['index'] = self.index
        return curr

    def __delete__(self, instance):
        del self.links
        config.routine.labels.pop(self.label)

    def __str__(self):
        return f'{self.label}:'


class Jump(Component):
    """Jumps to the given Label."""

    id = '>'

    def __init__(self, label, frequency=1, skip='False'):
        super().__init__(locals())
        self.label = str(label)
        self.frequency = settings.validate_nonnegative_int(frequency)
        self.counter = int(settings.validate_boolean(skip))
        self.link = None

    def main(self):
        if self.link is None:
            print(f"\n[!] Label '{self.label}' does not exist.")
        else:
            if self.counter == 0:
                config.routine.index = self.link.index
            self._increment_counter()

    @utils.run_if_enabled
    def _increment_counter(self):
        self.counter = (self.counter + 1) % self.frequency

    def bind(self):
        """
        Binds this Goto to its corresponding Label. If the Label's index changes, this Goto
        instance will automatically be able to access the updated value.
        :return:    Whether the binding was successful
        """

        if self.label in config.routine.labels:
            self.link = config.routine.labels[self.label]
            self.link.links.add(self)
            return True
        return False

    def __delete__(self, instance):
        if self.link is not None:
            self.link.links.remove(self)

    def __str__(self):
        return f'  > {self.label}'


class Setting(Component):
    """Changes the value of the given setting variable."""

    id = '$'

    def __init__(self, target, value):
        super().__init__(locals())
        self.key = str(target)
        if self.key not in settings.SETTING_VALIDATORS:
            raise ValueError(f"Setting '{target}' does not exist")
        self.value = settings.SETTING_VALIDATORS[self.key](value)

    def main(self):
        setattr(settings, self.key, self.value)

    def __str__(self):
        return f'  $ {self.key} = {self.value}'


SYMBOLS = {
    '*': Point,
    '@': Label,
    '>': Jump,
    '$': Setting
}


#############################
#       Shared Commands     #
#############################
class Command(Component):
    id = 'Command Superclass'

    def __init__(self, *args):
        super().__init__(*args)
        self.id = self.__class__.__name__

    def __str__(self):
        variables = self.__dict__
        result = '    ' + self.id
        if len(variables) - 1 > 0:
            result += ':'
        for key, value in variables.items():
            if key != 'id':
                result += f'\n        {key}={value}'
        return result


def _try_skill_during_move():
    """
    If the current command book has SKILL_COOLDOWNS, use one random off-cooldown skill.
    Uses the same CooldownTracker as SkillRotation so cooldowns stay in sync.
    """
    if getattr(config.bot, 'rune_active', False):       # a rune is up: no attacking at all until it is solved
        return
    from src.routine.cooldown_tracker import CooldownTracker
    module = getattr(config.bot.command_book, 'module', None) if getattr(config.bot, 'command_book', None) else None
    cooldowns = getattr(module, 'SKILL_COOLDOWNS', None) if module else None
    if cooldowns is None:
        return
    tracker = getattr(config.bot, 'cooldown_tracker', None)
    if tracker is None or getattr(tracker, '_cooldowns_ref', None) is not cooldowns:
        tracker = CooldownTracker(cooldowns)
        tracker._cooldowns_ref = cooldowns
        setattr(config.bot, 'cooldown_tracker', tracker)
    skill_ids = [k for k, cd in cooldowns.items() if cd > 0]
    available = [k for k in tracker.get_available() if k in skill_ids]
    if not available:
        return
    skill_id = random.choice(available)
    press_count = 1
    if module is not None:
        skill_press_counts = getattr(module, 'SKILL_PRESS_COUNTS', None) or {}
        press_count = skill_press_counts.get(skill_id, 1)
    actual_key = _resolve_key(module, skill_id)
    press(actual_key, press_count, down_time=0.05, up_time=0.05)
    tracker.record_used(skill_id)
    time.sleep(0.05)


class Move(Command):
    """Moves to a given position using the shortest path based on the current Layout."""

    def __init__(self, x, y, max_steps=15):
        super().__init__(locals())
        self.target = (float(x), float(y))
        self.max_steps = settings.validate_nonnegative_int(max_steps)
        self.prev_direction = ''

    def _new_direction(self, new):
        # Never hold 'up' during movement (rope lift only); release if stuck
        if new == 'up':
            key_up('up')
            self.prev_direction = ''
            return
        key_down(new)
        if self.prev_direction and self.prev_direction != new:
            key_up(self.prev_direction)
        self.prev_direction = new

    def main(self):
        config.moving = True            # lets the command book know the bot is travelling (see "Chain while moving")
        try:
            self._move()
        finally:
            config.moving = False

    def _move(self):
        counter = self.max_steps
        level_misses = 0                # level changes in a row that did not bring the character any closer in height
        path = config.layout.shortest_path(config.player_pos, self.target)
        for i, point in enumerate(path):
            if rune_interrupt():
                break
            toggle = True
            self.prev_direction = ''
            local_error = utils.distance(config.player_pos, point)
            global_error = utils.distance(config.player_pos, self.target)
            while config.enabled and counter > 0 and not rune_interrupt() and \
                    local_error > settings.move_tolerance and \
                    global_error > settings.move_tolerance and not _near(self.target):
                if toggle:
                    d_x = point[0] - config.player_pos[0]
                    if abs(d_x) > settings.move_tolerance / math.sqrt(2):
                        if d_x < 0:
                            key = 'left'
                        else:
                            key = 'right'
                        self._new_direction(key)
                        # A jump during horizontal movement only when the character is not getting anywhere (stuck on a
                        # ladder, a step): a random hop would eat a chained skill and throw off the height reading
                        stuck = abs(config.player_pos[0] - getattr(self, '_last_x', -1.0)) < 0.003
                        self._last_x = config.player_pos[0]
                        if stuck and random.random() < 0.5:
                            jump_key = getattr(
                                getattr(getattr(config.bot, 'command_book', None), 'module', None), 'Key', None
                            )
                            jump_key = getattr(jump_key, 'JUMP', 'space') if jump_key else 'space'
                            press(jump_key, 1, down_time=0.05, up_time=0.05)
                            time.sleep(utils.rand_float(0.05, 0.12))
                        step(key, point)
                        if settings.record_layout:
                            config.layout.add(*config.player_pos)
                        counter -= 1
                        _try_skill_during_move()
                        if i < len(path) - 1:
                            time.sleep(0.15)
                else:
                    d_y = point[1] - config.player_pos[1]
                    small = SMALL_LEVEL if settings.skill_rotation_mode else 0.0     # a ledge or a hop is not a level
                    if abs(d_y) > max(settings.move_tolerance / math.sqrt(2), small):
                        if d_y < 0:
                            # Go up: rope lift only (step('up') uses rope lift in command book, no up key)
                            if self.prev_direction:
                                key_up(self.prev_direction)
                                self.prev_direction = ''
                            key_up('up')
                            y_was = config.player_pos[1]
                            step('up', point)
                            level_misses = level_misses + 1 if y_was - config.player_pos[1] < 0.03 else 0
                        else:
                            key = 'down'
                            if self.prev_direction:         # never hold Down while travelling (it lays the character
                                key_up(self.prev_direction)  # flat); the command book's drop presses it with the jump
                                self.prev_direction = ''
                            step(key, point)
                        if settings.record_layout:
                            config.layout.add(*config.player_pos)
                        counter -= 1
                        _try_skill_during_move()
                        if i < len(path) - 1:
                            time.sleep(0.05)
                if level_misses >= 2:
                    counter = 0         # two lifts in a row got nowhere: give this target up (the point is skipped for a while)
                local_error = utils.distance(config.player_pos, point)
                global_error = utils.distance(config.player_pos, self.target)
                toggle = not toggle
            if self.prev_direction:
                key_up(self.prev_direction)


class Adjust(Command):
    """Fine-tunes player position using small movements."""

    def __init__(self, x, y, max_steps=5):
        super().__init__(locals())
        self.target = (float(x), float(y))
        self.max_steps = settings.validate_nonnegative_int(max_steps)


def step(direction, target):
    """
    The default 'step' function. If not overridden, immediately stops the bot.
    :param direction:   The direction in which to move.
    :param target:      The target location to step towards.
    :return:            None
    """

    print("\n[!] Function 'step' not implemented in current command book, aborting process.")
    config.enabled = False


class Wait(Command):
    """Waits for a set amount of time."""

    def __init__(self, duration):
        super().__init__(locals())
        self.duration = float(duration)

    def main(self):
        time.sleep(self.duration)


class Walk(Command):
    """Walks in the given direction for a set amount of time."""

    def __init__(self, direction, duration):
        super().__init__(locals())
        self.direction = settings.validate_horizontal_arrows(direction)
        self.duration = float(duration)

    def main(self):
        key_down(self.direction)
        time.sleep(self.duration)
        key_up(self.direction)
        time.sleep(0.05)


class Fall(Command):
    """
    Performs a down-jump and then free-falls until the player exceeds a given distance
    from their starting position.
    """

    def __init__(self, distance=settings.move_tolerance / 2):
        super().__init__(locals())
        self.distance = float(distance)

    def main(self):
        start = config.player_pos
        key_down('down')
        time.sleep(0.05)
        if config.stage_fright and utils.bernoulli(0.5):
            time.sleep(utils.rand_float(0.2, 0.4))
        counter = 6
        while config.enabled and \
                counter > 0 and \
                utils.distance(start, config.player_pos) < self.distance:
            press('space', 1, down_time=0.1)
            counter -= 1
        key_up('down')
        time.sleep(0.05)


# Standard keys for skill rotation (fallback when Key lookup fails)
SKILL_ROTATION_MAIN_ATTACK_KEY = 'ctrl'
SKILL_ROTATION_JUMP_KEY = 'space'


def _resolve_key(module, skill_id: str) -> str:
    """Resolve skill ID to physical key. Supports rebinds via Key class.
    If skill_id is a Key attribute (e.g. STRIKE), returns Key.STRIKE (user's binding).
    Otherwise returns skill_id as literal key (backwards compat for key-based cooldowns)."""
    if module is None or not hasattr(module, 'Key'):
        return skill_id
    return getattr(module.Key, skill_id, skill_id)


class SkillRotation(Command):
    """
    Alternate between main-attack phase and skill phase for a duration.
    - Main attack: hold main attack key + left or right for 1–3 sec (attack while moving),
      unless the command book module defines callable `skill_rotation_main_attack(main_key, duration)`.
    - Skill phase: use one random skill that is off cooldown; if all on CD,
      keep attacking with direction until one is ready.
    Uses Key class for key lookup so user rebinds are respected.
    """
    id = 'SkillRotation'

    def __init__(self, duration=5):
        super().__init__(locals())
        self.duration = float(duration)

    def _main_attack_phase(self, main_key: str, max_sec: float = 5.0) -> None:
        """Hold main attack key + a direction (left/right) to attack while moving for 1–3 sec."""
        if max_sec <= 0.05:
            return
        if max_sec >= 1.0:
            duration = utils.rand_float(1.0, min(3.0, max_sec))
        elif max_sec > 0.2:
            duration = utils.rand_float(0.2, max_sec)
        else:
            duration = utils.rand_float(0.05, max_sec)
        module = getattr(getattr(config.bot, 'command_book', None), 'module', None)
        custom_main = getattr(module, 'skill_rotation_main_attack', None) if module else None
        if callable(custom_main):
            custom_main(main_key, duration)
            return
        direction = random.choice(('left', 'right'))
        key_down(direction)
        key_down(main_key)
        end_hold = time.time() + duration
        while config.enabled and time.time() < end_hold and not rune_interrupt():
            time.sleep(0.05)
        key_up(main_key)
        key_up(direction)
        time.sleep(0.03)

    def main(self):
        from src.routine.cooldown_tracker import CooldownTracker
        module = getattr(config.bot.command_book, 'module', None) if getattr(config.bot, 'command_book', None) else None
        cooldowns = getattr(module, 'SKILL_COOLDOWNS', None) if module else None
        if cooldowns is None:
            cooldowns = {}
        tracker = getattr(config.bot, 'cooldown_tracker', None)
        if tracker is None or getattr(tracker, '_cooldowns_ref', None) is not cooldowns:
            tracker = CooldownTracker(cooldowns)
            tracker._cooldowns_ref = cooldowns
            setattr(config.bot, 'cooldown_tracker', tracker)
        # Main attack = first skill with 0 cd (or fallback)
        main_attack_id = next((k for k, cd in cooldowns.items() if cd == 0), None)
        main_key = _resolve_key(module, main_attack_id) if main_attack_id else SKILL_ROTATION_MAIN_ATTACK_KEY
        # Skills with cd > 0 for rotation
        skill_ids = [k for k, cd in cooldowns.items() if cd > 0]
        end = time.time() + self.duration
        while config.enabled and time.time() < end and not rune_interrupt():
            remaining = end - time.time()
            self._main_attack_phase(main_key, max_sec=min(5.0, max(0.2, remaining)))
            if not config.enabled or time.time() >= end or rune_interrupt():
                break
            available = [k for k in tracker.get_available() if k in skill_ids]
            while config.enabled and time.time() < end and not available and not rune_interrupt():
                self._main_attack_phase(main_key, max_sec=0.3)
                available = [k for k in tracker.get_available() if k in skill_ids]
            if not config.enabled or time.time() >= end or rune_interrupt():
                break
            if available:
                skill_id = random.choice(available)
                press_count = 1
                if module is not None:
                    skill_press_counts = getattr(module, 'SKILL_PRESS_COUNTS', None) or {}
                    press_count = skill_press_counts.get(skill_id, 1)
                actual_key = _resolve_key(module, skill_id)
                press(actual_key, press_count, down_time=0.05, up_time=0.05)
                tracker.record_used(skill_id)
            time.sleep(0.05)


class Buff(Command):
    """Undefined 'buff' command for the default command book."""

    def main(self):
        print("\n[!] 'Buff' command not implemented in current command book, aborting process.")
        config.enabled = False
