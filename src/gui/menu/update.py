"""The Update menu: keeps this folder in sync with the MapleAI repo on GitHub.

    Refresh  rescans: what you changed here, and whether GitHub has newer changes
    Update   downloads GitHub's newer changes and keeps your own edits on top of them
    Rebuild  makes this folder identical to GitHub (your edits to tracked files are erased)
    Push     uploads your changes to GitHub

The git work lives in plain functions near the top, so it can be tested without a window.
"""

import os
import queue
import threading
import datetime
import tkinter as tk


class _LazyGit:
    """GitPython takes a noticeable moment to load, and it is only needed when System > Update is used."""
    def __getattr__(self, name):
        import git as _git
        return getattr(_git, name)


git = _LazyGit()
from src.common import config
from src.gui import theme
from src.gui.interfaces import MenuBarItem, LabelFrame, Frame
from tkinter.messagebox import askyesno, showinfo, showerror

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
REMOTE, BRANCH = 'origin', 'main'

# Never uploaded: keys, logs and screenshots. Added to .gitignore before every Push.
# The 'resources' folder is yours (routines, layouts, saved keys) so it stays private, except the class books.
IGNORED = ['.env', 'mapleai.log', 'failed_detections/', 'debug_capture_*.png', 'rune_try_*.png',
           'rune_last_sent.png', 'placement_debug.png', 'placement_raw.png', 'map_data/', '__pycache__/', '*.pyc', 'resources/*', '!resources/command_books/']
OBSOLETE = ['resources/']          # an older rule that hid the class books too

NOT_A_REPO = ("This folder isn't linked to a GitHub repo yet.\n\n"
              "In PowerShell, from this folder, run:\n"
              "  git init\n  git add .\n  git commit -m \"MapleAI\"\n  git branch -M main\n"
              "  git remote add origin https://github.com/YOUR_USERNAME/YOUR_REPO.git\n"
              "  git push -u origin main")


# ---- git operations (no window needed) -------------------------------------------------------
def open_repo(root=None):
    """The repo for this folder, or None when it isn't one."""
    try:
        return git.Repo(root or ROOT, search_parent_directories=False)
    except (git.exc.InvalidGitRepositoryError, git.exc.NoSuchPathError):
        return None


def _count(repo, spec):
    return int(repo.git.rev_list('--count', spec).strip() or 0)


def _fetch(repo):
    repo.git.fetch(REMOTE, BRANCH)


def status(repo):
    """What the Refresh button shows: a summary line and the list of local changes."""
    info = {'url': '', 'behind': 0, 'ahead': 0, 'changes': [], 'online': True}
    try:
        info['url'] = repo.remotes[REMOTE].url
    except Exception:
        return dict(info, online=False, note="No remote called '%s'. Link this folder to your GitHub repo first." % REMOTE)
    try:
        _fetch(repo)
        info['behind'] = _count(repo, 'HEAD..%s/%s' % (REMOTE, BRANCH))
        info['ahead'] = _count(repo, '%s/%s..HEAD' % (REMOTE, BRANCH))
    except git.exc.GitCommandError:
        info['online'] = False
    names = {'M': 'modified', 'A': 'added', 'D': 'deleted', 'R': 'renamed', '?': 'new'}
    for line in repo.git.status('--porcelain').splitlines():
        code, path = line[:2].strip(), line[3:]
        info['changes'].append('%s - %s' % (names.get(code[:1], 'changed'), path))
    return info


def regenerate_books(root):
    """Rewrites the generated class books (resources/command_books) from tools/, so books follow the repo. A book
    that is not marked as generated (a community or hand-written one) is never touched."""
    script = os.path.join(root, 'tools', 'make_books.py')
    if not os.path.isfile(script):
        return ''
    try:
        import runpy
        runpy.run_path(script, run_name='make_books_from_update')['main']()
        return ' Class books regenerated.'
    except Exception as e:                                    # never let this break an update
        return " (Couldn't regenerate the class books: %s)" % e


def update(repo):
    """Download GitHub's newer changes and put the user's own edits back on top."""
    _fetch(repo)
    behind = _count(repo, 'HEAD..%s/%s' % (REMOTE, BRANCH))
    if behind == 0:
        return 'Already up to date.'
    try:
        repo.git.pull('--rebase', '--autostash', REMOTE, BRANCH)
    except git.exc.GitCommandError as e:
        try:
            repo.git.rebase('--abort')
        except git.exc.GitCommandError:
            pass
        raise RuntimeError("Couldn't merge GitHub's changes with yours automatically, so nothing was changed.\n"
                           "Use Rebuild to take GitHub's version (this erases your edits), or push your "
                           "changes first.\n\n" + str(e.stderr or e).strip()[-400:])
    note = regenerate_books(repo.working_tree_dir)
    return 'Updated (%d new change%s from GitHub).%s Restart MapleAI to use them.' % (
        behind, '' if behind == 1 else 's', note)


def rebuild(repo):
    """Make every tracked file identical to GitHub. Untracked files (logs, screenshots) are left alone."""
    _fetch(repo)
    repo.git.reset('--hard', '%s/%s' % (REMOTE, BRANCH))
    return 'Rebuilt: this folder now matches GitHub.%s Restart MapleAI to use it.' % regenerate_books(repo.working_tree_dir)


def _ensure_ignored(root):
    path = os.path.join(root, '.gitignore')
    have = open(path).read().splitlines() if os.path.isfile(path) else []
    if any(line.strip() in OBSOLETE for line in have):
        have = [line for line in have if line.strip() not in OBSOLETE]
        with open(path, 'w') as f:
            f.write('\n'.join(have) + '\n')
    missing = [p for p in IGNORED if p not in have]
    if missing:
        with open(path, 'a') as f:
            f.write(('\n' if have and have[-1] else '') + '\n'.join(missing) + '\n')


def push(repo, root=None):
    """Commit everything that changed (except the ignored files) and upload it."""
    if os.path.isdir(os.path.join(root or ROOT, 'resources', '.git')):
        raise RuntimeError("The 'resources' folder is still its own Git repo, so Git can't upload the class books in it.\n\n"
                           "Close MapleAI, run  python tools/remove_unused.py  once, and then press Push again.")
    _ensure_ignored(root or ROOT)
    _fetch(repo)
    if _count(repo, 'HEAD..%s/%s' % (REMOTE, BRANCH)) > 0:
        raise RuntimeError('GitHub has newer changes than this folder. Press Update first, then Push.')
    repo.git.add('-A')
    if repo.git.diff('--cached', '--name-only').strip():
        stamp = datetime.datetime.now().strftime('%Y-%m-%d %H:%M')
        repo.git.commit('-m', 'MapleAI update ' + stamp)
    if _count(repo, '%s/%s..HEAD' % (REMOTE, BRANCH)) == 0:
        return 'Nothing to push: GitHub already has everything.'
    n = _count(repo, '%s/%s..HEAD' % (REMOTE, BRANCH))
    with repo.git.custom_environment(GIT_TERMINAL_PROMPT='0'):       # fail instead of waiting for a prompt
        repo.git.push(REMOTE, BRANCH)
    return 'Pushed %d commit%s to GitHub.' % (n, '' if n == 1 else 's')


# ---- the menu and the window ----------------------------------------------------------------
class Update(MenuBarItem):
    def __init__(self, parent, **kwargs):
        super().__init__(parent, 'Update', **kwargs)
        self.add_command(label='MapleAI on GitHub...', command=lambda: UpdatePrompt(config.gui.root))


class UpdatePrompt(tk.Toplevel):
    RESOLUTION = '640x470'

    def __init__(self, parent, **kwargs):
        super().__init__(parent, **kwargs)
        self.repo = open_repo()
        self.jobs = queue.Queue()
        self.busy = False

        self.title('MapleAI on GitHub')
        self.configure(bg=theme.BG)
        try:
            self.iconphoto(False, tk.PhotoImage(file='assets/icon.png'))
        except Exception:
            pass
        self.geometry(UpdatePrompt.RESOLUTION)
        self.resizable(False, False)
        self.transient(parent)
        self.grab_set()
        self.after(60, lambda: theme._dark_title_bar(self))

        self.columnconfigure(0, weight=1)
        self.rowconfigure(0, weight=1)

        self.summary = tk.StringVar(value='Checking GitHub...')
        self.list_var = tk.StringVar(value=[])

        card = LabelFrame(self, 'MapleAI on GitHub')
        card.grid(row=0, column=0, sticky=tk.NSEW, padx=14, pady=(14, 6))
        card.columnconfigure(0, weight=1)
        card.rowconfigure(1, weight=1)
        tk.Label(card, textvariable=self.summary, bg=theme.CARD, fg=theme.TEXT, anchor='w', justify=tk.LEFT,
                 wraplength=440, font=theme.bold_font(9)).grid(row=0, column=0, sticky=tk.EW, pady=(0, 8))
        box = theme.Well(card, radius=12, pad=6)
        box.grid(row=1, column=0, sticky=tk.NSEW)
        self.listbox = tk.Listbox(box.body, listvariable=self.list_var, exportselection=False, activestyle='none',
                                  borderwidth=0, highlightthickness=0)
        self.listbox.pack(fill='both', expand=True)
        self.listbox.bindtags((self.listbox, config.gui.root, 'all'))     # a read-only list

        controls = Frame(card)
        controls.grid(row=0, column=1, rowspan=2, sticky=tk.NS, padx=(14, 0))
        self.buttons = {}
        for text, action, kind in (('Refresh', self._refresh, 'soft'), ('Update', self._update, 'primary'),
                                   ('Push', self._push, 'primary'), ('Rebuild', self._rebuild, 'dark')):
            b = theme.CrystalButton(controls, text, command=action, kind=kind, width=104, height=30, size=10)
            b.pack(side=tk.TOP, pady=5)
            self.buttons[text] = b

        self.message = tk.StringVar()
        tk.Label(self, textvariable=self.message, bg=theme.BG, fg=theme.MUTED, anchor='w', justify=tk.LEFT,
                 wraplength=600, font=theme.bold_font(9)).grid(row=1, column=0, sticky=tk.EW, padx=18, pady=(0, 12))

        self.after(100, self._poll)
        if self.repo is None:
            self.summary.set(NOT_A_REPO)
            self.list_var.set([])
        else:
            self._refresh()

    # -- background work: git can take seconds, so it never runs on the window's own thread
    def _run(self, work, then=None, status='Working...'):
        if self.busy or self.repo is None:
            return
        self.busy = True
        self.message.set(status)

        def job():
            try:
                self.jobs.put((True, work(self.repo), then))
            except Exception as e:
                self.jobs.put((False, e, then))
        threading.Thread(target=job, daemon=True).start()

    def _poll(self):
        try:
            while True:
                ok, value, then = self.jobs.get_nowait()
                self.busy = False
                if ok:
                    then(value) if then else None
                else:
                    self.message.set('')
                    showerror(title='MapleAI on GitHub', message=str(value), parent=self)
                    self._refresh()
        except queue.Empty:
            pass
        if self.winfo_exists():
            self.after(100, self._poll)

    def _refresh(self):
        self._run(status, self._show_status, 'Checking GitHub...')

    def _show_status(self, info):
        self.message.set('')
        if info.get('note'):
            self.summary.set(info['note'])
            return
        url = info['url'].replace('https://github.com/', '').replace('.git', '')
        if not info['online']:
            line = "Couldn't reach GitHub (%s). Showing local changes only." % url
        elif info['behind']:
            line = '%s: GitHub has %d newer change%s. Press Update.' % (url, info['behind'], '' if info['behind'] == 1 else 's')
        elif info['ahead']:
            line = '%s: you have %d change%s GitHub has not seen. Press Push.' % (url, info['ahead'], '' if info['ahead'] == 1 else 's')
        else:
            line = '%s: up to date.' % url
        if info['changes']:
            line += '   (%d file%s changed here)' % (len(info['changes']), '' if len(info['changes']) == 1 else 's')
        self.summary.set(line)
        self.list_var.set(info['changes'] or ['No local changes.'])

    def _stopped(self):
        if config.enabled:
            showinfo(title='MapleAI on GitHub', message='Press Stop first - MapleAI is running.', parent=self)
            return False
        return True

    def _finish(self, text):
        self.message.set(text)
        self._refresh_quiet()

    def _refresh_quiet(self):
        self.busy = False
        self._run(status, self._keep_message_status, self.message.get())

    def _keep_message_status(self, info):
        keep = self.message.get()
        self._show_status(info)
        self.message.set(keep)

    def _update(self):
        if self._stopped():
            self._run(update, self._finish, 'Updating from GitHub...')

    def _push(self):
        if self._stopped():
            self._run(push, self._finish, 'Uploading to GitHub...')

    def _rebuild(self):
        if not self._stopped():
            return
        if not askyesno(title='Rebuild from GitHub',
                        message="Rebuilding makes this folder identical to GitHub. Any changes you made to "
                                "tracked files here (command books, settings, code) are erased. "
                                "Do you wish to proceed?", icon='warning', parent=self):
            return
        self._run(rebuild, self._finish, 'Rebuilding from GitHub...')
