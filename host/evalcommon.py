import os
import subprocess
import time
import numpy as np
from scipy.io import wavfile

from gait import ROOT

DATA = os.path.join(ROOT, "data")
FIGS = os.path.join(ROOT, "figs")
FS = 16000


def ensure_dirs(name):
    d = os.path.join(DATA, name)
    os.makedirs(d, exist_ok=True)
    os.makedirs(FIGS, exist_ok=True)
    return d


def ask(msg):
    input(f"\n>>> {msg}\n    press Enter when ready ")


def countdown(n=3, doing=None):
    for i in range(n, 0, -1):
        print(f"    {i}...", flush=True)
        time.sleep(1)
    print(f"    RECORDING NOW: {doing}" if doing else "    GO", flush=True)


def record(seconds, device=None, fs=FS):
    import sounddevice as sd
    x = sd.rec(int(seconds * fs), samplerate=fs, channels=1, device=device)
    sd.wait()
    return x[:, 0].astype(float)


def save_wav(path, x, fs=FS):
    wavfile.write(path, fs, (np.clip(x, -1, 1) * 32767).astype(np.int16))


def load_wav(path):
    fs, x = wavfile.read(path)
    x = x.astype(float) / 32768
    if x.ndim > 1:
        x = x.mean(axis=1)
    return fs, x


def tone_wav(path, f, seconds, amp=0.3, fs=44100):
    t = np.arange(int(seconds * fs)) / fs
    env = np.minimum(1, np.minimum(t, seconds - t) / 0.05)
    save_wav(path, amp * env * np.sin(2 * np.pi * f * t), fs)


def speech_wav(path):
    if os.path.exists(path):
        return path
    text = ("The quick brown fox jumps over the lazy dog. Robots are machines that sense, think and act. "
            "This recording contains ordinary speech used to test how often the detector raises a false alarm. "
            "Today the weather is cloudy with a chance of rain in the afternoon and clear skies in the evening. "
            "Please remember to bring your notebook, your charger and a bottle of water to the lab tomorrow. ") * 4
    aiff = path.replace(".wav", ".aiff")
    subprocess.run(["say", "-o", aiff, text], check=True)
    subprocess.run(["afconvert", "-f", "WAVE", "-d", "LEI16@16000", aiff, path], check=True)
    os.remove(aiff)
    return path


def play(path, volume=None):
    cmd = ["afplay", path]
    if volume is not None:
        cmd += ["-v", str(volume)]
    return subprocess.Popen(cmd)
