import threading
import time
import numpy as np
from scipy import signal


class LightThrottle:
    def __init__(self, alpha=0.01, alpha_slow=0.0005, on_thresh=0.12, full_shadow=0.6):
        self.alpha = alpha
        self.alpha_slow = alpha_slow
        self.on_thresh = on_thresh
        self.full_shadow = full_shadow
        self.baseline = None
        self.shadow = 0.0

    def update(self, raw):
        raw = max(float(raw), 1.0)
        if self.baseline is None:
            self.baseline = raw
        self.shadow = max(0.0, 1.0 - raw / self.baseline)
        a = self.alpha if self.shadow < self.on_thresh else self.alpha_slow
        self.baseline += a * (raw - self.baseline)
        return self.speed()

    def speed(self):
        if self.shadow < self.on_thresh:
            return 0.0
        return float(np.clip((self.shadow - self.on_thresh) / (self.full_shadow - self.on_thresh), 0, 1))


def yin(frame, fs, fmin=70.0, fmax=500.0, thresh=0.15):
    n = len(frame)
    tmax = int(fs / fmin)
    tmin = int(fs / fmax)
    w = n - tmax
    x = frame - frame.mean()
    e = np.cumsum(np.concatenate(([0.0], x * x)))
    energy0 = e[w] - e[0]
    lags = np.arange(1, tmax + 1)
    energy_lag = e[lags + w] - e[lags]
    spec = np.fft.rfft(x, 2 * n)
    corr = np.fft.irfft(spec * np.conj(np.fft.rfft(x[:w], 2 * n)))[1:tmax + 1]
    d = energy0 + energy_lag - 2 * corr
    cmnd = d * lags / np.maximum(np.cumsum(d), 1e-12)
    cand = np.where(cmnd[tmin - 1:] < thresh)[0]
    if len(cand) == 0:
        return None, float(cmnd[tmin - 1:].min())
    i = cand[0] + tmin - 1
    while i + 1 < len(cmnd) and cmnd[i + 1] < cmnd[i]:
        i += 1
    if 0 < i < len(cmnd) - 1:
        a, b, c = cmnd[i - 1], cmnd[i], cmnd[i + 1]
        den = a - 2 * b + c
        shift = 0.5 * (a - c) / den if abs(den) > 1e-12 else 0.0
    else:
        shift = 0.0
    tau = i + 1 + shift
    return fs / tau, float(cmnd[i])


class HumSteer:
    def __init__(self, fs, center_hz=180.0, semitone_range=5.0, min_rms=0.005, max_spread=0.5):
        self.fs = fs
        self.center_hz = center_hz
        self.range = semitone_range
        self.min_rms = min_rms
        self.max_spread = max_spread
        self.hist = []
        self.pitch = None

    def update(self, frame):
        rms = np.sqrt(np.mean(frame ** 2))
        f = None
        if rms > self.min_rms:
            f, _ = yin(frame, self.fs)
        self.hist = (self.hist + [f])[-5:]
        good = [h for h in self.hist if h is not None]
        self.pitch = None
        if len(good) >= 4:
            st = 12 * np.log2(np.array(good))
            if st.max() - st.min() <= 2 * self.max_spread:
                self.pitch = float(np.median(good))
        return self.turn()

    def semitones(self):
        if self.pitch is None:
            return None
        return 12 * np.log2(self.pitch / self.center_hz)

    def turn(self):
        s = self.semitones()
        if s is None:
            return 0.0
        if abs(s) < 0.75:
            return 0.0
        return float(np.clip(-s / self.range, -1, 1))


class SnapDetector:
    def __init__(self, fs, ratio_db=18.0, hf_frac=0.5, refractory=0.4):
        self.fs = fs
        self.sos = signal.butter(4, 2000, "highpass", fs=fs, output="sos")
        self.zi = signal.sosfilt_zi(self.sos) * 0
        self.bg = None
        self.ratio = 10 ** (ratio_db / 10)
        self.hf_frac = hf_frac
        self.refractory = refractory
        self.last = -1e9
        self.t = 0.0
        self.prev_hf = 0.0

    def update(self, block):
        hp, self.zi = signal.sosfilt(self.sos, block, zi=self.zi)
        e_hf = np.mean(hp ** 2) + 1e-12
        e_all = np.mean(block ** 2) + 1e-12
        if self.bg is None:
            self.bg = e_hf
        onset = e_hf > self.ratio * self.bg and e_hf / e_all > self.hf_frac and e_hf > 4 * self.prev_hf
        self.prev_hf = e_hf
        hit = False
        if onset and self.t - self.last > self.refractory:
            self.last = self.t
            hit = True
        if not onset:
            self.bg += 0.02 * (e_hf - self.bg)
        self.t += len(block) / self.fs
        return hit


class Esp32:
    def __init__(self, port, baud=115200):
        import serial
        self.ser = serial.Serial(port, baud, timeout=0.1)
        self.lock = threading.Lock()
        self.latest = None
        self.log = []
        self.running = True
        threading.Thread(target=self._run, daemon=True).start()

    def _run(self):
        while self.running:
            line = self.ser.readline().decode(errors="ignore").strip()
            if not line.startswith("D,"):
                continue
            try:
                _, ms, f, b, s, ldr = line.split(",")
                row = (time.time(), int(ms), int(f), int(b), int(s), int(ldr))
            except ValueError:
                continue
            with self.lock:
                self.latest = row
                self.log.append(row)

    def read(self):
        with self.lock:
            rows, self.log = self.log, []
            return self.latest, rows

    def send_state(self, s):
        self.ser.write(str(int(s)).encode())


class Mic:
    def __init__(self, device=None, fs=16000, block=256, frame=1024):
        import sounddevice as sd
        self.fs = fs
        self.block = block
        self.buf = np.zeros(frame)
        self.lock = threading.Lock()
        self.queue = []
        self.stream = sd.InputStream(device=device, channels=1, samplerate=fs, blocksize=block, callback=self._cb)
        self.stream.start()

    def _cb(self, indata, frames, t, status):
        with self.lock:
            self.queue.append(indata[:, 0].copy())

    def read(self):
        with self.lock:
            blocks, self.queue = self.queue, []
        out = []
        for b in blocks:
            self.buf = np.concatenate((self.buf[len(b):], b))
            out.append((b, self.buf.copy()))
        return out
