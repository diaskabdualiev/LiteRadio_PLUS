"""Drive the Cetus Pro sticks from the laptop through the LiteRadio 2 SE (firmware with PC control,
protocol: firmware/USER/Drivers/pc_control.h).

The radio must be ON (normal mode) and on USB. SC is the selector: SC HIGH = laptop drives the sticks CH1-4,
SC mid/low = hand sticks. CH7 (Cetus speed) is always MEDIUM. SA arm, SB mode, SD stay physical. Stop sending -> after 100 ms the sticks are back and PC
control stays locked until SC goes down and up again.

CLI:
  monitor                      listen only: state, switches (SA = arm), what is sent on air
  hold [--thr 988]             PC control, sticks centered, throttle = --thr
  sweep --ch 3 --thr 1100      PC control, slow sine on one stick channel (props OFF!)
Library:
  from pc_control import Radio
  r = Radio(); r.send(ail=1500, ele=1500, thr=988, rud=1500); print(r.status)   # call 50+ times per second
"""
import argparse, math, struct, sys, time
import hid

VID, PID = 0x0483, 0x5750
STATES = {0: "MANUAL", 1: "PC ACTIVE", 2: "LOCKED (SC down/up)"}
POS = {0: "low", 1: "mid", 2: "high"}
ARM_WHEN_SA_HIGH = True   # Cetus manual: SA up = armed. Confirm on the bench which physical SA position gives HIGH.


class Radio:
    def __init__(self):
        devs = hid.enumerate(VID, PID)
        if not devs:
            raise RuntimeError("LiteRadio 0483:5750 not found (USB cable? firmware?)")
        self.h = hid.device(); self.h.open_path(devs[0]["path"]); self.h.set_nonblocking(True)
        self.seq = 0
        self.status = None        # dict, updated by poll(); None until the radio answers (radio OFF -> stays None)

    def send(self, ail=1500, ele=1500, thr=988, rud=1500, active=True, mask=0x0F):
        """Sticks in microseconds 988..2012 (1500 center). active=False: only listen, PC does not take control."""
        self.seq = (self.seq + 1) & 0xFFFF
        ch = [int(max(988, min(2012, v))) for v in (ail, ele, thr, rud)]
        body = struct.pack("<2sBBHH4H", b"PC", 1, 1 if active else 0, self.seq, mask, *ch)
        if self.h.write([0x00] + list(body.ljust(64, b"\x00"))) < 0:
            raise RuntimeError("HID write failed (radio disconnected?)")
        self.poll()

    def poll(self):
        while True:
            r = self.h.read(64)
            if not r:
                return self.status
            if len(r) >= 16 and r[0] == ord("P") and r[1] == ord("C"):
                sw = r[3]
                sa_high = bool(sw & 1)
                self.status = dict(
                    state=r[2], pc_active=r[2] == 1,
                    sa_high=sa_high, armed_cmd=(sa_high == ARM_WHEN_SA_HIGH),   # what the radio commands, not FC state
                    sb=(sw >> 1) & 3, sc=(sw >> 3) & 3, sd_high=bool(sw & 0x20), rf_on=bool(sw & 0x80),
                    seq=r[4] | (r[5] << 8), age_ms=r[6], rx=r[7],
                    out=list(struct.unpack("<4H", bytes(r[8:16]))))

    def close(self):
        self.h.close()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("mode", choices=["monitor", "hold", "sweep"])
    ap.add_argument("--rate", type=float, default=50.0)
    ap.add_argument("--thr", type=int, default=988, help="throttle for hold/sweep (988 = min)")
    ap.add_argument("--ch", type=int, default=3, choices=[1, 2, 3, 4], help="stick channel for sweep")
    ap.add_argument("--amp", type=int, default=100, help="sweep amplitude, us")
    ap.add_argument("--period", type=float, default=4.0, help="sweep period, s")
    a = ap.parse_args()
    try:
        r = Radio()
    except RuntimeError as e:
        sys.exit(str(e))
    t0 = next_t = time.time(); last_print = 0
    print(f"{a.mode}: {a.rate:.0f} Hz, Ctrl+C to stop")
    try:
        while True:
            now = time.time()
            st = [1500, 1500, a.thr, 1500]
            if a.mode == "sweep":
                st[a.ch - 1] = (a.thr if a.ch == 3 else 1500) + a.amp * math.sin(2 * math.pi * (now - t0) / a.period)
            r.send(*st, active=a.mode != "monitor")
            if now - last_print >= 0.2:
                last_print = now
                s = r.status
                if s:
                    print(f"\r{STATES.get(s['state'], s['state']):<20} ARM(SA)={'ON ' if s['armed_cmd'] else 'off'} "
                          f"SB={POS[s['sb']]:<4} SC={POS[s['sc']]:<4} SD={'high' if s['sd_high'] else 'low '} "
                          f"air A/E/T/R={s['out']} age={s['age_ms']:3d}ms   ", end="", flush=True)
                else:
                    print("\rno status: radio OFF / joystick mode / old firmware                        ", end="", flush=True)
            next_t += 1.0 / a.rate
            time.sleep(max(0.0, next_t - time.time()))
    except KeyboardInterrupt:
        print("\nstopped: sticks are back within 100 ms")
    except RuntimeError as e:
        sys.exit(f"\n{e}")


if __name__ == "__main__":
    main()
