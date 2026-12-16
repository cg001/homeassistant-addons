# NOTAM LOAU

Home-Assistant-App für den Flugplatz Stockerau (LOAU). Sie holt alle 30 Minuten das
**öffentliche NOTAM-Briefing der FIR Wien (LOVV)** von Austro Control und stellt die NOTAMs
als Sensor `sensor.notam_loau` bereit.

> **Nur zur Information, keine Flugvorbereitung.** Austro Control kennzeichnet das neue
> Homebriefing (Quelle dieser App) noch als Einführungsphase. Verbindlich ist
> [homebriefing.com](https://www.homebriefing.com).

## Was die App tut
1. Lädt das PDF von `https://hbr3-ops-pilot.austrocontrol.at/briefing/public` (kein Konto nötig).
2. Wandelt es mit `pdftotext` in Text und liest jedes NOTAM (Felder A bis G).
3. Markiert NOTAMs als **nah**, wenn
   - der Ort (Feld A) in `nahe_orte` steht, oder
   - eine Koordinate im Text im Umkreis `radius_km` um `breite`/`laenge` liegt, oder
   - der Text eines der `nahe_stichworte` enthält (Gebiete ohne Koordinaten, z. B. FELIXDORF).
4. Schreibt den Sensor über die Home-Assistant-API. Sonst ändert die App nichts.

Das öffentliche Briefing ist ein **Gebiets-Briefing** (Strecke, Warnungen, Gebiete, Hindernisse).
Flugplatz-NOTAMs einzelner Plätze (z. B. LOWW-Pisten) enthält es nicht.

## Sensor
- Zustand: Anzahl der nahen NOTAMs
- Attribute: `nah` (Volltext, Zeitplan, Höhen, Entfernung), `fir` (übrige, nur erste Zeile),
  `anzahl_gesamt`, `pib_id`, `gueltig`, `abgerufen`, `hinweis`, bei Störung `fehler`
- Zeiten in UTC. Attribute bleiben unter 16 KB (Grenze des Recorders).
- Der Sensor wird von der App gesetzt und ist nach einem Neustart von Home Assistant bis zum
  nächsten Abruf (höchstens `intervall_minuten`) leer.

## Beispiel-Karte (Markdown)
```yaml
type: markdown
content: >-
  {% for n in state_attr('sensor.notam_loau','nah') or [] %}
  **{{ n.id }}** {{ n.ort }} · {{ n.von }}–{{ n.bis }} UTC{% if n.km %} · {{ n.km }} km{% endif %}

  {{ n.text }}

  {% endfor %}
```

## Optionen
| Option | Standard | Bedeutung |
|---|---|---|
| `quelle_url` | Austro-Control-Briefing | Adresse des PDF |
| `intervall_minuten` | 30 | Abrufabstand (15 bis 1440) |
| `breite`, `laenge` | LOAU | Mittelpunkt für die Entfernung |
| `radius_km` | 60 | Umkreis für „nah“ |
| `nahe_orte` | LOAU, LOXT, LOWW, … | ICAO-Orte, die immer als nah gelten |
| `nahe_stichworte` | STOCKERAU, TULLN, … | Ortsnamen im Text, die als nah gelten |
| `entity_id` | `sensor.notam_loau` | Name des Sensors |

## Entwicklung
Tests ohne Netz und ohne Home Assistant:
```
python3 -m unittest discover -s notam_loau/tests -v
python3 notam_loau/src/notam.py --test-text notam_loau/tests/fixtures/pib-lovv-2026-12-16.txt
```
