"""Liest NOTAMs aus dem Text (pdftotext -layout) eines Austro-Control-Briefings (PIB).

Nur Standardbibliothek, damit der Parser auch ohne Home Assistant testbar ist.
"""
from __future__ import annotations

import math
import re
from datetime import datetime, timezone

RE_NTM = re.compile(r"^\s*[+*\-]?\s*NTM:\s*(\S+)")
RE_FOOTER = re.compile(r"^\s*Generated at .*Page \d+ of \d+\s*$")
RE_FIELD = re.compile(r"^\s*([A-G])\)\s*(.*)$")
RE_FROM_TO = re.compile(r"FROM:\s*(.*?)\s+C\)\s*TO:\s*(.*)$")
RE_DATE = re.compile(r"(\d{2}) ([A-Z][a-z]{2}) (\d{4}) (\d{2}):(\d{2})")
RE_VALID = re.compile(r"(\d{2} [A-Z][a-z]{2} \d{4} \d{2}:\d{2}) - (\d{2} [A-Z][a-z]{2} \d{4} \d{2}:\d{2})")
RE_PIB = re.compile(r"PIB Id:\s*(\S+)")
# Koordinaten: 484530N 0151100E | 473021N0140612E | 464739N 110515E | 475145.00N 0141828.00E
#              | N474755 E0161321
RE_COORD_A = re.compile(r"\b(\d{2})(\d{2})(\d{2})(?:\.\d+)?N\s*(\d{2,3})(\d{2})(\d{2})(?:\.\d+)?E\b")
RE_COORD_B = re.compile(r"\bN(\d{2})(\d{2})(\d{2})\s*E(\d{2,3})(\d{2})(\d{2})\b")
MONATE = {m: i for i, m in enumerate(
    ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"], 1)}
END_MARK = "End of briefing"


def parse_date(text: str):
    m = RE_DATE.search(text or "")
    if not m:
        return None
    d, mon, y, hh, mm = m.groups()
    return datetime(int(y), MONATE[mon], int(d), int(hh), int(mm), tzinfo=timezone.utc)


def coords(text: str):
    out = []
    for rx in (RE_COORD_A, RE_COORD_B):
        for la_d, la_m, la_s, lo_d, lo_m, lo_s in rx.findall(text):
            lat = int(la_d) + int(la_m) / 60 + int(la_s) / 3600
            lon = int(lo_d) + int(lo_m) / 60 + int(lo_s) / 3600
            if 45 <= lat <= 50 and 8 <= lon <= 18:
                out.append((lat, lon))
    return out


def distance_km(a, b):
    lat1, lon1, lat2, lon2 = map(math.radians, (*a, *b))
    h = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    return 6371.0 * 2 * math.asin(math.sqrt(h))


def parse_header(text: str) -> dict:
    head = text[:3000]
    out = {}
    m = RE_PIB.search(head)
    if m:
        out["pib_id"] = m.group(1)
    m = RE_VALID.search(head)
    if m:
        out["gueltig_von"] = parse_date(m.group(1))
        out["gueltig_bis"] = parse_date(m.group(2))
    return out


def parse_notams(text: str) -> list[dict]:
    """Zerlegt den Briefing-Text in NOTAM-Einträge mit den Feldern A bis G."""
    if END_MARK in text:
        text = text.split(END_MARK, 1)[0]
    notams, cur, feld = [], None, None
    for line in text.splitlines():
        if RE_FOOTER.match(line):
            continue
        m = RE_NTM.match(line)
        if m:
            cur = {"id": m.group(1), "A": "", "B": "", "C": "", "D": "", "E": [], "F": "", "G": ""}
            notams.append(cur)
            feld = None
            continue
        if cur is None:
            continue
        m = RE_FIELD.match(line)
        if m:
            feld, rest = m.group(1), m.group(2).strip()
            if feld == "A":
                cur["A"] = rest.replace("LOCATION:", "").strip()
            elif feld == "B":
                ft = RE_FROM_TO.search(rest)
                if ft:
                    cur["B"], cur["C"] = ft.group(1).strip(), ft.group(2).strip()
                else:
                    cur["B"] = rest.replace("FROM:", "").strip()
            elif feld == "D":
                cur["D"] = rest.replace("SCHEDULE:", "").strip()
            elif feld == "E":
                cur["E"] = [rest] if rest else []
            elif feld in "FG":
                cur[feld] = rest.split(":", 1)[-1].strip()
            continue
        if feld == "E" and line.strip():
            cur["E"].append(line.strip())
    for n in notams:
        n["E"] = "\n".join(n["E"]).strip()
    return [n for n in notams if n["A"] or n["E"]]


def bewerte(notams: list[dict], zentrum, radius_km: float, nahe_orte: set[str], jetzt=None,
            stichworte: set[str] | None = None) -> list[dict]:
    """Ergänzt Entfernung, Nähe und Aktivität; sortiert nahe zuerst, dann nach Entfernung.

    Nah ist ein NOTAM, wenn sein Ort (Feld A) in nahe_orte steht, eine Koordinate im Radius liegt
    oder der Text eines der Stichworte (Ortsnamen ohne Koordinaten, z. B. FELIXDORF) enthält.
    """
    jetzt = jetzt or datetime.now(timezone.utc)
    stichworte = {s.upper() for s in (stichworte or set()) if s}
    out = []
    for n in notams:
        orte = set(n["A"].split())
        stichwort = any(re.search(r"\b" + re.escape(s) + r"\b", n["E"].upper()) for s in stichworte)
        dists = [distance_km(zentrum, c) for c in coords(n["E"])]
        km = round(min(dists)) if dists else None
        von, bis = parse_date(n["B"]), parse_date(n["C"])
        out.append({
            "id": n["id"],
            "ort": n["A"],
            "von": von,
            "bis": bis,
            "zeitplan": n["D"],
            "text": n["E"],
            "unten": n["F"],
            "oben": n["G"],
            "km": km,
            "nah": bool(orte & nahe_orte) or (km is not None and km <= radius_km) or stichwort,
            "aktiv": bool(von and von <= jetzt and (bis is None or jetzt <= bis)),
        })
    out.sort(key=lambda x: (not x["nah"], x["km"] if x["km"] is not None else 9999,
                            x["von"] or datetime.max.replace(tzinfo=timezone.utc)))
    return out
