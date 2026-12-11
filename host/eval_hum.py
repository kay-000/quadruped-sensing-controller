import argparse
import warnings
warnings.filterwarnings("ignore")
import glob
import json
import os
import time
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from evalcommon import ensure_dirs, ask, countdown, record, save_wav, load_wav, tone_wav, speech_wav, play, FIGS, FS
from sensors import yin, HumSteer

NAME = "hum"
OFFSETS = [-4, -2, 0, 2, 4]
TRIAL = 5.0
BLOCK = 256
FRAME = 1024
LAG = 5


def offline_pitch(x, fs=FS, frame=2048, hop=256):
    out = []
    for i in range(0, len(x) - frame, hop):
        f = x[i:i + frame]
        p = None
        if np.sqrt(np.mean(f ** 2)) > 0.003:
            p, _ = yin(f, fs, thresh=0.1)
        out.append(p)
    return out


def stream(x, fs=FS, center=180.0):
    h = HumSteer(fs, center_hz=center)
    buf = np.zeros(FRAME)
    t, p, w = [], [], []
    for i in range(0, len(x) - BLOCK, BLOCK):
        buf = np.concatenate((buf[BLOCK:], x[i:i + BLOCK]))
        w.append(h.update(buf))
        p.append(h.pitch)
        t.append((i + BLOCK) / fs)
    return np.array(t), p, np.array(w)


def collect(args):
    d = ensure_dirs(NAME)
    ask("CENTER PITCH: hum one steady, comfortable note for about 3 seconds after GO")
    countdown()
    x = record(4.0, args.mic)
    save_wav(os.path.join(d, "center.wav"), x)
    ps = [p for p in offline_pitch(x) if p]
    if not ps:
        raise SystemExit("no hum detected. Check the mic (--mic Yeti) and hum louder")
    center = float(np.median(ps))
    print(f"    your center pitch is {center:.0f} Hz. Use --center {center:.0f} when running main.py")
    meta = {"center": center, "trials": []}
    noise = speech_wav(os.path.join(d, "speech_noise.wav"))
    for cond in ("quiet", "noise"):
        if cond == "noise":
            ask("NOISE CONDITION: speech will play from the laptop while you hum. Keep the laptop volume where it was")
        for k in OFFSETS:
            f = center * 2 ** (k / 12)
            ref = os.path.join(d, f"ref_{k:+d}.wav")
            tone_wav(ref, f, 1.5)
            ask(f"[{cond}] listen to the reference note ({f:.0f} Hz), then hum it for ~3 s after GO")
            play(ref).wait()
            countdown(2)
            bg = play(noise, args.noise_volume) if cond == "noise" else None
            x = record(TRIAL, args.mic)
            if bg:
                bg.terminate()
            name = f"{cond}_{k:+d}.wav"
            save_wav(os.path.join(d, name), x)
            meta["trials"].append({"file": name, "cond": cond, "offset": k, "target_hz": f})
            ps = [p for p in offline_pitch(x) if p]
            print(f"    measured {np.median(ps):.0f} Hz" if ps else "    no hum detected")
    ask("SILENCE + NOISE ONLY: stay quiet for 5 s while the speech plays (measures false pitch readings)")
    bg = play(noise, args.noise_volume)
    x = record(TRIAL, args.mic)
    bg.terminate()
    save_wav(os.path.join(d, "noise_only.wav"), x)
    json.dump(meta, open(os.path.join(d, "meta.json"), "w"), indent=1)
    print("saved to", d)


def cents(a, b):
    return 1200 * np.log2(a / b)


def onset_latency(x, t, p):
    e = np.array([np.sqrt(np.mean(x[i:i + BLOCK] ** 2)) for i in range(0, len(x) - BLOCK, BLOCK)])
    floor = np.percentile(e, 10)
    on = np.where(e > max(5 * floor, 0.005))[0]
    if len(on) == 0:
        return None
    i0 = on[0]
    got = [i for i in range(i0, len(p)) if p[i] is not None]
    if not got:
        return None
    return t[got[0]] - t[i0] + BLOCK / FS


def analyze(args):
    d = ensure_dirs(NAME)
    mp = os.path.join(d, "meta.json")
    if not os.path.exists(mp):
        raise SystemExit("no hum data yet")
    meta = json.load(open(mp))
    center = meta["center"]
    rows = []
    lines = ["cond   offset  target_hz  hummed_hz  target_err_c  est_vs_ref_c  voiced_%  latency_ms"]
    for tr in meta["trials"]:
        _, x = load_wav(os.path.join(d, tr["file"]))
        t, p, w = stream(x, center=center)
        ref = offline_pitch(x)
        p_al = p[LAG:]
        n = min(len(p_al), len(ref))
        pairs = [(a, b) for a, b in zip(p_al[:n], ref[:n]) if a and b]
        est_err = np.median(np.abs([cents(a, b) for a, b in pairs])) if pairs else np.nan
        vals = [a for a in p if a]
        hummed = np.median(vals) if vals else np.nan
        voiced_ref = sum(1 for r in ref if r)
        voiced = 100 * len(pairs) / voiced_ref if voiced_ref else 0
        lat = onset_latency(x, t, p)
        rows.append({**tr, "hummed": hummed, "est_err": est_err, "voiced": voiced, "lat": lat, "t": t, "p": p, "w": w})
        lines.append(f"{tr['cond']:<6} {tr['offset']:>+6d} {tr['target_hz']:>10.1f} {hummed:>10.1f} "
                     f"{cents(hummed, tr['target_hz']):>13.0f} {est_err:>13.1f} {voiced:>9.0f} "
                     f"{(lat or np.nan) * 1000:>11.0f}")
    for cond in ("quiet", "noise"):
        r = [x for x in rows if x["cond"] == cond]
        if not r:
            continue
        te = np.nanmean([abs(cents(x["hummed"], x["target_hz"])) for x in r])
        ee = np.nanmean([x["est_err"] for x in r])
        lv = [x["lat"] for x in r if x["lat"]]
        la = np.mean(lv) if lv else np.nan
        lines.append(f"\n{cond}: mean |target error| {te:.0f} cents, mean |estimator vs offline| {ee:.1f} cents, "
                     f"mean onset latency {la * 1000:.0f} ms")
    npath = os.path.join(d, "noise_only.wav")
    if os.path.exists(npath):
        _, xn = load_wav(npath)
        _, pn, wn = stream(xn, center=center)
        lines.append(f"noise only: pitch reported in {100 * np.mean([q is not None for q in pn]):.1f}% of frames, "
                     f"nonzero turn in {100 * np.mean(np.abs(wn) > 0):.1f}% of frames")

    fig, ax = plt.subplots(1, 2, figsize=(11, 4.5))
    for cond, mk in (("quiet", "o"), ("noise", "s")):
        r = [x for x in rows if x["cond"] == cond]
        if r:
            ax[0].plot([x["target_hz"] for x in r], [x["hummed"] for x in r], mk, ms=8, label=cond)
    lim = [center * 2 ** (-5 / 12), center * 2 ** (5 / 12)]
    ax[0].plot(lim, lim, "k--", lw=1, label="ideal")
    ax[0].set_xlabel("reference pitch (Hz)")
    ax[0].set_ylabel("estimated pitch (Hz)")
    ax[0].set_title("Hummed pitch vs reference")
    ax[0].legend(fontsize=8)
    ax[0].grid(alpha=0.3)
    for x in rows:
        if x["cond"] == "quiet":
            ax[1].plot(x["t"], [12 * np.log2(q / center) if q else np.nan for q in x["p"]], lw=1.2,
                       label=f"{x['offset']:+d} st")
    ax[1].set_xlabel("time (s)")
    ax[1].set_ylabel("semitones from center")
    ax[1].set_title("Real-time pitch track (quiet)")
    ax[1].legend(fontsize=7)
    ax[1].grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(os.path.join(FIGS, "hum_accuracy.png"), dpi=150)

    q = [x for x in rows if x["cond"] == "quiet"]
    if q and os.path.exists(os.path.join(d, "speech_noise.wav")):
        _, sp = load_wav(os.path.join(d, "speech_noise.wav"))
        snrs = [30, 20, 10, 5, 0, -5]
        acc, vr = [], []
        for snr in snrs:
            errs, vo, tot = [], 0, 0
            for k, x in enumerate(q):
                _, clean = load_wav(os.path.join(d, x["file"]))
                ref = offline_pitch(clean)
                seg = sp[(k * len(clean)) % max(1, len(sp) - len(clean)):][:len(clean)]
                seg = np.pad(seg, (0, len(clean) - len(seg)))
                ps = np.mean(clean[np.abs(clean) > 0.01] ** 2) if np.any(np.abs(clean) > 0.01) else np.mean(clean ** 2)
                pn = np.mean(seg ** 2) + 1e-12
                noisy = clean + seg * np.sqrt(ps / pn / 10 ** (snr / 10))
                _, p, _ = stream(noisy, center=center)
                p = p[LAG:]
                n = min(len(p), len(ref))
                for a, b in zip(p[:n], ref[:n]):
                    if b:
                        tot += 1
                        if a:
                            vo += 1
                            errs.append(abs(cents(a, b)))
            acc.append(np.median(errs) if errs else np.nan)
            vr.append(100 * vo / tot if tot else 0)
        fig, ax = plt.subplots(1, 2, figsize=(10, 4))
        ax[0].plot(snrs, vr, "o-")
        ax[0].set_ylabel("hum frames detected (%)")
        ax[1].plot(snrs, acc, "o-")
        ax[1].set_ylabel("median pitch error (cents)")
        for a in ax:
            a.set_xlabel("signal-to-noise ratio (dB)")
            a.invert_xaxis()
            a.grid(alpha=0.3)
        fig.suptitle("Pitch estimator with added speech noise")
        fig.tight_layout()
        fig.savefig(os.path.join(FIGS, "hum_snr.png"), dpi=150)
        lines.append("\nadded-noise sweep (SNR dB: detected %, median error cents)")
        lines += [f"  {s:>4}: {v:5.1f}%  {a:6.1f}" for s, v, a in zip(snrs, vr, acc)]
    txt = "\n".join(lines)
    print(txt)
    open(os.path.join(FIGS, "hum_summary.txt"), "w").write(txt + "\n")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--mic", help="input device name or index, e.g. Yeti")
    ap.add_argument("--noise-volume", type=float, default=0.5)
    ap.add_argument("--analyze-only", action="store_true")
    a = ap.parse_args()
    if not a.analyze_only:
        collect(a)
    analyze(a)
