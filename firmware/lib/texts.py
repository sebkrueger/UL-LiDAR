# -*- coding: utf-8 -*-
"""All texts of the user interface, in German (the device is used by
German-speaking pilots). Code, comments and documentation are in English.

Keep the lines short: the display is 320 px wide. tests/sim_main.py checks
that every text fits.
"""

import calib
import status

# --- start-up -------------------------------------------------------------------
TITLE = "UL-LIDAR"
SUBTITLE = "Bodenabstand"
VERSION = "Version {}"
SELFTEST = "Selbsttest …"
NOT_INSTRUMENT = "Informationshilfe, kein Fluginstrument"
MAINTENANCE = "WARTUNG"
MAINTENANCE_LINES = ("USB frei für mpremote.", "Watchdog aus.", "Neu starten:",
                     "USB ab- und anstecken.")
CRASH = "SOFTWAREFEHLER"
CRASH_RESTART = "Gerät startet neu …"

# --- main view ------------------------------------------------------------------
MAIN_LABEL = "Höhe Fahrwerk"
UNIT = "m"
IN_FLIGHT = "Im Flug"
IN_FLIGHT_SUB = "Messung unter 10 m"
DISTURBED = "Messung gestört"
DISTURBED_SUB = "Keine Höhenanzeige"
FAULT = "GERÄT GESTÖRT"
FAULT_SUB = "Keine Höhenangabe"
NO_CAL_1 = "Kalibrierung"
NO_CAL_2 = "erforderlich"
NO_CAL_SUB = "Keine Werte gespeichert"
SENSOR_LIDAR = "LIDAR"
SENSOR_IMU = "Lage"
LOW_ULIDAR = "LIDAR-Spannung niedrig"
LOW_VSYS = "Versorgung schwach"

REASON = {
    status.R_LIDAR_NODATA: ("LIDAR: keine Daten", "Stecker und Kabel prüfen"),
    status.R_IMU: ("Lagesensor ausgefallen", "Gerät neu starten"),
    status.R_OVERVOLTAGE: ("LIDAR-Spannung zu hoch", "LIDAR sofort trennen!"),
    status.R_OVEREXPOSED: ("LIDAR übersteuert", "Sonne oder Reflektor"),
    status.R_STALE: ("Keine aktuellen Werte", ""),
    status.R_RATE: ("Messrate zu niedrig", ""),
    status.R_ERRORS: ("Übertragungsfehler", "Kabel prüfen"),
    status.R_TILT: ("Lage über 30°", "Korrektur ungenau"),
    status.R_TEMP: ("LIDAR-Temperatur", "außerhalb -20 … 60 °C"),
}

# --- calibration ----------------------------------------------------------------
CAL_TITLE = "Kalibrierung"
CAL_CONDITIONS = ("Flugzeug am Boden, in Ruhe", "Motor aus",
                  "Glatter, fester Boden", "(Piste, Hangar)")
CAL_HOLD = "Rot 2 s halten"
CAL_HOLDING = "Rot gedrückt halten …"
CAL_RELEASE = "Taste loslassen"
CAL_STILL = "Nicht bewegen"
CAL_MEASURING = "Messung läuft …"
CAL_OK = "Gespeichert"
CAL_OK_HEIGHT = "Sensorhöhe {} cm"
CAL_OK_ATTITUDE = "Bodenlage gespeichert"
CAL_FAILED_1 = "Kalibrierung"
CAL_FAILED_2 = "nicht möglich"
CAL_RETRY = "Rot 2 s halten: erneut"
GREEN_CANCEL = "Grün: Abbrechen"
GREEN_CONTINUE = "Grün: Weiter"

CAL_REASON = {
    calib.FAIL_IMU: "Lagesensor liefert keine Werte",
    calib.FAIL_MOTION: "Flugzeug nicht in Ruhe",
    calib.FAIL_LIDAR: "Kein gültiger LIDAR-Wert",
    calib.FAIL_SPREAD: "LIDAR-Wert schwankt",
    calib.FAIL_RANGE: "Abstand nicht 10 … 200 cm",
    calib.FAIL_AXES: "Lagesensor unplausibel",
    calib.FAIL_MOUNT: "Einbaulage unklar (Config)",
    calib.FAIL_SAVE: "Speichern fehlgeschlagen",
    calib.CANCELLED: "Abgebrochen",
}

# --- start-up check of the stored values --------------------------------------
DEV_TITLE = "Werte weichen ab"
DEV_HEIGHT = "Höhe {} cm, gesp. {} cm"
DEV_ANGLE = "Lage {}° verändert"
DEV_RECAL = "Rot 2 s halten: neu kalibrieren"

# --- horizon ----------------------------------------------------------------------
HORIZON_FAULT = "LIDAR gestört"
HORIZON_NOTE = "Kein Fluginstrument"

# --- diagnostics ------------------------------------------------------------------
DBG_TITLE = "Diagnose"
DBG_RAW = "Abstand roh"
DBG_HEIGHT = "Höhe Fahrwerk"
DBG_SIGNAL = "Signal"
DBG_NO_DATA = "keine Daten"
DBG_NO_ECHO = "kein Echo"
DBG_OVER = "übersteuert"
DBG_LIDAR = "LIDAR {} Hz  Fehler {}  {} °C"
DBG_IMU = "Lage  {} Hz  verloren {}  {}"
DBG_IMU_OK = "OK"
DBG_IMU_FAIL = "AUS"
DBG_SUPPLY = "U LIDAR {} V   VSYS {} V"
DBG_CAL = "Kalibrierung: {} cm, Lage gespeichert"
DBG_NO_CAL = "Kalibrierung: keine"
DBG_PERF = "Schleife max {} ms  Anzeige {}/s"
DBG_SYSTEM = "Laufzeit {}   Start: {}"
DBG_RESET_POWER = "Strom"
DBG_RESET_WDT = "Watchdog"
DBG_RESET_OTHER = "Reset"
DBG_LAST_ERROR = "Letzter Fehler: {}"
