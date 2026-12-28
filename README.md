<img src="custom_components/daheimlader/brand/icon.png" alt="" width="96" align="right">

# DaheimLader für Home Assistant

Bindet die Wallbox **DaheimLader Touch PRO** lokal per Modbus TCP in Home Assistant ein, ohne Cloud und ohne evcc. Die Integration liest die Messwerte, steuert das Laden und lädt auf Wunsch mit PV-Überschuss. Netzbezug und Solarleistung kommen dabei aus Sensoren, die du frei auswählst.

> Inoffizielles Projekt, keine Verbindung zur DaheimLaden GmbH. Grundlage ist die Modbus/TCP-Spezifikation des Herstellers vom 28.07.2026.

## Voraussetzungen

- Home Assistant 2026.3 oder neuer
- DaheimLader Touch PRO mit Firmware `AC_M3W_3.11STP` oder neuer
- Wallbox per LAN oder WLAN im selben Netzwerk, am besten mit fester IP-Adresse
- Kein zweites System, das die Wallbox gleichzeitig steuert. Entferne sie in evcc, bevor du die Integration einrichtest.

Smart PRO und Business PRO haben laut Spezifikation dieselben Register, sind aber nicht getestet.

## Installation

### HACS

1. HACS öffnen, dann oben rechts **⋮ → Benutzerdefinierte Repositories**.
2. `https://github.com/micha3l41/DaheimladerHA` als Typ **Integration** hinzufügen.
3. **DaheimLader** herunterladen und Home Assistant neu starten.

### Manuell

Den Ordner `custom_components/daheimlader` nach `config/custom_components/` kopieren und Home Assistant neu starten.

## Einrichtung

1. **Einstellungen → Geräte & Dienste → Integration hinzufügen → DaheimLader**.
2. IP-Adresse der Wallbox eingeben. Der Port ist normalerweise `502`.

Abfrageintervall (Standard: 10 Sekunden) und Überschussladen stellst du über **Konfigurieren** ein, die Adresse über **⋮ → Neu konfigurieren**.

### Anfangszustand: automatisch laden

Bei der ersten Einrichtung stellt die Integration den **Lademodus** einmalig auf **Plug & Charge**. Die Wallbox lädt ein Fahrzeug dann automatisch, sobald es angeschlossen wird, auch wenn Home Assistant nicht läuft. Eine RFID-Karte ist dafür nicht nötig, es kann also jeder laden, der Zugang zur Wallbox hat. Wenn du das nicht möchtest, stelle den Lademodus auf **Authentifizierung**. Die Integration ändert ihn danach nur noch für das Überschussladen.

## Entitäten

| Typ | Entität | Register |
|---|---|---|
| Schalter | Laden (Start/Stopp) | 95, Anzeige aus 0 |
| Zahl | Ladestrom in A | 91, Grenzen aus 34 und 32 |
| Auswahl | Phasen (1-phasig/3-phasig) | 186, Anzeige aus 184 |
| Auswahl | Lademodus (Plug & Charge/Authentifizierung) | 93 |
| Binärsensor | Ladekabel | 2 |
| Sensor | Ladezustand, Fehler | 0, 4 |
| Sensor | Ladeleistung, Leistung L1–L3 | 12–24 |
| Sensor | Strom L1–L3 | 6–10 |
| Sensor | Spannung L1–L3 | 109–113 |
| Sensor | Zählerstand (für das Energie-Dashboard geeignet) | 28 |
| Sensor | Geladene Energie, Ladezeit | 72, 78 |
| Sensor | Phasenwechsel | 188 |
| Schalter, Sensor | Überschussladen, Verfügbarer Überschuss (nur mit mindestens einem Sensor) | – |
| Sensor, anfangs deaktiviert | Maximaler/minimaler Strom Wallbox, maximaler Strom Kabel, RFID-Karte | 32–36, 54 |

### Verhalten beim Steuern

- **Laden** ist an, solange die Wallbox lädt oder auf das Fahrzeug wartet. Der Schalter zeigt also den echten Zustand und nicht den letzten Befehl.
- **Ladestrom** wird auf ganze Ampere abgerundet. Die Wallbox nimmt nur alle 4 Sekunden eine Änderung an. Kommen mehr, sendet die Integration nur den neuesten Wert.
- **Phasen:** Ein Wechsel unterbricht das Laden für etwa 2 Minuten. Während eines Wechsels lehnt die Integration einen weiteren ab.
- **Lademodus:** Nach einer älteren Fassung der Spezifikation wirken Start und Stopp nur im Modus **Authentifizierung**. Stelle ihn ein, wenn der Schalter nichts bewirkt.

## PV-Überschussladen

Überschussladen ist freiwillig und anfangs aus. Alle Sensoren sind optional; sobald einer ausgewählt ist, erscheint der Schalter **Überschussladen**.

### Einrichten

1. **Einstellungen → Geräte & Dienste → DaheimLader → Konfigurieren** öffnen und die Sensoren auswählen:

   | Feld | Bedeutung |
   |---|---|
   | Sensor für Netzbezug | Leistung am Hausanschluss, positiv bei Bezug, negativ bei Einspeisung. Empfohlen. |
   | Vorzeichen umkehren | Einschalten, wenn dein Sensor es andersherum anzeigt. |
   | Sensor für Einspeisung | Nur nötig, wenn der Netzsensor bei Einspeisung 0 statt eines negativen Werts anzeigt. |
   | Sensor für Solarleistung | Obergrenze für das Auto. So wird kein Hausspeicher ins Auto entladen. Ohne Netzsensor zählt die gesamte Solarleistung als Überschuss, der Hausverbrauch bleibt unberücksichtigt. |
   | Startverzögerung | So lange muss der Überschuss reichen, bevor das Laden startet (Standard: 2 Minuten). |
   | Stoppverzögerung | So lange lädt das Auto bei zu wenig Überschuss mit Mindeststrom weiter (Standard: 5 Minuten). |

   Auswählbar sind Sensoren der Geräteklasse „Leistung“ in W oder kW, keine Energiezähler in kWh.
2. Auswahl **Phasen** passend zur Anlage einstellen. Mit 6 A Mindeststrom beginnt das Laden bei etwa **1,4 kW einphasig** und **4,1 kW dreiphasig**.
3. Schalter **Überschussladen** einschalten.

Beim Einschalten stellt die Integration den Lademodus auf **Authentifizierung**, damit das Laden nicht schon beim Einstecken beginnt. Beim Ausschalten stellt sie Lademodus und Ladestrom von vorher wieder her. War vorher Plug & Charge aktiv, lädt ein angeschlossenes Fahrzeug dann sofort. Schalte Überschussladen aus, bevor du die Integration entfernst.

### So wird geregelt

`Verfügbarer Überschuss = Ladeleistung − Netzbezug + Einspeisung`, höchstens die Solarleistung. Nicht ausgewählte Sensoren werden weggelassen.

- Der Ladestrom folgt dem Überschuss in ganzen Ampere, höchstens alle 30 Sekunden.
- Reicht der Überschuss nicht mehr, lädt das Auto während der Stoppverzögerung mit Mindeststrom weiter und bezieht dabei etwas Netzstrom.
- Liefert ein Sensor keinen Wert, gilt der Überschuss als 0.
- Solange **Überschussladen** an ist, überschreibt die Regelung Änderungen an **Laden**, **Ladestrom** und **Lademodus**.
- Ein Hausspeicher, der gerade lädt, hat Vorrang: Was in den Speicher fließt, zählt nicht als Überschuss.
- Die Phasen werden nicht automatisch umgeschaltet.

### Alternative: eine andere Integration regelt

Statt der eingebauten Regelung kann eine andere Integration die Entitäten **Laden** und **Ladestrom** steuern. Lass **Überschussladen** dann ausgeschaltet, sonst arbeiten beide gegeneinander, und stelle den Lademodus selbst auf **Authentifizierung**. Die Namen in den Beispielen gelten für ein deutsches Home Assistant.

#### PV Excess Control

[PV Excess Control](https://github.com/InventoCasa/PV-Excess-Control) wird über die Oberfläche eingerichtet. Lege ein Gerät mit dynamischem Strom an:

| Feld | Wert |
|---|---|
| Schalter | `switch.daheimlader_laden` |
| Current Entity | `number.daheimlader_ladestrom` |
| Min Current / Max Current | `6` / `16` |
| Current Step | `1.0` |
| Phases | `1` oder `3`, wie an der Wallbox eingestellt |

#### Solar Optimizer

[Solar Optimizer](https://github.com/jmcollin78/solar_optimizer) braucht für ein Gerät mit variabler Leistung diese Angaben (Beispiel einphasig):

```yaml
name: "Wallbox"
entity_id: "switch.daheimlader_laden"
power_min: 1380        # 6 A × 230 V
power_max: 3680        # 16 A × 230 V
power_step: 230        # 1 A × 230 V
power_entity_id: "number.daheimlader_ladestrom"
change_power_service: "number/set_value"
convert_power_divide_factor: 230
action_mode: "service_call"
activation_service: "switch/turn_on"
deactivation_service: "switch/turn_off"
duration_min: 15
duration_stop_min: 15
duration_power_min: 1
check_usable_template: "{{ is_state('binary_sensor.daheimlader_ladekabel', 'on') }}"
```

Für drei Phasen gelten `power_min: 4140`, `power_max: 11040`, `power_step: 690` und `convert_power_divide_factor: 690`.

Die Felder können sich mit neuen Versionen ändern. Maßgeblich ist die Dokumentation der jeweiligen Integration.

### Wichtig: kein Rückfallwert bei Ausfall

Die PRO-Modelle haben laut Spezifikation keine Register für einen sicheren Strom bei Verbindungsabbruch (87 und 89). Fällt Home Assistant während des Ladens aus, regelt niemand mehr nach, und das Auto lädt gegebenenfalls mit Netzstrom weiter. Der Ladestrom ist deshalb **kein Schutz vor Überlastung**. Leitung, Absicherung und maximaler Strom müssen an der Wallbox selbst richtig eingestellt sein.

## Fehlersuche

- **Keine Modbus-Verbindung:** IP-Adresse und Firmware prüfen und evcc oder andere Modbus-Clients trennen.
- **Laden startet nicht:** Den Lademodus prüfen, siehe oben. Manche Fahrzeuge schlafen nach einer Pause ein und müssen geweckt werden.
- **Fehler melden:** Auf der Geräteseite die Diagnose herunterladen und an ein [Issue](https://github.com/micha3l41/DaheimladerHA/issues) anhängen. IP-Adresse, Seriennummer und RFID-Karte werden darin geschwärzt.

Ausführliches Protokoll in der `configuration.yaml`:

```yaml
logger:
  logs:
    custom_components.daheimlader: debug
```

## Entwicklung

Die Tests laufen gegen eine simulierte Wallbox:

```bash
pip install -r requirements_test.txt
pytest
ruff check . && ruff format --check .
```

## Lizenz

[MIT](LICENSE)
