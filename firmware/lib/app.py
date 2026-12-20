"""UL-LIDAR application: main loop, views, calibration, plausibility.

One cooperative loop, no threads and no blocking waits: every pass polls the
LIDAR and the IMU, reads the buttons, updates the state and draws what has
changed. The watchdog is fed once per pass (main.py), so a hang restarts the
unit; after a watchdog restart it goes straight to the height view.

See firmware/README.md, step 2, for the behaviour in detail.
"""

import gc
import sys
import time

import calib
import machine
import status
import texts as T
import tf02pro
import views
from bno085_shtp import BNO085SHTP
from buttons import PRESSED, Button
from machine import ADC, I2C, UART, Pin
from measure import Accumulator, Attitude, Lidar, Quantizer, RateWindow, RestMonitor, age
from st7789 import ST7789

import config as C

V_DARK = 0
V_LIGHT = 1
V_HORIZON = 2
V_DEBUG = 3
VIEW_COUNT = 4

D_NONE = 0
D_HOLD = 1
D_RELEASE = 2
D_SETTLE = 3
D_MEASURE = 4
D_RESULT = 5
D_DEVIATION = 6

MAX_SHOWN_CM = 995          # one digit before the comma: 9,95 m with 5 cm steps


def read_volts(adc, divider, cal, n):
    total = 0
    for _ in range(n):
        total += adc.read_u16()
    return total / n / 65535 * C.ADC_VREF * divider * cal


def uptime_text(ms):
    s = ms // 1000
    return "{}:{:02d}:{:02d}".format(s // 3600, s // 60 % 60, s % 60)


class App:
    def __init__(self, lcd, screen, lidar_uart, imu, green, red, adc_lidar, adc_vsys,
                 cfg=C, after_wdt=False, reset_text=""):
        self.cfg = cfg
        self.lcd = lcd
        self.screen = screen
        self.imu = imu
        self.green = green
        self.red = red
        self.adc_lidar = adc_lidar
        self.adc_vsys = adc_vsys
        self.after_wdt = after_wdt
        self.reset_text = reset_text
        now = time.ticks_ms()
        self.boot_ms = now
        self.lidar = Lidar(lidar_uart, cfg)
        self.att = Attitude(cfg)
        self.quant = Quantizer(cfg.STEP_CM, cfg.HYST_CM)
        self.status = status.Status(cfg)
        self.inp = status.Inputs()
        self.rest = RestMonitor(cfg, now)
        self.cal_acc = Accumulator()
        self.lidar.sinks.append(self.rest)
        self.lrate = RateWindow(self.lidar, now)
        self.irate = RateWindow(imu, now)
        self.cal = None
        self.last_error = ""
        self.u_lidar = 0.0
        self.u_vsys = 0.0
        self._volt_ms = None
        self.read_voltages(now)
        self.load_calibration()
        self.load_last_error()

        v = cfg.VIEW_START
        self.view = v if 0 <= v < VIEW_COUNT else V_DARK
        self.main_variant = V_LIGHT if self.view == V_LIGHT else V_DARK
        self.dialog = D_NONE
        self.dialog_ms = now
        self.cal_reason = calib.OK
        self.cal_d0 = 0
        self.dev_lines = ("", "")
        self.boot_check_done = after_wdt or self.cal is None
        self.splash = True
        self.button_ms = now
        self.prev_state = None
        self.shown_cm = None

        # drawing state
        self.dirty = True
        self._key = None
        self._shown_cm = None
        self._draw_ms = None
        self._full_ms = now
        self._dlg_draw_ms = None
        # statistics for P5/P6 and the diagnostics view
        self.draws = 0
        self.draw_gap_max = 0
        self.draw_rate = 0.0
        self.draw_gap_last = 0
        self.loop_max = 0
        self.loop_max_last = 0
        self._loop_ms = now
        screen.splash(cfg.FIRMWARE_VERSION)

    # --- calibration storage --------------------------------------------------------
    def load_calibration(self):
        cal = calib.load(self.cfg.CAL_FILE)
        if cal is not None and not self.apply_calibration(cal):
            cal = None
        if cal is None:
            self.att.clear_calibration()
            self.lidar.d0 = 0.0
        self.cal = cal

    def apply_calibration(self, cal):
        if not self.att.set_calibration(cal.up):
            return False
        self.cal = cal
        self.lidar.d0 = cal.d0
        self.lidar.median.reset()
        self.quant.reset()
        return True

    def load_last_error(self):
        try:
            with open(self.cfg.ERROR_FILE) as f:
                self.last_error = f.read(200).strip()
        except OSError:
            self.last_error = ""

    # --- sensors --------------------------------------------------------------------
    def read_voltages(self, now):
        cfg = self.cfg
        last = self._volt_ms
        if last is not None and time.ticks_diff(now, last) < cfg.VOLTAGE_PERIOD_MS:
            return
        self._volt_ms = now
        self.u_lidar = read_volts(self.adc_lidar, cfg.ULIDAR_DIVIDER, cfg.ULIDAR_CAL,
                                  cfg.VOLTAGE_SAMPLES)
        self.u_vsys = read_volts(self.adc_vsys, cfg.VSYS_DIVIDER, cfg.VSYS_CAL,
                                 cfg.VOLTAGE_SAMPLES)

    def poll_sensors(self, now):
        lid = self.lidar
        lid.poll()
        imu = self.imu
        n = imu.poll()
        if n:
            att = self.att
            att.update(imu.quaternion(), now)
            lid.cos_tilt = att.cos_tilt
            lid.offset_cm = att.gear_offset_cm      # lever arm and half track
            up = att.up
            self.rest.imu(up, imu.ax_mg, imu.ay_mg, imu.az_mg, n)
            if self.dialog == D_MEASURE:
                self.cal_acc.imu(up, imu.ax_mg, imu.ay_mg, imu.az_mg, n)

    def poll_during_draw(self):
        """Hook of the display driver (lcd.poll): read the sensors before and
        between the SPI bands, so a long redraw does not starve the IMU."""
        self.poll_sensors(time.ticks_ms())

    # --- one pass of the main loop -------------------------------------------------------
    def step(self):
        now = time.ticks_ms()
        self.poll_sensors(now)
        ev_g = self.green.update(now)
        ev_r = self.red.update(now)
        if ev_g or ev_r:
            self.button_ms = now
        self.read_voltages(now)
        if self.lrate.update(now):
            self.irate.update(now)
            self.window_stats()
        if self.rest.update(now):
            self.rest_window_done(now)
        self.handle_input(now, ev_g, ev_r)
        st_changed = self.update_status(now)
        drew = self.draw(now, st_changed)
        t = time.ticks_diff(time.ticks_ms(), self._loop_ms)
        if t > self.loop_max:
            self.loop_max = t
        self._loop_ms = time.ticks_ms()
        if not drew:
            time.sleep_ms(1)

    def window_stats(self):
        """Once per second: rates for the diagnostics view and the console (P1-P6)."""
        self.draw_rate = self.draws
        self.draw_gap_last = self.draw_gap_max
        self.loop_max_last = self.loop_max
        self.draws = 0
        self.draw_gap_max = 0
        self.loop_max = 0
        if self.cfg.CONSOLE_STATS:
            lid = self.lidar
            imu = self.imu
            print("P1 LIDAR {:.0f}/s err {}  P2 IMU {:.0f}/s lost {} read gap {} ms  "
                  "P4 rx {} B  P5/P6 view {} {}/s gap {} ms  loop {} ms  free {}".format(
                      self.lrate.rate or 0, self.lrate.errors, self.irate.rate or 0, imu.lost,
                      imu.poll_gap_max, lid.peak_fill, self.view, self.draw_rate,
                      self.draw_gap_last, self.loop_max_last, gc.mem_free()))
            lid.peak_fill = 0
            imu.poll_gap_max = 0

    # --- start-up check of the stored values ---------------------------------------
    def rest_window_done(self, now):
        cfg = self.cfg
        rest = self.rest
        if self.dialog == D_DEVIATION and not rest.still:
            self.close_dialog(now)         # the aircraft moves: the note is not needed
        if self.boot_check_done:
            return
        if self.cal is None or time.ticks_diff(now, self.boot_ms) > cfg.BOOT_CHECK_WINDOW_MS:
            self.boot_check_done = True
            return
        if self.splash or self.dialog != D_NONE or not (rest.still and rest.ground):
            return
        self.boot_check_done = True
        dh = rest.mean_d - self.cal.d0
        da = self.att.deviation_deg(rest.mean_up)
        if abs(dh) > cfg.BOOT_DEV_HEIGHT_CM or da > cfg.BOOT_DEV_ANGLE_DEG:
            self.dev_lines = (T.DEV_HEIGHT.format(round(rest.mean_d), round(self.cal.d0)),
                              T.DEV_ANGLE.format(views.fmt_dec(da, 1)))
            self.open_dialog(D_DEVIATION, now)

    # --- buttons and dialogs -----------------------------------------------------------
    def open_dialog(self, d, now):
        self.dialog = d
        self.dialog_ms = now
        self.dirty = True

    def close_dialog(self, now):
        if self.dialog == D_MEASURE:
            self.lidar.sinks.remove(self.cal_acc)
        self.dialog = D_NONE
        self.dialog_ms = now
        self.dirty = True

    def fail_calibration(self, reason, now):
        if self.dialog == D_MEASURE:
            self.lidar.sinks.remove(self.cal_acc)
        self.cal_reason = reason
        self.dialog = D_RESULT
        self.dialog_ms = now
        self.dirty = True

    def handle_input(self, now, ev_g, ev_r):
        cfg = self.cfg
        d = self.dialog
        if self.splash:
            return
        if ev_r == PRESSED and d in (D_NONE, D_RESULT, D_DEVIATION):
            self.open_dialog(D_HOLD, now)
            return
        elapsed = time.ticks_diff(now, self.dialog_ms)
        if d == D_NONE:
            if ev_g == PRESSED:
                self.view = (self.view + 1) % VIEW_COUNT
                if self.view in (V_DARK, V_LIGHT):
                    self.main_variant = self.view
                self.dirty = True
            self.auto_return(now)
        elif d == D_HOLD:
            if ev_g == PRESSED or not self.red.down():
                self.close_dialog(now)
            elif self.red.held_ms(now) >= cfg.CAL_HOLD_MS:
                if age(now, self.lidar.last_valid_ms) > cfg.STALE_MS:
                    self.fail_calibration(calib.FAIL_LIDAR, now)
                elif age(now, self.imu.last_ms) > cfg.IMU_FAIL_MS:
                    self.fail_calibration(calib.FAIL_IMU, now)
                else:
                    self.open_dialog(D_RELEASE, now)
        elif d == D_RELEASE:
            if ev_g == PRESSED:
                self.close_dialog(now)
            elif not self.red.down():
                self.open_dialog(D_SETTLE, now)
        elif d == D_SETTLE:
            if ev_g == PRESSED:
                self.close_dialog(now)
            elif elapsed >= cfg.CAL_SETTLE_MS:
                self.cal_acc.reset(now)
                self.lidar.sinks.append(self.cal_acc)
                self.open_dialog(D_MEASURE, now)
        elif d == D_MEASURE:
            if ev_g == PRESSED:
                self.close_dialog(now)
            elif elapsed >= cfg.CAL_MEASURE_MS:
                self.finish_calibration(now, elapsed)
        elif d == D_RESULT:
            if ev_g == PRESSED or elapsed >= cfg.CAL_RESULT_MS:
                self.close_dialog(now)
        elif d == D_DEVIATION:
            if ev_g == PRESSED or elapsed >= cfg.DEVIATION_TIMEOUT_MS:
                self.close_dialog(now)

    def auto_return(self, now):
        """Options for the flight test (config): back to the height view automatically."""
        cfg = self.cfg
        if (self.view == V_DEBUG and cfg.DEBUG_AUTO_RETURN_S > 0
                and time.ticks_diff(now, self.button_ms) > cfg.DEBUG_AUTO_RETURN_S * 1000):
            self.view = self.main_variant
            self.dirty = True

    def finish_calibration(self, now, ms):
        self.lidar.sinks.remove(self.cal_acc)
        cfg = self.cfg

        def forward_ok(up):
            return Attitude(cfg).set_calibration(up)

        reason, d0, up = calib.evaluate(self.cal_acc, cfg, ms, forward_ok)
        self.dialog = D_RESULT
        self.dialog_ms = now
        self.dirty = True
        self.cal_reason = reason
        if reason != calib.OK:
            return
        n = self.cal.n + 1 if self.cal is not None else 1
        cal = calib.CalData(d0, up, n, cfg.FIRMWARE_VERSION)
        try:
            calib.save(cfg.CAL_FILE, cal)
        except OSError as e:
            print("calibration not saved:", e)
            self.cal_reason = calib.FAIL_SAVE
            return
        self.apply_calibration(cal)
        self.boot_check_done = True
        self.cal_d0 = round(d0)
        print("calibration stored: d0 {:.1f} cm, up {}".format(d0, up))

    # --- state of the height display ------------------------------------------------------
    def update_status(self, now):
        inp = self.inp
        inp.calibrated = self.cal is not None
        inp.u_lidar = self.u_lidar
        inp.lidar_rate = self.lrate.rate
        inp.lidar_error_share = self.lrate.error_share
        inp.tilt_deg = self.att.tilt_deg
        inp.imu_last_ms = self.imu.last_ms
        h = self.lidar.height(now)
        inp.height = h
        st = self.status
        in_flight = st.update_in_flight(h)
        state, reason = status.evaluate(now, self.lidar, inp, self.cfg, in_flight)
        changed = st.update(now, state, reason)
        if changed:
            if (self.cfg.HORIZON_AUTO_RETURN and self.view == V_HORIZON
                    and self.prev_state == status.IN_FLIGHT and st.state == status.VALUE):
                self.view = self.main_variant
                self.dirty = True
            self.prev_state = st.state
        if st.state == status.VALUE and h is not None:
            cm = self.quant.update(h)
            if cm > MAX_SHOWN_CM:
                cm = MAX_SHOWN_CM
            self.shown_cm = cm
        else:
            self.quant.reset()
            self.shown_cm = None
        return changed

    def banner(self):
        cfg = self.cfg
        if self.u_lidar < cfg.ULIDAR_WARN_LOW:
            return T.LOW_ULIDAR
        if self.u_vsys < cfg.VSYS_WARN_LOW:
            return T.LOW_VSYS
        return ""

    # --- drawing ------------------------------------------------------------------------
    def draw(self, now, st_changed):
        cfg = self.cfg
        if self.splash:
            t = time.ticks_diff(now, self.boot_ms)
            ready = self.lidar.last_ms is not None and self.imu.last_ms is not None
            if (ready and t >= cfg.SPLASH_MS) or t >= cfg.SPLASH_MAX_MS:
                self.splash = False
                self.dirty = True
            else:
                return False
        if self.dialog != D_NONE:
            return self.draw_dialog(now)
        v = self.view
        st = self.status
        if v in (V_DARK, V_LIGHT):
            key = (v, st.state, st.reason, self.banner())
            full = self.dirty or key != self._key or time.ticks_diff(now, self._full_ms) > 5000
            if full:
                self._full_ms = now
            elif st.state != status.VALUE or self.shown_cm == self._shown_cm:
                return False
            self.screen.main(v, st.state, st.reason, self.shown_cm or 0, key[3], full)
            self._key = key
            self._shown_cm = self.shown_cm
        elif v == V_HORIZON:
            fault_imu = st.state == status.FAULT and st.reason == status.R_IMU
            if fault_imu or self.cal is None:
                key = ("hz", fault_imu)
                if not self.dirty and key == self._key:
                    return False
                if fault_imu:
                    self.screen.fault(st.reason)
                else:
                    self.screen.no_cal()
                self._key = key
            else:
                if not self.dirty and self._draw_ms is not None and time.ticks_diff(
                        now, self._draw_ms) < cfg.HORIZON_MIN_INTERVAL_MS:
                    return False
                banner = T.HORIZON_FAULT if st.state == status.FAULT else ""
                self.screen.horizon(self.att.pitch, self.att.roll, cfg.HORIZON_PX_PER_DEG,
                                    banner, self.horizon_height_text())
                self._key = None
        else:
            if not self.dirty and self._draw_ms is not None and time.ticks_diff(
                    now, self._draw_ms) < 250:
                return False
            self.draw_debug(now)
            self._key = None
        self.dirty = False
        self.count_draw(now)
        return True

    def count_draw(self, now):
        if self._draw_ms is not None:
            gap = time.ticks_diff(now, self._draw_ms)
            if gap > self.draw_gap_max:
                self.draw_gap_max = gap
        self._draw_ms = now
        self.draws += 1
        self.poll_sensors(time.ticks_ms())      # what arrived during the last SPI band
        gc.collect()

    def horizon_height_text(self):
        if not self.cfg.HORIZON_SHOW_HEIGHT:
            return ""
        st = self.status.state
        if st == status.VALUE and self.shown_cm is not None:
            return views.fmt_m(self.shown_cm)
        if st == status.IN_FLIGHT:
            return T.IN_FLIGHT
        return "-,-- m"

    def draw_dialog(self, now):
        cfg = self.cfg
        d = self.dialog
        sc = self.screen
        progress = d in (D_HOLD, D_SETTLE, D_MEASURE)
        if not self.dirty:
            if not progress or (self._dlg_draw_ms is not None and time.ticks_diff(
                    now, self._dlg_draw_ms) < 100):
                return False
        elapsed = time.ticks_diff(now, self.dialog_ms)
        if d == D_HOLD:
            sc.cal_hold(self.red.held_ms(now) / cfg.CAL_HOLD_MS)
        elif d == D_RELEASE:
            sc.cal_progress(T.CAL_RELEASE, 0)
        elif d == D_SETTLE:
            sc.cal_progress(T.CAL_MEASURING, 0)
        elif d == D_MEASURE:
            sc.cal_progress(T.CAL_MEASURING, elapsed / cfg.CAL_MEASURE_MS)
        elif d == D_RESULT:
            if self.cal_reason == calib.OK:
                sc.cal_ok(self.cal_d0)
            else:
                sc.cal_failed(T.CAL_REASON.get(self.cal_reason, ""))
        elif d == D_DEVIATION:
            sc.deviation(self.dev_lines[0], self.dev_lines[1])
        self._dlg_draw_ms = now
        self.dirty = False
        self._key = None
        self.count_draw(now)
        return True

    def draw_debug(self, now):
        cfg = self.cfg
        lid = self.lidar
        imu = self.imu
        white = views.WHITE
        yellow = views.YELLOW
        red = views.RED
        grey = views.GREY_TEXT
        no_data = age(now, lid.last_ms) > cfg.LIDAR_FAIL_MS
        if no_data:
            raw, raw_col = T.DBG_NO_DATA, red
        elif lid.last_status == tf02pro.NO_ECHO:
            raw, raw_col = T.DBG_NO_ECHO, grey
        elif lid.last_status == tf02pro.OVEREXPOSED:
            raw, raw_col = T.DBG_OVER, yellow
        else:
            raw, raw_col = "{} cm".format(lid.dist_cm), white
        h = lid.height(now)
        height = views.fmt_m(h) if (h is not None and self.cal is not None) else "–"
        signal = None if no_data or lid.last_ms is None else lid.strength
        lr = self.lrate
        rate = "–" if lr.rate is None else "{:.0f}".format(lr.rate)
        col = red if no_data else (yellow if (lr.rate is not None and lr.rate < cfg.PERF_FRAMES_MIN)
                                   or lr.errors else white)
        lines = [(T.DBG_LIDAR.format(rate, lr.errors, views.fmt_dec(lid.temp_c(), 1)), col)]
        ir = self.irate
        imu_ok = age(now, imu.last_ms) <= cfg.IMU_FAIL_MS
        rate = "–" if ir.rate is None else "{:.0f}".format(ir.rate)
        lines.append((T.DBG_IMU.format(rate, imu.lost, T.DBG_IMU_OK if imu_ok else T.DBG_IMU_FAIL),
                      white if imu_ok else red))
        if self.u_lidar > cfg.ULIDAR_ALARM_HIGH:
            col = red
        elif self.u_lidar < cfg.ULIDAR_WARN_LOW or self.u_vsys < cfg.VSYS_WARN_LOW:
            col = yellow
        else:
            col = white
        lines.append((T.DBG_SUPPLY.format(views.fmt_dec(self.u_lidar, 2),
                                          views.fmt_dec(self.u_vsys, 2)), col))
        if self.cal is not None:
            lines.append((T.DBG_CAL.format(round(self.cal.d0)), white))
        else:
            lines.append((T.DBG_NO_CAL, yellow))
        lines.append((T.DBG_PERF.format(self.loop_max_last, self.draw_rate), white))
        lines.append((T.DBG_SYSTEM.format(uptime_text(time.ticks_diff(now, self.boot_ms)),
                                          self.reset_text), white))
        if self.last_error:
            lines.append((T.DBG_LAST_ERROR.format(self.last_error), yellow))
        self.screen.debug(lines, raw, raw_col, height, signal, cfg.FIRMWARE_VERSION)


# --- start-up ------------------------------------------------------------------------------
def reset_text(cause):
    if cause == getattr(machine, "WDT_RESET", 3):
        return T.DBG_RESET_WDT
    if cause == getattr(machine, "PWRON_RESET", 1):
        return T.DBG_RESET_POWER
    return T.DBG_RESET_OTHER


def save_error(text):
    try:
        with open(C.ERROR_FILE, "w") as f:
            f.write(text[:200])
    except OSError:
        pass


def run(font_dir="lib/fonts"):
    """Entry point, called by main.py."""
    machine.freq(C.CPU_FREQ, C.PERI_FREQ)
    cause = machine.reset_cause()
    after_wdt = cause == getattr(machine, "WDT_RESET", 3)
    green = Button(C.BTN_GREEN_PIN, C.DEBOUNCE_MS)
    red = Button(C.BTN_RED_PIN, C.DEBOUNCE_MS)
    lcd = ST7789(C.LCD_SPI_ID, C.LCD_SCK_PIN, C.LCD_MOSI_PIN, C.LCD_CS_PIN, C.LCD_DC_PIN,
                 C.LCD_RST_PIN, C.LCD_BL_PIN, C.LCD_SPI_BAUD, C.LCD_WIDTH, C.LCD_HEIGHT,
                 C.LCD_MADCTL, C.LCD_BGR, C.LCD_INVERT, C.BL_PWM_FREQ,
                 band_rows=C.LCD_SHOW_BAND_ROWS)
    lcd.backlight(C.BACKLIGHT_PERCENT)
    screen = None
    try:
        screen = views.Screen(lcd, font_dir)
        # Maintenance start: both buttons held at power-up -> no watchdog, REPL free
        if not after_wdt and green.raw_down() and red.raw_down():
            screen.maintenance(C.FIRMWARE_VERSION)
            print("maintenance start: main.py ends, watchdog not started")
            return None
        uart = UART(C.LIDAR_UART_ID, baudrate=C.LIDAR_BAUD, tx=Pin(C.LIDAR_TX_PIN),
                    rx=Pin(C.LIDAR_RX_PIN), rxbuf=C.UART_RXBUF, timeout=0)
        i2c = I2C(C.IMU_I2C_ID, sda=Pin(C.IMU_SDA_PIN), scl=Pin(C.IMU_SCL_PIN),
                  freq=C.IMU_I2C_FREQ)
        imu = BNO085SHTP(i2c, C.IMU_I2C_ADDR, Pin(C.IMU_INT_PIN, Pin.IN, Pin.PULL_UP),
                         Pin(C.IMU_RST_PIN, Pin.OUT, value=1), C.IMU_REPORT_INTERVAL_US)
        imu.hardware_reset()
        app = App(lcd, screen, uart, imu, green, red, ADC(Pin(C.ADC_ULIDAR_PIN)),
                  ADC(Pin(C.ADC_VSYS_PIN)), C, after_wdt, reset_text(cause))
        lcd.poll = app.poll_during_draw      # sensors are read during every SPI transfer
        print("UL-LIDAR {} started, reset cause {}, free memory {}".format(
            C.FIRMWARE_VERSION, cause, gc.mem_free()))
        wdt = machine.WDT(timeout=C.WATCHDOG_TIMEOUT_MS) if C.WATCHDOG_ENABLED else None
        while True:
            if wdt is not None:
                wdt.feed()
            app.step()
    except KeyboardInterrupt:
        raise
    except Exception as e:      # show the error, then restart (watchdog or reset)
        sys.print_exception(e)
        text = "{}: {}".format(type(e).__name__, e)
        save_error(text)
        lcd.poll = None                      # the crash screen must not touch the sensors
        try:
            if screen is not None:
                screen.crash(text)
            else:
                import gfx
                lcd.fill(0)
                gfx.text(lcd, "SOFTWAREFEHLER", 8, 20, 0xFFFF, 2)
                gfx.text(lcd, text[:38], 8, 60, 0xFFFF)
                lcd.show()
        except Exception:
            pass
        time.sleep_ms(3000)
        machine.reset()
    return None
