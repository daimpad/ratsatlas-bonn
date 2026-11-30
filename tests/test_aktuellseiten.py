"""Unterseiten „Neu eingereicht“ und „Nächste Sitzungen“ (pipeline/aktuellseiten.py, Entscheidungen 30.11.2026)."""
import json
import tempfile
import unittest
from pathlib import Path

from pipeline import aktuellseiten


def _p(ref, datum, **kw):
    return {"reference": ref, "name": f"Titel {ref}", "paper_type": "Antrag", "date": datum, **kw}


def _site(tmp):
    site = Path(tmp)
    base = site / "data" / "export" / "bonn"
    (base / "ortsteile").mkdir(parents=True)
    (base / "ohne-ortsbezug").mkdir()
    (base / "index.json").write_text(json.dumps({
        "aktuell": {"heute": "2026-11-30"},
        "ortsteile": [{"name": "Endenich", "slug": "endenich", "stadtbezirk": "Bonn", "count": 2}],
        "bezirke": [], "ohne_ortsbezug": [{"jahr": "2026", "count": 2}]}), encoding="utf-8")
    (base / "ortsteile" / "endenich.json").write_text(json.dumps({"papers": [
        _p("262300", "2026-11-30", seite=True), _p("262301 ST", "2026-11-30"), _p("250001", "2026-10-31")]}),
        encoding="utf-8")
    (base / "ohne-ortsbezug" / "2026.json").write_text(json.dumps({"papers": [
        _p("262200", "2026-11-01", seite=True), _p("262400", "2026-12-01")]}), encoding="utf-8")
    (base / "zeit.json").write_text(json.dumps({"meetings": [
        {"date": "2026-12-01", "time": "18:00", "gremium": "Rat", "web": "https://example.org/to", "cancelled": False},
        {"date": "2026-12-01", "time": "17:00", "gremium": "Bezirksvertretung Bonn", "web": None, "cancelled": False},
        {"date": "2026-12-02", "time": "17:00", "gremium": "Hauptausschuss", "web": None, "cancelled": True},
        {"date": "2026-11-29", "time": "17:00", "gremium": "Schulausschuss", "web": None, "cancelled": False},
        {"date": "2027-01-26", "time": "17:00", "gremium": "Planungsausschuss", "web": None, "cancelled": False},
        {"date": "2027-01-24", "time": "17:00", "gremium": "Sozialausschuss", "web": None, "cancelled": False}]}),
        encoding="utf-8")
    return site


class Seiten(unittest.TestCase):
    def test_neue_vorlagen_30_tage_neueste_zuerst(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = _site(tmp) / "data" / "export" / "bonn"
            refs = [v["reference"] for v in aktuellseiten.neue_vorlagen(base, "2026-11-30")]
        # 31.10. liegt vor dem Fenster (1.11. bis 30.11.), 1.12. nach dem Datenstand
        self.assertEqual(refs, ["262301 ST", "262300", "262200"])

    def test_sitzungen_acht_wochen_ohne_abgesagte(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = _site(tmp) / "data" / "export" / "bonn"
            liste = aktuellseiten.naechste_sitzungen(base, "2026-11-30")
        self.assertEqual([(m["date"], m["gremium"]) for m in liste],
                         [("2026-12-01", "Bezirksvertretung Bonn"), ("2026-12-01", "Rat"), ("2027-01-24", "Sozialausschuss")])
        self.assertEqual(liste[1]["frist"], "2026-11-10")

    def test_seiten(self):
        with tempfile.TemporaryDirectory() as tmp:
            site = _site(tmp)
            pfade = aktuellseiten.write(site, "https://example.org/", lambda *a: a[4])
            neu = (site / "neu-eingereicht" / "index.html").read_text(encoding="utf-8")
            sitz = (site / "naechste-sitzungen" / "index.html").read_text(encoding="utf-8")
        self.assertEqual(pfade, ["neu-eingereicht/", "naechste-sitzungen/"])
        self.assertIn('<a class="akts-titel" href="../vorgang/262300/">Titel 262300</a>', neu)          # mit Seite je Vorgang
        self.assertIn('href="../?gebiet=ortsteil:endenich#262301%20ST"', neu)       # sonst die Karte
        self.assertIn('<span class="akts-chip akts-chip-ort">Endenich</span><span class="akts-ref">Drucksache 262300</span>', neu)
        self.assertIn('akts-chip-ort">stadtweit</span>', neu)
        self.assertLess(neu.index("Montag, 30.11.2026"), neu.index("Sonntag, 01.11.2026"))
        self.assertIn("Tagesordnung folgt", sitz)
        self.assertIn('<b>1</b>Di</span>', sitz)                                  # Datumskachel
        self.assertIn("Woche vom 30.11. bis 06.12.2026", sitz)
        self.assertIn('href="https://example.org/to"', sitz)
        self.assertNotIn("Hauptausschuss", sitz)
        # Frist 10.11. liegt vor dem Datenstand: nicht mehr nennen; 24.01.2027 → Frist 03.01.2027
        self.assertNotIn("10.11.2026", sitz)
        self.assertIn("Frist für Anträge: 03.01.2027", sitz)

    def test_ohne_daten_keine_seiten(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(aktuellseiten.write(Path(tmp), "https://example.org/", None), [])


if __name__ == "__main__":
    unittest.main()
