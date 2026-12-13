import cv2
import numpy as np
import tkinter as tk
from PIL import ImageTk, Image, ImageDraw
from src.gui import theme
from src.gui.interfaces import LabelFrame
from src.common import config, settings, utils
from src.routine.components import Point


class Minimap(LabelFrame):
    ZONE_SCALE = 0.6        # the green zone circles are drawn at 60% of the move tolerance (the tolerance itself is unchanged)

    def __init__(self, parent, **kwargs):
        super().__init__(parent, 'Minimap', **kwargs)

        self.FULL_SIZE = (820, 330)
        self.COMPACT_SIZE = (560, 240)
        self.WIDTH, self.HEIGHT = self.FULL_SIZE
        self.canvas = tk.Canvas(self, bg=theme.CARD,
                                width=self.WIDTH, height=self.HEIGHT,
                                borderwidth=0, highlightthickness=0)
        self.canvas.pack(expand=True)
        self._map_size = None
        self._shown_name = ''                            # the map name now in the panel's title
        self._map_alpha = self._map_rgba = self._map_full = None
        self._map_shown = None                           # smoothed player position (see _smooth)
        self.container = None
        # Reuse a single PhotoImage and update with paste() to avoid Tk/PIL memory leak
        # when repeatedly calling canvas.itemconfig(image=...) with new PhotoImages.
        self._photo = None

    def set_compact(self, on):
        """Switches between the full size picture and the smaller one used by the compact window."""
        self.WIDTH, self.HEIGHT = self.COMPACT_SIZE if on else self.FULL_SIZE
        self.canvas.configure(width=self.WIDTH, height=self.HEIGHT)
        # the drawing buffers depend on the size: start them again
        if self.container is not None:
            self.canvas.delete(self.container)
        self.container = None
        self._photo = None
        self._map_size = None
        self._map_full = None

    def _smooth(self, pos):
        """The player's position as drawn: it eases toward the real one, so the one-pixel steps the minimap
        can show do not make the dot and the line jitter. A big jump (new map, teleport) snaps at once."""
        if self._map_shown is None or abs(pos[0] - self._map_shown[0]) + abs(pos[1] - self._map_shown[1]) > 0.12:
            self._map_shown = tuple(pos)
        else:
            self._map_shown = (self._map_shown[0] + (pos[0] - self._map_shown[0]) * 0.5,
                           self._map_shown[1] + (pos[1] - self._map_shown[1]) * 0.5)
        return self._map_shown

    def _decorate(self, img):
        """Extra marks drawn under the player's dot (none here; the Edit page adds the selected point)."""

    def display_minimap(self, data=None):
        """Updates the page with the current minimap (or with DATA, same layout, if given)."""

        name = getattr(config, 'map_name', '') or ''
        if name != self._shown_name:                     # the map's name (read from the game) goes in the panel's title
            self._shown_name = name
            self.set_title(f'Minimap  -  {name}' if name else 'Minimap')

        minimap = data or config.capture.minimap
        if not minimap:
            return

        rune_active = minimap['rune_active']
        rune_pos = minimap['rune_pos']
        path = minimap['path']
        player_pos = minimap['player_pos']

        img = cv2.cvtColor(minimap['minimap'], cv2.COLOR_BGR2RGB)
        height, width, _ = img.shape

        # Resize minimap to fit the Canvas
        ratio = min(self.WIDTH / width, self.HEIGHT / height)
        new_width = int(width * ratio)
        new_height = int(height * ratio)
        if new_height <= 0 or new_width <= 0:
            return
        img = cv2.resize(img, (new_width, new_height), interpolation=cv2.INTER_AREA)
        shown = self._smooth(player_pos)

        # Mark the position of the active rune
        if rune_active:
            cv2.circle(img, utils.convert_to_absolute(rune_pos, img), 4, (128, 0, 128), -1, cv2.LINE_AA)

        # Draw the current path that the program is taking (anti-aliased, starting at the smoothed player)
        if config.enabled and len(path) > 1:
            points = [utils.convert_to_absolute(p, img) for p in path]
            if utils.distance(path[0], player_pos) < 0.02:
                points[0] = utils.convert_to_absolute(shown, img)
            cv2.polylines(img, [np.array(points, np.int32)], False, (0, 255, 255), 2, cv2.LINE_AA)

        # Draw each Point in the routine as a circle
        zone = max(3, round(img.shape[1] * settings.move_tolerance * self.ZONE_SCALE))
        zone_color = (0, 255, 0) if config.enabled else (255, 0, 0)
        for p in config.routine.sequence:
            if isinstance(p, Point):
                cv2.circle(img, utils.convert_to_absolute(p.location, img), zone, zone_color, 1, cv2.LINE_AA)

        self._decorate(img)

        # Display the current Layout
        if config.layout:
            config.layout.draw(img)

        # Draw the player's position on top of everything
        cv2.circle(img, utils.convert_to_absolute(shown, img), 4, (20, 20, 20), -1, cv2.LINE_AA)     # a dark centre on the yellow marker

        # Reuse one PhotoImage and update it with paste(): creating a new one every frame leaks in Tk.
        try:
            if self._map_size != (new_width, new_height):
                scale = 3                          # round the map's own corners (drawn big, shrunk smooth)
                big = Image.new('L', (new_width * scale, new_height * scale), 0)
                ImageDraw.Draw(big).rounded_rectangle((0, 0, new_width * scale - 1, new_height * scale - 1),
                                                      radius=14 * scale, fill=255)
                self._map_alpha = np.asarray(big.resize((new_width, new_height), Image.LANCZOS))
                self._map_rgba = np.empty((new_height, new_width, 4), np.uint8)
                self._map_rgba[..., 3] = self._map_alpha
                self._map_size = (new_width, new_height)
                if self._map_full is None:             # see-through around the map
                    self._map_full = Image.new('RGBA', (self.WIDTH, self.HEIGHT), (0, 0, 0, 0))
                else:
                    self._map_full.paste((0, 0, 0, 0), (0, 0, self.WIDTH, self.HEIGHT))
            self._map_rgba[..., :3] = img              # one array, no per-frame convert / putalpha
            self._map_full.paste(Image.fromarray(self._map_rgba, 'RGBA'),
                             ((self.WIDTH - new_width) // 2, (self.HEIGHT - new_height) // 2))

            if self._photo is None:
                self._photo = ImageTk.PhotoImage(image=self._map_full)
                self.container = self.canvas.create_image(
                    self.WIDTH // 2, self.HEIGHT // 2, image=self._photo, anchor=tk.CENTER
                )
            else:
                self._photo.paste(self._map_full)
        except MemoryError:
            # If allocation fails, skip this frame update (next frame will retry).
            pass
