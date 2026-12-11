import argparse
import glob
import json
import os
import time
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from evalcommon import ensure_dirs, ask, countdown, FIGS
from sensors import LightThrottle

HEIGHTS = [2, 5, 10, 20, 30]
HOLD = 3.0
NAME = "light"


def find_port():
    from main import find_port as fp
    return fp()


def grab(esp, seconds):
    esp.read()
    time.sleep(seconds)
    _, rows = esp.read()
    return [r[5] for r in rows]


def collect(args):
    from sensors import Esp32
    d = ensure_dirs(NAME)
    port = args.port or find_port()
    if not port:
        raise SystemExit("ESP32 not found. Plug it in or pass --port")
    esp = Esp32(port)
    time.sleep(1)
    for cond in args.conditions:
        ask(f"LIGHTING '{cond}': set the room lighting for this condition. "
            "First it records the room light with NO hand, so keep your hand away")
        countdown(doing="hand AWAY from the sensor (5 s)")
        out = {"condition": cond, "no_hand": grab(esp, 5.0), "heights": {}}
        print(f"    no-hand mean reading {np.mean(out['no_hand']):.0f}")
        for h in HEIGHTS:
            ask(f"[{cond}] hold your flat palm {h} cm above the photoresistor (use a ruler) and keep it still")
            countdown(2, doing=f"hand {h} cm above the sensor, hold still (3 s)")
            vals = grab(esp, HOLD)
            out["heights"][str(h)] = vals
            print(f"    {h} cm: mean {np.mean(vals):.0f}, std {np.std(vals):.1f}")
        json.dump(out, open(os.path.join(d, f"calib_{cond}.json"), "w"))
    ask("ADAPTATION TEST (60 s): keep the hand away. At about 15 s, switch a lamp OFF (or ON). "
        "At about 35 s, hold your hand 5 cm above the sensor for 5 s, then remove it")
    countdown(doing="hand AWAY, follow the timer below")
    esp.read()
    t0 = time.time()
    rows = []
    while time.time() - t0 < 60:
        time.sleep(0.5)
        _, r = esp.read()
        rows += r
        print(f"\r    {time.time() - t0:4.0f} s", end="", flush=True)
    print()
    json.dump({"t": [r[0] - rows[0][0] for r in rows], "ldr": [r[5] for r in rows]},
              open(os.path.join(d, "adaptation.json"), "w"))
    print("saved to", d)


def analyze(args):
    d = ensure_dirs(NAME)
    files = sorted(glob.glob(os.path.join(d, "calib_*.json")))
    if not files:
        raise SystemExit("no calibration data yet")
    fig, ax = plt.subplots(1, 2, figsize=(11, 4.5))
    lines = ["condition  height_cm  raw_mean  raw_std  shadow  shadow_std"]
    all_h, all_s = [], []
    for f in files:
        c = json.load(open(f))
        base = np.mean(c["no_hand"])
        hs = np.array(sorted(int(h) for h in c["heights"]))
        m = np.array([np.mean(c["heights"][str(h)]) for h in hs])
        s = np.array([np.std(c["heights"][str(h)]) for h in hs])
        sh = 1 - m / base
        ax[0].errorbar(hs, m, yerr=s, marker="o", capsize=3, label=f"{c['condition']} (no hand {base:.0f})")
        ax[1].errorbar(hs, sh, yerr=s / base, marker="o", capsize=3, label=c["condition"])
        all_h += list(hs)
        all_s += list(sh)
        for h, a, b, x in zip(hs, m, s, sh):
            lines.append(f"{c['condition']:<10} {h:>9} {a:>9.0f} {b:>8.1f} {x:>7.3f} {b / base:>10.4f}")
    ax[0].set_xlabel("hand height (cm)")
    ax[0].set_ylabel("ADC reading")
    ax[0].set_title("Raw reading")
    ax[1].set_xlabel("hand height (cm)")
    ax[1].set_ylabel("shadow fraction (1 - reading / no-hand reading)")
    ax[1].set_title("Normalized by room light level")
    for a in ax:
        a.grid(alpha=0.3)
        a.legend(fontsize=8)
    lt = LightThrottle()
    hh = np.linspace(min(all_h), max(all_h), 100)
    order = np.argsort(all_h)
    fit = np.polyfit(np.log(np.array(all_h)[order]), np.array(all_s)[order], 1)
    ax[1].plot(hh, np.polyval(fit, np.log(hh)), "k--", lw=1, label="fit: a ln(h) + b")
    ax[1].axhline(lt.on_thresh, color="r", ls=":", lw=1)
    ax[1].legend(fontsize=8)
    pred = np.polyval(fit, np.log(np.array(all_h)))
    rmse = np.sqrt(np.mean((pred - np.array(all_s)) ** 2))
    lines.append(f"\nfit shadow = {fit[0]:.4f} ln(h_cm) + {fit[1]:.4f}, RMSE {rmse:.4f}")
    lines.append(f"speed=0 above about {np.exp((lt.on_thresh - fit[1]) / fit[0]):.1f} cm, "
                 f"full speed below about {np.exp((lt.full_shadow - fit[1]) / fit[0]):.1f} cm")
    fig.tight_layout()
    fig.savefig(os.path.join(FIGS, "light_calibration.png"), dpi=150)

    ap = os.path.join(d, "adaptation.json")
    if os.path.exists(ap):
        a = json.load(open(ap))
        t = np.array(a["t"])
        raw = np.array(a["ldr"])
        lt = LightThrottle()
        base, spd = [], []
        lt_fixed = None
        spd_fixed = []
        for r in raw:
            spd.append(lt.update(r))
            base.append(lt.baseline)
            if lt_fixed is None:
                lt_fixed = r
            sf = max(0.0, 1 - r / lt_fixed)
            spd_fixed.append(np.clip((sf - lt.on_thresh) / (lt.full_shadow - lt.on_thresh), 0, 1))
        fig, ax = plt.subplots(2, 1, figsize=(10, 6), sharex=True)
        ax[0].plot(t, raw, lw=0.8, label="reading")
        ax[0].plot(t, base, lw=1.5, label="adaptive room-light estimate")
        ax[0].set_ylabel("ADC reading")
        ax[0].legend(fontsize=8)
        ax[1].plot(t, spd_fixed, lw=1, label="fixed calibration")
        ax[1].plot(t, spd, lw=1.5, label="adaptive")
        ax[1].set_ylabel("speed command")
        ax[1].set_xlabel("time (s)")
        ax[1].legend(fontsize=8)
        for x in ax:
            x.grid(alpha=0.3)
        fig.tight_layout()
        fig.savefig(os.path.join(FIGS, "light_adaptation.png"), dpi=150)
        dts = np.diff(t)
        lines.append(f"\nsample interval median {1000 * np.median(dts):.1f} ms")
    txt = "\n".join(lines)
    print(txt)
    open(os.path.join(FIGS, "light_summary.txt"), "w").write(txt + "\n")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--port")
    ap.add_argument("--conditions", nargs="+", default=["bright", "dim"])
    ap.add_argument("--analyze-only", action="store_true")
    a = ap.parse_args()
    if not a.analyze_only:
        collect(a)
    analyze(a)
