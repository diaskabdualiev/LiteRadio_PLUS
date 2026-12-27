/* PC control for LiteRadio 2 SE V2 CC2500: the computer drives the STICKS (CH1-4) over the existing custom HID.
 * SC is the control selector: SC HIGH = laptop drives the sticks, SC mid/low = hand sticks.
 * CH7 (Cetus speed gear) is fixed to MEDIUM (1500) on air; SC no longer changes the speed.
 * SA (arm, CH5), SB (flight mode, CH6) and SD (VTX, CH8) always come from the physical switches.
 * Host -> radio, 64-byte HID OUT report (hidapi: prepend report id 0x00):
 *   [0]='P' [1]='C' [2]=version(1) [3]=flags(bit0: PC wants control)
 *   [4..5]=seq u16 LE (must change every packet) [6..7]=mask u16 LE (bits 0-3 -> CH1-4, others ignored)
 *   [8..15]=CH1..CH4 u16 LE, microseconds 988..2012 (CH1 Ail, CH2 Ele, CH3 Thr, CH4 Rud); bytes 16..63 ignored
 * Radio -> host, 16-byte HID IN status report every 50 ms while packets arrive and RF is on:
 *   [0]='P' [1]='C' [2]=state (0 manual, 1 PC active, 2 locked)
 *   [3]=switches: bit0 SA high, bits1-2 SB pos, bits3-4 SC pos (0 low,1 mid,2 high), bit5 SD high, bit7 RF on
 *   [4..5]=last seq [6]=age of last packet ms (max 255) [7]=packets received (low byte)
 *   [8..15]=CH1..CH4 actually sent on air
 * PC control only while RF is on and SC is high; no valid packet for 100 ms -> sticks, locked until SC leaves high.
 * In USB joystick mode (radio off) PC packets are ignored and nothing is sent, so the simulator joystick is untouched. */
#ifndef PC_CONTROL_H
#define PC_CONTROL_H
#include <stdint.h>

#define PC_PROTO_VERSION   1
#define PC_FLAG_ACTIVE     0x01
#define PC_TIMEOUT_MS      100
#define PC_SC_HIGH_LEVEL   1750
#define PC_CH7_FIXED_US    1500   /* Cetus speed gear: medium */

enum { PC_STATE_MANUAL = 0, PC_STATE_ACTIVE = 1, PC_STATE_LOCKED = 2 };

void PC_OnHidOut(const uint8_t *buf, uint16_t len);          /* USB IRQ context */
void PC_Apply(uint16_t *out, const uint16_t *switchesRaw);   /* mixes task, every cycle */
#endif
