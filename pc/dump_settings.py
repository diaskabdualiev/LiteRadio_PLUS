"""Read-only dump of LiteRadio 2 SE V2 settings over USB HID (radio OFF, USB connected).
Uses only the REQUEST_INFO (0x11) read requests of stock firmware 2.0.x; nothing is written to flash."""
import sys, time, json, hid
d = [x for x in hid.enumerate() if x['vendor_id'] == 0x0483 and x['product_id'] == 0x5750]
if not d: sys.exit("LiteRadio not found")
h = hid.device(); h.open_path(d[0]['path']); h.set_nonblocking(True)
def drain():
    while h.read(64): pass
def ask(t1, t2, want):
    h.write([0, 0x11, t1, t2] + [0]*61)
    end = time.time() + 1.5
    while time.time() < end:
        r = h.read(64)
        if r and r[0] == want: return r
        time.sleep(0.005)
    return None
def stop():
    h.write([0, 0x11, 0x00, 0x01] + [0]*61); time.sleep(0.1); drain()
out = {}
stop()
out['device_info'] = ask(0x03, 0x00, 0x5a); stop()
out['lite_config'] = ask(0x02, 0x00, 0x05); stop()
out['internal_config'] = ask(0x02, 0x01, 0x06) ; stop()
out['channels'] = {}
for ch in range(1, 9):
    out['channels'][ch] = ask(0x01, ch, 0x01); stop()
out['extra_config'] = ask(0x04, 0x00, 0x08); stop()
print(json.dumps(out, indent=1))
