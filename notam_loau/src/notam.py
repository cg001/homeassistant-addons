"""NOTAM LOAU: holt das öffentliche Austro-Control-Briefing (PDF), liest die NOTAMs
und schreibt sie als Sensor in Home Assistant (über die Supervisor-API).

Keine Zugangsdaten nötig. Schreibt nur den eigenen Sensor, sonst nichts.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import time
import urllib.request
from datetime import datetime, timezone

from notam_parser import bewerte, parse_header, parse_notams

OPTIONS_FILE = "/data/options.json"
HA_API = "http://supervisor/core/api"
USER_AGENT = "HomeAssistant-NOTAM-LOAU/{ver} (Flugplatz Stockerau, Infobildschirm)"
MAX_ATTR_BYTES = 15000  # Recorder speichert Attribute nur bis 16 KB
HINWEIS = ("Nur zur Information, keine Flugvorbereitung. Quelle: Austro Control Homebriefing "
           "(öffentliches Briefing, laut Austro Control noch Einführungsphase). "
           "Verbindlich: homebriefing.com.")


def log(msg: str) -> None:
    print(f"{datetime.now().strftime('%Y-%m-%d %H:%M:%S')} {msg}", flush=True)


def lade_optionen() -> dict:
    opt = {
        "quelle_url": "https://hbr3-ops-pilot.austrocontrol.at/briefing/public",
        "intervall_minuten": 30,
        "breite": 48.4094,
        "laenge": 16.1911,
        "radius_km": 60,
        "nahe_orte": "LOAU,LOXT,LOWW,LOAN,LOAV,LOAG,LOAS,LOAD,LOBU",
        "nahe_stichworte": "STOCKERAU,TULLN,LANGENLEBARN,KORNEUBURG,HOLLABRUNN,KREMS,FELIXDORF,ALLENTSTEIG,SANKT POELTEN,ST. POELTEN",
        "entity_id": "sensor.notam_loau",
    }
    if os.path.exists(OPTIONS_FILE):
        with open(OPTIONS_FILE, encoding="utf-8") as f:
            opt.update(json.load(f))
    return opt


def hole_pdf(url: str, version: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT.format(ver=version)})
    with urllib.request.urlopen(req, timeout=60) as r:
        ctype = r.headers.get("Content-Type", "")
        data = r.read()
    if "pdf" not in ctype.lower() or not data.startswith(b"%PDF"):
        raise ValueError(f"Antwort ist kein PDF (Content-Type {ctype!r}, {len(data)} Bytes)")
    return data


def pdf_zu_text(data: bytes) -> str:
    with tempfile.NamedTemporaryFile(suffix=".pdf") as f:
        f.write(data)
        f.flush()
        res = subprocess.run(["pdftotext", "-layout", f.name, "-"], capture_output=True, timeout=60, check=True)
    return res.stdout.decode("utf-8", errors="replace")


def zeit(dt) -> str | None:
    if not dt:
        return None
    if dt.year != datetime.now(timezone.utc).year:
        return dt.strftime("%d.%m.%Y %H:%M")
    return dt.strftime("%d.%m. %H:%M")


def liste_aus(opt: dict, schluessel: str) -> set[str]:
    return {o.strip().upper() for o in str(opt.get(schluessel, "")).split(",") if o.strip()}


def baue_attribute(head: dict, liste: list[dict], opt: dict) -> dict:
    def kurz(n, volltext):
        text = n["text"] if volltext else n["text"].split("\n", 1)[0]
        grenze = 700 if volltext else 90
        if len(text) > grenze:
            text = text[: grenze - 1] + "…"
        e = {"id": n["id"], "ort": n["ort"], "von": zeit(n["von"]), "bis": zeit(n["bis"]) or "unbefristet",
             "text": text, "km": n["km"], "aktiv": n["aktiv"]}
        if volltext:
            e.update({"zeitplan": n["zeitplan"], "unten": n["unten"], "oben": n["oben"]})
        return e

    nah = [kurz(n, True) for n in liste if n["nah"]]
    fir = [kurz(n, False) for n in liste if not n["nah"]]
    attr = {
        "friendly_name": "NOTAM LOAU",
        "icon": "mdi:alert-octagram-outline",
        "unit_of_measurement": "NOTAMs",
        "anzahl_gesamt": len(liste),
        "anzahl_nah": len(nah),
        "radius_km": opt["radius_km"],
        "pib_id": head.get("pib_id"),
        "gueltig": f"{zeit(head.get('gueltig_von'))} – {zeit(head.get('gueltig_bis'))} UTC",
        "abgerufen": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "hinweis": HINWEIS,
        "nah": nah,
        "fir": fir,
    }
    # Unter der Recorder-Grenze bleiben: zuerst FIR-Liste kürzen, dann Volltexte
    while len(json.dumps(attr, ensure_ascii=False).encode()) > MAX_ATTR_BYTES and attr["fir"]:
        attr["fir"].pop()
        attr["fir_gekuerzt"] = True
    while len(json.dumps(attr, ensure_ascii=False).encode()) > MAX_ATTR_BYTES and attr["nah"]:
        attr["nah"].pop()
        attr["nah_gekuerzt"] = True
    return attr


def setze_sensor(entity_id: str, state, attr: dict) -> None:
    token = os.environ.get("SUPERVISOR_TOKEN")
    if not token:
        raise RuntimeError("SUPERVISOR_TOKEN fehlt (homeassistant_api in config.yaml?)")
    body = json.dumps({"state": state, "attributes": attr}, ensure_ascii=False).encode()
    req = urllib.request.Request(f"{HA_API}/states/{entity_id}", data=body, method="POST",
                                 headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        if r.status not in (200, 201):
            raise RuntimeError(f"HA-API antwortet {r.status}")


def ein_lauf(opt: dict, version: str, letzte_attr: dict | None) -> dict | None:
    try:
        text = pdf_zu_text(hole_pdf(opt["quelle_url"], version))
        head = parse_header(text)
        notams = parse_notams(text)
        if not notams:
            raise ValueError("keine NOTAMs im Briefing gefunden (Format geändert?)")
        liste = bewerte(notams, (float(opt["breite"]), float(opt["laenge"])), float(opt["radius_km"]),
                        liste_aus(opt, "nahe_orte"), stichworte=liste_aus(opt, "nahe_stichworte"))
        attr = baue_attribute(head, liste, opt)
        setze_sensor(opt["entity_id"], attr["anzahl_nah"], attr)
        log(f"OK: {attr['anzahl_gesamt']} NOTAMs, davon {attr['anzahl_nah']} im Umkreis, PIB {attr['pib_id']}")
        return attr
    except Exception as e:  # noqa: BLE001 – Lauf darf nie die App beenden
        log(f"FEHLER: {e}")
        attr = dict(letzte_attr or {"friendly_name": "NOTAM LOAU", "icon": "mdi:alert-octagram-outline",
                                    "hinweis": HINWEIS, "nah": [], "fir": []})
        attr["fehler"] = str(e)[:300]
        attr["fehler_seit"] = attr.get("fehler_seit") or datetime.now(timezone.utc).isoformat(timespec="seconds")
        try:
            setze_sensor(opt["entity_id"], "unavailable" if letzte_attr is None else letzte_attr.get("anzahl_nah", 0), attr)
        except Exception as e2:  # noqa: BLE001
            log(f"FEHLER beim Setzen des Sensors: {e2}")
        return letzte_attr


def main() -> None:
    version = os.environ.get("ADDON_VERSION", "dev")
    opt = lade_optionen()
    intervall = max(15, int(opt["intervall_minuten"])) * 60
    log(f"NOTAM LOAU {version} startet, Intervall {intervall // 60} min, Quelle {opt['quelle_url']}")
    letzte = None
    while True:
        letzte = ein_lauf(opt, version, letzte)
        time.sleep(intervall)


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--test-text":
        # Probelauf ohne Netz und ohne HA: Text-Datei auswerten und Attribute ausgeben
        o = lade_optionen()
        t = open(sys.argv[2], encoding="utf-8").read()
        lst = bewerte(parse_notams(t), (o["breite"], o["laenge"]), o["radius_km"],
                      liste_aus(o, "nahe_orte"), stichworte=liste_aus(o, "nahe_stichworte"))
        print(json.dumps(baue_attribute(parse_header(t), lst, o), ensure_ascii=False, indent=1))
    else:
        main()
