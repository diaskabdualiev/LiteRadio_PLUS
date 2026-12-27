#include "pc_control.h"
#include "stm32f1xx_hal.h"
#include "usb_device.h"
#include "usbd_customhid.h"
#include "switches.h"
#include "gimbal.h"

typedef struct {
    uint16_t ch[8];
    uint16_t mask;
    uint16_t seq;
    uint8_t  flags;
    uint32_t tick;
    uint16_t count;
} PcCmd_t;

static volatile PcCmd_t pcCmd;
static uint8_t  pcState = PC_STATE_MANUAL;
static uint8_t  statusDiv = 0;

void PC_OnHidOut(const uint8_t *buf, uint16_t len)
{
    if (len < 24 || buf[2] != PC_PROTO_VERSION) return;
    uint16_t seq = (uint16_t)(buf[4] | (buf[5] << 8));
    if (pcCmd.count != 0 && seq == pcCmd.seq) return;          /* repeated report: not fresh */
    for (int i = 0; i < 8; i++)
        pcCmd.ch[i] = (uint16_t)(buf[8 + 2 * i] | (buf[9 + 2 * i] << 8));
    pcCmd.mask  = (uint16_t)(buf[6] | (buf[7] << 8));
    pcCmd.flags = buf[3];
    pcCmd.seq   = seq;
    pcCmd.tick  = HAL_GetTick();
    pcCmd.count++;
}

static uint16_t clampUs(uint16_t v)
{
    if (v < CHANNEL_OUTPUT_MIN) return CHANNEL_OUTPUT_MIN;
    if (v > CHANNEL_OUTPUT_MAX) return CHANNEL_OUTPUT_MAX;
    return v;
}

static void put16(uint8_t *p, uint16_t v) { p[0] = (uint8_t)v; p[1] = (uint8_t)(v >> 8); }

void PC_Apply(uint16_t *out, const uint16_t *switchesRaw)
{
    PcCmd_t c;
    __disable_irq();
    c = *(PcCmd_t *)&pcCmd;
    __enable_irq();

    uint32_t now = HAL_GetTick();
    uint32_t age = now - c.tick;
    uint8_t scHigh = switchesRaw[SWC] > PC_SC_HIGH_LEVEL;
    uint8_t fresh  = (c.count != 0) && (age <= PC_TIMEOUT_MS) && (c.flags & PC_FLAG_ACTIVE);

    switch (pcState) {
    case PC_STATE_MANUAL: if (scHigh && fresh) pcState = PC_STATE_ACTIVE; break;
    case PC_STATE_ACTIVE: if (!scHigh) pcState = PC_STATE_MANUAL; else if (!fresh) pcState = PC_STATE_LOCKED; break;
    default:              if (!scHigh) pcState = PC_STATE_MANUAL; break;
    }

    if (pcState == PC_STATE_ACTIVE) {
        for (int i = 0; i < 8; i++) {
            if (i == 4 || i == 7) continue;                     /* CH5 arm, CH8 VTX: physical only */
            if (c.mask & (1u << i)) out[i] = clampUs(c.ch[i]);
            else if (i == 6) out[i] = SWITCH_MIN_VALUE;         /* SC is the PC switch: speed gear low unless PC sets it */
        }
    }

    if (c.count != 0 && age < 1000 && ++statusDiv >= 25) {    /* ~50 ms at 2 ms mixer period */
        uint8_t r[16] = {'P', 'C'};
        statusDiv = 0;
        r[2] = pcState; r[3] = scHigh;
        put16(&r[4], c.seq); put16(&r[6], c.count); put16(&r[8], switchesRaw[SWC]);
        put16(&r[10], out[0]); put16(&r[12], out[2]); put16(&r[14], (uint16_t)(age > 65535 ? 65535 : age));
        USBD_CUSTOM_HID_SendReport(&hUsbDeviceFS, r, sizeof(r));
    }
}
