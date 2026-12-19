from machine import SoftI2C, Pin
import time
from i2c import BNO08X_I2C

class LogI2C:
    def __init__(self, bus): self.b = bus
    def readfrom(self, *a): return self.b.readfrom(*a)
    def readfrom_into(self, *a): return self.b.readfrom_into(*a)
    def readfrom_mem(self, *a): return self.b.readfrom_mem(*a)
    def writeto_mem(self, *a): return self.b.writeto_mem(*a)
    def writeto(self, addr, buf, *a):
        n = self.b.writeto(addr, buf, *a)
        print("WRITE", len(buf), "bytes, ACKs", n)
        return n

int_pin = Pin(19, Pin.IN, Pin.PULL_UP)
reset_pin = Pin(18, Pin.OUT, value=1)
i2c = LogI2C(SoftI2C(scl=Pin(20), sda=Pin(21), freq=100_000))
bno = BNO08X_I2C(i2c, address=0x4b, reset_pin=reset_pin, int_pin=int_pin, debug=True)

print("INT after init:", int_pin.value())
for _ in range(20):
    if int_pin.value():
        break
    bno._new_data_interrupt = True
    bno.update_sensors()
    time.sleep_ms(5)
print("INT after drain:", int_pin.value())

print("Rate:", bno.game_quaternion.enable(100))