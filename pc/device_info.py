import sys, time, hid
devs = [d for d in hid.enumerate() if d['vendor_id'] in (0x0483,)]
print("all HID with VID 0483:", [(hex(d['product_id']), d['product_string'], d['manufacturer_string'], d['release_number'], d['interface_number'], hex(d['usage_page'])) for d in devs])
lr = [d for d in devs if d['product_id'] == 0x5750]
if not lr:
    print("LiteRadio (0483:5750) not found"); sys.exit(1)
h = hid.device(); h.open_path(lr[0]['path']); h.set_nonblocking(True)
def ask(t1, t2):
    pkt = [0x00, 0x11, t1, t2] + [0]*61   # report id 0 + 64 bytes
    h.write(pkt)
    end = time.time() + 1.5
    while time.time() < end:
        r = h.read(64)
        if r and r[0] in (0x5a, 0x05):
            return r
        time.sleep(0.01)
ri = ask(0x03, 0x00)
print("DEVICE_INFO raw:", ri)
if ri:
    w = [ri[i] | (ri[i+1] << 8) for i in range(0, 12, 2)]
    print(f"liteRadioHardwareType={ri[2]} internalRadioType={ri[3]} throttlePos={ri[4]} hw={ri[5]}.{ri[6]}.{ri[7]} fw={ri[8]}.{ri[9]}.{ri[10]}")
ci = ask(0x02, 0x00)
print("LITE_CONFIG raw:", ci)
if ci: print(f"protocol VERSION_INDEX(build)={ci[1]} protocolIndex={ci[2]}")
ask(0x00, 0x01)  # stop request
