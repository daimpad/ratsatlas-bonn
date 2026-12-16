"""Seite „Ratsgeschehen in Zahlen“ (pipeline/inzahlen.py, Phase 1, 16.12.2026): Zählregeln an erfundenen Daten."""
import json
import re
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from pipeline import gebietsseiten, inzahlen

THEMA = SimpleNamespace(key="verkehr", titel="Verkehr und Mobilität", pfad="thema/verkehr-und-mobilitaet/", seit="2025-11-01")


def _p(ref, datum, typ="Beschlussvorlage", **kw):
    return {"reference": ref, "name": f"Titel {ref}", "paper_type": typ, "date": datum, "superordinated": [],
            "parties": ["Verwaltung"] if typ in ("Beschlussvorlage", "Stellungnahme der Verwaltung") else [],
            "originators": [], "themes": [], "locations": [], "process": [], "steps": [], "amt": "61 Stadtplanungsamt", **kw}


def _schritt(datum, ergebnis, gremium="Rat"):
    return {"typ": "entscheidung", "label": gremium, "date": datum, "result": ergebnis}


PAPERS_ORT = [
    # am ersten Tag des Fensters (16.12.2025) nicht mehr gezählt, wie die Karte
    _p("250900", "2025-12-16", steps=[_schritt("2025-12-20", "ungeändert beschlossen")]),
    _p("260001", "2025-12-17", process=[{"gremium": "Rat"}, {"gremium": "Bezirksvertretung Bonn"}],
       themes=[{"theme": "verkehr"}, {"theme": "bauen"}], locations=[{"confidence": "mittel"}, {"confidence": "hoch"}],
       steps=[_schritt("2026-03-01", "geändert beschlossen"), _schritt("2026-02-01", "vertagt", "Hauptausschuss")]),
    _p("260002 ST", "2026-02-01", "Stellungnahme der Verwaltung", superordinated=[{"reference": "260001"}],
       amt="66 Tiefbauamt", locations=[{"confidence": "niedrig"}]),
]
PAPERS_OHNE = [
    _p("260100", "2026-05-01", "Antrag", amt="01-2 Ratsbüro", parties=["Grüne", "SPD"],
       originators=[{"actor": "Grüne", "actor_type": "Fraktion/Gruppe"},
                    {"actor": "SPD-Bezirksfraktion Beuel", "actor_type": "Bezirksfraktion"}],
       steps=[_schritt("2026-06-01", "abgelehnt", "Bezirksvertretung Beuel"), _schritt(None, "ungeändert beschlossen")]),
    _p("260101", "2026-06-01", "Kleine Anfrage", amt="01-2 Ratsbüro", parties=["Volt"],
       originators=[{"actor": "Volt", "actor_type": "Fraktion/Gruppe"}],
       steps=[_schritt("2026-07-01", "zurückgezogen")]),
    _p("260102", "2026-07-01", "Anregungen und Beschwerden", amt="01-2 Ratsbüro", parties=["Einwohner:innen"],
       steps=[_schritt("2026-08-01", "Formelle Annahme der Anregung und Beschwerde")]),
    _p("260103", "2026-08-01", "Tagesordnungspunkte in nichtöffentlicher Sitzung", amt=None, parties=[]),
    _p("251050", "2025-10-15", "Antrag", parties=["CDU"],   # vor der Wahlperiode und vor dem Fenster
       originators=[{"actor": "CDU", "actor_type": "Fraktion/Gruppe"}]),
]


def _site(tmp):
    site = Path(tmp)
    base = site / "data" / "export" / "bonn"
    for d in ("ortsteile", "ohne-ortsbezug", "dossiers"):
        (base / d).mkdir(parents=True)
    (base / "index.json").write_text(json.dumps({
        "zahlen": {"seit": "2025-12-16", "bis": "2026-12-16"}, "aktuell": {"heute": "2026-12-16"},
        "ortsteile": [{"name": "Endenich", "slug": "endenich", "stadtbezirk": "Bonn", "count": 3, "jahr": 2}],
        "bezirke": [{"name": "Bonn", "slug": "bonn", "count": 0, "jahr": 2}],
        "ohne_ortsbezug": [{"jahr": "2026", "count": 5}]}), encoding="utf-8")
    (base / "ortsteile" / "endenich.json").write_text(json.dumps({"papers": PAPERS_ORT}), encoding="utf-8")
    (base / "ohne-ortsbezug" / "2026.json").write_text(json.dumps({"papers": PAPERS_OHNE}), encoding="utf-8")
    (base / "zeit.json").write_text(json.dumps({
        "months": ["2025-10", "2025-11", "2025-12", "2026-01", "2026-12"],
        "terms": [{"name": "11. Wahlperiode", "start": "2020-11-01", "end": "2025-10-31"},
                  {"name": "12. Wahlperiode", "start": "2025-11-01", "end": "2030-10-31"}],
        "meetings": [{"date": "2026-12-17", "time": "18:00", "gremium": "Sportausschuss", "cancelled": False},
                     {"date": "2027-01-13", "time": "18:00", "gremium": "Schulausschuss", "cancelled": False},
                     {"date": "2027-01-14", "time": "18:00", "gremium": "Rat", "cancelled": True}]}), encoding="utf-8")
    (base / "dossiers" / "verkehr.json").write_text(json.dumps({"straenge": [
        {"titel": "Bus und Bahn", "vorlagen": [{"reference": "260001"}, {"reference": "260100"}]},
        {"titel": "weitere", "vorlagen": [{"reference": "260101"}]}]}), encoding="utf-8")
    return site


@mock.patch("pipeline.llmstxt._neueste", lambda: None)
class Kennzahlen(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.site = _site(self.tmp.name)
        self.k = inzahlen.kennzahlen(self.site / "data" / "export" / "bonn", [THEMA])

    def tearDown(self):
        self.tmp.cleanup()

    def test_zwoelf_monate_wie_die_karte(self):
        self.assertEqual(self.k["vorlagen"], {"n": 6, "neu": 5, "folge": 1})
        self.assertEqual(self.k["von"], "2025-12-17")
        self.assertEqual(self.k["gesamt"], 8)

    def test_entscheidungen_am_sitzungstag_ohne_schleife_und_rueckzug(self):
        e = self.k["entscheidungen"]
        # 250900 (Vorlage vor dem Fenster, Sitzung im Fenster) zählt; vertagt und zurückgezogen nicht
        self.assertEqual(e["n"], 4)
        self.assertEqual(dict(e["gruppen"]), {"beschlossen oder angenommen": 3, "abgelehnt": 1})
        self.assertEqual(dict(e["gremien"]), {"Rat": 3, "Bezirksvertretung Beuel": 1})
        self.assertEqual(e["ohne_tag"], 1)
        self.assertIn(("Formelle Annahme der Anregung und Beschwerde", 1), e["wortlaut"])

    def test_ergebnisgruppen(self):
        self.assertEqual(inzahlen.ergebnisgruppe("erledigt durch Stellungnahme der Verwaltung"), "erledigt")
        self.assertEqual(inzahlen.ergebnisgruppe("ungeändert beschlossen - mit Maßgabe"), "beschlossen oder angenommen")
        self.assertEqual(inzahlen.ergebnisgruppe("abgelehnt"), "abgelehnt")
        self.assertEqual(inzahlen.ergebnisgruppe("zur Kenntnis genommen"), "zur Kenntnis genommen")

    def test_fraktionen_nur_wahlperiode_gemeinsam_bei_jeder(self):
        fr = dict(self.k["fraktionen"])
        self.assertEqual(set(fr), {"Grüne", "SPD", "Volt"})     # CDU-Antrag liegt vor der 12. Wahlperiode
        self.assertEqual((fr["Grüne"]["gemeinsam"], fr["Grüne"]["bv"]), (1, 0))
        self.assertEqual((fr["SPD"]["gemeinsam"], fr["SPD"]["bv"]), (1, 1))
        self.assertEqual(fr["Volt"]["allein"], 1)
        self.assertEqual(self.k["politik"], {"n": 2, "ohne": 0})

    def test_aemter_nur_verwaltung_ratsbuero_getrennt(self):
        self.assertEqual(dict(self.k["aemter"]), {"61 Stadtplanungsamt": 1, "66 Tiefbauamt": 1})
        self.assertEqual(self.k["amt_politik"], [("01-2 Ratsbüro", 2)])

    def test_einreichende_themen_orte_gremien(self):
        self.assertEqual(dict(self.k["einreichende"]),
                         {"Verwaltung": 2, "Fraktionen und Gruppen": 2, "Einwohner:innen": 1, "ohne Angabe": 1})
        self.assertEqual(self.k["ohne_angabe"], [("Tagesordnungspunkte in nichtöffentlicher Sitzung", 1)])
        self.assertEqual(dict(self.k["orte"]), {"Ort belegt": 1, "Ort unklar": 1, "ohne Ortsbezug": 4})
        self.assertEqual((self.k["themen"]["ohne"], self.k["themen"]["mehrere"]), (5, 1))
        self.assertEqual(dict(self.k["gremien"]), {"Rat": 1, "Bezirksvertretung Bonn": 1})

    def test_themenseiten_sitzungen_monate(self):
        self.assertEqual(self.k["themenseiten"], [("Verkehr und Mobilität", "thema/verkehr-und-mobilitaet/", 3, "2025-11-01")])
        self.assertEqual([m["gremium"] for m in self.k["sitzungen"]], ["Sportausschuss", "Schulausschuss"])
        self.assertEqual(self.k["monate"], [("2025-10", 1), ("2025-11", 0), ("2025-12", 2), ("2026-01", 0), ("2026-12", 0)])
        self.assertEqual(self.k["wp"]["start"], "2025-11-01")

    def test_csv_mit_kopf_und_lizenz(self):
        t = inzahlen.tabellen(self.k)
        text = inzahlen.csv_text("entscheidungen", *t["entscheidungen"], self.k["stand"])
        kopf = [z for z in text.splitlines() if z.startswith("# ")]
        self.assertIn("# Lizenz: " + inzahlen.LITE, kopf)
        self.assertIn("# Datenstand: 2026-12-16", kopf)
        self.assertTrue(any(z.startswith("# Zitieren: Ratsatlas Bonn, Datenstand 16.12.2026.") for z in kopf))
        self.assertIn("kennzahl,kategorie,merkmal,wert,von,bis", text)
        self.assertIn("entscheidungen,Rat,Gremium,3,2025-12-17,2026-12-16", text)
        self.assertEqual(t["gebiete"][1], inzahlen.OSM)
        self.assertEqual(t["fraktionen"][1], inzahlen.CC0)

    def test_seite_und_dateien_stabil(self):
        page = gebietsseiten._page
        self.assertEqual(inzahlen.write(self.site, "https://example.org/", page, [THEMA]), ["in-zahlen/"])
        html = (self.site / "in-zahlen" / "index.html").read_text(encoding="utf-8")
        alle = (self.site / "in-zahlen" / "daten" / "alle.csv").read_text(encoding="utf-8")
        inzahlen.write(self.site, "https://example.org/", page, [THEMA])
        self.assertEqual(html, (self.site / "in-zahlen" / "index.html").read_text(encoding="utf-8"))
        self.assertIn("<h1>Ratsgeschehen in Zahlen</h1>", html)
        self.assertIn('href="../thema/verkehr-und-mobilitaet/"', html)
        self.assertIn('href="../ortsteil/endenich/"', html)
        self.assertIn('<script src="../inzahlen.js" defer></script>', html)
        self.assertIn('href="https://example.org/in-zahlen/"', html)   # canonical
        self.assertNotIn("None", html)
        for name in inzahlen.tabellen(self.k):
            self.assertTrue((self.site / "in-zahlen" / "daten" / f"{name}.csv").exists(), name)
        links = re.findall(r'href="(daten/[^"]+)"', html)
        self.assertGreaterEqual(len(links), 12)
        for link in links:
            self.assertTrue((self.site / "in-zahlen" / link).exists(), link)
        self.assertIn("fraktionen,SPD,davon in einer Bezirksvertretung,1,2025-11-01,2026-12-16", alle)

    def test_ohne_export_keine_seite(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(inzahlen.write(Path(tmp), "https://example.org/", gebietsseiten._page, [THEMA]), [])


if __name__ == "__main__":
    unittest.main()
