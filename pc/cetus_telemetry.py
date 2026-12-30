#!/usr/bin/env python3
"""Чтение телеметрии полётника BETAFPV Cetus Pro по его USB (CDC, 0493:5740).

Протокол — урезанный MAVLink 1.0 от BETAFPV; форматы взяты из исходников
BETAFPV_Configurator (libraries/mavlink.js). Скрипт ТОЛЬКО слушает и раз в
секунду шлёт HEARTBEAT(flightMode=0, armedStatus=1) — ровно то, что шлёт
Configurator, чтобы полётник отдавал поток. Никаких COMMAND / MOTORS_TEST /
калибровок / записи настроек он не отправляет.

  python pc/cetus_telemetry.py --seconds 20
"""
import argparse, json, os, struct, subprocess, sys, time

import serial
from serial.tools import list_ports

MSGS = {
    1: ("HEARTBEAT", "<BB", [0, 1], 196, ["flightMode", "armedStatus"]),
    2: ("FIRMWARE_INFO", "<HBBBBBB", [1, 2, 3, 4, 0, 5, 6], 170,
        ["targetId", "majorVersion", "minorVersion", "patchVersion", "year", "month", "day"]),
    3: ("SYS_STATUS", "<ffBBB", [2, 3, 4, 0, 1], 83,
        ["sensorsPresent", "sensorsEnabled", "sensorsHealth", "voltageBattery", "currentBattery"]),
    4: ("IMU", "<fffffffff", list(range(9)), 53,
        ["xAcc", "yAcc", "zAcc", "xGyro", "yGyro", "zGyro", "xMag", "yMag", "zMag"]),
    5: ("ATTITUDE", "<hhh", [0, 1, 2], 209, ["roll", "pitch", "yaw"]),
    6: ("LOCAL_POSITION", "<ffffff", list(range(6)), 245,
        ["xPosition", "yPosition", "zPosition", "xSpeed", "ySpeed", "zSpeed"]),
    7: ("RC_CHANNELS", "<hhhhhhhhhhhhBB", list(range(14)), 45,
        [f"chan{i}_raw" for i in range(1, 13)] + ["count", "rssi"]),
    8: ("COMMAND", "<ffHB", [3, 2, 0, 1], 58, ["target_component", "command", "param1", "param2"]),
    9: ("COMMAND_ACK", "<HB", [0, 1], 143, ["command", "result"]),
    10: ("STATUS_TEXT", "<B50s", [0, 1], 215, ["severity", "text"]),
    11: ("MOTORS_TEST", "<hhhhB", [4, 0, 1, 2, 3], 18,
         ["motorTestMode", "ouputMotor1", "ouputMotor2", "ouputMotor3", "ouputMotor4"]),
    12: ("ALTITUDE", "<hh", [0, 1], 79, ["tof", "barometer"]),
    13: ("RATE", "<fffffffffff", list(range(11)), 119,
         ["rcRateRoll", "rateRoll", "rcExpoRoll", "rcRatePitch", "ratePitch", "rcExpoPitch",
          "rcRateYaw", "rateYaw", "rcExpoYaw", "throttleMid", "throttleExpo"]),
    14: ("PID", "<fffffffffBBBBBB", [0, 1, 2, 9, 10, 3, 4, 5, 11, 12, 6, 7, 8, 13, 14], 158,
         ["PID_ROLL_P", "PID_ROLL_I", "PID_ROLL_D", "PID_ROLL_I_MAX", "PID_ROLL_D_CUTFREQ",
          "PID_PITCH_P", "PID_PITCH_I", "PID_PITCH_D", "PID_PITCH_I_MAX", "PID_PITCH_D_CUTFREQ",
          "PID_YAW_P", "PID_YAW_I", "PID_YAW_D", "PID_YAW_I_MAX", "PID_YAW_D_CUTFREQ"]),
    15: ("MOTORS_MINIVALUE", "<H", [0], 194, ["miniValue1"]),
    16: ("UNIQUE_DEVICE_ID", "<" + "B" * 12, list(range(12)), 247, [f"chipId{i}" for i in range(1, 13)]),
}


def x25(data, crc=0xFFFF):
    for b in data:
        t = (b ^ (crc & 0xFF)) & 0xFF
        t = (t ^ (t << 4)) & 0xFF
        crc = ((crc >> 8) ^ (t << 8) ^ (t << 3) ^ (t >> 4)) & 0xFFFF
    return crc


def heartbeat(seq):
    payload = struct.pack("<BB", 0, 1)          # как в Configurator: heartbeat(0, 1)
    body = bytes([len(payload), seq & 0xFF, 0, 0, 1]) + payload
    crc = x25(bytes([196]), x25(body))
    return b"\xfe" + body + struct.pack("<H", crc)


class Parser:
    def __init__(self):
        self.buf = bytearray()
        self.crc_err = 0
        self.unknown = {}

    def feed(self, data):
        self.buf += data
        out = []
        while True:
            i = self.buf.find(b"\xfe")
            if i < 0:
                self.buf.clear(); break
            if i:
                del self.buf[:i]
            if len(self.buf) < 8:
                break
            n = self.buf[1]
            if len(self.buf) < 8 + n:
                break
            frame = bytes(self.buf[:8 + n])
            mid = frame[5]
            d = MSGS.get(mid)
            if d is None:
                self.unknown[mid] = self.unknown.get(mid, 0) + 1
                del self.buf[:1]; continue
            name, fmt, order, ce, fields = d
            crc = x25(bytes([ce]), x25(frame[1:6 + n]))
            if crc != struct.unpack("<H", frame[6 + n:8 + n])[0] or n != struct.calcsize(fmt):
                self.crc_err += 1
                del self.buf[:1]; continue
            t = struct.unpack(fmt, frame[6:6 + n])
            vals = {f: t[order[k]] for k, f in enumerate(fields)}
            if "text" in vals:
                vals["text"] = vals["text"].split(b"\0")[0].decode("latin1")
            out.append((name, vals))
            del self.buf[:8 + n]
        return out


def find_port():
    for p in list_ports.comports():
        if (p.vid, p.pid) == (0x0493, 0x5740):
            return p.device
    return None


def configurator_running():
    try:
        return subprocess.run(["pgrep", "-x", "BETAFPV_Configurator"], capture_output=True).returncode == 0
    except Exception:
        return False


def fmt_line(last):
    hb = last.get("HEARTBEAT", {}); ss = last.get("SYS_STATUS", {}); rc = last.get("RC_CHANNELS", {})
    al = last.get("ALTITUDE", {}); at = last.get("ATTITUDE", {}); lp = last.get("LOCAL_POSITION", {})
    ch = " ".join(str(rc.get(f"chan{i}_raw", "-")) for i in range(1, 9))
    return (f"arm={hb.get('armedStatus','?')} mode={hb.get('flightMode','?')} "
            f"V={ss.get('voltageBattery', float('nan')):.2f} I={ss.get('currentBattery', float('nan')):.2f} "
            f"rssi={rc.get('rssi','?')} ch=[{ch}] tof={al.get('tof','?')} baro={al.get('barometer','?')} "
            f"att={at.get('roll','?')},{at.get('pitch','?')},{at.get('yaw','?')} "
            f"pos={lp.get('xPosition',0):.1f},{lp.get('yPosition',0):.1f},{lp.get('zPosition',0):.1f} "
            f"spd={lp.get('xSpeed',0):.1f},{lp.get('ySpeed',0):.1f},{lp.get('zSpeed',0):.1f}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port")
    ap.add_argument("--seconds", type=float, default=20)
    ap.add_argument("--no-heartbeat", action="store_true", help="только слушать, ничего не слать")
    ap.add_argument("--force", action="store_true", help="запускать, даже если открыт Configurator")
    ap.add_argument("--drain", type=float, default=6, help="сколько ждать затухания потока после стопа heartbeat, с")
    a = ap.parse_args()

    if configurator_running() and not a.force:
        sys.exit("Открыт BETAFPV Configurator: он держит порт. Нажми Disconnect и закрой его.")
    port = a.port or find_port()
    if not port:
        sys.exit("Дрон (USB 0493:5740) не найден.")

    os.makedirs("logs", exist_ok=True)
    logpath = time.strftime("logs/cetus_%Y%m%d_%H%M%S.jsonl")
    s = serial.Serial(port, 115200, timeout=0.02)
    time.sleep(0.1)
    s.reset_input_buffer()               # выбросить остатки прошлого сеанса (например, Configurator)
    p = Parser(); last = {}; counts = {}; first = {}; seq = 0; nbytes = 0; last_rx = None; warned = False
    t0 = time.time(); next_hb = t0; next_print = t0 + 1
    with open(logpath, "w") as log:
        while time.time() - t0 < a.seconds:
            now = time.time()
            if not a.no_heartbeat and now >= next_hb:
                s.write(heartbeat(0)); seq += 1; next_hb = now + 1.0   # как Configurator: seq всегда 0
            chunk = s.read(4096)
            if chunk:
                nbytes += len(chunk); last_rx = now
            elif last_rx is None and now - t0 > 3 and not warned:
                warned = True
                print("!! 3 с без единого байта: дрон молчит. Перевоткни USB дрона и запусти снова.", flush=True)
            for name, vals in p.feed(chunk):
                counts[name] = counts.get(name, 0) + 1
                first.setdefault(name, now)
                last[name] = vals
                log.write(json.dumps({"t": round(now - t0, 4), "msg": name, **vals}) + "\n")
                if name in ("STATUS_TEXT", "FIRMWARE_INFO", "COMMAND_ACK"):
                    print(f"[{now - t0:5.1f}s] {name} {vals}")
            if now >= next_print:
                print(f"[{now - t0:5.1f}s] " + fmt_line(last), flush=True)
                next_print = now + 1
        # Стоп heartbeat: смотрим, перестаёт ли полётник слать поток, и только потом закрываем порт
        # (закрытие порта посреди потока может «заклинить» USB-передачу полётника).
        t_stop = time.time(); stopped_after = None; tail = 0; quiet_since = t_stop
        while time.time() - t_stop < a.drain:
            chunk = s.read(4096)
            now = time.time()
            if chunk:
                tail += len(chunk); quiet_since = now
                for name, vals in p.feed(chunk):
                    log.write(json.dumps({"t": round(now - t0, 4), "msg": name, **vals}) + "\n")
            elif now - quiet_since > 1.0:
                stopped_after = quiet_since - t_stop
                break
    s.close()
    dur = t_stop - t0
    print("\n== Итог за %.1f с, порт %s" % (dur, port))
    print(f"  байт принято: {nbytes} (~{nbytes / max(dur, 1e-3):.0f} Б/с)")
    if nbytes == 0:
        print("  поток не шёл вообще: перевоткни USB дрона (вынуть, 3 с, вставить) и запусти снова")
    elif stopped_after is not None:
        print(f"  после остановки heartbeat поток прекратился через ~{stopped_after:.1f} с (ещё {tail} Б)")
    else:
        print(f"  после остановки heartbeat поток НЕ прекратился за {a.drain:.0f} с ({tail} Б)")
    for name, c in sorted(counts.items(), key=lambda kv: -kv[1]):
        print(f"  {name:16s} {c:6d}  ~{c / max(dur - (first[name] - t0), 1e-3):6.1f} Гц")
    print(f"  ошибок CRC: {p.crc_err}; неизвестные id: {p.unknown or 'нет'}")
    for name in ("FIRMWARE_INFO", "SYS_STATUS", "HEARTBEAT", "RC_CHANNELS", "LOCAL_POSITION", "ALTITUDE", "ATTITUDE"):
        if name in last:
            print(f"  последнее {name}: {last[name]}")
    print("Лог:", logpath)


if __name__ == "__main__":
    main()
