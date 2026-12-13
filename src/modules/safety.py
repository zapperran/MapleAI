"""Safety watch: reacts when another player's dot shows up on the minimap while MapleAI is running.

Each kind of dot has its own reaction (see SafetySettings):
    Strangers = red dots, Party = orange dots, Guild = pale blue dots.
The reactions, mildest first: Ignore, Only warn me, Pause until they leave, Stop MapleAI, Close the game.
Close the game ends the game's program straight away (the quit window would only get in the way) and then
tells you why, and suggests restarting and changing channel.

Two more events have a reaction of their own (the same list without the pause):
    Death = the revive window is showing, Moved = the map changed while MapleAI was running (the map's name on the
    minimap is different, a light-blue quest NPC is on the minimap, or a new NPC marker showed up).
"""

import os
import time
import threading
import cv2
from src.common import config, sounds
from src.common.interfaces import Configurable
from src.modules.deathwatch import ReviveFinder, count_npcs, count_quest_npcs

REACTIONS = ('Ignore', 'Only warn me', 'Pause until they leave', 'Stop MapleAI', 'Close the game')
EVENT_REACTIONS = ('Ignore', 'Only warn me', 'Stop MapleAI', 'Close the game')     # for Death and Moved
COLORS = (('Strangers', 'red'), ('Party', 'orange'), ('Guild', 'blue'))      # setting name, dot color
WHO = {                     # how a dot is described: one, many, dot color
    'Strangers': ('a stranger', 'strangers', 'red'),
    'Party': ('a party member', 'party members', 'orange'),
    'Guild': ('a guild member', 'guild members', 'blue'),
}


def _same_name(a, b):
    """Two readings of a map's name that are the same map (the text is read from a small picture, so a letter may
    differ)."""
    import difflib
    import re
    if re.findall(r'\d+', a) != re.findall(r'\d+', b):           # "Passage 5" and "Passage 6" are different maps
        return False
    return difflib.SequenceMatcher(None, a.lower(), b.lower()).ratio() >= 0.85


def describe(setting, count):
    one, many, color = WHO[setting]
    return f'{one} ({color} dot)' if count == 1 else f'{count} {many} ({color} dots)'

CHECK_EVERY = 0.1           # seconds between looks at the minimap
REACT_AFTER = 0.15          # a dot must be seen on two looks in a row (about 0.2 s): one stray frame does not count
RESUME_AFTER = 4.0          # seconds with no dots before a paused MapleAI carries on
MINIMAP_TRUST_AFTER = 3.0     # seconds the minimap has to have been found and checking out before it is read for players or NPCs
DEATH_EVERY = 0.5           # seconds between looks for the revive window
DEATH_AFTER = 0.5           # the revive window has to stay for this long
NPC_SETTLE = 3.0            # after Start, the NPC markers already on the map are counted for this long
MINIMAP_MAX_AGE = 1.5       # a look at the minimap older than this (seconds) is not judged: the capture is lagging
NPC_HOLD = 1.0              # a new NPC marker has to stay for this long
MAP_EVERY = 1.0             # seconds between looks at the map's name
MAP_SETTLE = 3.0            # after Start, the name read in this time is the map MapleAI began on
MAP_PICTURE_EVERY = 3.0     # without the name strip, the minimap picture is matched this often instead
MAP_CONFIRM = 2             # a different map has to be read this many looks in a row
STRIP_CHANGE = 6.0          # the name strip is only read again when its picture changed this much (grey levels)


class SafetySettings(Configurable):
    DEFAULT_CONFIG = {
        'Enabled': True,
        'Strangers': 'Close the game',
        'Party': 'Close the game',
        'Guild': 'Close the game',
        'Death': 'Close the game',
        'Moved': 'Close the game',
        'Game name': 'Swordie Plus',        # the game's program or window name, used to close it
        'Limit run': False,                 # end the run (and close the game) after a maximum time
        'Limit minutes': 120,
    }

    def get(self, key):
        value = self.config.get(key, self.DEFAULT_CONFIG[key])
        if key in ('Strangers', 'Party', 'Guild') and value not in REACTIONS:
            return self.DEFAULT_CONFIG[key]
        if key in ('Death', 'Moved') and value not in EVENT_REACTIONS:
            return self.DEFAULT_CONFIG[key]
        return value

    def set(self, key, value):
        if key in self.DEFAULT_CONFIG:
            self.config[key] = value

    def limit_minutes(self):
        """The maximum run time in minutes, or None while the limit is off."""
        if not self.config.get('Limit run', False):
            return None
        try:
            return max(1, min(1440, int(float(self.config.get('Limit minutes', 120)))))
        except (TypeError, ValueError):
            return 120


def rank(reaction):
    return REACTIONS.index(reaction) if reaction in REACTIONS else 0


#################################
#       Closing the game        #
#################################
def _exe_name(pid):
    """The program file name (lower case, like 'swordie plus.exe') of a process, or ''."""
    import ctypes
    kernel = ctypes.windll.kernel32
    handle = kernel.OpenProcess(0x1000, False, pid)         # PROCESS_QUERY_LIMITED_INFORMATION
    if not handle:
        return ''
    try:
        buf = ctypes.create_unicode_buffer(1040)
        size = ctypes.c_ulong(1040)
        if kernel.QueryFullProcessImageNameW(handle, 0, buf, ctypes.byref(size)):
            return os.path.basename(buf.value).lower()
        return ''
    finally:
        kernel.CloseHandle(handle)


def _alive(pid):
    import ctypes
    kernel = ctypes.windll.kernel32
    handle = kernel.OpenProcess(0x1000, False, pid)
    if not handle:
        return False
    try:
        code = ctypes.c_ulong()
        return bool(kernel.GetExitCodeProcess(handle, ctypes.byref(code))) and code.value == 259    # STILL_ACTIVE
    finally:
        kernel.CloseHandle(handle)


def find_game_windows(name):
    """Visible windows whose program or title contains NAME. Never MapleAI's own."""
    import win32gui
    import win32process
    want = name.strip().lower()
    if want.endswith('.exe'):
        want = want[:-4]
    found = []
    if not want:
        return found

    def visit(hwnd, _):
        if win32gui.IsWindowVisible(hwnd):
            title = win32gui.GetWindowText(hwnd)
            if title:
                pid = win32process.GetWindowThreadProcessId(hwnd)[1]
                if pid != os.getpid() and (want in title.lower() or want in _exe_name(pid)):
                    found.append((hwnd, pid, title))
        return True

    win32gui.EnumWindows(visit, None)
    return found


def close_game(name):
    """Ends the game's program at once. Returns True if a game window was found and its program is gone."""
    import subprocess
    windows = find_game_windows(name)
    if not windows:
        return False
    pids = {pid for _, pid, _ in windows}
    for hwnd, pid, title in windows:
        print(f"[!] Safety: ending '{title}'")
    for pid in pids:
        subprocess.run(['taskkill', '/PID', str(pid), '/F'], capture_output=True)
    deadline = time.time() + 5
    while time.time() < deadline and any(_alive(p) for p in pids):
        time.sleep(0.2)
    return not any(_alive(p) for p in pids)


SNAPSHOT_FOLDER = 'failed_detections'       # never uploaded by the GitHub push
SNAPSHOTS_KEPT = 20


def snapshot(reason):
    """Saves a picture of the whole desktop (every screen) just before the run is ended, so what happened can be
    looked at afterwards. Returns the file name, or None. Never raises: this must not get in the way of closing."""
    try:
        import mss.tools
        from src.common.fastgrab import new_mss as _new_mss
        os.makedirs(SNAPSHOT_FOLDER, exist_ok=True)
        slug = ''.join(c if c.isalnum() else '_' for c in reason)[:40].strip('_') or 'ended'
        path = os.path.join(SNAPSHOT_FOLDER, f"ended_{time.strftime('%Y-%m-%d_%H-%M-%S')}_{slug}.png")
        with _new_mss() as sct:
            shot = sct.grab(sct.monitors[0])                # monitor 0 = all screens together
            mss.tools.to_png(shot.rgb, shot.size, level=1, output=path)
        old = sorted(f for f in os.listdir(SNAPSHOT_FOLDER) if f.startswith('ended_'))[:-SNAPSHOTS_KEPT]
        for f in old:
            try:
                os.remove(os.path.join(SNAPSHOT_FOLDER, f))
            except OSError:
                pass
        print(f'[~] Saved a picture of the desktop: {path}')
        return path
    except Exception as e:
        print(f'[~] Could not save a picture of the desktop: {e}')
        return None


#################################
#         The watcher           #
#################################
class Safety:
    def __init__(self):
        self.settings = SafetySettings('safety')
        config.safety = self
        self.ready = False
        self.level = 0              # the strongest reaction already taken for the dots now on the map
        self.paused = False         # MapleAI was paused by this watch and will carry on by itself
        self.revive = ReviveFinder()
        self.thread = threading.Thread(target=self._main)
        self.thread.daemon = True

    def start(self):
        print('\n[~] Started safety watch')
        self.thread.start()

    def look(self, minimap):
        """The strongest reaction asked for by the dots on MINIMAP, and what is behind it: (setting, count) pairs."""
        from src.modules.notifier import count_other_players
        worst, found = 0, []
        for setting, color in COLORS:
            reaction = self.settings.get(setting)
            if rank(reaction) == 0:
                continue
            n = count_other_players(minimap, config.player_pos, (color,))
            if n:
                r = rank(reaction)
                if r > worst:
                    worst, found = r, [(setting, n)]
                elif r == worst:
                    found.append((setting, n))
        return worst, found

    def _main(self):
        self.ready = True
        while True:
            try:
                time.sleep(CHECK_EVERY)
                self.step(time.time())
            except Exception as e:
                print(f'\n[!] Safety watch: {e}')
                time.sleep(2)

    def step(self, now):
        """One look at the minimap and the game. Split out of the loop so it can be tested."""
        capture = getattr(config, 'capture', None)
        trusted = getattr(capture, 'trusted', None)
        minimap_ok = trusted is None or bool(trusted(MINIMAP_TRUST_AFTER))
        if minimap_ok:
            self._watch_players(now)
        else:
            # The minimap is being measured again, or does not check out: whatever the crop shows right now cannot be
            # believed, so nothing that reads it is judged, and what was being counted starts over.
            (self.__dict__.get('_state') or {}).update({'seen': None, 'clear': None})
            ev = self.__dict__.get('_events')
            if ev:
                for k in ('npc_start', 'npc_base', 'npc_since'):
                    ev.pop(k, None)
        self._watch_events(now, minimap_ok)               # the revive window is read from the whole screen: always
        self._watch_limit(now)

    def _watch_limit(self, now):
        """The maximum run time: when the run has been going this long it ends and the game is closed."""
        lim = self.__dict__.setdefault('_limit', {'last': None, 'ran': 0.0, 'fired': False, 'told': None})
        if not config.enabled:
            lim.update({'last': None, 'ran': 0.0, 'fired': False, 'told': None})      # a new run starts from zero
            return
        if lim['last'] is not None:
            lim['ran'] += min(now - lim['last'], 2.0)       # counted while running (a stalled loop does not add a lot)
        lim['last'] = now
        minutes = self.settings.limit_minutes()
        if minutes is None or lim['fired']:
            return
        if lim['told'] != minutes:
            lim['told'] = minutes
            print(f'[~] Run time limit: this run ends after {minutes} minutes and the game is closed.')
        if lim['ran'] >= minutes * 60:
            lim['fired'] = True
            self._act('Close the game', f'the run reached its time limit of {minutes} minutes',
                      f'This run reached the maximum run time you set ({minutes} minutes).',
                      because='The run time limit is on.',
                      next_time='Start the game again whenever you are ready.')

    @staticmethod
    def _portal_marks():
        """The known map's own portals on the minimap (their rings come and go as the character stands over them)."""
        try:
            hit = getattr(config.routine, '_hit', None)
            if hit:
                from src.map import mapdb
                return mapdb.portal_marks(hit)
        except Exception:
            pass
        return []

    def _watch_events(self, now, minimap_ok=True):
        """The revive window, and NPC markers that were not on the map when MapleAI started."""
        ev = self.__dict__.setdefault('_events', {})
        if not config.enabled:                              # only while MapleAI is running
            ev.clear()
            return
        capture = getattr(config, 'capture', None)
        moved, death = self.settings.get('Moved'), self.settings.get('Death')
        minimap = capture.minimap.get('minimap') if capture is not None and capture.minimap else None
        if minimap is not None and now - capture.minimap.get('time', now) > MINIMAP_MAX_AGE:
            minimap = None              # the capture is lagging: an old look is not judged, and counting starts over
            for k in ('npc_start', 'npc_base', 'npc_since', 'npc_shape'):
                ev.pop(k, None)
        if minimap is not None and ev.get('npc_shape') not in (None, minimap.shape):
            for k in ('npc_start', 'npc_base', 'npc_since'):      # a crop of another size: a new count, not a comparison
                ev.pop(k, None)
        if minimap is not None:
            ev['npc_shape'] = minimap.shape
        if moved != 'Ignore' and minimap_ok and minimap is not None and not ev.get('moved_fired'):
            n = count_npcs(minimap, self._portal_marks())
            if ev.get('npc_start') is None:
                ev['npc_start'], ev['npc_base'] = now, n
            elif now - ev['npc_start'] < NPC_SETTLE:
                ev['npc_base'] = max(ev['npc_base'], n)
            elif n > ev['npc_base']:
                ev.setdefault('npc_since', now)
                if now - ev['npc_since'] >= NPC_HOLD:
                    ev['moved_fired'] = True
                    try:
                        from src.modules.deathwatch import find_portals
                        print(f"[safety] green rings on the minimap now: "
                              f"{[(round(x), round(y)) for x, y in find_portals(minimap)]}; {ev['npc_base']} counted at "
                              f"the start; the map's portals: {[(round(x), round(y)) for x, y in self._portal_marks()]}")
                    except Exception:
                        pass
                    self._act(moved, 'an NPC marker showed up on the minimap',
                              'An NPC appeared on the minimap that was not there when MapleAI started. That usually '
                              'means your character was moved to another map, for example after dying or being '
                              'teleported.')
            else:
                ev.pop('npc_since', None)
        if moved != 'Ignore' and minimap_ok and minimap is not None and not ev.get('quest_fired'):
            if count_quest_npcs(minimap):                  # a light-blue quest NPC: not on any training map
                ev.setdefault('quest_since', now)
                if now - ev['quest_since'] >= NPC_HOLD:
                    ev['quest_fired'] = True
                    self._act(moved, 'a light-blue quest NPC is on the minimap',
                              'A light-blue quest NPC showed up on the minimap. There is none on a training map, so '
                              'your character is most likely on another map.')
            else:
                ev.pop('quest_since', None)
        if moved != 'Ignore' and minimap_ok and not ev.get('map_fired'):
            try:
                self._watch_map(now, ev, moved, capture, minimap)
            except Exception as e:
                ev['map_fired'] = True                      # never let a broken map check hold up the other watches
                print(f'[!] Safety: the map check stopped ({e})')
        if death != 'Ignore' and not ev.get('death_fired') and now - ev.get('death_last', 0) >= DEATH_EVERY:
            ev['death_last'] = now
            if self.revive.found(getattr(capture, 'frame', None)):
                ev.setdefault('death_since', now)
                if now - ev['death_since'] >= DEATH_AFTER:
                    ev['death_fired'] = True
                    self._act(death, 'the revive window is showing, your character died',
                              'The revive window appeared, which means your character died while MapleAI was running.')
            else:
                ev.pop('death_since', None)

    def _watch_map(self, now, ev, moved, capture, minimap):
        """Has the map changed since MapleAI started? The map's name is read from the minimap's name strip (only when
        the strip's picture changed); without the strip the minimap picture is matched against the map data."""
        if now - ev.get('map_last', 0) < MAP_EVERY:
            return
        ev['map_last'] = now
        ev.setdefault('map_start', now)
        name = None
        strip = capture.title_strip() if capture is not None else None
        if strip is not None:
            last = ev.get('strip')
            if last is None or last.shape != strip.shape or float(cv2.absdiff(last, strip).mean()) > STRIP_CHANGE:
                from src.map import mapdb
                ev['strip'] = strip
                read = mapdb.read_title(strip)
                ev['name'] = read[1] if read else None
            name = ev.get('name')
        elif minimap is not None and now - ev.get('map_pic', 0) >= MAP_PICTURE_EVERY:
            from src.map import mapdb
            ev['map_pic'] = now
            if mapdb.available():
                hit = mapdb.identify(minimap)
                name = hit['name'] if hit else None
        if not name:
            return
        if now - ev['map_start'] < MAP_SETTLE or ev.get('map0') is None:
            ev['map0'] = name
            return
        if _same_name(name, ev['map0']):
            ev['map_diff'] = 0
            return
        ev['map_diff'] = ev.get('map_diff', 0) + 1
        if ev['map_diff'] >= MAP_CONFIRM:
            ev['map_fired'] = True
            was = ev['map0']
            self._act(moved, f'the map changed ({was} to {name})',
                      f'The map changed from {was} to {name} while MapleAI was running. That usually means your '
                      'character took a portal or was moved.')

    def _watch_players(self, now):
        state = self.__dict__.setdefault('_state', {'seen': None, 'clear': None})
        if not self.settings.get('Enabled'):
            self.level, self.paused = 0, False
            state['seen'] = state['clear'] = None
            return
        if self.paused and config.enabled:          # you pressed Start yourself: you are in charge again
            self.paused = False
        active = config.enabled or self.paused
        capture = getattr(config, 'capture', None)
        minimap = capture.minimap.get('minimap') if capture is not None and capture.minimap else None
        if not active or minimap is None:
            state['seen'] = None
            return
        worst, found = self.look(minimap)
        if worst:
            state['clear'] = None
            if state['seen'] is None:
                state['seen'] = now
            if now - state['seen'] >= REACT_AFTER and worst > self.level:
                self.level = worst
                self.react(worst, found)
        else:
            state['seen'] = None
            if self.level:
                if state['clear'] is None:
                    state['clear'] = now
                elif now - state['clear'] >= RESUME_AFTER:
                    self.level, state['clear'] = 0, None
                    if self.paused:
                        self.paused = False
                        if not config.enabled:
                            print('[~] Safety: the map is clear, carrying on')
                            from src.modules.listener import Listener
                            Listener.toggle_enabled()

    def react(self, level, found):
        from src.modules.listener import Listener
        who = ' and '.join(describe(setting, n) for setting, n in found)
        reaction = REACTIONS[level]
        if reaction == 'Only warn me':
            print(f'[!] Safety: {who} on the map')
            return
        if reaction == 'Pause until they leave':
            print(f'[!] Safety: {who} on the map, pausing until they leave')
            if config.enabled:
                Listener.toggle_enabled()
            self.paused = True
            return
        self._act(reaction, f'{who} on the map',
                  f'{who[0].upper() + who[1:]} appeared on the minimap while MapleAI was running.')

    def _act(self, reaction, log, why, because=None, next_time=None):
        """Stops MapleAI, and ends the game too when REACTION says so. LOG is the line for the Activity Log and WHY
        the reason shown to the person."""
        from src.modules.listener import Listener
        if reaction == 'Only warn me':
            print(f'[!] Safety: {log}')
            return
        snapshot(log)                       # the screen as it is right now, before anything is stopped or closed
        self.paused = False
        if config.enabled:
            Listener.toggle_enabled()
        if reaction == 'Stop MapleAI':
            print(f'[!] Safety: {log}, MapleAI stopped')
            return
        name = self.settings.get('Game name')
        print(f'[!] Safety: {log}, ending the game')
        closed = close_game(name)
        when = time.strftime('%I:%M %p').lstrip('0')
        if closed:
            sounds.play('game_closed', 0.8)         # assets/alerts/game_closed.wav, along with the message
            text = (f'MapleAI ended the game at {when}.\n\n'
                    f'Why: {why} {because or "Safety is set to close the game for that."}\n\n'
                    + (f'Next: {next_time}' if next_time else
                       'Next time: restart the game and change channel before you start MapleAI again.'))
        else:
            text = (f'MapleAI stopped at {when}, but could not end the game.\n\n'
                    f'Why: {why}\n\n'
                    f"No game named '{name}' was found, or it would not close. Set the game's name in "
                    'Settings > Safety, or close it yourself. Then restart the game and change channel before '
                    'you start MapleAI again.')
        print('[!] Safety: ' + text.split('\n\n')[1])
        gui = getattr(config, 'gui', None)
        if gui is not None:
            gui.show_notice('MapleAI Safety', text)
