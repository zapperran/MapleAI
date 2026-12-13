import sys
import time
import numpy as np

REGION = (0, 0, 260, 110)
RUNS = 300


def report(name, times, frames=None):
    t = np.array(times) * 1000
    line = f'{name:<12} average {t.mean():6.2f} ms   fastest {t.min():6.2f}   slowest {t.max():6.2f}   -> {1000 / t.mean():5.0f} reads/s'
    if frames is not None:
        changed = sum(1 for a, b in zip(frames, frames[1:]) if not np.array_equal(a, b))
        line += f'   (picture changed {changed} of {len(frames) - 1} times)'
    print(line)


def bench(name, grab):
    try:
        for _ in range(10):
            grab()
        times, frames = [], []
        for _ in range(RUNS):
            t0 = time.perf_counter()
            img = grab()
            times.append(time.perf_counter() - t0)
            if img is not None:
                frames.append(np.asarray(img))
            time.sleep(0.005)
        report(name, times, frames)
    except Exception as e:
        print(f'{name:<12} could not run: {type(e).__name__}: {e}')


def main():
    print(f'Python {sys.version.split()[0]}; reading a {REGION[2] - REGION[0]}x{REGION[3] - REGION[1]} piece of the screen, {RUNS} times each\n')
    try:
        import mss
        sct = mss.mss()
        box = {'left': REGION[0], 'top': REGION[1], 'width': REGION[2] - REGION[0], 'height': REGION[3] - REGION[1]}
        bench('mss (now)', lambda: np.frombuffer(sct.grab(box).raw, dtype=np.uint8))
    except Exception as e:
        print(f'mss could not run: {e}')
    for lib in ('dxcam', 'bettercam'):
        try:
            mod = __import__(lib)
            cam = mod.create(output_idx=0, output_color='BGRA')
            bench(lib, lambda: cam.grab(region=REGION, new_frame_only=False))
            try:
                cam.release()
            except Exception:
                pass
        except ImportError:
            print(f'{lib:<12} not installed')
        except Exception as e:
            print(f'{lib:<12} could not run: {type(e).__name__}: {e}')
    print('\nSend me these lines.')


main()
