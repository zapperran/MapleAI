"""The skills of a command book as an editable list (Settings tab > Skills).

Each skill has a name, a key, a cooldown, a role (Chain, Cooldown skill or Movement) and an on/off switch.
They are saved per command book in .settings/skills/<command book>.json and applied to the command book
module when it loads and when you press Save skills:

    Chain skills    are pressed back to back, to attack and to travel.
    Cooldown skills are cast as soon as they are ready (the cooldown tells the bot how long that takes).
    Movement keys   (Jump, Rope Lift) are what the bot uses to get around.

A command book can define DEFAULT_SKILLS (and DEFAULT_FREQUENT) to say what its starting list is. Without
them the list is built from the book's Key class and SKILL_COOLDOWNS.
"""

import os
import re
import json
from src.common import chain as chainrules

ROLES = ('Chain', 'Cooldown skill', 'Movement')
DIR = os.path.join('.settings', 'skills')
RESERVED = ('FREQUENT',)


def slug(name):
    return re.sub(r'[^A-Za-z0-9]+', '_', str(name).strip()).strip('_').upper() or 'SKILL'


def pretty(skill_id):
    return skill_id.replace('_', ' ').title()


def path(book):
    return os.path.join(DIR, re.sub(r'[^A-Za-z0-9._-]+', '_', book) + '.json')


def _clean(skills):
    """Validates a list of skill dicts: unique ids, a real role, a number for the cooldown, lower case keys."""
    out, used = [], set()
    for s in skills:
        name = str(s.get('name') or '').strip()
        if not name:
            continue
        sid = str(s.get('id') or slug(name)).upper()
        base, n = sid, 2
        while sid in used or sid in RESERVED:
            sid, n = f'{base}_{n}', n + 1
        used.add(sid)
        role = s.get('role') if s.get('role') in ROLES else 'Cooldown skill'
        try:
            cooldown = max(0.0, float(s.get('cooldown') or 0))
        except (TypeError, ValueError):
            cooldown = 0.0
        key = str(s.get('key') or '').strip().lower()
        try:
            casts = min(99, max(1, int(float(s.get('casts') or 1))))
        except (TypeError, ValueError):
            casts = 1
        out.append({'id': sid, 'name': name, 'key': key, 'cooldown': cooldown, 'role': role,
                    'enabled': bool(s.get('enabled', True)), 'casts': casts})
    return out


def defaults(module):
    """The starting skill list and Frequent skill key for a command book module."""
    given = getattr(module, 'DEFAULT_SKILLS', None)
    if given:
        return _clean([dict(s) for s in given]), str(getattr(module, 'DEFAULT_FREQUENT', '') or '')
    Key = getattr(module, 'Key', None)
    cooldowns = getattr(module, 'SKILL_COOLDOWNS', None) or {}
    casts = getattr(module, 'SKILL_CASTS', None) or {}
    chain = set(getattr(module, 'ATTACK_CHAIN', ()) or ())
    items = []
    for sid, key in (Key.__dict__.items() if Key else ()):
        if sid.startswith('_') or not isinstance(key, str):
            continue
        if sid in cooldowns and cooldowns[sid] > 0:
            role = 'Cooldown skill'
        elif sid in chain or sid in cooldowns:
            role = 'Chain'
        else:
            role = 'Movement'
        items.append({'id': sid, 'name': pretty(sid), 'key': key, 'cooldown': cooldowns.get(sid, 0),
                      'role': role, 'enabled': True, 'casts': casts.get(sid, 1)})
    return _clean(items), ''


def load(book, module):
    """(skills, frequent_key) for BOOK: the saved list if there is one, otherwise the book's defaults."""
    try:
        with open(path(book)) as f:
            data = json.load(f)
        saved = data.get('skills', [])
        if any('casts' not in s for s in saved):          # a list saved before 'casts' existed: use the book's
            base = {s['id']: s.get('casts', 1) for s in defaults(module)[0]}
            for s in saved:
                s.setdefault('casts', base.get(str(s.get('id') or slug(s.get('name', ''))).upper(), 1))
        return _clean(saved), str(data.get('frequent') or '').strip().lower()
    except FileNotFoundError:
        pass
    except Exception as e:
        print(f'[!] Could not read {path(book)} ({e}); using the default skills')
    return defaults(module)


def load_chain(book):
    """The saved chain rules (order, use, after) of BOOK, or [] when none were saved."""
    try:
        with open(path(book)) as f:
            return list(json.load(f).get('chain') or [])
    except Exception:
        return []


def save(book, skills, frequent='', chain=None):
    """Writes the list (cleaned) and returns it. CHAIN is the list of chain rules; left out, the saved ones stay."""
    skills = _clean(skills)
    chain = load_chain(book) if chain is None else [chainrules.clean_entry(e) for e in chain]
    os.makedirs(DIR, exist_ok=True)
    tmp = path(book) + '.tmp'
    with open(tmp, 'w') as f:
        json.dump({'skills': skills, 'frequent': str(frequent or '').strip().lower(), 'chain': chain}, f, indent=2)
    os.replace(tmp, path(book))
    return skills


def chain_entries(book, module, skills=None):
    """The chain rules in order for BOOK: the saved ones merged with the skills that are chain skills now."""
    if skills is None:
        skills = load(book, module)[0]
    ids = [s['id'] for s in skills if s['role'] == 'Chain' and s['enabled'] and s['key']]
    Key = getattr(module, 'Key', None)
    return chainrules.merge(load_chain(book), ids, bool(getattr(Key, 'JUMP', '')))


def reset(book):
    try:
        os.remove(path(book))
    except FileNotFoundError:
        pass


def apply(module, skills, frequent='', rules=None):
    """Puts SKILLS onto the command book module: Key bindings, SKILL_COOLDOWNS, ATTACK_CHAIN and MOVE_CHAIN.
    Skills that are switched off, have no key, or were removed are not used at all. If no chain skill is left
    the Frequent skill key takes over the chain, and with that empty as well the bot only moves and casts
    the cooldown skills that are on."""
    Key = module.Key
    chain, cooldowns, casts = [], {}, {}
    ids = set()
    for s in skills:
        sid = s['id']
        ids.add(sid)
        live = s['enabled'] and s['key']
        setattr(Key, sid, s['key'] if s['enabled'] else '')
        if not live:
            continue
        if s['role'] == 'Chain':
            chain.append(sid)
            cooldowns[sid] = 0
        elif s['role'] == 'Cooldown skill':
            cooldowns[sid] = max(1.0, float(s['cooldown']))
            if int(s.get('casts', 1)) > 1:
                casts[sid] = int(s['casts'])
    for old in getattr(module, '_skill_ids', set()) - ids:      # removed since the last apply: unbind
        setattr(Key, old, '')
    module._skill_ids = set(ids) | getattr(module, '_skill_ids', set())
    Key.FREQUENT = frequent or ''
    if not chain and frequent:
        chain = ['FREQUENT']
        cooldowns['FREQUENT'] = 0
    ordered = {k: v for k, v in cooldowns.items() if v == 0}
    ordered.update({k: v for k, v in cooldowns.items() if v > 0})
    module.SKILL_COOLDOWNS = ordered
    module.SKILL_CASTS = casts
    if rules:                                   # the saved order (the chain skills in the order the player set)
        order = list(dict.fromkeys(e['id'] for e in rules if e['id'] in chain))     # each skill once, in the player's order
        chain = order + [c for c in chain if c not in order]
    module.ATTACK_CHAIN = tuple(chain)
    module.MOVE_CHAIN = tuple(chain)
    module.CHAIN_RULES = list(rules or [])      # order, use and after for each chain item (FLASH_JUMP included)
    return chain


def apply_saved(book, module):
    skills, frequent = load(book, module)
    chain = apply(module, skills, frequent, chain_entries(book, module, skills))
    on = sum(1 for s in skills if s['enabled'] and s['key'])
    print(f'[~] Skills for {book}: {on} of {len(skills)} in use; chain = {", ".join(chain) or "none"}')
