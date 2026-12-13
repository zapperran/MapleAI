import time
import tkinter as tk
import numpy as np

R = (0, 0, 260, 110)
COL = ['#ff0000', '#0000ff']


def right(img, want):
    if img is None:
        return None
    c = np.asarray(img)[55, 130]
    b, r = int(c[0]), int(c[2])
    return (r > 200 and b < 60) if want == 0 else (b > 200 and r < 60)


def test(name, grab, root):
    for rest in (0.0, 0.03):
        ok = none = 0
        t = 0.0
        for i in range(100):
            want = i % 2
            root.configure(bg=COL[want])
            root.update()
            if rest:
                time.sleep(rest)
            t0 = time.perf_counter()
            img = grab()
            t += time.perf_counter() - t0
            res = right(img, want)
            if res is None:
                none += 1
            elif res:
                ok += 1
        print(f'{name:<22} wait {int(rest * 1000):>2} ms after the flash: right color {ok:>3}/100, no picture {none:>3}, read {t * 10:5.2f} ms')


root = tk.Tk()
root.overrideredirect(True)
root.attributes('-topmost', True)
root.geometry('260x110+0+0')
root.update()
time.sleep(0.5)
import mss
sct = mss.mss()
box = {'left': 0, 'top': 0, 'width': 260, 'height': 110}
test('mss (now)', lambda: np.frombuffer(sct.grab(box).raw, dtype=np.uint8).reshape(110, 260, 4), root)
import dxcam
cam = dxcam.create(output_idx=0, output_color='BGRA')
test('dxcam (new frames)', lambda: cam.grab(region=R), root)
test('dxcam (always a pic)', lambda: cam.grab(region=R, new_frame_only=False), root)
root.destroy()
print('Send me these lines.')
