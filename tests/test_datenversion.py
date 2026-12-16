"""Datenversionen (pipeline/datenversion.py, 16.12.2026): Name, Anlass, Verzeichnis, Vorbereitung, DCAT, Seite rss/."""
import json
import os
import sqlite3
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest import mock

from pipeline import config, datenversion as dv, publish, rssseite, seo


class NameUndAnlass(unittest.TestCase):
    def test_name_nach_dem_tag(self):
        self.assertEqual(dv.name(date(2027, 1, 1), set()), "2027.01.01")
        self.assertEqual(dv.name(date(2027, 1, 1), {"2027.01.01"}), "2027.01.01.2")
        self.assertEqual(dv.name(date(2027, 1, 1), {"2027.01.01", "2027.01.01.2"}), "2027.01.01.3")

    def test_anlass(self):
        erster, zweiter = date(2027, 2, 1), date(2027, 2, 2)
        self.assertEqual(dv.bestimmen("schedule", [], erster), "2027.02.01")
        self.assertEqual(dv.bestimmen("schedule", [], zweiter), "")          # täglich nur am 1. des Monats
        self.assertEqual(dv.bestimmen("workflow_dispatch", [], zweiter), "2027.02.02")
        self.assertEqual(dv.bestimmen("push", [], erster), "")               # nach einem Merge nie

    def test_vorhandene_tags_aus_git_ls_remote(self):
        tags = ("abc\trefs/tags/daten-2027.02.01\nabd\trefs/tags/daten-2027.02.01^{}\n"
                "abe\trefs/tags/v1.0\n")
        self.assertEqual(dv.bestimmen("workflow_dispatch", tags, date(2027, 2, 1)), "2027.02.01.2")

    def test_nur_gueltige_namen(self):
        for wert, erwartet in (("2027.01.01", "2027.01.01"), ("2027.01.01.2", "2027.01.01.2"), ("", None),
                               ("2027-01-01", None), ("1; rm", None)):
            with mock.patch.dict(os.environ, {"DATENVERSION": wert}):
                self.assertEqual(dv.aktuell(), erwartet)


class Verzeichnis(unittest.TestCase):
    def test_liste_neueste_zuerst_mit_der_version_dieses_laufs(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "versionen.tsv"
            f.write_text("\t".join(dv.SPALTEN) + "\n"
                         "2027.01.01\t2027-01-01\t25000\t12000\t16000\tkf-3c5441c38770\tabc\t00\n"
                         "2027.02.01\t2027-02-01\t25100\t12050\t16100\tkf-3c5441c38770\tabd\t11\n", encoding="utf-8")
            with mock.patch.dict(os.environ, {"DATENVERSION": "2027.03.01"}):
                self.assertEqual([z["version"] for z in dv.liste(f)], ["2027.03.01", "2027.02.01", "2027.01.01"])
            with mock.patch.dict(os.environ, {"DATENVERSION": ""}):
                self.assertEqual([z["version"] for z in dv.liste(f)], ["2027.02.01", "2027.01.01"])

    def test_fremder_kopf_bricht_ab(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "versionen.tsv"
            f.write_text("version\tdatum\n2027.01.01\t2027-01-01\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                dv.verzeichnis(f)

    def test_ohne_verzeichnis_leer(self):
        self.assertEqual(dv.verzeichnis(Path("/nicht/da.tsv")), [])


class Vorbereiten(unittest.TestCase):
    def test_dateien_der_version(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            (d / "bonn").mkdir()
            (d / dv.ZIP).write_bytes(b"PK-Inhalt")
            (d / "bonn" / "dcat.jsonld").write_text("{}", encoding="utf-8")
            (d / "bonn" / "kurzfassungen.tsv").write_text(
                "drucksache\tkurzfassung\tmodell\terzeugt\tkennzeichnung\tfassung\tanweisung\n"
                "260001\tText\tm\t2026-12-16\tKI\t7\tkf-3c5441c38770\n260002\tText\tm\t2026-11-01\tKI\t7\t\n",
                encoding="utf-8")
            db = d / "allris.sqlite"
            con = sqlite3.connect(db)
            con.executescript("CREATE TABLE paper (id); CREATE TABLE paper_location (paper_id);"
                              "INSERT INTO paper VALUES (1),(2),(3); INSERT INTO paper_location VALUES (1),(1),(2);")
            con.commit()
            con.close()
            aus = d / "_datenversion"
            with mock.patch.dict(os.environ, {"DATENVERSION": "2027.01.01", "GITHUB_SHA": "a" * 40}), \
                    mock.patch.object(config, "EXPORT", d), mock.patch.object(config, "DB", db), \
                    mock.patch.object(dv, "AUSGABE", aus), mock.patch("builtins.print"):
                z = dv.vorbereiten()
            self.assertEqual((z["vorlagen"], z["mit_ortsbezug"], z["kurzfassungen"]), (3, 2, 2))
            self.assertEqual(z["anweisung"], "kf-3c5441c38770")
            zeile = (aus / "zeile.tsv").read_text(encoding="utf-8").rstrip("\n").split("\t")
            self.assertEqual(len(zeile), len(dv.SPALTEN))
            self.assertEqual(zeile[0], "2027.01.01")
            self.assertEqual((aus / "kopf.tsv").read_text(encoding="utf-8"), "\t".join(dv.SPALTEN) + "\n")
            self.assertEqual((aus / "ratsatlas-bonn-daten-2027.01.01.zip").read_bytes(), b"PK-Inhalt")
            self.assertTrue((aus / "dcat-2027.01.01.jsonld").exists())
            notiz = (aus / "notiz.md").read_text(encoding="utf-8")
            self.assertIn("SHA-256", notiz)
            self.assertIn("Ratsatlas Bonn, Datenversion 2027.01.01.", notiz)

    def test_ohne_version_nichts(self):
        with mock.patch.dict(os.environ, {"DATENVERSION": ""}), mock.patch("builtins.print"):
            self.assertIsNone(dv.vorbereiten())


class AngabenAufDerSeite(unittest.TestCase):
    def test_dcat_version_nur_im_versionslauf(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "dcat.jsonld"
            with mock.patch.dict(os.environ, {"DATENVERSION": "2027.01.01"}):
                publish.write_dcat(f, "2019-10-01", "2027-01-01")
            doc = json.loads(f.read_text(encoding="utf-8"))
            self.assertEqual(doc["dcat:version"], "2027.01.01")
            self.assertTrue(doc["dct:publisher"]["foaf:name"].startswith("Ratsatlas Bonn"))
            with mock.patch.dict(os.environ, {"DATENVERSION": ""}):
                publish.write_dcat(f, "2019-10-01", "2027-01-02")
            self.assertNotIn("dcat:version", json.loads(f.read_text(encoding="utf-8")))

    def test_strukturierte_daten_mit_datensatz(self):
        html = Path("site/index.html").read_text(encoding="utf-8").replace(seo.DEFAULT_URL, "https://bonn.ratsatlas.de/")
        with mock.patch.dict(os.environ, {"DATENVERSION": "2027.01.01"}):
            neu = seo._mit_datensatz(html, "https://bonn.ratsatlas.de/")
        start = neu.index('<script type="application/ld+json">') + len('<script type="application/ld+json">')
        graph = json.loads(neu[start:neu.index("</script>", start)])["@graph"]
        ds = [k for k in graph if k["@type"] == "Dataset"]
        self.assertEqual(len(ds), 1)
        self.assertEqual(ds[0]["version"], "2027.01.01")
        self.assertEqual(ds[0]["distribution"][0]["contentUrl"], config.PAKET_URL)
        self.assertEqual(seo._mit_datensatz(neu, "https://bonn.ratsatlas.de/").count('"Dataset"'), 1)   # nicht doppelt

    def test_abschnitt_auf_rss(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "versionen.tsv"
            f.write_text("\t".join(dv.SPALTEN) + "\n2027.01.01\t2027-01-01\t25000\t12000\t16000\t\tabc\t00\n",
                         encoding="utf-8")
            with mock.patch.dict(os.environ, {"DATENVERSIONEN": str(f), "DATENVERSION": ""}):
                html = rssseite.versionen()
            self.assertIn('id="versionen"', html)
            self.assertIn("releases/tag/daten-2027.01.01", html)
            self.assertIn("25.000 Vorlagen, davon 12.000 mit Ortsbezug", html)
            self.assertIn("Ratsatlas Bonn, Datenversion 2027.01.01. Daten: Stadt Bonn (CC0)", html)
            with mock.patch.dict(os.environ, {"DATENVERSIONEN": str(Path(d) / "fehlt.tsv"), "DATENVERSION": ""}):
                self.assertIn("Noch keine Datenversion", rssseite.versionen())


if __name__ == "__main__":
    unittest.main()


class LlmsTxtUndZitat(unittest.TestCase):
    """llms.txt und Zitierhinweis im Dialog „Über“ (16.12.2026)."""

    def _verzeichnis(self, d):
        f = Path(d) / "versionen.tsv"
        f.write_text("\t".join(dv.SPALTEN) + "\n2027.01.01\t2027-01-01\t25000\t12000\t16000\t\tabc\t00\n"
                     "2027.02.01\t2027-02-01\t25100\t12100\t16100\t\tdef\t11\n", encoding="utf-8")
        return f

    def test_llms_txt_aufbau(self):
        from pipeline import llmstxt
        with tempfile.TemporaryDirectory() as d:
            f = self._verzeichnis(d)
            with mock.patch.dict(os.environ, {"DATENVERSIONEN": str(f), "DATENVERSION": ""}):
                site = Path(d) / "_site"
                site.mkdir()
                self.assertEqual(llmstxt.write(site, "https://bonn.ratsatlas.de/"), "llms.txt")
                t = (site / "llms.txt").read_text(encoding="utf-8")
        zeilen = t.splitlines()
        self.assertEqual(zeilen[0], "# Ratsatlas Bonn")
        self.assertTrue(zeilen[2].startswith("> "))
        self.assertEqual([z for z in zeilen if z.startswith("## ")],
                         ["## Daten", "## Seiten", "## Zitieren", "## Optional"])
        self.assertIn("Ratsatlas Bonn, Datenversion 2027.02.01. Daten: Stadt Bonn (CC0)", t)   # neueste
        self.assertIn(dv.release_url("2027.02.01"), t)
        self.assertIn(config.PAKET_URL, t)
        self.assertIn("https://bonn.ratsatlas.de/data/export/bonn/dcat.jsonld", t)
        self.assertIn(llmstxt.OPARL_LITE_MCP, t)
        self.assertNotRegex(t, r"\d{4}-\d{2}-\d{2}T")   # kein Erzeugungszeitpunkt
        # jede Linkzeile im Format „- [Name](Adresse)“ mit absoluter Adresse
        for z in zeilen:
            if z.startswith("- ["):
                self.assertRegex(z, r"^- \[[^\]]+\]\(https://[^)\s]+\)(: .+)?$", z)

    def test_llms_txt_ohne_verzeichnis(self):
        from pipeline import llmstxt
        with tempfile.TemporaryDirectory() as d:
            with mock.patch.dict(os.environ, {"DATENVERSIONEN": str(Path(d) / "fehlt.tsv"), "DATENVERSION": ""}):
                t = llmstxt.text("https://bonn.ratsatlas.de/", llmstxt._neueste())
        self.assertIn("Datenversion JJJJ.MM.TT", t)
        self.assertNotIn("/releases/tag/", t)

    def test_zitat_im_dialog(self):
        html = Path("site/index.html").read_text(encoding="utf-8").replace(seo.DEFAULT_URL, "https://bonn.ratsatlas.de/")
        self.assertIn('id="about-zitat">Ratsatlas Bonn, Datenversion JJJJ.MM.TT.', html)
        with tempfile.TemporaryDirectory() as d:
            f = self._verzeichnis(d)
            with mock.patch.dict(os.environ, {"DATENVERSIONEN": str(f), "DATENVERSION": ""}):
                neu = seo._mit_zitat(html, "https://bonn.ratsatlas.de/")
            with mock.patch.dict(os.environ, {"DATENVERSIONEN": str(Path(d) / "fehlt.tsv"), "DATENVERSION": ""}):
                unveraendert = seo._mit_zitat(html, "https://bonn.ratsatlas.de/")
        self.assertIn('id="about-zitat">Ratsatlas Bonn, Datenversion 2027.02.01. Daten: Stadt Bonn (CC0), '
                      'OParl-Lite Bonn (CC BY 4.0), OpenStreetMap (ODbL). https://bonn.ratsatlas.de/</p>', neu)
        self.assertEqual(unveraendert, html)
