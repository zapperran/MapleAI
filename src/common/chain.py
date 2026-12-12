"""Chain rules: the ORDER of a command book's chain skills, how OFTEN each is used and WHEN (after what).

This is shared by every command book: the book's attack loop asks a Planner for the next pass and casts what
it returns, so a rule set up once in Settings > Skills > Chain order works the same for every class.

Each chain item (a chain skill, or FLASH_JUMP) has
    use    how often it joins a pass: Always, Often, Sometimes or Rarely
    unless  never joins a pass in which ANY of these items has been cast (beats 'after')
    after  when it may join: Anything, or only if ANY of the chosen items has already been cast in the same pass
           (e.g. Thunderbolt after Tidal Crash or after a Flash jump, Ascension after Thunderbolt)
A skill can have several steps (e.g. Thunderbolt once after Tidal Crash and once after a Flash jump).
A pass walks the items in order. An item that is not used (by chance or because its 'after' item was not cast)
is skipped and the next one is looked at, so the chain never stalls.
"""

import random
import time

FLASH_JUMP = 'FLASH_JUMP'
ANYTHING = 'Anything'
USE_LEVELS = {'Always': 1.0, 'Often': 0.7, 'Sometimes': 0.4, 'Rarely': 0.15}
USE_ORDER = tuple(USE_LEVELS)
FLASH_FRESH = 0.7               # a flash jump made by other code (travel, edge) counts for this many seconds


def _after_list(after):
    """'after' as a list of ids (a single id or the old text form is accepted); empty means Anything."""
    if after is None:
        return []
    items = [after] if isinstance(after, str) else list(after)
    out = []
    for a in items:
        a = str(a).strip().upper()
        if a and a not in ('ANYTHING', 'ANY') and a not in out:
            out.append(a)
    return out


def clean_entry(e, known=None):
    """One chain step: {'id', 'use', 'after': [ids], 'unless': [ids]} ('after' empty = Anything)."""
    sid = str(e.get('id') or '').upper()
    use = e.get('use') if e.get('use') in USE_LEVELS else 'Always'
    after, unless = _after_list(e.get('after')), _after_list(e.get('unless'))
    if known is not None:
        after = [a for a in after if a in known and a != sid]
        unless = [a for a in unless if a in known and a != sid]
    return {'id': sid, 'use': use, 'after': after, 'unless': unless}


MAX_STEPS_PER_SKILL = 3


def merge(saved, chain_ids, has_flash):
    """The chain steps in order: the saved ones whose skill still exists (a skill may have up to
    MAX_STEPS_PER_SKILL steps), then any chain skill without a step yet. FLASH_JUMP is offered when the book has
    a jump key; the first time it is 'Rarely' and last."""
    ids = list(chain_ids) + ([FLASH_JUMP] if has_flash else [])
    out, count = [], {}
    for e in saved or []:
        sid = str(e.get('id') or '').upper()
        if sid in ids and count.get(sid, 0) < MAX_STEPS_PER_SKILL:
            out.append(clean_entry(e))
            count[sid] = count.get(sid, 0) + 1
    for sid in ids:
        if sid not in count:
            out.append({'id': sid, 'use': 'Rarely' if sid == FLASH_JUMP else 'Always', 'after': [], 'unless': []})
    known = set(ids)
    return [clean_entry(e, known) for e in out]


class Planner:
    def __init__(self, rng=None):
        self.rng = rng or random
        self.flash_at = 0.0

    def note_flash(self, when=None):
        """Other code made a flash jump (walking to a point, off an edge): 'after Flash jump' items may follow."""
        self.flash_at = when if when is not None else time.time()

    def plan(self, entries, enabled, now=None, can=None):
        """One pass: the ids to cast, in order. ENABLED is the set of ids that can be cast right now (switched on,
        with a key). CAN(id) may say no for an item that is not possible at this moment (a flash jump next to a wall)."""
        now = time.time() if now is None else now
        cast = []
        if now - self.flash_at <= FLASH_FRESH:
            cast_set = {FLASH_JUMP}
        else:
            cast_set = set()
        for e in entries:
            sid = e['id']
            if sid not in enabled:
                continue
            if e['after'] and not cast_set.intersection(e['after']):
                continue
            if e.get('unless') and cast_set.intersection(e['unless']):
                continue
            if self.rng.random() >= USE_LEVELS.get(e['use'], 1.0):
                continue
            if can is not None and not can(sid):       # asked last: it can be costly (it looks at the minimap)
                continue
            cast.append(sid)
            cast_set.add(sid)
        if not cast:                              # never an empty pass: the first usable skill that has no 'after'
            for e in entries:
                if e['id'] in enabled and e['id'] != FLASH_JUMP and not e['after'] and not e.get('unless'):
                    cast.append(e['id'])
                    break
        return cast
