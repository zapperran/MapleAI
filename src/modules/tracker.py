"""Tracks what a run earns: meso, NX and experience, plus runes solved and failed.

A run is one Start to Stop. The numbers are read off the game screen every few seconds (see profit_reader.py), and a
changed number is only believed once it has been seen again, so one misread can never move the totals. When a run
ends it is added to the saved list of runs (src/common/profits.py) and the window shows a report."""

import threading
import time
import traceback

from src.common import config, profits, prefs
from src.common.profits import FIELDS
from src.modules import profit_reader

READ_EVERY = 5.0         # seconds between screen reads during a run
BASELINE_EVERY = 1.0     # seconds between reads while the starting numbers are still being confirmed
BASELINE_GIVE_UP = 15.0  # a number that cannot be read in this time is left out of the report
REBASE_WINDOW = 10.0       # seconds after a pause during which a changed number is treated as the gap, not earnings
INVENTORY_CHECK = 0.7    # seconds between looks for the Inventory window during a run
INVENTORY_LOST_AFTER = 3  # looks in a row without it before the macro is paused


def require_inventory():
    """The tick box on the Profits page: pause the macro whenever the Inventory window is not showing."""
    return bool(prefs.get('require_inventory', True))


class Filter:
    """Turns noisy readings of one number into a trusted value.

    Meso and experience change every few seconds while you farm, so waiting for the exact same number twice in a
    row would never succeed. Instead a reading is trusted when it fits what the number can do:
      * a small rise from the trusted value is accepted at once (that is what earning looks like);
      * anything else (a bigger jump, a drop, the very first reading) has to be confirmed by the next reading,
        which must be the same number or a small rise from it.
    A misread (a dropped or extra digit) is nearly always a big jump or a drop, so it never gets through."""

    MESO_PER_SECOND = 15_000_000     # the most meso that can plausibly come in per second (a very strong farm)

    def __init__(self, field):
        self.field = field
        self.value = None
        self.pending = None
        self.count = 0
        self.anchor = None
        self.chain_start = None      # the first of the readings that are waiting to be confirmed
        self.last = None             # when the previous reading came in

    def _slack(self, base, dt=5.0):
        """How far a number may rise between two readings and still count as ordinary earning. For meso that grows
        with the time since the last reading (a percentage of the total is no good: at 700 million, 1% is less than
        what a good farm earns in five seconds, so nothing was ever accepted)."""
        if self.field == 'exp':
            return 0.5                                   # percent
        if self.field == 'meso':
            return max(300_000, 0.01 * (base or 0), self.MESO_PER_SECOND * dt)
        return max(1_000, 0.01 * (base or 0))

    def feed(self, raw, now=None):
        """Returns (old, new) when a new value is accepted, otherwise None."""
        if raw is None:
            return None
        dt = 5.0 if (now is None or self.last is None) else min(30.0, max(1.0, now - self.last))
        if now is not None:
            self.last = now
        if raw == self.value:
            self.pending, self.count = None, 0
            return None
        if self.value is not None and 0 < raw - self.value <= self._slack(self.value, dt):
            return self._accept(raw)                     # ordinary earning
        if self.pending is not None and 0 <= raw - self.pending <= self._slack(self.pending, dt):
            self.count += 1                              # the previous reading, confirmed (or a small rise from it)
            if self.count >= self._needed():
                return self._accept(raw)
            self.pending = raw                           # still waiting for one more agreeing reading
            return None
        self.pending, self.count, self.chain_start = raw, 1, raw    # unconfirmed: wait for the next reading
        return None

    def _needed(self):
        """How many readings in a row must agree. Two is enough for an ordinary change, but the very first
        reading of a run and one that changes the number of digits (a misread, nearly always) need three."""
        if self.value is None:
            return 3
        p = self.pending
        return 3 if (p > 3 * self.value or p < self.value / 3) else 2

    def _accept(self, raw):
        if self.value is None:
            self.anchor = self.chain_start               # the first reading of the run: the true starting point
        old, self.value = self.value, raw
        self.pending, self.count = None, 0
        return old, raw


class Session:
    def __init__(self, t, runes):
        self.t0 = t
        self.stamp = profits.stamp(t)
        self.filters = {f: Filter(f) for f in FIELDS}
        self.start = {f: None for f in FIELDS}
        self.now = {f: None for f in FIELDS}
        self.exp_gain = 0.0
        self.runes0 = runes                 # (solved, failed) when the run began
        self.paused = 0.0                   # seconds spent waiting for the Inventory window (not counted)
        self.hold_started = None
        self.rebase = set()                 # fields whose first change after a pause only re-sets the baseline
        self.rebase_until = 0.0             # ...but only for a few seconds after the pause ends

    def elapsed(self, now):
        held = (now - self.hold_started) if self.hold_started else 0.0
        return max(0.0, now - self.t0 - self.paused - held)

    def feed(self, readings):
        for field, raw in readings.items():
            accepted = self.filters[field].feed(raw, time.time())
            if accepted is None:
                continue
            old, new = accepted
            if self.start[field] is None:
                anchor = self.filters[field].anchor
                self.start[field] = anchor if anchor is not None else new
            elif field in self.rebase and old is not None and time.time() < self.rebase_until:
                self.rebase.discard(field)          # the first change after a pause: not earnings
                if field != 'exp':
                    self.start[field] += new - old
            elif field == 'exp' and old is not None:
                delta = new - old
                if delta < -50:             # the bar wrapped past 100%: a level up
                    delta += 100.0
                self.exp_gain += delta
            self.now[field] = new

    def baseline_done(self, t):
        return all(v is not None for v in self.start.values()) or t - self.t0 > BASELINE_GIVE_UP

    def gains(self):
        out = {}
        for f in FIELDS:
            if self.start[f] is None or self.now[f] is None:
                out[f] = None
            elif f == 'exp':
                out[f] = self.exp_gain
            else:
                out[f] = self.now[f] - self.start[f]
        return out


def _runes():
    return getattr(config, 'runes_solved', 0), getattr(config, 'runes_failed', 0)


def pick_runs(runs):
    """(the runs the average is made from, the map they are from or ''). With "this map only" on and the map known, only
    the earlier runs on that map count: a map's numbers are only comparable with the same map's."""
    name = getattr(config, 'map_name', '') or ''
    if name and prefs.get('avg_this_map', True):
        return [r for r in runs if (r.get('map') or '') == name], name
    return runs, ''


def build(session, seconds, live, runs, status, note=None):
    """The picture of a run that the Profits page and the report draw. Reads its arguments and the map being shown."""
    runs, on_map = pick_runs(runs)
    avg = profits.averages(runs)
    gains = session.gains() if session else {f: None for f in FIELDS}
    rows = {}
    for f in FIELDS:
        rows[f] = {'start': session.start[f] if session else None,
                   'now': session.now[f] if session else None,
                   'gain': gains[f],
                   'hour': profits.per_hour(gains[f], seconds),
                   'avg': avg[f]}
    solved0, failed0 = session.runes0 if session else _runes()
    solved, failed = _runes()
    return {'live': live, 'status': status, 'note': note, 'seconds': seconds,
            'started': session.stamp if session else None,
            'rows': rows, 'runs': len(runs), 'on_map': on_map,
            'runes_ok': max(0, solved - solved0), 'runes_fail': max(0, failed - failed0)}


class Tracker(threading.Thread):
    def __init__(self):
        super().__init__(daemon=True)
        self.ready = False
        self.session = None
        self.last = None                     # the picture of the last finished run
        self.runs = profits.load_runs()
        self._last_read = 0.0
        self._finishing = False
        self.holding = False                 # the macro is paused, waiting for the Inventory window
        self._cancel = False
        self._missing = 0
        self._last_check = 0.0
        config.tracker = self

    def snapshot(self):
        """What the Profits page shows right now (called from the window's thread)."""
        note = None if profit_reader.available() or not self.session else profit_reader.why()
        s = self.session
        if s is not None:
            now = time.time()
            if self.holding:
                return build(s, s.elapsed(now), True, self.runs, 'Paused: open the Inventory window',
                             'MapleAI is paused and records nothing until the Inventory window is showing '
                             'and readable. Press Start/Stop to cancel this run.')
            status = ('Finishing: reading the final numbers' if self._finishing else 'Running')
            return build(s, s.elapsed(now), True, self.runs, status, note)
        if self.last is not None:
            data = dict(self.last)
            data['live'] = False
            data['status'] = 'Last run, finished. Press Start for a new one'
            data['runs'] = len(pick_runs(self.runs)[0])
            return data
        data = build(None, 0, False, self.runs, 'Press Start to begin tracking')
        return data

    # ---- the loop ----

    def run(self):
        self.ready = True
        was = False
        while True:
            time.sleep(0.2)
            try:
                on = bool(config.enabled)
                if self.holding:
                    self._watch_hold()
                    was = self.session is not None      # resumed: the same run goes on (no new one starts)
                    continue
                if on and not was:
                    self._begin()
                if on and self.session is not None:
                    self._tick()
                if was and not on:
                    self._end()
                was = on
            except Exception:
                print(f'[!] Profits: {traceback.format_exc().splitlines()[-1]}')
                was = bool(config.enabled)
                time.sleep(1.0)

    def _begin(self):
        self.session = Session(time.time(), _runes())
        self._last_read = 0.0
        self._finishing = False
        if not profit_reader.available():
            print(f'[!] Profits: {profit_reader.why()}')
        self._post('session_started')

    def _read(self):
        frame = getattr(getattr(config, 'capture', None), 'frame', None)
        if frame is None:
            return
        self.session.feed(profit_reader.read_all(frame))
        self._last_read = time.time()

    # ---- waiting for the Inventory window ----

    def inventory_ok(self):
        frame = getattr(getattr(config, 'capture', None), 'frame', None)
        return frame is None or profit_reader.inventory_visible(frame)

    def can_start(self):
        """Used by the Start key: with the tick box on, the macro only starts while the Inventory window is showing."""
        return not require_inventory() or self.inventory_ok()

    def cancel_hold(self):
        """The Start/Stop key while paused: cancels the run. Returns True when there was a pause to cancel."""
        if not self.holding:
            return False
        self._cancel = True
        return True

    def _hold(self):
        s = self.session
        s.hold_started = time.time()
        s.rebase = set(FIELDS)
        s.rebase_until = float('inf')       # (the window starts when the pause ends)
        self.holding = True
        config.enabled = False
        print('[!] The Inventory window is not showing: MapleAI is paused and records nothing until it is back')
        gui = getattr(config, 'gui', None)
        if gui is not None and hasattr(gui, 'show_toast'):
            gui.show_toast('Paused: open the Inventory', 'MapleAI waits until the Inventory window is showing and '
                           'readable, then carries on by itself.', 6)

    def _watch_hold(self):
        s = self.session
        if self._cancel or s is None:
            self._cancel = False
            self.holding = False
            self.session = None
            print('[~] The run was cancelled while waiting for the Inventory window')
            self._post('session_ended', None)
            return
        if time.time() - self._last_check < 0.5:
            return
        self._last_check = time.time()
        if not self.inventory_ok():
            return
        now = time.time()
        s.paused += now - s.hold_started
        s.hold_started = None
        s.rebase_until = now + REBASE_WINDOW
        self.holding = False
        self._missing = 0
        capture = getattr(config, 'capture', None)
        if capture is not None:
            capture.calibrated = False          # the same fresh start the Start key gives
        config.enabled = True
        print('[~] The Inventory window is showing again: MapleAI carries on')

    def _tick(self):
        now = time.time()
        bot = getattr(config, 'bot', None)
        busy = bot is not None and (getattr(bot, 'rune_active', False) or getattr(bot, 'rune_claiming', False))
        if not busy and require_inventory() and now - self._last_check >= INVENTORY_CHECK:
            self._last_check = now
            self._missing = 0 if self.inventory_ok() else self._missing + 1
            if self._missing >= INVENTORY_LOST_AFTER:
                self._hold()
                return
        bot = getattr(config, 'bot', None)
        if bot is not None and (getattr(bot, 'rune_active', False) or getattr(bot, 'rune_claiming', False)):
            return                      # a rune is being taken: nothing heavy may run beside it
        interval = READ_EVERY if self.session.baseline_done(now) else BASELINE_EVERY
        if now - self._last_read >= interval:
            self._read()

    def _end(self):
        s = self.session
        self._finishing = True
        seconds = s.elapsed(time.time())
        logged = seconds >= profits.MIN_LOGGED_SECONDS
        self._post('session_stopped')       # the window comes back and the popup goes at once, before any reading
        data = None
        if logged:                          # a run under a minute is never reported, so it is not read again either
            for _ in range(2):              # the final numbers: two reads, so a changed number is confirmed
                self._read()
            data = build(s, seconds, False, self.runs, 'Finished')
        if logged:
            entry = {'when': s.stamp, 'seconds': int(seconds), 'gain': s.gains(),
                     'hour': {f: data['rows'][f]['hour'] for f in FIELDS},
                     'runes_ok': data['runes_ok'], 'runes_fail': data['runes_fail'],
                     'map': getattr(config, 'map_name', '') or ''}
            data['entry'] = entry               # the report's Log / Don't log button works on this
            profits.add_run(entry)
            self.runs = profits.load_runs()
            self.last = data
        self.session = None
        self._finishing = False
        print(f'[~] Run finished after {profits.fmt_duration(seconds)}'
              + ('' if logged else ' (too short to report: runs under a minute are not logged)'))
        self._post('session_ended', data if logged else None)

    def set_logged(self, entry, keep):
        """The report's button: keep this run in the saved list (True) or take it out (False)."""
        if keep and not profits.has_run(entry):
            profits.add_run(entry)
        elif not keep:
            profits.remove_run(entry)
        self.runs = profits.load_runs()

    @staticmethod
    def _post(name, *args):
        gui = getattr(config, 'gui', None)
        function = getattr(gui, name, None)
        if function is not None:
            gui.post(function, *args)
