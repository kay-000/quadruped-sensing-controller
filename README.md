# Controlling a Simulated Quadruped Robot Using Hand Shadows, Humming, and Finger Snaps

A physical controller for a simulated Unitree Go2 quadruped in MuJoCo. An ESP32 reads three push buttons and a photoresistor, and a USB microphone records the user's voice.

| Input | Command |
|---|---|
| Green / red button (held) | Walk forward / backward |
| Hand shadow over the photoresistor | Walking speed |
| Humming pitch above or below a comfortable note | Turn right or left |
| Finger snap | Emergency stop |
| Yellow button | Stand or sit |

**Paper:** [paper/paper.pdf](paper/paper.pdf)
**Demo video:** [Google Drive](https://drive.google.com/file/d/1UbX_PMuX5ohkIldHTrI_PgMz3_e0LdAE/view?usp=sharing)

<p align="center">
  <img src="report/figs/sim_screenshot.png" width="45%">
  <img src="report/figs/setup_photo.jpg" width="30%">
</p>

## Hardware

- ESP32 development board (38-pin)
- Three push buttons and one photoresistor on a breadboard, each wired from a GPIO pin to ground using the internal pull-up resistors
- USB microphone

![Wiring](wiring/wiring.png)

| Component | ESP32 pin |
|---|---|
| Forward button (green) | GPIO 25 |
| Backward button (red) | GPIO 26 |
| Stand/sit button (yellow) | GPIO 27 |
| Photoresistor | GPIO 32 |

## Setup

1. Upload `firmware/controller/controller.ino` to the ESP32 with the Arduino IDE.
2. Install the Python dependencies:
   ```
   pip install -r requirements.txt
   ```
3. Check the inputs:
   ```
   python host/test_inputs.py
   ```

## Running

```
mjpython host/main.py --mic <microphone name> --center <comfortable humming pitch in Hz>
```

On Linux, use `python` instead of `mjpython`. Without the ESP32, the arrow keys drive the robot, F5 switches between standing and sitting, and F6 triggers the emergency stop. `--no-mic` disables the microphone.

## Experiments

| Script | Measures |
|---|---|
| `host/eval_light.py` | Photoresistor reading against hand height in two lighting conditions, and adaptation to a change in room light |
| `host/eval_hum.py --mic <name>` | Pitch accuracy and response time, with and without background speech |
| `host/eval_snap.py --mic <name>` | Snap detection rate and false alarms during speech, music and everyday sounds |

Each script prompts for each step and saves its figures and a summary to `figs/`. Raw recordings are not included in this repository.

## Repository structure

```
firmware/   ESP32 firmware
host/       sensing, gait, controller and evaluation scripts
wiring/     breadboard wiring diagram
figs/       experiment figures and summaries
report/     LaTeX source of the paper
paper/      compiled paper
unitree_go2/  robot model from MuJoCo Menagerie (BSD-3-Clause, Unitree Robotics)
```

## Acknowledgments

The robot model is from [MuJoCo Menagerie](https://github.com/google-deepmind/mujoco_menagerie). Pitch estimation uses the YIN algorithm (de Cheveigné and Kawahara, 2002).
