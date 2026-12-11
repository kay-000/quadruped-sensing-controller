import argparse
import csv
import glob
import os
import time
import numpy as np
import mujoco
import mujoco.viewer

from gait import Robot, ROOT
from sensors import LightThrottle, HumSteer, SnapDetector, Esp32, Mic

SIT, STAND, WALK, ESTOP = 0, 1, 2, 3
NAMES = {SIT: "SITTING", STAND: "STANDING", WALK: "WALKING", ESTOP: "E-STOP"}
KEY_UP, KEY_DOWN, KEY_LEFT, KEY_RIGHT, KEY_F5, KEY_F6 = 265, 264, 263, 262, 294, 295


def find_port():
    pats = ("/dev/cu.usbserial*", "/dev/cu.SLAB_USBtoUART*", "/dev/cu.wchusbserial*", "/dev/cu.usbmodem*")
    for p in pats:
        hits = glob.glob(p)
        if hits:
            return hits[0]
    return None


class Controller:
    def __init__(self, args):
        self.robot = Robot()
        self.state = STAND
        self.light = LightThrottle()
        self.esp = None
        port = args.port or find_port()
        if port and not args.no_esp:
            self.esp = Esp32(port)
            print("ESP32 on", port)
        else:
            print("No ESP32: keyboard mode (arrows drive, F5 stand/sit, F6 e-stop)")
        self.mic = None
        if not args.no_mic:
            self.mic = Mic(device=args.mic)
            self.hum = HumSteer(self.mic.fs, center_hz=args.center)
            self.snap = SnapDetector(self.mic.fs)
        self.key_v = 0.0
        self.key_w = 0.0
        self.key_toggle = False
        self.key_estop = False
        self.prev_stand_btn = 0
        self.buttons = (0, 0, 0)
        self.ldr = 0
        self.speed = 0.0
        self.turn = 0.0
        self.snapped = False
        os.makedirs(os.path.join(ROOT, "logs"), exist_ok=True)
        self.log_path = os.path.join(ROOT, "logs", time.strftime("run_%Y%m%d_%H%M%S.csv"))
        self.log = csv.writer(open(self.log_path, "w", newline=""))
        self.log.writerow(["t", "ldr", "baseline", "shadow", "speed", "fwd", "back", "stand_btn",
                           "pitch_hz", "semitones", "turn", "snap", "state", "x", "y", "yaw"])
        self.t0 = time.time()

    def on_key(self, key):
        if key == KEY_UP:
            self.key_v = min(1.0, self.key_v + 0.25)
        elif key == KEY_DOWN:
            self.key_v = max(-1.0, self.key_v - 0.25)
        elif key == KEY_LEFT:
            self.key_w = min(1.0, self.key_w + 0.5)
        elif key == KEY_RIGHT:
            self.key_w = max(-1.0, self.key_w - 0.5)
        elif key == KEY_F5:
            self.key_toggle = True
        elif key == KEY_F6:
            self.key_estop = True

    def read_inputs(self):
        toggle = self.key_toggle
        self.key_toggle = False
        estop = self.key_estop
        self.key_estop = False
        if self.esp:
            latest, rows = self.esp.read()
            for r in rows:
                self.ldr = r[5]
                self.speed = self.light.update(self.ldr)
                if r[4] and not self.prev_stand_btn:
                    toggle = True
                self.prev_stand_btn = r[4]
            if latest:
                self.buttons = latest[2:5]
        self.turn = self.key_w
        if self.mic:
            for block, frame in self.mic.read():
                if self.snap.update(block):
                    estop = True
                    self.snapped = True
                w = self.hum.update(frame)
            if self.key_w == 0:
                self.turn = self.hum.turn()
        return toggle, estop

    def command(self):
        toggle, estop = self.read_inputs()
        if estop and self.state != ESTOP:
            self.state = ESTOP
        elif toggle:
            self.state = STAND if self.state in (SIT, ESTOP) else SIT
        if self.esp:
            v = self.speed * (self.buttons[0] - self.buttons[1])
        else:
            v = self.key_v
        w = self.turn
        if self.state in (STAND, WALK):
            self.state = WALK if (abs(v) > 0.02 or abs(w) > 0.02) else STAND
        else:
            v = w = 0.0
        if self.esp:
            self.esp.send_state(self.state)
        return v, w, self.state in (STAND, WALK)

    def write_log(self):
        x, y = self.robot.data.qpos[:2]
        yaw = self.robot.rpy()[2]
        pitch = self.hum.pitch if self.mic else None
        semi = self.hum.semitones() if self.mic else None
        self.log.writerow([f"{time.time() - self.t0:.3f}", self.ldr, f"{self.light.baseline or 0:.1f}",
                           f"{self.light.shadow:.3f}", f"{self.speed:.3f}", *self.buttons,
                           f"{pitch:.1f}" if pitch else "", f"{semi:.2f}" if semi is not None else "",
                           f"{self.turn:.2f}", int(self.snapped), self.state, f"{x:.3f}", f"{y:.3f}", f"{yaw:.3f}"])
        self.snapped = False

    def hud(self):
        p = f"{self.hum.pitch:.0f} Hz" if self.mic and self.hum.pitch else "-"
        return (f"{NAMES[self.state]}\nlight speed {self.speed:.2f}  (shadow {self.light.shadow:.2f})\n"
                f"hum {p}  turn {self.turn:+.2f}\nbuttons F/B/S {self.buttons}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port")
    ap.add_argument("--mic", help="input device name or index, e.g. Yeti")
    ap.add_argument("--center", type=float, default=180.0, help="comfortable humming pitch in Hz")
    ap.add_argument("--no-esp", action="store_true")
    ap.add_argument("--no-mic", action="store_true")
    args = ap.parse_args()
    c = Controller(args)
    r = c.robot
    with mujoco.viewer.launch_passive(r.model, r.data, key_callback=c.on_key) as viewer:
        viewer.cam.distance = 1.8
        dt = 0.02
        next_t = time.time()
        while viewer.is_running():
            v, w, standing = c.command()
            r.step(v, w, standing)
            if r.fallen():
                r.reset()
            c.write_log()
            viewer.cam.lookat[:] = r.data.qpos[:3]
            try:
                viewer.set_texts((mujoco.mjtFontScale.mjFONTSCALE_150, mujoco.mjtGridPos.mjGRID_TOPLEFT, c.hud(), ""))
            except AttributeError:
                pass
            viewer.sync()
            next_t += dt
            time.sleep(max(0.0, next_t - time.time()))
    print("log saved to", c.log_path)


if __name__ == "__main__":
    main()
