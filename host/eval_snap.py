import argparse
import warnings
warnings.filterwarnings("ignore")
import json
import os
import threading
import time
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from evalcommon import ensure_dirs, ask, countdown, record, save_wav, load_wav, speech_wav, play, FIGS, FS
from sensors import SnapDetector

NAME = "snap"
N_SNAPS = 30
GAP = 2.5
BLOCK = 256
THRESHOLDS = [8, 10, 12, 14, 16, 18, 20, 22, 25, 28, 32]
DEFAULT_DB = 18


def detect(x, ratio_db=DEFAULT_DB):
    s = SnapDetector(FS, ratio_db=ratio_db)
    return [(i + BLOCK) / FS for i in range(0, len(x) - BLOCK, BLOCK) if s.update(x[i:i + BLOCK])]


def collect(args):
    d = ensure_dirs(NAME)
    meta = {}
    dur = 3 + N_SNAPS * GAP + 2
    ask(f"SNAPS: snap your fingers once each time 'SNAP' appears ({N_SNAPS} times, about {dur:.0f} s). "
        "Sit where you normally would when driving the robot")
    countdown()
    prompts = []
    t0 = time.time()

    def prompter():
        time.sleep(3)
        for i in range(N_SNAPS):
            prompts.append(time.time() - t0)
            print(f"    SNAP  ({i + 1}/{N_SNAPS})", flush=True)
            time.sleep(GAP)

    th = threading.Thread(target=prompter)
    th.start()
    x = record(dur, args.mic)
    th.join()
    save_wav(os.path.join(d, "snaps.wav"), x)
    meta["prompts"] = prompts
    print(f"    detected {len(detect(x))} snaps")

    noise = speech_wav(os.path.join(d, "speech_noise.wav"))
    ask("SPEECH (60 s): stay quiet while recorded speech plays from the laptop")
    bg = play(noise, args.noise_volume)
    x = record(60, args.mic)
    bg.terminate()
    save_wav(os.path.join(d, "fa_speech.wav"), x)
    print(f"    false alarms: {len(detect(x))}")

    ask("MUSIC (60 s): start a song on your laptop or phone at normal listening volume, then press Enter")
    x = record(60, args.mic)
    save_wav(os.path.join(d, "fa_music.wav"), x)
    print(f"    false alarms: {len(detect(x))}  (you can stop the music now)")

    ask("EVERYDAY SOUNDS (60 s): talk out loud, type on the keyboard, set a cup down, move your chair. "
        "Do NOT snap or clap")
    x = record(60, args.mic)
    save_wav(os.path.join(d, "fa_everyday.wav"), x)
    print(f"    false alarms: {len(detect(x))}")

    ask("CLAPS (optional, 20 s): clap about 10 times to see whether claps are confused with snaps")
    x = record(20, args.mic)
    save_wav(os.path.join(d, "fa_claps.wav"), x)
    print(f"    triggers from claps: {len(detect(x))}")
    json.dump(meta, open(os.path.join(d, "meta.json"), "w"))
    print("saved to", d)


def score_snaps(hits, prompts):
    matched = set()
    lat = []
    for p in prompts:
        c = [h for h in hits if p - 0.3 <= h <= p + 1.5 and h not in matched]
        if c:
            matched.add(c[0])
            lat.append(c[0] - p)
    extra = len([h for h in hits if h not in matched])
    return len(lat), extra, lat


def analyze(args):
    d = ensure_dirs(NAME)
    mp = os.path.join(d, "meta.json")
    if not os.path.exists(mp):
        raise SystemExit("no snap data yet")
    prompts = json.load(open(mp))["prompts"]
    _, xs = load_wav(os.path.join(d, "snaps.wav"))
    fa = {}
    for k in ("speech", "music", "everyday", "claps"):
        p = os.path.join(d, f"fa_{k}.wav")
        if os.path.exists(p):
            fa[k] = load_wav(p)[1]
    det, far = [], {k: [] for k in fa}
    lines = ["threshold_dB  detected_%  extra_in_snap_run  " + "  ".join(f"{k}_per_min" for k in fa)]
    for th in THRESHOLDS:
        n, extra, _ = score_snaps(detect(xs, th), prompts)
        det.append(100 * n / len(prompts))
        row = f"{th:>12} {det[-1]:>11.0f} {extra:>18}"
        for k, x in fa.items():
            r = len(detect(x, th)) / (len(x) / FS / 60)
            far[k].append(r)
            row += f" {r:>13.2f}"
        lines.append(row)
    n, extra, lat = score_snaps(detect(xs), prompts)
    lines.append(f"\ndefault threshold {DEFAULT_DB} dB: {n}/{len(prompts)} snaps detected, {extra} extra triggers")

    fig, ax = plt.subplots(1, 2, figsize=(11, 4.5))
    for k, mk in zip(far, "osd^"):
        ax[0].plot(far[k], det, mk + "-", label=k)
    ax[0].set_xlabel("false alarms per minute")
    ax[0].set_ylabel("snaps detected (%)")
    ax[0].set_title("Detection vs false alarms (each point is a threshold)")
    ax[0].legend(fontsize=8)
    ax[0].grid(alpha=0.3)
    t = np.arange(len(xs)) / FS
    ax[1].plot(t, xs, lw=0.4, color="0.5")
    for p in prompts:
        ax[1].axvline(p, color="C0", lw=0.6, alpha=0.5)
    for h in detect(xs):
        ax[1].axvline(h, color="C3", lw=1)
    ax[1].set_xlabel("time (s)")
    ax[1].set_ylabel("microphone signal")
    ax[1].set_title("Snap run: prompts (blue) and detections (red)")
    fig.tight_layout()
    fig.savefig(os.path.join(FIGS, "snap_detection.png"), dpi=150)
    txt = "\n".join(lines)
    print(txt)
    open(os.path.join(FIGS, "snap_summary.txt"), "w").write(txt + "\n")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--mic", help="input device name or index, e.g. Yeti")
    ap.add_argument("--noise-volume", type=float, default=0.5)
    ap.add_argument("--analyze-only", action="store_true")
    a = ap.parse_args()
    if not a.analyze_only:
        collect(a)
    analyze(a)
