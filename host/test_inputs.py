import argparse
import time

from main import find_port
from sensors import Esp32


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port")
    ap.add_argument("--seconds", type=float, default=15)
    ap.add_argument("--rate", type=float, default=5)
    args = ap.parse_args()
    port = args.port or find_port()
    if not port:
        raise SystemExit("ESP32 not found. Plug it in or pass --port")
    esp = Esp32(port)
    time.sleep(1)
    esp.read()
    print(f"{'time':>5}  {'GREEN':>5} {'RED':>5} {'YELLOW':>6}  {'light':>5}")
    seen = {"GREEN": 0, "RED": 0, "YELLOW": 0}
    t0 = time.time()
    while time.time() - t0 < args.seconds:
        time.sleep(1 / args.rate)
        _, rows = esp.read()
        if not rows:
            print(f"{time.time() - t0:5.1f}  no data")
            continue
        f = max(r[2] for r in rows)
        b = max(r[3] for r in rows)
        s = max(r[4] for r in rows)
        ldr = rows[-1][5]
        seen["GREEN"] |= f
        seen["RED"] |= b
        seen["YELLOW"] |= s
        print(f"{time.time() - t0:5.1f}  {f:>5} {b:>5} {s:>6}  {ldr:>5}")
    print("\npressed at least once:", ", ".join(k for k, v in seen.items() if v) or "none")
    print("never registered:", ", ".join(k for k, v in seen.items() if not v) or "none")


if __name__ == "__main__":
    main()
