"""Flash LiteRadio 2 SE V2 application BIN through the stock BETAFPV bootloader (USB CDC, YMODEM).

Replicates BETAFPV Configurator src/js/firmware_flasher_LiteRadio.js byte-for-byte:
  "update\r\n" -> wait 'C' -> SOH header "Bootloader_F.bin\0<size>" -> on ACK send STX 1K packets
  -> after last ACK send EOT -> on NAK send empty SOH header.
The bootloader writes the app from 0x08008000; it does not touch itself or the settings page 0x08007000.
Usage: flash_ymodem.py PORT FILE.bin [--dry-run]
"""
import sys, time, binascii

SOH, STX, EOT, ACK, NAK, CAN, C = 0x01, 0x02, 0x04, 0x06, 0x15, 0x18, 0x43

def crc_cfg(data):  # port of Configurator CRC16_Check / CRC16_Name (CRC-ITU, init 0)
    crc = 0
    for b in data:
        crc ^= (b << 8) & 0xFF00
        for _ in range(8):
            crc = ((crc << 1) ^ 0x1021) if crc & 0x8000 else (crc << 1)
        crc &= 0xFFFF
    return crc

def crc(data):
    v = binascii.crc_hqx(bytes(data), 0)
    assert v == crc_cfg(data)
    return v

def header(size):
    p = bytearray(133); p[0], p[1], p[2] = SOH, 0x00, 0xFF
    name = b"Bootloader_F.bin\x00" + str(size).encode()
    p[3:3 + len(name)] = name
    c = crc(p[3:131]); p[131], p[132] = c >> 8, c & 0xFF
    return bytes(p)

def null_header():  # Configurator sends SOH 00 FF + zeros, CRC bytes left 0 (== CRC of zeros)
    p = bytearray(133); p[0], p[1], p[2] = SOH, 0x00, 0xFF
    assert crc(p[3:131]) == 0
    return bytes(p)

def data_packets(blob):
    pkts = []
    for i in range(0, len(blob), 1024):
        n = i // 1024 + 1
        chunk = blob[i:i + 1024].ljust(1024, b"\x00")  # Configurator Buffer is zero-filled
        p = bytearray([STX, n & 0xFF, (~n) & 0xFF]) + chunk
        c = crc(chunk); p += bytes([c >> 8, c & 0xFF])
        pkts.append(bytes(p))
    return pkts

def check_bin(blob):
    sp = int.from_bytes(blob[0:4], "little"); rv = int.from_bytes(blob[4:8], "little")
    ok = 0x20000000 <= sp <= 0x20005000 and 0x08008000 <= rv < 0x08020000
    print(f"size={len(blob)} SP=0x{sp:08X} reset=0x{rv:08X} -> {'OK' if ok else 'BAD'}")
    return ok

def hexs(b): return " ".join(f"{x:02X}" for x in b)

def main():
    port, path = sys.argv[1], sys.argv[2]; dry = "--dry-run" in sys.argv
    blob = open(path, "rb").read()
    if not check_bin(blob): sys.exit("BIN does not look like a LiteRadio app at 0x08008000")
    hdr, pkts, nh = header(len(blob)), data_packets(blob), null_header()
    print(f"header: {hexs(hdr[:40])} ... CRC {hexs(hdr[131:])}")
    print(f"data packets: {len(pkts)}, last payload {len(blob) - (len(pkts)-1)*1024} bytes")
    if dry: print("dry run, nothing sent"); return
    import serial
    s = serial.Serial(port, 115200, timeout=0.05)
    log = []
    def rx(timeout):
        end, got = time.time() + timeout, bytearray()
        while time.time() < end:
            b = s.read(256)
            if b: got += b; log.append(bytes(b))
            elif got: break
        return bytes(got)
    def wait_for(want, timeout):
        end, seen = time.time() + timeout, bytearray()
        while time.time() < end:
            b = rx(0.2); seen += b
            if CAN in b and want != CAN: return None, bytes(seen)
            for w in want:
                if w in b: return w, bytes(seen)
        return None, bytes(seen)
    pre = rx(0.3)
    if pre: print("pending before start:", pre)
    s.write(b"update\r\n")
    w, seen = wait_for([C], 10)
    print("after 'update':", seen[:80])
    if w != C: sys.exit("no 'C' from bootloader; nothing was written")
    time.sleep(0.05); rx(0.1)
    s.write(hdr)
    w, seen = wait_for([ACK, NAK], 30)
    print("after header:", hexs(seen[:16]))
    if w != ACK: sys.exit("header not ACKed")
    for i, p in enumerate(pkts, 1):
        for attempt in range(3):
            s.write(p)
            w, seen = wait_for([ACK, NAK], 5)
            if w == ACK: break
            print(f"packet {i}: {hexs(seen[:8]) or 'timeout'}, retry {attempt+1}")
        else:
            sys.exit(f"packet {i} failed; app area is incomplete -> re-run or SETUP+power and use Configurator")
        if i % 5 == 0 or i == len(pkts): print(f"packet {i}/{len(pkts)} ACK")
    s.write(bytes([EOT]))
    w, seen = wait_for([NAK, ACK, C], 5)
    print("after EOT:", hexs(seen[:8]))
    if w == ACK:
        w, seen = wait_for([C], 3); print("after ACK of EOT:", hexs(seen[:8]))
    s.write(nh)
    tail = rx(2.0)
    print("after null header:", hexs(tail[:16]) or "(nothing)")
    s.close()
    print("DONE")

if __name__ == "__main__":
    main()
