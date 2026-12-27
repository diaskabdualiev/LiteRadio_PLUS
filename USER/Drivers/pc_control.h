/* PC control for LiteRadio 2 SE V2 CC2500: channels from a computer over the existing custom HID OUT endpoint.
 * Host -> radio, 64-byte HID OUT report (hidapi: prepend report id 0x00):
 *   [0]='P' [1]='C' [2]=version(1) [3]=flags(bit0: PC wants control)
 *   [4..5]=seq u16 LE (must change every packet) [6..7]=mask u16 LE (bit i -> channel i+1)
 *   [8..23]=ch1..ch8 u16 LE, microseconds 988..2012 (same units as the mixer output)
 * Radio -> host, 16-byte HID IN status report while commands arrive (every 50 ms):
 *   [0]='P' [1]='C' [2]=state(0 manual,1 PC active,2 locked) [3]=SC high
 *   [4..5]=last seq [6..7]=accepted packets [8..9]=SC raw [10..11]=CH1 out [12..13]=CH3 out [14..15]=age ms
 * Safety: CH5 (SA, arm) and CH8 (SD, VTX) always come from the physical switches.
 * PC control only while SC is high; no valid packet for 100 ms -> manual sticks and lock until SC leaves high. */
#ifndef PC_CONTROL_H
#define PC_CONTROL_H
#include <stdint.h>

#define PC_PROTO_VERSION   1
#define PC_FLAG_ACTIVE     0x01
#define PC_TIMEOUT_MS      100
#define PC_SC_HIGH_LEVEL   1750

enum { PC_STATE_MANUAL = 0, PC_STATE_ACTIVE = 1, PC_STATE_LOCKED = 2 };

void PC_OnHidOut(const uint8_t *buf, uint16_t len);          /* USB IRQ context */
void PC_Apply(uint16_t *out, const uint16_t *switchesRaw);   /* mixes task, every cycle */
#endif
