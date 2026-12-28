<img src="custom_components/daheimlader/brand/icon.png" alt="" width="96" align="right">

# DaheimLader für Home Assistant

Bindet die Wallbox **DaheimLader Touch PRO** lokal per Modbus TCP in Home Assistant ein, ohne Cloud und ohne evcc. Die Integration liest die Messwerte, steuert das Laden und stellt die Entitäten bereit, die andere Integrationen für PV-Überschussladen brauchen.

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

Das Abfrageintervall (Standard: 10 Sekunden) änderst du über **Konfigurieren**, die Adresse über **⋮ → Neu konfigurieren**.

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
| Sensor, anfangs deaktiviert | Maximaler/minimaler Strom Wallbox, maximaler Strom Kabel, RFID-Karte | 32–36, 54 |

### Verhalten beim Steuern

- **Laden** ist an, solange die Wallbox lädt oder auf das Fahrzeug wartet. Der Schalter zeigt also den echten Zustand und nicht den letzten Befehl.
- **Ladestrom** wird auf ganze Ampere abgerundet. Die Wallbox nimmt nur alle 4 Sekunden eine Änderung an. Kommen mehr, sendet die Integration nur den neuesten Wert.
- **Phasen:** Ein Wechsel unterbricht das Laden für etwa 2 Minuten. Während eines Wechsels lehnt die Integration einen weiteren ab.
- **Lademodus:** Nach einer älteren Fassung der Spezifikation wirken Start und Stopp nur im Modus **Authentifizierung**. Stelle ihn ein, wenn der Schalter nichts bewirkt.

## PV-Überschussladen

Die Integration rechnet keinen Überschuss aus. Das übernimmt eine andere Integration, die den Netz- oder PV-Sensor auswertet und diese Entitäten steuert:

| Aufgabe | Entität |
|---|---|
| Laden starten und stoppen | Schalter **Laden** |
| Leistung anpassen | Zahl **Ladestrom** |
| Aktuelle Ladeleistung | Sensor **Ladeleistung** |
| Fahrzeug angeschlossen | Binärsensor **Ladekabel** |

Mit dem Mindeststrom von 6 A beginnt das Laden bei etwa **1,4 kW einphasig** und **4,1 kW dreiphasig**. Stelle die Auswahl **Phasen** passend zu deiner Anlage ein und trage in der Überschuss-Integration dieselbe Phasenzahl ein.

Die Namen in den Beispielen gelten für ein deutsches Home Assistant. Deine Entitäts-IDs findest du auf der Geräteseite.

### PV Excess Control

[PV Excess Control](https://github.com/InventoCasa/PV-Excess-Control) wird über die Oberfläche eingerichtet. Lege ein Gerät mit dynamischem Strom an:

| Feld | Wert |
|---|---|
| Schalter | `switch.daheimlader_laden` |
| Current Entity | `number.daheimlader_ladestrom` |
| Min Current / Max Current | `6` / `16` |
| Current Step | `1.0` |
| Phases | `1` oder `3`, wie an der Wallbox eingestellt |

### Solar Optimizer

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
