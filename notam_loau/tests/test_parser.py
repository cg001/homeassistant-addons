"""Tests für den NOTAM-Parser mit einem echten öffentlichen Briefing (FIR LOVV, 16.12.2026)."""
import json
import os
import sys
import unittest
from datetime import datetime, timezone

HIER = os.path.dirname(__file__)
sys.path.insert(0, os.path.join(HIER, "..", "src"))

from notam_parser import bewerte, coords, distance_km, parse_header, parse_notams  # noqa: E402
import notam  # noqa: E402

LOAU = (48.4094, 16.1911)
JETZT = datetime(2026, 12, 16, 9, 0, tzinfo=timezone.utc)
NAHE = {"LOAU", "LOXT", "LOWW", "LOAN", "LOAV", "LOAG", "LOAS", "LOAD", "LOBU"}
STICH = {"FELIXDORF", "TULLN", "LANGENLEBARN"}


def lade():
    with open(os.path.join(HIER, "fixtures", "pib-lovv-2026-12-16.txt"), encoding="utf-8") as f:
        return f.read()


class ParserTest(unittest.TestCase):
    def setUp(self):
        self.text = lade()
        self.notams = parse_notams(self.text)

    def test_alle_notams_gefunden(self):
        self.assertEqual(len(self.notams), self.text.count("NTM:"))
        self.assertEqual(len(self.notams), 63)

    def test_kopf(self):
        h = parse_header(self.text)
        self.assertEqual(h["pib_id"], "LOWW2612160262")
        self.assertEqual(h["gueltig_von"], datetime(2026, 12, 16, 8, 13, tzinfo=timezone.utc))

    def test_felder_ueber_seitenumbruch(self):
        # A3288/26: F und G stehen erst nach dem Seitenumbruch
        n = next(x for x in self.notams if x["id"] == "A3288/26")
        self.assertEqual(n["A"], "LOVV")
        self.assertEqual(n["D"], "1220-1340 1630-1750")
        self.assertEqual((n["F"], n["G"]), ("FL105", "FL245"))
        self.assertNotIn("Generated at", n["E"])

    def test_ohne_enddatum(self):
        n = next(x for x in self.notams if x["id"] == "M5563/24")
        self.assertEqual(n["C"], "")
        self.assertEqual(n["A"], "LIMM LOVV")

    def test_koordinaten_formate(self):
        self.assertEqual(len(coords("PSN: 481958N 0160754E")), 1)
        self.assertEqual(len(coords("IRDNING PSN 473021N0140612E")), 1)
        self.assertEqual(len(coords("N474755 E0161321 - N474752 E0161325")), 2)
        self.assertEqual(len(coords("475145.00N 0141828.00E - 463741.3N 0141844.0E")), 2)
        self.assertEqual(coords("REF AIP AUSTRIA ENR 5.1-16"), [])

    def test_entfernung(self):
        # Kran Langenlebarn (LOXT) liegt rund 10 km von LOAU
        self.assertAlmostEqual(distance_km(LOAU, coords("481958N 0160754E")[0]), 10, delta=1)

    def test_bewertung(self):
        liste = bewerte(self.notams, LOAU, 60, NAHE, jetzt=JETZT, stichworte=STICH)
        nah = {n["id"] for n in liste if n["nah"]}
        self.assertIn("B2196/26", nah)          # LOXT, Ort in Liste
        self.assertIn("B2782/26", nah)          # Drohnen Alland, 41 km
        self.assertIn("A3249/26", nah)          # Felixdorf, nur Stichwort
        self.assertNotIn("A3233/26", nah)       # Seetaleralpe, weit weg
        self.assertTrue(liste[0]["nah"])        # nahe zuerst
        aktiv = {n["id"]: n["aktiv"] for n in liste}
        self.assertTrue(aktiv["A3289/26"])      # 08:50–10:00, um 09:00 aktiv
        self.assertFalse(aktiv["A3288/26"])     # beginnt erst 12:20
        self.assertFalse(aktiv["A3234/26"])     # erst morgen

    def test_attribute_unter_recorder_grenze(self):
        liste = bewerte(self.notams, LOAU, 60, NAHE, jetzt=JETZT, stichworte=STICH)
        attr = notam.baue_attribute(parse_header(self.text), liste, {"radius_km": 60})
        self.assertLessEqual(len(json.dumps(attr, ensure_ascii=False).encode()), notam.MAX_ATTR_BYTES)
        self.assertEqual(attr["anzahl_gesamt"], 63)
        self.assertEqual(attr["anzahl_nah"], len(attr["nah"]))


if __name__ == "__main__":
    unittest.main()
