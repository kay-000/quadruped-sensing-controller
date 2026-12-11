import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, Circle, Rectangle

S = 0.6
NC = 35
RT, RB = "abcde", "fghij"
x0, ytop = 1.0, 9.0


def hole(col, row):
    x = x0 + (col - 1) * S
    if row == "T-": y = ytop + 1.5
    elif row == "T+": y = ytop + 0.9
    elif row == "B+": y = ytop - 9 * S - 0.6 - 0.9
    elif row == "B-": y = ytop - 9 * S - 0.6 - 1.5
    elif row in RT: y = ytop - RT.index(row) * S
    else: y = ytop - 5 * S - 0.6 - RB.index(row) * S + S
    return x, y


fig, ax = plt.subplots(figsize=(15, 10))
bl, br = x0 - 0.7, x0 + (NC - 1) * S + 0.7
bb, bt = hole(1, "B-")[1] - 0.5, hole(1, "T-")[1] + 0.5
ax.add_patch(FancyBboxPatch((bl, bb), br - bl, bt - bb, boxstyle="round,pad=0.05", fc="#f4f1e8", ec="0.5"))
gy = (hole(1, "e")[1] + hole(1, "f")[1]) / 2
ax.add_patch(Rectangle((bl, gy - 0.12), br - bl, 0.24, fc="#ddd8c8", ec="none"))
for r, c in (("T-", "#1f5fbf"), ("T+", "#c0392b"), ("B+", "#c0392b"), ("B-", "#1f5fbf")):
    y = hole(1, r)[1]
    ax.plot([bl + 0.2, br - 0.2], [y + (0.26 if r in ("T-", "B+") else -0.26)] * 2, color=c, lw=1.5)
    ax.text(bl - 0.1, y, "−" if "-" in r else "+", color=c, ha="right", va="center", fontsize=14, weight="bold")
for col in range(1, NC + 1):
    for r in list(RT) + list(RB) + ["T-", "T+", "B+", "B-"]:
        x, y = hole(col, r)
        ax.add_patch(Rectangle((x - 0.08, y - 0.08), 0.16, 0.16, fc="0.35", ec="none"))
    if col in (1, 5, 10, 15, 20, 25, 30, 35):
        ax.text(hole(col, "a")[0], hole(col, "T+")[1] - 0.45, str(col), ha="center", fontsize=8, color="0.4")
for r in RT + RB:
    x, y = hole(1, r)
    ax.text(x - 0.4, y, r, ha="center", va="center", fontsize=9, color="0.4")

top_pins = ["5V", "CMD", "D3", "D2", "13", "GND", "12", "14", "27", "26", "25", "33", "32", "35", "34", "VN", "VP", "EN", "3V3"]
bot_pins = ["CLK", "D0", "D1", "15", "2", "0", "4", "16", "17", "5", "18", "19", "GND", "21", "RX", "TX", "22", "23", "GND"]
xa, yb = hole(1, "b")
xz, yi = hole(19, "i")
ax.add_patch(FancyBboxPatch((xa - 0.35, yi - 0.3), xz - xa + 0.7, yb - yi + 0.6, boxstyle="round,pad=0.05",
                            fc="#1f3b57", ec="k", alpha=0.93, zorder=5))
ax.add_patch(Rectangle((xa - 0.85, (yb + yi) / 2 - 0.35), 0.55, 0.7, fc="0.7", ec="k", zorder=6))
ax.text(xa - 1.0, (yb + yi) / 2 - 0.65, "USB", ha="center", fontsize=9)
ax.text((xa + xz) / 2, (yb + yi) / 2, "ESP32", color="w", ha="center", va="center", fontsize=16, weight="bold", zorder=7)
COL = {"25": "#2e9e44", "26": "#d62828", "27": "#d4a000", "32": "#1f6fd1", "GND": "k"}
pinx = {}
for i, n in enumerate(top_pins):
    x, y = hole(i + 1, "b")
    pinx.setdefault(n, i + 1)
    ax.add_patch(Circle((x, y), 0.13, fc=COL.get(n, "0.8"), ec="k", zorder=8))
    ax.text(x, y - 0.42, n, color="w", ha="center", va="center", fontsize=7.5, rotation=90, zorder=8,
            weight="bold" if n in COL else "normal")
for i, n in enumerate(bot_pins):
    x, y = hole(i + 1, "i")
    ax.add_patch(Circle((x, y), 0.13, fc="0.8", ec="k", zorder=8))
    ax.text(x, y + 0.42, n, color="0.8", ha="center", va="center", fontsize=7.5, rotation=90, zorder=8)


def wire(pts, color, lw=3.2):
    xs, ys = zip(*pts)
    ax.plot(xs, ys, color=color, lw=lw, solid_capstyle="round", solid_joinstyle="round", zorder=12)
    for p in (pts[0], pts[-1]):
        ax.add_patch(Circle(p, 0.12, fc=color, ec="k", zorder=13))


def button(c, color, label):
    xl, yt = hole(c, "e")
    xr, ybb = hole(c + 2, "f")
    ax.add_patch(Rectangle((xl - 0.17, ybb - 0.17), xr - xl + 0.34, yt - ybb + 0.34, fc="0.15", ec="k", zorder=9))
    ax.add_patch(Circle(((xl + xr) / 2, (yt + ybb) / 2), 0.36, fc=color, ec="k", zorder=10))
    for cc, rr in ((c, "e"), (c + 2, "e"), (c, "f"), (c + 2, "f")):
        ax.add_patch(Circle(hole(cc, rr), 0.09, fc="silver", ec="k", zorder=11))
    ax.text((xl + xr) / 2, bb - 0.45, label, ha="center", fontsize=10, weight="bold", color=color)


btns = [(24, "25", "#2e9e44", "FORWARD"), (28, "26", "#d62828", "BACKWARD"), (32, "27", "#d4a000", "STAND/SIT")]
for c, *_ in btns:
    button(c, btns[[b[0] for b in btns].index(c)][2], btns[[b[0] for b in btns].index(c)][3])
l1, l2 = 21, 22
x1, yc = hole(l1, "c")
x2, _ = hole(l2, "c")
ax.add_patch(Circle(((x1 + x2) / 2, yc + 0.55), 0.33, fc="#f3d28b", ec="#8a5a00", lw=2, zorder=10))
for x in (x1, x2):
    ax.plot([x, (x1 + x2) / 2], [yc, yc + 0.4], color="#8a5a00", lw=2, zorder=9)
    ax.add_patch(Circle((x, yc), 0.09, fc="silver", ec="k", zorder=11))
ax.text((x1 + x2) / 2, bb - 0.45, "PHOTORESISTOR", ha="center", fontsize=10, weight="bold", color="#1f6fd1")

heights = {"32": 11.8, "25": 12.4, "26": 13.0, "27": 13.6}
targets = {"25": 24, "26": 28, "27": 32, "32": l1}
for pin, h in heights.items():
    sx, sy = hole(pinx[pin], "a")
    tx, ty = hole(targets[pin], "a")
    wire([(sx, sy), (sx, h), (tx, h), (tx, ty)], COL[pin])
gx, gy2 = hole(6, "a")
wire([(gx, gy2), (gx, hole(6, "T-")[1])], "k", 2.8)
for c, *_ in btns:
    wire([hole(c + 2, "j"), hole(c + 2, "B-")], "k", 2.8)
wire([hole(l2, "a"), hole(l2, "T-")], "k", 2.8)
t, b = hole(35, "T-"), hole(35, "B-")
wire([(t[0] + 0.0, t[1]), (br + 0.4, t[1]), (br + 0.4, b[1]), b], "k", 2.8)

notes = ("Every hole in a numbered column (a–e, or f–j) is connected. Plug each wire into a FREE hole in the same column as its ESP32 pin.\n"
         "Colored wires: ESP32 pin column → part.   Black wires: to the blue (−) rails.   No resistors needed.\n"
         "Buttons straddle the middle gap: signal on the top-left leg's column, GND from the bottom-right leg's column (diagonal).\n"
         "Your ESP32 may be flipped or in different columns: go by the pin names printed on it, not the column numbers.")

ax.set_xlim(-0.5, 23.5)
ax.set_ylim(bb - 1.0, 14.3)
ax.set_aspect("equal")
ax.axis("off")
fig.tight_layout()
fig.savefig("wiring.png", dpi=120)
