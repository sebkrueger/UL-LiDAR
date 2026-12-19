from machine import I2C, Pin
import time

ADDR = 0x4B
i2c = I2C(0, sda=Pin(20), scl=Pin(21), freq=400_000)
intn = Pin(19, Pin.IN, Pin.PULL_UP)
rst = Pin(18, Pin.OUT, value=1)
seq = [0] * 6

def read_packet():
    h = i2c.readfrom(ADDR, 4)
    n = (h[0] | h[1] << 8) & 0x7FFF
    if n == 0:
        return None
    p = i2c.readfrom(ADDR, n)
    return p[2], n, p[4:]

def send(chan, payload):
    n = len(payload) + 4
    i2c.writeto(ADDR, bytes([n & 0xFF, n >> 8, chan, seq[chan]]) + payload)
    seq[chan] = (seq[chan] + 1) & 0xFF

def listen(ms, label):
    t0 = time.ticks_ms()
    counts = {}
    while time.ticks_diff(time.ticks_ms(), t0) < ms:
        if intn.value() == 0:
            r = read_packet()
            if r:
                chan, n, data = r
                key = (chan, data[0] if data else None)
                if key not in counts:
                    print(label, "chan", chan, "len", n, "first bytes", bytes(data[:8]))
                counts[key] = counts.get(key, 0) + 1
    print(label, "summary (channel, report id): count", counts, "INT now", intn.value())

rst(0); time.sleep_ms(10); rst(1)
listen(1500, "after reset:")
send(2, bytes([0xF9, 0x00]))
listen(500, "product id:")
send(2, bytes([0xFD, 0x08, 0, 0, 0, 0x10, 0x27, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0]))
listen(2000, "set feature:")