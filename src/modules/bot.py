"""An interpreter that reads and executes user-created routines."""

import os
import re
import threading
import time
import cv2
from PIL import Image
from src.common import config, settings, utils
from src.detection.detection import RuneSolver
from src.routine import components
from src.routine.routine import Routine
from src.command_book.command_book import CommandBook
from src.routine.components import Point
from src.common.vkeys import press, click, key_down, key_up
from src.common.interfaces import Configurable


# The rune's buff icon
RUNE_BUFF_TEMPLATE = cv2.imread('assets/rune_buff_template.jpg', 0)

# If pressing Interact shows no arrows, the character is not quite on the rune. The bot then shifts
# along the platform by these amounts (in minimap fractions) and tries again, nearest offsets first.
RUNE_SWEEP = (0.0, 0.012, -0.012, 0.024, -0.024, 0.038, -0.038)
RUNE_RETRY_WAIT = 3.0            # seconds the game makes you wait after a wrong rune answer
RUNE_ARROW_WAIT = 3.5            # seconds to wait, after pressing Interact, for the four arrows to show up
RUNE_ARROW_SETTLE = 0.3          # the same four arrows must be seen for this long before they are entered
RUNE_BUFF_POLLS = 14             # looks for the buff every 0.2 s (after 0.8 s) and clicks it as soon as it shows
RUNE_ARROW_GAP = 0.12            # seconds between the arrow keys, so the game never drops one

# Folder for saving frames when rune detection fails (project root)
FAILED_DETECTIONS_FOLDER = "failed_detections"
attempts = 0

class Bot(Configurable):
    """A class that interprets and executes user-defined routines."""

    DEFAULT_CONFIG = {
        'Interact': 'j',        # Your NPC/Gather key (was 'y' in the stock bot, which is Erda Nova here)
        'Feed pet': '9',
        'Item buff 1': 'b',
        'Item buff 2': 'n',
        'Item buff 3': 'm',
        'Item buff 4': ',',
        'Familiar pot': '.',
    }

    def __init__(self):
        """Loads a user-defined routine on start up and initializes this Bot's main thread."""

        super().__init__('keybindings')
        config.bot = self
        if self.config.get('Interact') == 'y':
            # Old saved default from before: 'y' is Erda Nova, so use the NPC/Gather key instead
            self.config['Interact'] = 'j'
            self.save_config()
            print("[~] Interact key changed from 'y' to 'j'")

        self.rune_active = False
        self.rune_claiming = False          # True while the bot is on its way to / working on a rune
        self.rune_pos = (0, 0)
        self.rune_closest_pos = (0, 0)      # Location of the Point closest to rune
        self.submodules = []
        self.command_book = None            # CommandBook instance
        self.rune_solver = RuneSolver()

        config.routine = Routine()

        self.ready = False
        self.thread = threading.Thread(target=self._main)
        self.thread.daemon = True

    def start(self):
        """
        Starts this Bot object's thread.
        :return:    None
        """

        print('\n[~] Started main loop')
        self.thread.start()

    def _main(self):
        """
        The main body of Bot that executes the user's routine.
        :return:    None
        """

        print('\n[~] Rune solver: local (no API needed)')

        self.ready = True
        config.listener.enabled = True
        last_fed = time.time()
        # Item buffs 1-4: activate immediately (last_used=0). Familiar: wait full interval.
        last_item_buff = {1: 0.0, 2: 0.0, 3: 0.0, 4: 0.0}
        last_familiar_buff = time.time()
        while True:
            # No routine file needed: with nothing loaded (or auto.csv), the waypoints are built from the minimap
            routine = config.routine
            wants_auto = getattr(routine, 'auto_mode', False) or not getattr(routine, 'path', '')
            if config.enabled and self.command_book is not None and wants_auto and len(routine) == 0:
                done = routine.resolve_auto_routine(
                    skill_rotation_duration=getattr(settings, 'skill_rotation_duration', 5.0),
                    move_tolerance=getattr(settings, 'move_tolerance', 0.075),
                )
                time.sleep(0.5 if done else 3.0)
                continue
            if config.enabled and len(config.routine) > 0 and self.command_book is not None:
                # Buff and feed pets
                self.command_book.buff.main()
                pet_settings = config.gui.settings.pets
                auto_feed = pet_settings.auto_feed.get()
                num_pets = pet_settings.num_pets.get()
                now = time.time()
                if auto_feed and now - last_fed > 1200 / num_pets:
                    press(self.config['Feed pet'], 1)
                    last_fed = now
                ib = getattr(getattr(getattr(config, 'gui', None), 'settings', None), 'item_buffs', None)
                ib = ib.settings if ib else None
                if ib:
                    for i in range(1, 5):
                        interval = ib.get(f'Item buff {i}')
                        if interval > 0 and (last_item_buff[i] == 0 or now - last_item_buff[i] >= interval):
                            press(self.config[f'Item buff {i}'], 1)
                            time.sleep(2)
                            last_item_buff[i] = now
                    fam_interval = ib.get('Familiar pot')
                    if fam_interval > 0 and now - last_familiar_buff >= fam_interval:
                        press(self.config['Familiar pot'], 1)
                        time.sleep(2)
                        last_familiar_buff = now

                # Rune interrupt: nearest waypoint replaces current index so we solve without waiting
                # on the next random step to match rune_closest_pos.
                if self.rune_active:
                    rune_i = self._routine_index_closest_to_rune()
                    if rune_i is not None:
                        config.routine.index = rune_i

                element = config.routine[config.routine.index]
                if self.rune_active and isinstance(element, Point):
                    self._solve_rune()
                element.execute()
                config.routine.step()
            else:
                time.sleep(0.01)

    def _routine_index_closest_to_rune(self):
        """Routine index of the Point nearest to rune minimap coords; None if none."""
        seq = getattr(config.routine, 'sequence', None) or []
        rp = self.rune_pos
        best_i = None
        best_d = float('inf')
        for i, comp in enumerate(seq):
            if isinstance(comp, Point):
                d = utils.distance(rp, comp.location)
                if d < best_d:
                    best_d = d
                    best_i = i
        return best_i

    def _rune_rope_escape_jump_left(self):
        """Hold left and jump once (e.g. unstuck from rope) using this class's jump binding."""
        mod = getattr(self.command_book, 'module', None)
        jump_key = getattr(getattr(mod, 'Key', None), 'JUMP', 'space') if mod else 'space'
        key_down('left')
        time.sleep(0.05)
        press(jump_key, 1, down_time=0.08, up_time=0.12)
        key_up('left')
        time.sleep(0.25)

    def _rune_align_until_stable(self):
        """
        Move/adjust until minimap position is within tolerance of the rune for several
        consecutive checks. Handles rope stuck via jump+left.
        """
        rune_align_tol = 0.015      # was 0.04: the rune has to be right under the character
        max_align_attempts = 80     # checks are quick now (about every 0.1 s), so there are more of them
        align_verify_need = 3
        align_verify_sleep = 0.06   # looks again about 16 times a second (the position updates about 40 times)
        move = self.command_book['move']
        adjust = self.command_book['adjust']
        move(*self.rune_pos).execute()
        time.sleep(align_verify_sleep)
        align_attempt = 0
        consecutive_in_tol = 0
        stuck_pos_eps = 0.004
        stuck_same_need = 24        # about 2 seconds without any movement
        prev_align_pos = None
        stuck_same_count = 0
        while align_attempt < max_align_attempts:
            if not config.enabled:
                return      # Stopped with the Start/stop key: do not keep adjusting
            px, py = config.player_pos
            rx, ry = self.rune_pos
            # Height has a dead band (the dot and the rune marker never sit on exactly the same row): the same
            # one the command book uses, so a character standing on the right platform is never sent up or down.
            in_tol = abs(px - rx) <= rune_align_tol and -0.06 <= (ry - py) <= 0.09
            if align_attempt % 8 == 0 or in_tol:
                print(
                    f"[rune align] attempt {align_attempt + 1}/{max_align_attempts} "
                    f"player=({px:.4f},{py:.4f}) rune=({rx:.4f},{ry:.4f})"
                )
            if not in_tol:
                if prev_align_pos is not None:
                    if (abs(px - prev_align_pos[0]) <= stuck_pos_eps
                            and abs(py - prev_align_pos[1]) <= stuck_pos_eps):
                        stuck_same_count += 1
                    else:
                        stuck_same_count = 0
                prev_align_pos = (px, py)
                if stuck_same_count >= stuck_same_need:
                    print(
                        f"[rune align] no movement {stuck_same_need}x "
                        f"(eps={stuck_pos_eps}), jump+left to escape rope"
                    )
                    self._rune_rope_escape_jump_left()
                    stuck_same_count = 0
                    prev_align_pos = None
                    consecutive_in_tol = 0
                    time.sleep(align_verify_sleep)
                    align_attempt += 1
                    continue
            else:
                stuck_same_count = 0
                prev_align_pos = None
            if in_tol:
                consecutive_in_tol += 1
                print(
                    f"[rune align] within tol={rune_align_tol} "
                    f"verify {consecutive_in_tol}/{align_verify_need}"
                )
                if consecutive_in_tol >= align_verify_need:
                    print(
                        f"[rune align] stable after {align_verify_need} verifies "
                        f"(loop attempt {align_attempt + 1})"
                    )
                    break
                time.sleep(align_verify_sleep)
            else:
                if consecutive_in_tol:
                    print("[rune align] left tolerance, resetting verify count")
                consecutive_in_tol = 0
                adjust(*self.rune_pos).execute()
                time.sleep(align_verify_sleep)
            align_attempt += 1
        else:
            print(f"[rune align] hit max attempts ({max_align_attempts}), proceeding to interact")

    def _rune_try_climb_off_ladder_after_align(self):
        """
        Second-tier escape: if we verified near the rune but were on a ladder, holding up
        will move the minimap position. Hold up until position stops changing, then caller
        should re-align and re-verify.
        """
        stuck_pos_eps = 0.004
        hold_initial = 1.0
        stable_sleep = 0.15
        stable_need = 3
        max_extra_hold = 12.0

        def _moved(a, b):
            return max(abs(a[0] - b[0]), abs(a[1] - b[1])) > stuck_pos_eps

        p0 = config.player_pos
        key_down('up')
        try:
            time.sleep(hold_initial)
            p1 = config.player_pos
            if not _moved(p0, p1):
                return False
            print("[rune align] up-key moved player; holding up until climb stops")
            prev = p1
            stable = 0
            t0 = time.time()
            while time.time() - t0 < max_extra_hold:
                time.sleep(stable_sleep)
                cur = config.player_pos
                if _moved(prev, cur):
                    stable = 0
                    prev = cur
                else:
                    stable += 1
                    if stable >= stable_need:
                        break
            return True
        finally:
            key_up('up')
            time.sleep(0.2)

    @utils.run_if_enabled
    def _solve_rune(self):
        """Claims the rune. While this runs, the 'a rune appeared: stop what you are doing' interrupt is off,
        so the movement used to reach and line up with the rune is not cut short."""
        self.rune_claiming = True
        try:
            self._claim_rune()
        finally:
            self.rune_claiming = False

    def _claim_rune(self):
        """
        Moves to the position of the rune and solves the arrow-key puzzle.
        Reads the arrows locally from the screen (src/detection/local_solver.py).
        :return:    None
        """
        global attempts
        print("attempt: ", str(attempts))
        self._wait_for_rune_retry()
        self._rune_align_until_stable()
        if not config.enabled:
            return
        if self._rune_try_climb_off_ladder_after_align():
            print("[rune align] re-aligning after ladder climb-off")
            self._rune_align_until_stable()

        config.attack_paused = True         # keep skill keys out of the arrow input
        print('\nSolving rune:')
        solution_found = False
        frame = None
        rune_frame = None
        for i, off in enumerate(RUNE_SWEEP):
            if not config.enabled:
                return
            if i > 0:
                # The last try found no arrows: shift a little along the platform and try again
                self.command_book['adjust'](self.rune_pos[0] + off, self.rune_pos[1]).execute()
            time.sleep(0.15 if i == 0 else 0.4)       # first try: the position was just checked three times
            print(f"[rune] pressing Interact key '{self.config['Interact']}' "
                  f"at player={config.player_pos[0]:.3f},{config.player_pos[1]:.3f} "
                  f"rune={self.rune_pos[0]:.3f},{self.rune_pos[1]:.3f} offset={off:+.3f}")
            press(self.config['Interact'], 1, down_time=0.2)        # Inherited from Configurable
            time.sleep(0.15)
            rune_frame = config.capture.frame
            cooldown = getattr(config, 'rune_cooldown', None)
            if cooldown is not None and cooldown.on_interact(rune_frame):
                # The game says the rune cannot be used yet (the buff icon was not recognised): give up on it
                # for now instead of retrying, and carry on fighting.
                self.rune_active = False
                config.attack_paused = False
                return
            solution, rune_frame = self._wait_for_arrows(rune_frame)

            print(f"Solution {i}: {solution}")
            if solution and len(solution) == 4:
                print(', '.join(solution))
                print(f'Solution found (rune offset {off:+.3f}), entering result')
                for arrow in solution:
                    press(arrow, 1, down_time=0.1)
                    time.sleep(RUNE_ARROW_GAP)
                time.sleep(0.8)
                for _ in range(RUNE_BUFF_POLLS):
                    time.sleep(0.2)
                    if not config.enabled:
                        config.attack_paused = False
                        return
                    frame = config.capture.frame
                    rune_buff = utils.multi_match(frame[:frame.shape[0] // 8, :],
                                                 RUNE_BUFF_TEMPLATE,
                                                 threshold=0.7)
                    if rune_buff:
                        rune_buff_pos = min(rune_buff, key=lambda p: p[0])
                        target = (
                            round(rune_buff_pos[0] + config.capture.window['left']),
                            round(rune_buff_pos[1] + config.capture.window['top'])
                        )
                        click(target, button='right')
                        attempts = 0
                        solution_found = True
                        config.runes_solved = getattr(config, 'runes_solved', 0) + 1
                        break                       # counted once, the buff is clicked once
                if not solution_found:
                    # The arrows were entered but the rune buff never showed up: the answer was wrong.
                    # The game makes you wait 3 seconds before the next try.
                    self._rune_retry_at = time.time() + RUNE_RETRY_WAIT
                    print(f'[rune] the answer was wrong - waiting {RUNE_RETRY_WAIT:.0f}s before the next try')
                self.rune_active = False
                break
        config.attack_paused = False
        if not solution_found:
            config.runes_failed = getattr(config, 'runes_failed', 0) + 1
        if not solution_found and frame is not None:
            self._save_failed_detection(frame)
        if not solution_found and rune_frame is not None:
            self._save_failed_detection(rune_frame)
            # Private server: no cash shop round-trip, just give up on this rune attempt
            self.rune_active = False
        attempts += 1
        if attempts > 9:
            self.rune_active = False
        if attempts > 20:
            os.system('taskkill /f /im "MapleStory.exe"')
            os.system(f'taskkill /f /pid {os.getpid()}')

    def _wait_for_arrows(self, frame):
        """After Interact the arrows take a moment to appear (and pulse while they do). Looks at the screen every
        0.1 s for up to RUNE_ARROW_WAIT seconds and only returns an answer once the same four arrows have been seen
        for RUNE_ARROW_SETTLE seconds, so a half-drawn or wrongly read picture is never typed in.
        Returns (arrows or None, the last frame looked at)."""
        deadline = time.time() + RUNE_ARROW_WAIT
        seen, first_seen, said = None, 0.0, 0
        while config.enabled and time.time() < deadline:
            solution = self.rune_solver.solve(frame)
            now = time.time()
            if solution and len(solution) == 4:
                if solution == seen:
                    if now - first_seen >= RUNE_ARROW_SETTLE:
                        return solution, frame
                else:
                    seen, first_seen = solution, now
                    if said < 3:
                        said += 1
                        print(f'[rune] arrows on screen: {", ".join(solution)} (checking they stay the same)')
            else:
                seen = None
            time.sleep(0.1)
            frame = config.capture.frame
        return None, frame

    def _wait_for_rune_retry(self):
        """After a wrong answer the game blocks the rune for RUNE_RETRY_WAIT seconds; wait that out first."""
        wait_until = getattr(self, '_rune_retry_at', 0.0)
        while config.enabled and time.time() < wait_until:
            time.sleep(0.1)

    def _get_next_failed_image_number(self):
        """
        Return the next sequential number for failed detection images.
        Scans existing image_1.png, image_2.png, ... so numbering persists across restarts.
        """
        os.makedirs(FAILED_DETECTIONS_FOLDER, exist_ok=True)
        max_num = 0
        for name in os.listdir(FAILED_DETECTIONS_FOLDER):
            m = re.match(r'image_(\d+)\.png', name, re.IGNORECASE)
            if m:
                max_num = max(max_num, int(m.group(1)))
        return max_num + 1

    def _save_failed_detection(self, frame):
        """Save the full frame to failed_detections/image_N.png when rune detection fails."""
        try:
            os.makedirs(FAILED_DETECTIONS_FOLDER, exist_ok=True)
            next_num = self._get_next_failed_image_number()
            failed_image_path = os.path.join(FAILED_DETECTIONS_FOLDER, f'image_{next_num}.png')
            if frame.ndim == 3 and frame.shape[2] == 4:
                rgb = frame[..., :3][..., ::-1].copy()
            else:
                rgb = frame[..., ::-1].copy()
            Image.fromarray(rgb).save(failed_image_path)
            print(f"Saved failed detection to {failed_image_path}")
        except Exception as e:
            print(f"Error saving failed detection: {e}")

    def load_commands(self, file):
        try:
            self.command_book = CommandBook(file)
            config.gui.settings.update_class_bindings()
        except ValueError:
            pass    # TODO: UI warning popup, say check cmd for errors

