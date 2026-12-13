# MapleAI

MapleAI is a Windows program that plays MapleStory on private servers. It reads the game screen, finds your
character on the minimap, and plays by pressing keys, following a route of points that you set for each map.

> It only presses keys and reads pixels; it never touches the game's memory. Whether a server allows automation is
> up to that server. Use it at your own risk.

## Screenshots

All of these use the Gameboy theme (System > Theme); there are 60 to choose from.

**Bosses themes (System > Theme):** twelve themes with their own shapes, textures and animated effects.

![Bosses themes](docs/screenshots/boss_themes.png)

**View (Gameboy theme):** the live minimap, the Live panel, the Activity Log and the attack speed presets.

![View tab, Gameboy theme](docs/screenshots/view.png)

**Routing (Gameboy theme):** the minimap with its zones, the routine and the recorded positions.

![Routing tab, Gameboy theme](docs/screenshots/edit.png)

**Profits (Gameboy theme):** the live minimap, the current run with its running average and the Past Runs button.

![Profits tab, Gameboy theme](docs/screenshots/profits.png)

**Past Runs (Gameboy theme):** every saved run with its own gain and its per-hour rate, its map, a map filter, and the average and the total for the map you pick.

![Past Runs window, Gameboy theme](docs/screenshots/past_runs.png)

**Settings (Gameboy theme):** the skills table, controls, item buffs, pets and the Safety card.

![Settings tab, Gameboy theme](docs/screenshots/settings.png)

**Chain order (Gameboy theme):** the order of the chain skills, how often each is used and which skills each follows.

![Chain order window, Gameboy theme](docs/screenshots/chain_order.png)

**Theme picker (System > Theme):** the categories, the themes in each, and a preview of the one under the mouse.

![Theme picker, Gameboy theme](docs/screenshots/theme_picker.png)

**MapleAI on GitHub (System > Update):** keeps this folder in step with your repo.

![MapleAI on GitHub window, Gameboy theme](docs/screenshots/github.png)

## What it does

- **Follows a route.** You place points on the minimap. At each point MapleAI fights, then heads for the next one.
  The visiting order is shuffled each round, so it doesn't just ping-pong between the same two spots. Each platform
  gets a stay time that follows its size (about 8 to 11 seconds for a full floor); within it the character sweeps from
  zone to zone, and walks only for runes and exact positioning.
- **Knows the map.** MapleAI recognises the map from its minimap (and from the map's name when the minimap shows it),
  and places the zones on the map's real platforms, taken from the map data that comes with it (`assets/mapdata`: the
  platforms and minimap picture of each map). A map it doesn't know is read from the minimap picture instead. The map's
  name is shown in the Minimap title, in the activity log and in **Past Runs**. When the map changes, the zones are
  cleared and placed again for the new map. **File > New Routine** (or its key) drops points you saved by hand for a map and uses the
  map data again.
- **Fights with chains.** A background loop presses your main attack skills back to back while you travel and fight,
  also while walking, dropping, rising and in the air, and your cooldown skills are cast as soon as they are ready.
  Skills that need the ground wait until the character lands. **Settings > Skills > Chain order** sets the order of
  the chain, how often each skill is used (Always, Often, Sometimes, Rarely) and which skills each one can follow. Key presses are throttled, with random hold and gap
  times and a hard limit per second (Careful 6, Balanced 7 or Fast 9 presses a second).
- **Moves quickly.** It uses flash jump (a double jump, with Up held to go higher) or, for classes that teleport,
  Teleport. Rope Lift is used when a class has it (it fires with no stop to line up), and flash jump with Up is the fallback.
  Ledges and small hops are not mistaken for platforms, a drop is aimed where the platform you stand on lies above the
  one you want, and Down is not pressed where a drop cannot land on it.
- **Handles runes.** It reads the minimap for a rune, and as soon as one shows up it stops all attacking, walks to
  the rune, lines up with the platform it stands on, presses your Interact key and enters the arrows. The arrow solver runs on your own PC
  from a screenshot. There is no online service and no `.env` file.
- **Works for many classes.** There is a command book for every class on [Grandis Library](https://www.grandislibrary.com/classes),
  with the damaging active skills of each job, including V and HEXA versions. Open **Settings > Skills** to add or
  remove skills, change their keys, cooldowns and roles, or clear a key you don't use.
- **Remembers things.** Your points are saved per map, along with your last command book, your skill
  list and your key bindings. They are all there again the next time you start.
- **Watches for other players.** While it runs, MapleAI looks for other players' dots on the minimap: red for
  strangers, orange for party members and pale blue for guild members (yellow is you, green is an NPC). Each kind
  has its own reaction in Settings > Safety: ignore, warn, pause until they leave, stop, or close the game. All
  three close the game by default, so turn it off or change a reaction if that isn't what you want.
- **Notices a death or a move.** If the revive window shows up (your character died), the map's name changes, a
  light-blue quest NPC shows up on the minimap, or a new NPC marker appears that was not there when you started (your
  character was most likely moved to another map), it reacts the same way: it stops, can end the game, plays the sound and tells you why. Both have their own setting in
  Settings > Safety.
- **Tracks your earnings.** During a run it keeps count of the meso, NX and experience % you gain
  (read from the game screen) and the runes solved and failed. When you stop, a report window shows what the run
  earned and the rate per hour, with the profit numbers shaded from bright green to dark red depending on how the run
  compared with the average of your earlier runs (only the runs on the same map when **Average only runs on this map**
  is ticked on the Profits page). Every run of a minute or longer is saved in
  `.settings/profits.json`, and the **Past Runs** button on the Profits page lists them and can delete the ones you
  pick or the whole history. The report has a **Don't log this run** button for a run you don't want counted, and
  if the Inventory window closes mid-run, MapleAI pauses, records nothing and carries on by itself once it's showing
  again (there is a tick box for this on the Profits page).
- **Ends a run after a set time.** Tick *Maximum run time* in Settings > Safety and set the minutes: when a run lasts
  that long it ends by itself, the game is closed and a message tells you why. Each Start begins a new count.
- **Stays out of the way.** The **activity log popup** (F9) and the **profit popup** (F11) are small windows that
  never take the keyboard from the game. **Hide window** (F10) hides or shows the main window, and **Hide this window
  while running** (Settings > Controls) hides it on Start and shows it again when the run ends (press the profit popup key if you want the numbers
  meanwhile). When
  Safety ends a run it first saves a picture of the whole desktop in `.settings`, so you can see what happened.
- **Plays sounds.** One sound when it starts, another when it stops, another when a rune appears and one when the
  rune cooldown buff shows up. If you start while that cooldown is already running, a short popup says so and the
  next rune is taken automatically as soon as the cooldown ends.

## The window

- **View:** Start/Stop, a live minimap, the character's position, what it is heading for, rune status, uptime and
  runes solved, the attack speed presets, a *Chain skills while moving* tick box and an activity log.
- **Routing:** the routine (points and their commands), an editor for the selected point, a larger minimap, the
  current position and a list of recorded positions. Recording a position can add it to the routine for you.
- **Settings:** the skills table (with the Chain order window), the controls (Start/stop, Record position, Interact,
  Compact mode, New routine, Activity log popup, Hide window, Profit popup) and two switches (*Keep out of
  screenshots*, *Hide this window while running*), item buffs, pets and the Safety reactions with the maximum run time.
- **Profits:** the live minimap with the same picture as the end-of-run report under it, updating while a run is
  going, with the average of the earlier runs on the same map. The **Past Runs** button opens the list of saved runs,
  which you can filter by map (with that map's average), and where you can delete selected runs or all of them. The numbers shrink to fit when the window is small or in compact mode. When you press Start it jumps to this tab and brings the window in front of
  everything (without taking the keyboard from the game); when you press Stop the report appears and the page
  stays where it is. The window is left out of screen captures while a run is going, so it can sit over the game (turn this off with
  *Keep out of screenshots* in Settings > Controls when you want to take pictures of MapleAI).
- **File:** load a command book or a routine, or start a new routine (this also drops the points saved for the map you are on, so the map data places the zones again). **System:** **Update** keeps this folder in sync with your GitHub repo,
  and **Theme** opens the theme picker.
- **Compact mode:** the round button between the menus and the tabs (or its hotkey, F6 by default) shrinks the
  window to just the essentials of each tab and back. The layout follows the window size: drag the edges and it
  switches when the window gets small, and a maximized window always shows the full layout. In compact mode the
  View tab shows the attack speed as three small icons (turtle, dog, rabbit).
- **Themes:** **System > Theme** opens a picker that changes the colors while the program is open. There are 60 in
  seven categories (Crystal warm, Crystal cool, Neon, Bosses, Textured, Retro and Pop). The 12 **Bosses** themes
  (Black Mage, Damien, Malefic Star, Seren, Kalos, Kaling, Limbo, Baldix, Bellona, Malicia, Verus Hilla and Jupiter) each have
  their own button shapes, textures, ornaments and animated effects; the effects can be turned off with the **Theme
  effects** tick box in the theme picker. Many have
  their own material and lettering: carbon fibre, brushed metal, stitched leather, Game Boy, NES, C64, CRT screens,
  comic halftone and more. Resting the mouse on a theme previews it, and **Colorful top buttons** gives each top
  button its own color or one theme-matched color.

## Setting it up

**Requirements**
- Run the game **windowed at 1920 x 1080** (in-game Settings > Graphics > Resolution, Fullscreen Toggle off). That is
  the setup MapleAI was made and tested on. Other resolutions and fullscreen have not been tested and may not be
  recognised, because MapleAI matches pictures taken at that size.
- Keep the **Inventory window** open in the bottom right of the game for the Profits tab (meso and NX are read from it).
- The minimap may be shown with or without the map's name above it; with the name, the map is recognised faster.
- Don't cover the top-left of the game (the minimap) or the top-right (the buff bar) with other windows.


1. **Install:** download the **Install zip** (named like `MapleAI_v1.2.0_Install.zip`) from the
   [latest release](../../releases/latest), unzip it, and double-click **`Install_MapleAI.bat`**. It installs
   Python 3.11 if you don't have it, installs everything MapleAI needs (including the offline text reader used for the
   Profits page) and puts a **MapleAI** shortcut on your desktop that starts it as administrator. You don't need to
   install anything yourself. If you downloaded this folder from GitHub instead, the same file is in it.
2. **Start it** from the **MapleAI** shortcut on your desktop. (It needs administrator rights so that key presses
   reach the game; Windows asks you to confirm.)
3. In MapleStory, make sure the minimap is showing in the top-left of the game and nothing covers it (this includes
   the MapleAI window). It also helps to hide damage numbers, so nothing covers the rune arrows.
   If the game isn't open yet, a small window says MapleAI is waiting for the minimap. Open the game and log into
   a map, and the main window appears by itself. This only happens at start-up, never when you change maps.
4. Pick your class under **Command Book** in the View tab. Then open **Settings > Skills** and give each skill you
   use the same key it has in the game. Skills with no key are never pressed. Set **Interact** to your NPC/Gather
   key. MapleAI can't press Alt, so use a normal key for it.
5. To track earnings, keep the **Inventory** window open in the bottom right of the game, in its usual spot, and leave
   the experience % showing at the bottom of the screen. With the tick box on (the default), **Start** only works while the Inventory window is
   showing, and the run pauses if you close it. Anything that can't be read is shown as "-" in the report.
6. Place your points (see below). Press **Start** (or Insert), with the game window in front.

**Installing by hand instead** (only if you don't want the installer): install **Python 3.11** for Windows (3.10 also works), run
`pip install -r requirements.txt` in this folder, then `python setup.py` once for the desktop shortcut. Or start
MapleAI with `python main.py` from an administrator terminal.

## Placing points

Move your character to a spot, press the **Record position** key (F7 by default) and a point is added at that
spot. Use points on the platforms you want to hunt on, in a loop. Selecting a point in the Routing tab shows its
details and lets you change them. You don't have to place points at all: when you press Start on a map with no saved
points, MapleAI reads the live minimap, finds the platforms and places the points itself (stand on the bottom
level first). It also does this again by itself after a map change. Points you place yourself are saved for that
map (MapleAI recognises a map by how its minimap looks) and are used first when you come back.

## Keeping it up to date

**System > Update > MapleAI on GitHub** shows what has changed here and on GitHub.
- **Refresh** checks again, **Update** downloads newer changes and keeps your edits on top.
- **Push** uploads your changes (class books included). It never uploads `.env`, logs, screenshots or the rest of
  your `resources` folder (routines, layouts, saved keys).
- **Rebuild** makes this folder match GitHub exactly. It erases your edits to tracked files, so it asks first.

## Command books

Each class has a Python file in `resources/command_books`. They are generated from `tools/class_data.py` by
`tools/make_books.py`, and Thunder Breaker's book is written by hand. You can drop your own book into the folder and
it appears in the dropdown. The first lines of each file hold the skills, and the skills table in Settings changes them
without touching the file.

Things to know:
- Every key starts empty (except Jump on space and Teleport on `a`), so set yours before the first run.
- Some cooldowns are estimates. They are marked `# estimate` in the book, and you can change any cooldown in Settings.
- Blaze Wizard, Beast Tamer, Kinesis, Lara, Bishop, Fire/Poison and Ice/Lightning use Teleport. Everyone else uses
  flash jump.

## Known limits

- It does not look for monsters. It fights wherever its route takes it and stays on each platform for a time that
  follows its size, so points on busy platforms matter.
- It can only find the minimap at the top-left of the game, and only while a map is showing (not the login screen).
- Windows only, and the game should be running in a normal window with a fixed size.
- Rune solving is read from the screen, so anything drawn over the four arrows can make it fail. It saves a copy
  of those frames in `failed_detections` so you can look at them.
- If a key press doesn't reach the game, start MapleAI as administrator.

## Folders

- `src/` the program and window code. `assets/` pictures, sounds and fonts. `tools/` the book generator.
- `resources/` command books, routines, layouts and saved keys. `.settings/` saved choices (not uploaded).
