# LiteRadio 2 SE — PC control (FrSky D8, CC2500)

Fork of [BETAFPV/LiteRadio_PLUS](https://github.com/BETAFPV/LiteRadio_PLUS) that lets a **laptop fly the drone through the stock radio**.
The radio keeps working as usual; flip **SC up** and the sticks (CH1–4) come from the computer over USB HID instead of your thumbs.

Tested on a **BETAFPV LiteRadio 2 SE V2 CC2500** (hardware 2.0.1, stock firmware 2.0.2) flying a **Cetus Pro** over FrSky D8.
Other LiteRadio variants (ELRS, LiteRadio 3) are **not** supported by this build.

> ⚠️ Remove propellers for every first test. You fly at your own risk. The laptop can only move the sticks;
> arming (SA) and flight mode (SB) stay on the physical switches.

## What changed vs. upstream
- `USER/Drivers/pc_control.c/.h` — PC control logic; the protocol is documented at the top of `pc_control.h`.
- HID OUT endpoint 2 → 64 bytes, status report back to the host every 50 ms.
- `mixes.c` / `frsky_d8.c` / `status.c` — hook the PC values in before the D8 packet is built.
- GCC build (`Makefile`, `gcc-port/`) — no Keil needed. Upstream Keil project is untouched.

See the full diff: `git diff bdadac9 HEAD`.

## Safety logic
- **SC high** → laptop drives CH1–4; **SC mid/low** → hand sticks.
- No valid packet for **100 ms** → hand sticks, and PC control stays **locked** until SC is moved down and back up.
- SA (arm), SB (mode), SD — always physical. CH7 (Cetus speed) is fixed to medium (1500).
- In USB-joystick mode (radio off, cable in) PC packets are ignored.
- The radio is transmit-only on D8: it does **not** know whether the drone is really armed.

## Download
Prebuilt binaries are in [Releases](../../releases):
- `…pc-control_<commit>.bin` — this firmware.
- `…gcc-stock_ac904c5.bin` — unmodified upstream code built with GCC: use it to check the GCC build alone, or to go back.

The official BETAFPV firmware can also be flashed back with BETAFPV Configurator.

## Flash (no Configurator needed)
```bash
pip install -r pc/requirements.txt
```
1. Radio **off**, USB-C connected.
2. Hold **SETUP** (not BIND!), switch the radio on, release. A “STM32 Virtual COM Port” appears.
3. `python pc/flash_ymodem.py <port> <file.bin>` — port is `/dev/cu.usbmodem*` on macOS, `/dev/ttyACM*` on Linux, `COMx` on Windows.
   `--dry-run` only builds the packets.
4. Power-cycle the radio: 3 red blinks = D8. Binding to the drone survives reflashing (the D8 ID comes from the chip UID).

The flasher speaks the stock BETAFPV bootloader protocol (YMODEM 1K, same as Configurator). It writes only the application
from `0x08008000`; the bootloader and the settings page `0x08007000` are not touched.
Tested on macOS (Apple Silicon).

## Fly from the laptop
Radio **on**, USB cable connected.
- **Dashboard:** `python pc/dashboard/server.py` → http://127.0.0.1:8765. Shows who is in control, switches, what goes on air,
  link freshness. Modes: “watch only” (default) and “laptop drives the sticks” (sliders or mouse). Throttle capped at 1300 until
  you untick the limit. Space/Esc — release. Background tab → control released after 0.7 s. “Link loss test” button.
- **Script:** `python pc/pc_control.py monitor|hold|sweep`, or from your code:
  ```python
  from pc_control import Radio
  ```
Do not run the dashboard and the script at the same time.

Suggested first test (props off): flash `gcc-stock`, check the drone responds as usual → flash `pc-control` → `monitor`,
move SC → `hold` (SC up = PC active, your sticks do nothing) → arm, `sweep --ch 3 --thr 1100 --amp 100`, motors change speed →
Ctrl+C → locked → hand sticks.

## Other tools
- `pc/device_info.py`, `pc/dump_settings.py` — read model/version/settings (radio off, on cable, read-only).
- `pc/cetus_telemetry.py` — read Cetus Pro telemetry over the **drone's** USB (BETAFPV MAVLink: attitude, IMU, ToF, optical flow,
  battery). Sends heartbeats only.

## Build
1. Download Arm GNU Toolchain 14.3 (`arm-none-eabi`) for your OS from
   [developer.arm.com](https://developer.arm.com/downloads/-/arm-gnu-toolchain-downloads) and unpack it into `toolchain/`,
   or pass `TC=/path/to/bin`.
2. `make` → `build/app.bin`. With Arm GNU 14.3 the build is byte-identical to the release binary.

## License
GPL-3.0, same as upstream (see `LICENSE`). Original code © BETAFPV and contributors.

---

### Кратко по-русски
Форк прошивки BETAFPV LiteRadio 2 SE (CC2500, FrSky D8): тумблер SC вверх — стики задаёт ноутбук по USB, иначе — руки.
Нет пакетов 100 мс — управление возвращается рукам и блокируется до SC вниз/вверх. Арм и режим — только тумблерами.
Прошивка — `pc/flash_ymodem.py` (SETUP + включение), откат — `gcc-stock` из Releases или официальная прошивка через Configurator.
Проверено в полёте на Cetus Pro. Первые испытания — без пропеллеров.
