"""Creates a desktop shortcut that can run MapleAI from anywhere."""

import os
import sys
import ctypes
import argparse
import win32com.client as client


MAX_DEPTH = 1       # Run at most MAX_DEPTH additional times


def run_as_admin():
    if args.depth < MAX_DEPTH:
        print('\n[!] Insufficient privileges, re-running as administrator')
        ctypes.windll.shell32.ShellExecuteW(
            None,
            'runas',
            sys.executable,
            ' '.join(sys.argv + [f'--depth {args.depth + 1}']),
            None,
            1
        )
        print(' ~  Finished setting up MapleAI')
    exit(0)


def create_desktop_shortcut():
    """Creates and saves a desktop shortcut using absolute paths"""
    print('\n[~] Creating desktop shortcut for MapleAI:')
    cwd = os.getcwd()

    shell = client.Dispatch('WScript.Shell')
    shortcut_path = os.path.join(shell.SpecialFolders('Desktop'), 'MapleAI.lnk')
    shortcut = shell.CreateShortCut(shortcut_path)
    if args.stay:
        # old behaviour: a command window that stays open, handy when something needs debugging
        shortcut.Targetpath = os.path.join(os.environ['WINDIR'], 'System32', 'cmd.exe')
        shortcut.Arguments = '/k' + f' \"cd /d {cwd} & python main.py\"'
        print(" -  Leaving command prompt open after program finishes")
    else:
        # no command window at all: the window's Activity log shows everything, and mapleai.log keeps a copy
        pythonw = os.path.join(os.path.dirname(sys.executable), 'pythonw.exe')
        if not os.path.isfile(pythonw):
            pythonw = sys.executable
        shortcut.Targetpath = pythonw
        shortcut.Arguments = 'main.py'
        print(" -  No command window (output goes to the Activity log and mapleai.log)")
    shortcut.WorkingDirectory = cwd
    shortcut.IconLocation = os.path.join(cwd, 'assets', 'mapleai.ico')
    try:
        shortcut.save()
    except:
        run_as_admin()

    # Enable "run as administrator"
    with open(shortcut_path, 'rb') as lnk:
        arr = bytearray(lnk.read())

    arr[0x15] = arr[0x15] | 0x20        # Set the 6th bit of 21st byte to 1

    with open(shortcut_path, 'wb') as lnk:
        lnk.write(arr)
        print(' -  Enabled the "Run as Administrator" option')
    print(' ~  Successfully created MapleAI shortcut')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--depth', type=int, default=0)
    parser.add_argument('--stay', action='store_true')
    args = parser.parse_args()

    create_desktop_shortcut()
