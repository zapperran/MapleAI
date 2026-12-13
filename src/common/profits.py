"""Numbers and records for the Profits page: formatting, the saved list of past runs and the green-to-red grading."""

import json
import os
import time

HISTORY_FILE = os.path.join('.settings', 'profits.json')
MAX_RUNS = 500                    # the oldest runs are dropped after this many
MIN_LOGGED_SECONDS = 60           # shorter runs are not reported or logged (an accidental Start/Stop)

FIELDS = ('meso', 'nx', 'exp')
LABELS = {'meso': 'Meso', 'nx': 'NX', 'exp': 'Experience'}
COLORS = {'meso': '#F5C542', 'nx': '#4FC3F7', 'exp': '#C79BFF'}     # none of them green

GREEN = '#4CD964'                 # plain profit: a positive number with no past runs to compare with
DARK_RED = '#7A0A14'
# ratio of this run's rate to the average rate of every past run -> colour
STOPS = ((0.0, (0x7A, 0x0A, 0x14)),       # nothing earned: dark red
         (0.5, (0xC2, 0x3B, 0x22)),       # half the usual: red
         (0.8, (0xC9, 0xA2, 0x27)),       # a bit under: amber
         (1.0, (0x6F, 0xCB, 0x4C)),       # on average: green
         (1.3, (0x2F, 0xE0, 0x6D)))       # well above: bright green


def fmt_value(field, value, sign=False):
    if value is None:
        return '-'
    if field == 'exp':
        return f'{value:+.3f}%' if sign else f'{value:.3f}%'
    return f'{int(value):+,}' if sign else f'{int(value):,}'


def fmt_rate(field, value):
    """A per-hour number, e.g. '+12,345,678'."""
    if value is None:
        return '-'
    if field == 'exp':
        return f'{value:+.2f}%'
    return f'{int(round(value)):+,}'


def fmt_duration(seconds):
    seconds = int(max(0, seconds))
    h, rest = divmod(seconds, 3600)
    m, s = divmod(rest, 60)
    return f'{h}:{m:02d}:{s:02d}'


def per_hour(gain, seconds):
    if gain is None or seconds is None or seconds < 5:
        return None
    return gain * 3600.0 / seconds


def grade(rate, average):
    """The colour of a profit number: dark red (nothing earned) through amber to bright green (far above the average
    of every past run). With no past runs to compare with, a gain is plain green and a loss is dark red."""
    if rate is None:
        return None
    if rate == 0 and (average is None or average <= 0):
        return None                         # nothing earned and nothing usually earned (e.g. NX): no color
    if rate <= 0:
        return '#%02X%02X%02X' % STOPS[0][1]
    if average is None or average <= 0:
        return GREEN
    ratio = rate / average
    if ratio >= STOPS[-1][0]:
        return '#%02X%02X%02X' % STOPS[-1][1]
    for (r0, c0), (r1, c1) in zip(STOPS, STOPS[1:]):
        if ratio <= r1:
            t = (ratio - r0) / (r1 - r0)
            return '#%02X%02X%02X' % tuple(round(a + (b - a) * t) for a, b in zip(c0, c1))
    return GREEN


# ---- the saved runs -------------------------------------------------------------------------------------

def load_runs():
    try:
        with open(HISTORY_FILE, 'r') as f:
            runs = json.load(f).get('runs', [])
        return [r for r in runs if isinstance(r, dict) and r.get('seconds', 0) > 0]
    except (OSError, ValueError, AttributeError):
        return []


def add_run(entry):
    runs = load_runs()
    runs.append(entry)
    try:
        os.makedirs(os.path.dirname(HISTORY_FILE), exist_ok=True)
        with open(HISTORY_FILE, 'w') as f:
            json.dump({'runs': runs[-MAX_RUNS:]}, f, indent=1)
    except OSError as e:
        print(f'[!] Could not save the run to {HISTORY_FILE}: {e}')


def remove_run(entry):
    """Takes one run out of the saved list (the report's "Don't log this run"). Runs are matched by start time."""
    runs = load_runs()
    for i, run in enumerate(runs):
        if run.get('when') == entry.get('when') and run.get('seconds') == entry.get('seconds'):
            del runs[i]
            break
    else:
        return
    try:
        with open(HISTORY_FILE, 'w') as f:
            json.dump({'runs': runs}, f, indent=1)
    except OSError as e:
        print(f'[!] Could not update {HISTORY_FILE}: {e}')


def remove_runs(entries):
    """Takes several runs out of the saved list at once (the Past Runs window). Returns how many were removed."""
    runs = load_runs()
    keys = {(e.get('when'), e.get('seconds')) for e in entries}
    kept = [r for r in runs if (r.get('when'), r.get('seconds')) not in keys]
    return _write_runs(kept, len(runs) - len(kept))


def clear_runs():
    """Deletes the whole run history. Returns how many runs there were."""
    runs = load_runs()
    return _write_runs([], len(runs))


def _write_runs(runs, count):
    try:
        os.makedirs(os.path.dirname(HISTORY_FILE), exist_ok=True)
        with open(HISTORY_FILE, 'w') as f:
            json.dump({'runs': runs}, f, indent=1)
    except OSError as e:
        print(f'[!] Could not update {HISTORY_FILE}: {e}')
        return 0
    return count


def has_run(entry):
    return any(r.get('when') == entry.get('when') and r.get('seconds') == entry.get('seconds') for r in load_runs())


def averages(runs):
    """Per-hour average of every field over all past runs (total gained / total hours, so a long run counts more
    than a short one). A field a run could not read is left out of that field's average only."""
    out = {}
    for field in FIELDS:
        gain = seconds = 0.0
        for run in runs:
            g = (run.get('gain') or {}).get(field)
            if g is not None:
                gain += g
                seconds += run.get('seconds', 0)
        out[field] = per_hour(gain, seconds) if seconds >= 5 else None
    return out


def totals(runs):
    """What every run in RUNS gained added up, per field, and the time they took together. A field a run could not
    read is left out of that field's total only."""
    out = {f: None for f in FIELDS}
    for run in runs:
        for field in FIELDS:
            g = (run.get('gain') or {}).get(field)
            if g is not None:
                out[field] = (out[field] or 0) + g
    return out, sum(r.get('seconds', 0) for r in runs)


def stamp(t=None):
    return time.strftime('%Y-%m-%d %H:%M', time.localtime(t))
