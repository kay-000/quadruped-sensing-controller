import os
import numpy as np
import mujoco

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCENE = os.path.join(ROOT, "unitree_go2", "scene.xml")

L = 0.213
LEGS = ("FL", "FR", "RL", "RR")
HIP_POS = {"FL": (0.1934, 0.142), "FR": (0.1934, -0.142), "RL": (-0.1934, 0.142), "RR": (-0.1934, -0.142)}
PHASE = {"FL": 0.0, "RR": 0.0, "FR": 0.5, "RL": 0.5}
STAND_H = 0.27
SIT_H = 0.12
KP = 200.0
KD = 5.0
FWD_GAIN = 1.5
BACK_GAIN = 1.1
YAW_GAIN = 1.3


def leg_ik(x, y, z):
    q0 = np.arctan2(y, -z)
    h = np.hypot(y, z)
    d = np.clip(np.hypot(x, h), 0.05, 2 * L - 1e-3)
    q2 = -2 * np.arccos(d / (2 * L))
    q1 = np.arctan2(-x, h) - q2 / 2
    return q0, q1, q2


class Gait:
    def __init__(self, period=0.4, step_h=0.08, max_v=0.5, max_w=1.2):
        self.period = period
        self.step_h = step_h
        self.max_v = max_v
        self.max_w = max_w
        self.phase = 0.0
        self.height = STAND_H
        self.v = 0.0
        self.w = 0.0

    def update(self, dt, v_cmd, w_cmd, standing, roll=0.0, pitch=0.0):
        a = min(1.0, dt / 0.3)
        self.v += a * (np.clip(v_cmd, -1, 1) * self.max_v - self.v)
        self.w += a * (np.clip(w_cmd, -1, 1) * self.max_w - self.w)
        target_h = STAND_H if standing else SIT_H
        self.height += np.clip(target_h - self.height, -0.3 * dt, 0.3 * dt)
        moving = standing and (abs(self.v) > 0.02 or abs(self.w) > 0.05) and abs(self.height - STAND_H) < 0.01
        if moving:
            self.phase = (self.phase + dt / self.period) % 1.0
        else:
            self.phase = 0.0
        q = np.zeros(12)
        t_st = self.period / 2
        for i, leg in enumerate(LEGS):
            px, py = HIP_POS[leg]
            kv = FWD_GAIN if self.v > 0 else BACK_GAIN
            dx = kv * self.v * t_st - YAW_GAIN * self.w * t_st * py
            dy = YAW_GAIN * self.w * t_st * px
            x, y, z = 0.0, 0.0, -self.height
            if moving:
                p = (self.phase + PHASE[leg]) % 1.0
                if p < 0.5:
                    s = p / 0.5
                    x, y = dx * (0.5 - s), dy * (0.5 - s)
                else:
                    s = (p - 0.5) / 0.5
                    c = 0.5 - 0.5 * np.cos(np.pi * s)
                    x, y = dx * (c - 0.5), dy * (c - 0.5)
                    z += self.step_h * np.sin(np.pi * s)
            z += 0.5 * (py * np.sin(roll) - px * np.sin(pitch))
            q[3 * i:3 * i + 3] = leg_ik(x, y, z)
        return q


class Robot:
    def __init__(self):
        self.model = mujoco.MjModel.from_xml_path(SCENE)
        self.data = mujoco.MjData(self.model)
        mujoco.mj_resetDataKeyframe(self.model, self.data, 0)
        mujoco.mj_forward(self.model, self.data)
        self.gait = Gait()
        self.q_des = self.data.qpos[7:19].copy()
        self.lo = self.model.actuator_ctrlrange[:, 0]
        self.hi = self.model.actuator_ctrlrange[:, 1]

    def rpy(self):
        w, x, y, z = self.data.qpos[3:7]
        roll = np.arctan2(2 * (w * x + y * z), 1 - 2 * (x * x + y * y))
        pitch = np.arcsin(np.clip(2 * (w * y - z * x), -1, 1))
        yaw = np.arctan2(2 * (w * z + x * y), 1 - 2 * (y * y + z * z))
        return roll, pitch, yaw

    def fallen(self):
        r, p, _ = self.rpy()
        return abs(r) > 1.0 or abs(p) > 1.0

    def step(self, v_cmd, w_cmd, standing, n=10):
        dt = self.model.opt.timestep * n
        r, p, _ = self.rpy()
        self.q_des = self.gait.update(dt, v_cmd, w_cmd, standing, r, p)
        for _ in range(n):
            q = self.data.qpos[7:19]
            dq = self.data.qvel[6:18]
            self.data.ctrl[:] = np.clip(KP * (self.q_des - q) - KD * dq, self.lo, self.hi)
            mujoco.mj_step(self.model, self.data)

    def reset(self):
        mujoco.mj_resetDataKeyframe(self.model, self.data, 0)
        self.gait = Gait()
