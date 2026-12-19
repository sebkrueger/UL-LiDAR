from machine import SoftI2C, Pin
import time
from i2c import BNO08X_I2C

int_pin = Pin(19, Pin.IN, Pin.PULL_UP)
reset_pin = Pin(18, Pin.OUT, value=1)
i2c = SoftI2C(scl=Pin(20), sda=Pin(21), freq=400_000)
print([hex(a) for a in i2c.scan()])

bno = BNO08X_I2C(i2c, address=0x4b, reset_pin=reset_pin, int_pin=int_pin)
print("Rate:", bno.game_quaternion.enable(100))

t = time.ticks_ms()
n = 0
while True:
    bno.update_sensors()
    if bno.game_quaternion.updated:
        n += 1
        yaw, pitch, roll = bno.game_quaternion.euler
        if time.ticks_diff(time.ticks_ms(), t) >= 1000:
            print("%d Hz  roll %+7.2f  pitch %+7.2f  yaw %+7.2f" % (n, roll, pitch, yaw))
            n = 0
            t = time.ticks_ms()