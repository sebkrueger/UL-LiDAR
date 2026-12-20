# UL-LIDAR Bodenabstandsanzeige – Aufbau- und Einbauanleitung

Schritt-für-Schritt-Anleitung für alle, die das Gerät in ein Ultraleichtflugzeug einbauen und in Betrieb nehmen. Geschrieben für die Ikarus C42; das Vorgehen gilt sinngemäß für andere ULs mit Bugradfahrwerk.

**Firmware** 0.3.3 · **Stand** 20.12.2026 · **Gilt für** Anzeigeeinheit Gehäuse v6, LIDAR Benewake TF02-Pro, Lagesensor BNO085. Die Bedienungsanleitung folgt nach dem Test auf der Hardware (siehe [README](../README.md#planned-documents-german)).

> **Informationshilfe, kein zugelassenes Instrument.** Gelandet wird nach Sicht. Wenn Anzeige und Blick nach draußen nicht zusammenpassen, gilt immer der Blick nach draußen.
>
> **Der Einbau ist eine Änderung am Ultraleichtflugzeug.** Vor dem ersten Flug mit einem Prüfer Klasse 5 (§ 104 LuftPersV) oder dem Musterbetreuer klären, ob es eine kleine oder große Änderung ist, und die Änderung dokumentieren. Grundlage ist die PAUL (Prüfer-Anweisung für UL) von DULV und DAeC, Abschnitt „Änderung von Ultraleichtflugzeugen“.

---

## Inhalt

**Teil A – So misst das Gerät und wo Messfehler entstehen**

- [A1 Messprinzip](#a1-messprinzip)
- [A2 Neigung – rechnet das Gerät selbst](#a2-neigung-rechnet-das-gerät-selbst)
- [A3 Längsversatz zur Hauptfahrwerksachse (L)](#a3-längsversatz-zur-hauptfahrwerksachse-l)
- [A4 Querneigung und halbe Spurweite (s/2)](#a4-querneigung-und-halbe-spurweite-s2)
- [A5 Fahrwerk im Flug entlastet (D)](#a5-fahrwerk-im-flug-entlastet-d)
- [A6 LIDAR nicht senkrecht](#a6-lidar-nicht-senkrecht)
- [A7 Zusammenfassung](#a7-zusammenfassung)

**Teil B – Einbau Schritt für Schritt**

1. [Änderung mit dem Prüfer abstimmen](#schritt-1-änderung-mit-dem-prüfer-abstimmen)
2. [Anzeigeeinheit vorbereiten, Software aufspielen](#schritt-2-anzeigeeinheit-vorbereiten-software-aufspielen)
3. [Einbauort des LIDAR festlegen](#schritt-3-einbauort-des-lidar-festlegen)
4. [LIDAR-Halter montieren und ausrichten](#schritt-4-lidar-halter-montieren-und-ausrichten)
5. [Kabel verlegen](#schritt-5-kabel-verlegen)
6. [Anzeigeeinheit und Powerbank im Cockpit](#schritt-6-anzeigeeinheit-und-powerbank-im-cockpit)
7. [Einbauwerte messen und eintragen](#schritt-7-einbauwerte-messen-und-eintragen)
8. [Erste Kalibrierung](#schritt-8-erste-kalibrierung)
9. [Funktionsprüfung am Boden](#schritt-9-funktionsprüfung-am-boden)
10. [Dokumentation und Flugerprobung](#schritt-10-dokumentation-und-flugerprobung)

[Checkliste zum Abhaken](#checkliste-zum-abhaken) · [Anzeigen und Meldungen](#anzeigen-und-meldungen-kurzübersicht)

---

# Teil A – So misst das Gerät und wo Messfehler entstehen

## A1 Messprinzip

![Bild 1 – Aufbau im Flugzeug](images/installation/fig01_overview.svg)

Das LIDAR unter dem Rumpf misst 100-mal pro Sekunde den Abstand zum Boden. Die Anzeigeeinheit im Cockpit zieht davon die bei der Kalibrierung gespeicherte Sensorhöhe ab und zeigt die **Höhe der Haupträder über dem Boden** in Metern mit zwei Nachkommastellen, `0,00 m` bis `9,98 m` in 2-cm-Schritten. Darüber erscheint der graue Hinweis „Im Flug“. Die Anzeige ist feiner als der Sensor: Der TF02-Pro misst auf etwa ± 5 cm genau. Die 2-cm-Schritte zeigen Änderungen früh an, sind aber kein Maß für die absolute Genauigkeit.

Damit die Zahl stimmt, muss das Gerät wissen, wo der Sensor relativ zu den Rädern sitzt und wie das Flugzeug gerade liegt. Die folgenden Abschnitte zeigen, welche Fehler ohne diese Angaben entstehen. Alle drei Einbaufehler (A3 bis A5) haben dieselbe Richtung: **Die Anzeige ist zu hoch, die Räder sind näher am Boden, als das Gerät zeigt.**

## A2 Neigung – rechnet das Gerät selbst

![Bild 2 – Neigungskorrektur](images/installation/fig02_tilt_correction.svg)

Ist das Flugzeug geneigt, misst der Laserstrahl schräg und die Strecke wird länger. Der Lagesensor (IMU) in der Anzeigeeinheit misst die Neigung, und das Gerät rechnet die schräge Strecke auf die senkrechte Höhe um. **Dafür ist nichts einzutragen.** Drei Bedingungen gelten trotzdem:

- Die Anzeigeeinheit ist **fest mit dem Flugzeug verschraubt**, denn die IMU misst die Lage des Gehäuses, nicht die des Flugzeugs.
- Das LIDAR zeigt in Bodenlage **senkrecht nach unten** (siehe A6).
- Nach dem Einbau wird **kalibriert** (Schritt 8). Dabei speichert das Gerät, wie „waagerecht“ für dieses Flugzeug aussieht.

Bei mehr als 30° Neigung meldet das Gerät „Messung gestört – Lage über 30°“, weil die Korrektur dann zu ungenau wird.

## A3 Längsversatz zur Hauptfahrwerksachse (L)

![Bild 3 – Hebelarm](images/installation/fig03_lever_arm.svg)

Beim Abfangen hebt der Pilot die Nase, das Flugzeug dreht sich dabei ungefähr um die Haupträder. Sitzt das LIDAR **genau über der Hauptfahrwerksachse**, heben sich Rad und Sensor gemeinsam – es entsteht kein Fehler. Sitzt es **vor der Achse**, hebt es sich stärker als die Räder: Die Anzeige ist um `L · sin θ` zu hoch (θ = Nickwinkel gegenüber der Bodenlage).

Fehler ohne Korrektur (Anzeige zu hoch, Nase 5° bzw. 10° höher als am Boden):

| Versatz L | θ = 5° | θ = 10° |
|---|---|---|
| 20 cm | 1,7 cm | 3,5 cm |
| 30 cm | 2,6 cm | 5,2 cm |
| 50 cm | 4,4 cm | 8,7 cm |
| 100 cm | 8,7 cm | 17,4 cm |

- Bis etwa 20–30 cm Versatz bleibt der Fehler innerhalb der Sensorgenauigkeit von ± 5 cm. In 2-cm-Schritten ist er aber schon sichtbar – deshalb L messen und eintragen, sobald das LIDAR nicht genau auf der Achse sitzt.
- **Vor der Achse** ohne eingetragenes L: Anzeige zu hoch – die gefährliche Richtung.
- **Hinter der Achse** ohne eingetragenes L: Anzeige zu niedrig – die sichere Seite.
- Mit eingetragenem L (`LIDAR_LEVER_ARM_CM`, Schritt 7) rechnet das Gerät den Versatz heraus.

> **Achtung Vorzeichen.** Die Korrektur nutzt die Nickrichtung der IMU. Ist die Einbaurichtung in `config.py` falsch (`IMU_FORWARD_AXIS`), verdoppelt die Korrektur den Fehler, statt ihn zu beseitigen: bei L = 50 cm und 8° knapp 14 cm zu hoch. Deshalb erst den Horizont-Test machen (Schritt 9b), dann L eintragen. Ein LIDAR direkt an der Achse (L = 0) ist von diesem Risiko nicht betroffen – ein guter Grund für diesen Einbauort.

## A4 Querneigung und halbe Spurweite (s/2)

![Bild 4 – Querneigung](images/installation/fig04_bank_half_track.svg)

Hängt eine Fläche, zum Beispiel bei einer Seitenwindlandung, ist das untere Rad näher am Boden als die Rumpfmitte. Das LIDAR misst aber in der Mitte. Ohne Korrektur ist die Anzeige für das untere Rad um `s/2 · sin φ` zu hoch (s = Spurweite des Hauptfahrwerks, φ = Querneigung).

Fehler ohne Korrektur (Anzeige zu hoch):

| halbe Spurweite s/2 | φ = 3° | φ = 5° | φ = 10° |
|---|---|---|---|
| 60 cm | 3,1 cm | 5,2 cm | 10,4 cm |
| 80 cm | 4,2 cm | 7,0 cm | 13,9 cm |
| 100 cm | 5,2 cm | 8,7 cm | 17,4 cm |

Mit eingetragenem s/2 (`GEAR_HALF_TRACK_CM`, Schritt 7) bezieht sich die Anzeige immer auf das **untere Rad**, egal welche Fläche hängt. Diese Korrektur hängt nicht vom Vorzeichen der IMU-Einbaurichtung ab.

## A5 Fahrwerk im Flug entlastet (D)

![Bild 5 – Fahrwerk entlastet](images/installation/fig05_gear_drop.svg)

Bei der Kalibrierung steht das Flugzeug auf den Rädern: Reifen und Federbeine sind eingefedert. Im Flug ist das Fahrwerk entlastet, die Räder hängen um den Betrag D tiefer. Ohne Korrektur zeigt das Gerät beim ersten Bodenkontakt noch D an statt 0,00 m (bei D = 4 cm also 0,04 m). Danach federt das Fahrwerk ein und die Anzeige fällt auf 0,00 m.

Mit eingetragenem D (`GEAR_DROP_CM`, Schritt 7) erreicht die Anzeige 0,00 m genau dann, wenn das frei hängende Rad den Boden berührt.

## A6 LIDAR nicht senkrecht

![Bild 6 – LIDAR ausrichten](images/installation/fig06_lidar_alignment.svg)

Das Gerät nimmt an, dass der Laserstrahl bei der Kalibrierung senkrecht nach unten zeigt. Steht das LIDAR schief, trifft der Messfleck den Boden versetzt (bei 3 m Höhe und 2° etwa 10 cm, bei 5° etwa 26 cm) und die Neigungskorrektur rechnet mit einem falschen Winkel. **Ziel: in Bodenlage senkrecht innerhalb ± 2°**, in Längs- und in Querrichtung.

## A7 Zusammenfassung

| Einbauwert | in `config.py` | Was er korrigiert | Wenn er fehlt |
|---|---|---|---|
| L – Längsversatz LIDAR zur Hauptfahrwerksachse | `LIDAR_LEVER_ARM_CM` | Abfangen (Nase hoch) | vor der Achse: Anzeige zu hoch, dahinter: zu niedrig |
| s/2 – halbe Spurweite | `GEAR_HALF_TRACK_CM` | Querneigung | Anzeige für das untere Rad zu hoch |
| D – Fahrwerk entlastet | `GEAR_DROP_CM` | hängende Räder im Flug | Anzeige beim Aufsetzen um D zu hoch |
| Längsneigung am Boden | `AIRCRAFT_GROUND_PITCH_DEG` | nur künstlicher Horizont | Horizont steht um diesen Winkel falsch |
| Einbaurichtung der IMU | `IMU_FORWARD_AXIS` | Nick- und Rollrichtung | falsches Vorzeichen bei L, Horizont verkehrt |

Alle Werte stehen ab Werk auf 0 bzw. auf der Standardrichtung. Gemessen werden sie, nachdem alles eingebaut ist (Schritt 7). Nach dem Ändern genügt ein Neustart; eine neue Kalibrierung ist dafür nicht nötig.

---

# Teil B – Einbau Schritt für Schritt

**Werkzeug und Material:** Zollstock oder Maßband, zwei Lote (Schnur mit Gewicht), Kreide oder Klebeband für Bodenmarken, digitaler Neigungsmesser oder Wasserwaage, Multimeter, PC mit `mpremote` und USB-Kabel, Kabelbinder und Kabelclips, Gummitülle oder Kantenschutz, selbstsichernde Muttern oder Schraubensicherung, Gummi-Metall-Puffer M4, ebener fester Boden (Hangar oder Piste).

## Schritt 1 – Änderung mit dem Prüfer abstimmen

1. Vorab mit einem Prüfer Klasse 5 oder dem Musterbetreuer klären: Ort und Art der LIDAR-Befestigung, Kabeldurchführung, Befestigung der Anzeigeeinheit, Einstufung als kleine oder große Änderung.
2. Mitbringen: diese Anleitung, Fotos oder Skizze des Halters, Gewicht der Teile, Stromversorgung (Powerbank, **keine** Verbindung zum Bordnetz).
3. Den Befestigungspunkt an der Struktur nur nach Freigabe bohren oder kleben.

## Schritt 2 – Anzeigeeinheit vorbereiten, Software aufspielen

Voraussetzung ist eine fertig aufgebaute Anzeigeeinheit mit bestandenem Hardwaretest (englische Unterlagen: [Gehäuse](../case/README.md), [Lötplan](solder-plan.md), [Firmware](../firmware/README.md)).

1. **Sicherung F1** (PTC 0,75 A) ist bestückt. Für Tests am Tisch war sie entbehrlich, vor dem Einbau ins Flugzeug ist sie Pflicht.
2. Step-up auf **9,0 V** eingestellt und das Poti gesichert. In der Diagnose-Ansicht später 8,8–9,2 V „U LIDAR“ prüfen.
3. **MicroPython** ist auf dem Pico. Das geht nur vor dem Einschrauben des Pico (BOOTSEL-Taste); spätere Updates laufen über USB mit `mpremote bootloader`.
4. **Anwendung aufspielen** – aus dem Ordner `firmware/` am PC:

   ```sh
   mpremote cp config.py : + cp main.py : + cp -r lib : + reset
   ```

   Läuft schon eine ältere Version, das Gerät vorher im **Wartungsstart** einschalten: **beide Tasten gedrückt halten und dabei die Powerbank einstecken**. Das Display zeigt „WARTUNG“, der Watchdog startet nicht, und `mpremote` arbeitet ungestört.
5. Nach dem Neustart zeigt der Startbildschirm die Version 0.3.3. Ohne gespeicherte Kalibrierung erscheint rot „Kalibrierung erforderlich“ – das ist vor Schritt 8 normal.

## Schritt 3 – Einbauort des LIDAR festlegen

![Bild 7 – Einbauort](images/installation/fig07_mounting_location.svg)

| Rangfolge | Ort | Einbauwert L |
|---|---|---|
| 1 – ideal | mittig unter dem Rumpf, **auf der Hauptfahrwerksachse** | L ≈ 0, nichts einzutragen, unempfindlich gegen Vorzeichenfehler |
| 2 – gut | bis ca. 30 cm **hinter** der Achse | L messen und eintragen; ohne Eintrag zeigt das Gerät eher zu wenig |
| 3 – nur mit L | **vor** der Achse | L muss eingetragen sein, sonst zeigt das Gerät zu viel |

Außerdem:

- **Bodenabstand > 15 cm** (Messbereich ab 10 cm, Kalibrierung möglich zwischen 10 und 200 cm).
- **Spritzbereich des Bugrads:** Wasser, Gras und Steinchen fliegen entlang der Rumpfmitte nach hinten. Optik mit einem kleinen Spritzschutz davor schützen oder das LIDAR bis ca. 15 cm seitlich versetzen. Bei seitlichem Versatz später den **größeren** Abstand zu einer Radmitte als s/2 eintragen.
- Nicht im Abgasstrahl, Ölnebel oder Kühlluftaustritt.
- Messfenster nach unten frei, nichts im Strahl (Radschuhe, Antennen, Stufen).
- Gut erreichbar zum Reinigen.

## Schritt 4 – LIDAR-Halter montieren und ausrichten

![Bild 8 – Halter](images/installation/fig08_bracket.svg)

1. Halter **starr an tragender Rumpfstruktur** befestigen, an dem mit dem Prüfer abgestimmten Punkt. Nicht am Federbein: Es biegt sich bei jeder Landung und schwingt, dann ändern sich Winkel und Höhe ständig. Auch nicht an Verkleidungen, Radschuhen oder Gummilagern.
2. Halter mit **Langloch oder Bogenschlitz** bauen, damit sich die Neigung des LIDAR fein einstellen lässt.
3. Flugzeug in **normaler Bodenlage** auf ebenen Boden stellen (Reifendruck korrekt, Tank wie üblich, niemand an Bord).
4. Neigungsmesser oder Wasserwaage an die Unterseite des LIDAR halten und auf **0° ± 2° längs und quer** einstellen (Bild 6).
5. Alle Schrauben mit **selbstsichernden Muttern oder Schraubensicherung** sichern. Der Halter muss spielfrei sein: Rütteln von Hand darf nichts bewegen.

## Schritt 5 – Kabel verlegen

![Bild 9 – Kabel verlegen](images/installation/fig09_cable_routing.svg)

1. Geschirmtes, 4-adriges M8-Kabel verwenden; nicht knicken, Biegeradius einhalten.
2. **Zugentlastung an beiden Enden** – am LIDAR-Halter und an der Anzeigeeinheit.
3. Durch die Rumpfhaut nur mit **Gummitülle oder Kantenschutz**.
4. **Alle 15–20 cm befestigen** (Kabelbinder, Clips), so dass nichts scheuern kann.
5. **Abstand halten** zu beweglichen Teilen: Steuerstangen, Seilzüge, Pedale, Trimmung, Sitzverstellung. Steuer in alle Endlagen bewegen und prüfen, dass nichts das Kabel berührt.
6. **Nicht entlang von Zündkabeln** und nicht durch den Motorraum führen.
7. **M8-Stecker nur stecken oder ziehen, wenn die Powerbank abgezogen ist.**

## Schritt 6 – Anzeigeeinheit und Powerbank im Cockpit

![Bild 10 – Cockpit](images/installation/fig10_cockpit.svg)

**Anzeigeeinheit**

1. Oben auf dem Instrumentenbrett **fest verschrauben**: zwei Laschen M4, Lochabstand 117 mm. Gegen Vibration Gummi-Metall-Puffer M4 unter die Laschen. Die Lage muss trotzdem stabil bleiben, denn die IMU im Gehäuse misst die Lage des Flugzeugs. Ein Gehäuse, das wackelt oder nachgibt, verfälscht die Neigungskorrektur.
2. **Links etwa 40 mm frei** lassen für den USB- und den M8-Stecker.
3. Sicht nach vorn nicht einschränken; nicht im Kopfaufschlagbereich montieren.
4. Abstand zum **Magnetkompass** halten. Nach dem Einbau die Deviation prüfen, mit Gerät und Powerbank an ihrem Platz, eingeschaltet und ausgeschaltet.

**Powerbank**

1. **Keine Powerbank mit Abschaltautomatik bei geringer Last.** Das Gerät braucht nur etwa 0,3 A bei 5 V (1,5 W); manche Powerbanks schalten sich dabei nach einiger Zeit ab. Vorher am Boden mindestens 2 Stunden laufen lassen. Eine Powerbank mit 10 000 mAh reicht für etwa 20 Stunden.
2. **Getrennt vom Bordnetz** – keine Verbindung zur Bordelektrik.
3. **Gesichert** mit Gurt, Klett oder Tasche, so dass nichts lose ist und nichts die Steuerung behindert.
4. **Nicht in der Sonne** und nicht in der Nähe des Kompasses. Nur Markengeräte verwenden.
5. USB-Kabel mit Clips fixieren, damit es nicht herausgezogen werden kann und nicht scheuert.
6. **Spannung prüfen.** USB-Quellen liefern unterschiedlich viel: je nach Powerbank und Kabel etwa 4,8 bis 5,2 V. VSYS in der Diagnose liegt wegen einer Diode auf dem Pico rund 0,2 bis 0,35 V darunter. Die gelbe Zeile „Versorgung schwach“ erscheint erst unter 4,3 V (`VSYS_WARN_LOW`); der Pico arbeitet bis 1,8 V, und die 9 V für das LIDAR überwacht eine eigene Warnung. Erscheint sie dauerhaft, ein kürzeres, dickeres USB-Kabel oder eine andere Powerbank probieren.

## Schritt 7 – Einbauwerte messen und eintragen

![Bild 11 – Einbauwerte messen](images/installation/fig11_measuring.svg)

Flugzeug in **normaler Bodenlage auf ebenem, festem Boden**, alles eingebaut, niemand an Bord – derselbe Zustand wie bei der Kalibrierung (Schritt 8).

**a) Längsversatz L** (`LIDAR_LEVER_ARM_CM`)

1. Lot von der Mitte der Hauptradachse auf den Boden fällen, Marke setzen.
2. Lot von der Mitte der LIDAR-Linse auf den Boden fällen, Marke setzen.
3. Abstand der beiden Marken **in Längsrichtung** messen.
4. LIDAR **vor** der Achse: L positiv. **Hinter** der Achse: L negativ. Genau auf der Achse: 0.

**b) Halbe Spurweite s/2** (`GEAR_HALF_TRACK_CM`)

1. Die Mitten beider Reifenaufstandsflächen auf dem Boden markieren.
2. Abstand messen (Spurweite s) und halbieren.
3. Sitzt das LIDAR nicht mittig: Abstand von der LIDAR-Marke zu beiden Reifenmitten quer messen und den **größeren** Wert eintragen.

**c) Fahrwerk entlastet D** (`GEAR_DROP_CM`)

1. a1 = LIDAR-Linse bis Boden, Flugzeug steht (niemand an Bord). Das ist die Sensorhöhe, die auch die Kalibrierung anzeigt.
2. Flugzeug anheben, **nur an den Punkten, die das Handbuch dafür nennt**, bis die Haupträder frei hängen.
3. a2 = LIDAR-Linse bis Reifenunterkante.
4. D = a2 − a1. Beide Seiten messen, den größeren Wert nehmen.
5. Lässt sich das Flugzeug nicht anheben: D vorerst auf 0 lassen und nach der Flugerprobung festlegen (Schritt 10).

**d) Längsneigung am Boden** (`AIRCRAFT_GROUND_PITCH_DEG`, nur für den künstlichen Horizont)

1. Digitalen Neigungsmesser auf die Bezugslinie des Rumpfes legen (laut Wägebericht oder Wartungshandbuch).
2. Nase hoch = positiv. Wert in Grad eintragen.

**Eintragen**

Die Werte stehen in `config.py` im Abschnitt „Aircraft and installation“. Beispiel (Werte durch die eigenen Messungen ersetzen):

```python
AIRCRAFT_GROUND_PITCH_DEG = 2.5   # Längsneigung am Boden, Nase hoch positiv
LIDAR_LEVER_ARM_CM = -12          # LIDAR 12 cm hinter der Achse
GEAR_HALF_TRACK_CM = 80           # halbe Spurweite
GEAR_DROP_CM = 4                  # Räder hängen im Flug 4 cm tiefer
```

Aufspielen im Wartungsstart (beide Tasten beim Einstecken halten):

```sh
mpremote cp config.py : + reset
```

> Erst den **Horizont-Test** (Schritt 9b) machen, dann L eintragen: Das Vorzeichen von L hängt an der Einbaurichtung der IMU.

## Schritt 8 – Erste Kalibrierung

![Bild 12 – Erste Kalibrierung](images/installation/fig12_calibration.svg)

**Bedingungen:** Flugzeug auf ebenem, festem Boden (Hangar, Piste – kein Gras), in normaler Bodenlage, in Ruhe, **Motor aus**, niemand an Bord, alles eingebaut.

1. **Rot 2 Sekunden halten**, bis der Balken voll ist. Früher loslassen oder Grün bricht ab.
2. „Taste loslassen – Nicht bewegen“: loslassen, Flugzeug nicht berühren.
3. Das Gerät misst 3 Sekunden Abstand und Lage.
4. Grüner Bildschirm „Gespeichert – Sensorhöhe 42 cm – Bodenlage gespeichert“. **Sensorhöhe mit dem Zollstock nachmessen** (LIDAR-Linse bis Boden, ± 2 cm).

Die Werte bleiben ohne Strom im Gerät gespeichert. Ein gelber Bildschirm „Kalibrierung nicht möglich“ nennt den Grund:

| Meldung | Ursache und Abhilfe |
|---|---|
| Flugzeug nicht in Ruhe | Motor läuft, Wind, jemand lehnt am Flugzeug – Ursache beseitigen |
| Kein gültiger LIDAR-Wert | Messfenster verdeckt, Kabel, LIDAR ohne Strom |
| LIDAR-Wert schwankt | unruhiger Untergrund (Gras), Halter wackelt |
| Abstand nicht 10 … 200 cm | Einbauhöhe prüfen |
| Lagesensor liefert keine Werte / unplausibel | Anzeigeeinheit prüfen, Diagnose-Ansicht |
| Einbaulage unklar (Config) | `IMU_FORWARD_AXIS` passt nicht zur Einbaulage der Anzeigeeinheit |

**Neu kalibrieren** nach jeder Änderung an LIDAR oder Anzeigeeinheit (Halter verbogen, Gerät neu verschraubt). In der Luft ist keine Kalibrierung möglich.

**Startprüfung:** Steht das Flugzeug in den ersten 15 Sekunden nach dem Einschalten still am Boden, vergleicht das Gerät die gemessenen Werte mit den gespeicherten. Weicht die Sensorhöhe um mehr als 10 cm oder die Lage um mehr als 2° ab, erscheint gelb „Werte weichen ab“ (Rot halten = neu kalibrieren, Grün = weiter). Ursachen: verbogener Halter, gelockerte Anzeigeeinheit, anderer Untergrund, platter Reifen. Nach einem Neustart in der Luft arbeitet das Gerät ohne Rückfrage mit den gespeicherten Werten.

## Schritt 9 – Funktionsprüfung am Boden

![Bild 13 – Funktionsprüfung](images/installation/fig13_checks.svg)

**a) Ansichten und Diagnose.** Mit Grün durch die Ansichten schalten: Höhe dunkel, Höhe hell, Horizont, Diagnose. In der Diagnose prüfen:

- LIDAR etwa 100 Hz und keine Fehler, Temperatur plausibel.
- Lage (IMU) etwa 100 Hz, Status OK.
- U LIDAR 8,8–9,2 V, VSYS über 4,3 V (nicht gelb markiert).
- Signalbalken grün.

**b) Horizont-Test (Einbaurichtung der IMU).** Ansicht „Horizont“ wählen.

- Nase anheben (Heck herunterdrücken): Der Horizont wandert **nach unten**.
- Rechte Fläche herunterdrücken: Der Horizont dreht **gegen den Uhrzeigersinn**, der gelbe Zeiger wandert nach links.
- Ist beides umgekehrt: Vorzeichen von `IMU_FORWARD_AXIS` in `config.py` tauschen, aufspielen, neu starten, Test wiederholen.

Nur an Stellen drücken, die das Handbuch dafür zulässt, nie am Höhenleitwerk. Der Horizont ist kein Fluginstrument; er dient zur Prüfung der Lage.

**c) Nick-Test (Hebelarm L).** Erst nach Test b und mit eingetragenem L. Heck vorsichtig herunterdrücken, so dass die Nase einige Grad steigt und die Haupträder am Boden bleiben. Die Höhenanzeige muss bei **0,00 m bleiben (höchstens 0,04 m)**. Steigt sie an: L falsch gemessen oder mit falschem Vorzeichen eingetragen.

**d) Optional: D prüfen.** Ist das Flugzeug für die Messung von D angehoben, muss die Anzeige den Abstand Reifenunterkante – Boden zeigen.

**e) Motorlauf.** Bei laufendem Motor bleibt die Höhenanzeige ruhig bei 0,00 m, der Horizont steht ruhig. Zittert der Horizont stark: weichere Gummipuffer, die Lage der Einheit muss trotzdem fest bleiben.

**f) Funk.** Bei laufendem Motor mit offener Rauschsperre (Squelch) auf mehreren Frequenzen hören, Gerät ein und aus. Bei Störungen einen Klappferrit auf das M8-Kabel setzen (oder Ferrit FB1 bestücken).

**g) Kompass.** Deviation mit Gerät und Powerbank an ihrem Platz prüfen, ein- und ausgeschaltet.

**h) Stromunterbrechung.** Powerbank kurz abziehen und wieder einstecken: Das Gerät startet und arbeitet sofort mit den gespeicherten Werten.

**i) Rollen.** Auf der Piste rollen: Die Anzeige bleibt bei 0,00–0,04 m. Auf Gras darf sie springen.

## Schritt 10 – Dokumentation und Flugerprobung

1. Änderung wie mit dem Prüfer vereinbart dokumentieren: Fotos von Halter, Kabelführung und Anzeigeeinheit, eingetragene Werte, Ergebnis der Funktionsprüfung.
2. Eingetragene Werte hier notieren:

   | Wert | gemessen am | Wert |
   |---|---|---|
   | `LIDAR_LEVER_ARM_CM` | | |
   | `GEAR_HALF_TRACK_CM` | | |
   | `GEAR_DROP_CM` | | |
   | `AIRCRAFT_GROUND_PITCH_DEG` | | |
   | `IMU_FORWARD_AXIS` | | |
   | Sensorhöhe (Kalibrierung) | | |

3. **Flugerprobung** mit dem Gerät als reine Informationshilfe. Bei jeder Landung vergleichen: Was zeigt das Gerät im Moment des Aufsetzens? Bleibt beim Aufsetzen regelmäßig ein Rest stehen (z. B. 0,04 m), ist D zu klein eingetragen. Weitere Fragen für die Testpiloten stehen im [README](../README.md#planned-documents-german).
4. Über Wasser, hohem Gras, Feldern, Schnee und sehr dunklem oder nassem Untergrund kann die Messung ausfallen oder falsch sein.

---

## Checkliste zum Abhaken

| ✓ | Punkt |
|---|---|
| ☐ | Änderung mit Prüfer Klasse 5 oder Musterbetreuer abgestimmt |
| ☐ | Sicherung F1 bestückt, Step-up 9,0 V und gesichert |
| ☐ | Firmware 0.3.3 aufgespielt |
| ☐ | LIDAR mittig an der Hauptfahrwerksachse (oder L gemessen), Bodenabstand > 15 cm |
| ☐ | Halter starr an der Struktur, nicht am Federbein, Schrauben gesichert |
| ☐ | LIDAR in Bodenlage senkrecht, 0° ± 2° längs und quer |
| ☐ | Messfenster frei, Spritzschutz oder seitlicher Versatz bei Spritzwasser |
| ☐ | Kabel geschirmt, Zugentlastung beidseitig, Tülle, alle 15–20 cm befestigt |
| ☐ | Kabel frei von Steuerung, Pedalen, Zündkabeln – in allen Steuerendlagen geprüft |
| ☐ | Anzeigeeinheit fest verschraubt (M4, Gummi-Metall-Puffer), links 40 mm frei |
| ☐ | Sicht nach vorn frei, nicht im Kopfaufschlagbereich |
| ☐ | Powerbank ohne Abschaltautomatik, gesichert, nicht in der Sonne, getrennt vom Bordnetz |
| ☐ | USB-Kabel fixiert |
| ☐ | L, s/2, D und Längsneigung gemessen und in `config.py` eingetragen |
| ☐ | Horizont-Test bestanden (Richtung stimmt) |
| ☐ | Kalibrierung gespeichert, Sensorhöhe mit Zollstock bestätigt |
| ☐ | Nick-Test: Anzeige bleibt 0,00 m |
| ☐ | Diagnose: Raten 100 Hz, U LIDAR 8,8–9,2 V |
| ☐ | Motorlauf: Anzeige und Horizont ruhig |
| ☐ | Funk ohne Störungen, Kompassdeviation geprüft |
| ☐ | Stromunterbrechung getestet |
| ☐ | Änderung dokumentiert |

## Anzeigen und Meldungen (Kurzübersicht)

| Anzeige | Bedeutung |
|---|---|
| Zahl, z. B. `1,24 m` | gültiger, aktueller Messwert: Höhe der Haupträder über dem Boden (mit eingetragenem s/2: des unteren Rads) |
| grau „Im Flug – Messung unter 10 m“ mit grünen Punkten | über 10 m oder kein Bodenecho – im Flug normal, LIDAR und Lagesensor arbeiten |
| gelb „Messung gestört“ mit Grund | Werte kommen an, sind aber nicht vertrauenswürdig: Sonne/Reflektor, Lage über 30°, zu wenige Messwerte, Temperatur |
| rot „GERÄT GESTÖRT“ mit Grund | LIDAR sendet nichts, Lagesensor ausgefallen oder Überspannung am LIDAR – auch im Flug |
| rot „Kalibrierung erforderlich“ | keine Kalibrierung gespeichert (Schritt 8) |
| gelbe Zeile oben „LIDAR-Spannung niedrig“ oder „Versorgung schwach“ | LIDAR-Spannung unter 8,0 V bzw. USB-Versorgung (VSYS) unter 4,3 V – die Zahl bleibt sichtbar |

Die Zahl erscheint nur, wenn der Messwert frisch und gültig ist. Eine Warnung bleibt mindestens eine halbe Sekunde stehen, damit nichts flackert.
