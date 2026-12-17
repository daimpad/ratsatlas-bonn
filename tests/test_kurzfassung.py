import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from pipeline import config, kurzfassung

TEXT = ("Die Verwaltung schlägt vor, den Spielplatz an der Endenicher Straße neu zu gestalten. "
        "Dazu sollen neue Geräte aufgestellt und die Wege erneuert werden. Die Kosten trägt der städtische Haushalt.")


class KurzfassungTest(unittest.TestCase):
    def setUp(self):
        # Regelbetrieb: der Stand des Modells ist freigegeben (die Stichprobenphase prüft ModellstandTest)
        p = mock.patch.object(kurzfassung, "MODELLSTAND_FREIGEGEBEN", (1, kurzfassung.MODELLSTAND))
        p.start()
        self.addCleanup(p.stop)

    def test_wortliche_uebernahme_wird_erkannt(self):
        self.assertIsNotNone(kurzfassung.uebernahme("Dazu sollen neue Geräte aufgestellt und die Wege erneuert werden.", TEXT))
        self.assertIsNone(kurzfassung.uebernahme("Der Spielplatz bekommt neue Geräte und bessere Wege.", TEXT))

    def test_fraktion_und_gremium_nur_mit_beleg(self):
        text = "Die Verwaltung wird gebeten, den Spielplatz an der Endenicher Straße zu erneuern."
        kurz = "Die Grünen möchten einen neuen Spielplatz in Endenich. Darüber entscheidet bald der Rat."
        self.assertEqual(kurzfassung.fremder_akteur(kurz, text), "Grüne")
        self.assertEqual(kurzfassung.fremder_akteur(kurz, "Antrag der Fraktion BÜNDNIS 90/DIE GRÜNEN " + text), "Rat")
        self.assertIsNone(kurzfassung.fremder_akteur(kurz, "Antrag von Bündnis 90/Die Grünen an den Rat " + text))
        self.assertIsNone(kurzfassung.fremder_akteur("Der Beirat empfiehlt den Spielplatz.", text))
        self.assertEqual(kurzfassung.pruefe(kurz, text, "Antrag der Grünen"), "nicht in Titel oder Text: Rat")

    def test_lange_uebernahme_um_einen_gremiennamen(self):
        # Code-Prüfung 24.10.2026: sechs Wörter davor und danach blieben unbemerkt, weil jedes Fenster den Namen berührte
        text = ("Die Verwaltung wird gebeten, dem Ausschuss für Planung, Verkehr und Denkmalschutz bis Ende des Jahres "
                "zu berichten. Weitere Sätze folgen hier.")
        gremium = ["Ausschuss für Planung, Verkehr und Denkmalschutz"]
        kurz = "Die Verwaltung wird gebeten, dem Ausschuss für Planung, Verkehr und Denkmalschutz bis Ende des Jahres zu berichten."
        self.assertIsNotNone(kurzfassung.uebernahme(kurz, text, erlaubt=gremium))
        kurz = "Bis Ende des Jahres soll die Verwaltung dem Ausschuss für Planung, Verkehr und Denkmalschutz berichten."
        self.assertIsNone(kurzfassung.uebernahme(kurz, text, erlaubt=gremium))

    def test_titel_und_gremien_sind_keine_uebernahme(self):
        text = "Der Ausschuss für Planung, Verkehr und Denkmalschutz berät die Sanierung der Brücke an der Kölnstraße."
        kurz = "Der Ausschuss für Planung, Verkehr und Denkmalschutz soll über eine neue Brücke beraten."
        self.assertIsNotNone(kurzfassung.uebernahme(kurz, text))
        self.assertIsNone(kurzfassung.uebernahme(kurz, text, erlaubt=["Ausschuss für Planung, Verkehr und Denkmalschutz"]))
        titel = "Sanierung der Brücke an der Kölnstraße in der Nordstadt"
        kurz = "Die Verwaltung plant die Sanierung der Brücke an der Kölnstraße in der Nordstadt bis 2027."
        self.assertIsNone(kurzfassung.uebernahme(kurz, text + " " + titel, erlaubt=[titel]))

    def test_zahl_aus_dem_titel(self):
        text = "Der Bericht für alle vier Quartale liegt bei. Die Auslastung ist gestiegen."
        kurz = "Die Stabsstelle legt den Controllingbericht für das Jahr 2023 mit allen vier Quartalen vor."
        self.assertEqual(kurzfassung.pruefe(kurz, text), "Zahl nicht im Text: 2023")
        self.assertIsNone(kurzfassung.pruefe(kurz, text, "Controllingbericht 2023 der Beethovenhalle"))

    def test_entwurf_wird_nicht_aufbewahrt(self):
        # Prüfung November 2026, Nr. 25: verworfene Entwürfe standen im öffentlichen Branch kurzfassungen
        self.assertEqual(kurzfassung._ergebnis("Gut.", None), {"kurzfassung": "Gut.", "verworfen": None, "entwurf": None})
        self.assertEqual(kurzfassung._ergebnis("Mit 99 Bäumen.", "Zahl nicht im Text: 99"),
                         {"kurzfassung": None, "verworfen": "Zahl nicht im Text: 99", "entwurf": None})

    def test_hausnummer_als_wort_und_flurstueck(self):
        # Prüfung November 2026, Nr. 1: „zwischen den Hausnummern 51 und 61“ blieb unerkannt (57 Kurzfassungen)
        for t in ["Der Gehweg an der Meckenheimer Straße zwischen den Hausnummern 51 und 61 soll breiter werden.",
                  "Vor Haus-Nr. 12 soll ein Baum gefällt werden.", "Die Markierung vor den Häusern Nr. 73 - 89 entfällt.",
                  "Es geht um das Grundstück Gemarkung Beuel, Flur 3, Flurstück 1234."]:
            self.assertTrue(kurzfassung.hausnummer(t), t)
            self.assertEqual(kurzfassung.pruefe(t, TEXT), "Hausnummer genannt")
        self.assertFalse(kurzfassung.hausnummer("Die Verwaltung nennt keine Hausnummern und keine Häuser."))

    def test_pruefe(self):
        gut = "Der Spielplatz in Endenich soll neue Geräte und bessere Wege bekommen. Bezahlt wird das aus dem Haushalt der Stadt."
        self.assertIsNone(kurzfassung.pruefe(gut, TEXT))
        self.assertEqual(kurzfassung.pruefe("Zu kurz.", TEXT), "zu kurz")
        self.assertEqual(kurzfassung.pruefe("Ein Anwohner der Endenicher Straße 12 möchte einen neuen Spielplatz.", TEXT),
                         "Hausnummer genannt")
        self.assertTrue(kurzfassung.pruefe("Die Verwaltung schlägt vor, den Spielplatz an der Endenicher Straße neu zu gestalten.", TEXT)
                        .startswith("wörtliche Übernahme"))

    def test_hausnummern_in_allen_schreibweisen(self):
        # Code-Prüfung 23.10.2026: Buchstabenzusätze, „Str“ ohne Punkt und Straßen ohne Endung fehlten
        for t in ["an der Hauptstraße 12a", "Endenicher Allee 11a", "Bornheimer Str 5", "Am Burggraben 3",
                  "am Markt 2", "Kölnstraße Nr. 7"]:
            self.assertTrue(kurzfassung.hausnummer(t), t)
        for t in ["2 neue Bänke am Markt", "Bonner Wochenmarkt 25 % weniger", "am Holzlarer Weg, 500 Euro",
                  "Wohnungsmarkt 2025", "Kölnstraße 30 Prozent"]:
            self.assertFalse(kurzfassung.hausnummer(t), t)
        # auch ein zu kurzer Entwurf wird mit Hausnummer nicht aufbewahrt
        self.assertEqual(kurzfassung.pruefe("Bänke an der Hauptstraße 12a.", TEXT), "Hausnummer genannt")

    def test_markdown_wird_entfernt(self):
        self.assertEqual(kurzfassung.glaetten("Baum in der Straße *Am Herrengarten*, **gefällt**."),
                         "Baum in der Straße Am Herrengarten, gefällt.")
        self.assertEqual(kurzfassung.glaetten("3 * 4 Bäume"), "3 * 4 Bäume")

    def test_kostensatz_und_fremde_zahlen(self):
        text = "Die Verwaltung gewährt einen Zuschuss von 20.000 EUR für 2023 und 1.661.000 EUR für 2024."
        kurz = "Die Verwaltung schlägt einen Zuschuss von 20.000 Euro vor. Die Kosten trägt die Stadt."
        self.assertEqual(kurzfassung.ohne_kostensatz(kurz, text), "Die Verwaltung schlägt einen Zuschuss von 20.000 Euro vor.")
        self.assertEqual(kurzfassung.ohne_kostensatz(kurz, text + " Die Kosten trägt der Antragsteller."), kurz)
        self.assertIsNone(kurzfassung.fremde_zahl("Zuschuss von 1.661.000 Euro für 2024, Teil 2.", text))
        self.assertEqual(kurzfassung.fremde_zahl("insgesamt rund 4,1 Millionen Euro", text), "4,1")
        self.assertIsNone(kurzfassung.fremde_zahl("Der Vertrag endet 2024.", "Er läuft zum 31.12.2024 aus."))

    def test_ueberschrift_wird_entfernt(self):
        for kopf in ("Stellungnahme der Verwaltung", "Stadt Bonn – Mitteilung", "Beschlussvorlage der Verwaltung:",
                     "Absender: Mehrere Fraktionen (interfraktioneller Antrag)\nArt der Vorlage: Vorschlag"):
            self.assertEqual(kurzfassung.glaetten(f"{kopf}\n\nDie Verwaltung schlägt vor, den Baum zu fällen. Ersatz folgt."),
                             "Die Verwaltung schlägt vor, den Baum zu fällen. Ersatz folgt.")
        self.assertEqual(kurzfassung.glaetten("Kurz und ohne Punkt"), "Kurz und ohne Punkt")   # nur eine Zeile: bleibt

    def test_ohne_schluessel_nichts(self):
        with mock.patch.dict(os.environ, {}, clear=True), tempfile.TemporaryDirectory() as d:
            kurzfassung.erzeugen(d, anfrage=lambda *a: self.fail("keine Anfrage ohne Schlüssel"))
            self.assertFalse((Path(d) / "kurzfassungen.jsonl").exists())

    def test_gegenlesen_berichtigt_und_faellt_zurueck(self):
        with tempfile.TemporaryDirectory() as d:
            texte, papers = Path(d) / "texte.jsonl", Path(d) / "papers.jsonl"
            texte.write_text("\n".join(json.dumps({"uri": f"f{i}", "sha": f"s{i}", "text": TEXT}) for i in range(2)))
            papers.write_text("\n".join(json.dumps({"reference": f"26000{i}", "name": "Spielplatz", "paperType": "Antrag",
                                                    "mainFile": {"id": f"f{i}"}}) for i in range(2)))
            erste = "Der Rat hat beschlossen, den Spielplatz in Endenich mit neuen Geräten auszustatten."
            neu = iter(["Die Verwaltung schlägt vor, den Spielplatz in Endenich mit neuen Geräten auszustatten.", "OK"])
            anfrage = lambda titel, text, key: (erste, {})
            gegenlesen = lambda titel, text, kurz, key: (next(neu), {})
            with mock.patch.dict(os.environ, {"MISTRAL_API_KEY": "test"}), \
                    mock.patch.object(config, "TEXTE", texte), mock.patch.object(config, "PAPERS", papers):
                kurzfassung.erzeugen(Path(d) / "kurz", anfrage=anfrage, gegenlesen=gegenlesen)
            rows = sorted(kurzfassung.laden(Path(d) / "kurz").values(), key=lambda r: r["drucksache"])
            self.assertTrue(rows[0]["kurzfassung"].startswith("Die Verwaltung schlägt vor"))
            self.assertTrue(rows[0]["beim_gegenlesen_geaendert"])
            self.assertIsNone(rows[1]["kurzfassung"])   # „OK“ ist zu kurz: erste Fassung bleibt und wird geprüft
            self.assertEqual(rows[1]["verworfen"], "nicht in Titel oder Text: Rat")
            self.assertFalse(rows[1]["beim_gegenlesen_geaendert"])

    def test_gescheiterte_anfrage_haelt_den_lauf_nicht_an(self):
        # Code-Prüfung 23.10.2026: ein Fehler beendete bisher den ganzen Lauf, ohne Zwischenstand
        with tempfile.TemporaryDirectory() as d:
            texte, papers = Path(d) / "texte.jsonl", Path(d) / "papers.jsonl"
            texte.write_text("\n".join(json.dumps({"uri": f"f{i}", "sha": f"s{i}", "text": TEXT}) for i in range(2)))
            papers.write_text("\n".join(json.dumps({"reference": f"26000{i}", "name": f"Spielplatz Nr{i}",
                                                    "paperType": "Antrag", "mainFile": {"id": f"f{i}"}}) for i in range(2)))
            gut = "Der Spielplatz in Endenich soll neue Geräte und bessere Wege bekommen, bezahlt von der Stadt."
            calls = []
            def anfrage(titel, text, key):
                calls.append(1)
                if "Nr0" in titel:   # diese Anfrage scheitert immer
                    raise TimeoutError("Anbieter antwortet nicht")
                return gut, {}
            out = Path(d) / "kurz"
            with mock.patch.dict(os.environ, {"MISTRAL_API_KEY": "test"}), \
                    mock.patch.object(config, "TEXTE", texte), mock.patch.object(config, "PAPERS", papers):
                for _ in range(4):
                    kurzfassung.erzeugen(out, anfrage=anfrage)
            rows = {r["drucksache"]: r for r in kurzfassung.laden(out).values()}
            self.assertEqual(rows["260001"]["kurzfassung"], gut)          # zweiter Eintrag trotz Fehler davor erzeugt
            self.assertEqual(rows["260000"]["fehler"], "Anfrage gescheitert: TimeoutError")
            self.assertEqual(rows["260000"]["versuche"], kurzfassung.MAX_VERSUCHE)   # danach nicht mehr angefragt
            self.assertEqual(len(calls), 1 + kurzfassung.MAX_VERSUCHE)

    def test_antwort_als_liste_von_teilen(self):
        # 21./22.11.2026: Der Anbieter liefert `content` als Liste von Teilen. Gelesen wird nur der Textteil, nie der
        # Denkteil; ohne Textteil gilt die Anfrage als gescheitert, die Meldung nennt Form und Modell, nie den Text.
        from pipeline import sprachmodell
        teile = [{"type": "thinking", "thinking": [{"type": "text", "text": "GEHEIMER GEDANKE"}]},
                 {"type": "text", "text": " Die Antwort. "}]
        antwort = lambda content, ende="stop": {"model": "modell-x", "choices": [{"finish_reason": ende,
                                                                                 "message": {"content": content}}]}
        self.assertEqual(sprachmodell.antworttext(antwort(" Text \n")), "Text")
        self.assertEqual(sprachmodell.antworttext(antwort(teile)), "Die Antwort.")
        with self.assertRaises(sprachmodell.AntwortFormat) as f:
            sprachmodell.antworttext(antwort(teile[:1]))
        self.assertIn("Liste mit Teilen thinking", str(f.exception))
        self.assertIn("modell-x", str(f.exception))
        self.assertNotIn("GEHEIM", str(f.exception))
        for content in (teile[:1], teile, "Ein abgeschnittener Sa"):   # an der Längengrenze: nie ein vollständiger Text
            with self.assertRaises(sprachmodell.AntwortFormat) as f:
                sprachmodell.antworttext(antwort(content, "length"))
            self.assertIn("Längengrenze", str(f.exception))
            self.assertNotIn("GEHEIM", str(f.exception))
        for leer in ({}, {"choices": []}, antwort(None), antwort(""), antwort([])):
            self.assertRaises(sprachmodell.AntwortFormat, sprachmodell.antworttext, leer)

    def test_anfrage_mit_denkaufwand_und_rueckfall(self):
        # Denkschritte zählen zur Längengrenze: höhere Grenze, kleiner Denkaufwand; nimmt der Anbieter die Angabe
        # nicht an (HTTP 400 oder 422), wird ohne sie angefragt und der Lauf merkt sich das
        import io
        import urllib.error
        gesendet = []
        def urlopen(req, timeout=0):
            body = json.loads(req.data)
            gesendet.append(body)
            if "reasoning_effort" in body:
                raise urllib.error.HTTPError(req.full_url, 422, "Unprocessable Entity", {}, io.BytesIO(b""))
            return io.BytesIO(json.dumps({"choices": [{"message": {"content": "Kurz."}}], "usage": {"completion_tokens": 7}}).encode())
        with mock.patch.object(kurzfassung, "_ohne_denkaufwand", False), \
                mock.patch.object(kurzfassung.urllib.request, "urlopen", urlopen), mock.patch("builtins.print"):
            # die Kennung nennt die tatsächlich gesendete Anfrage, nach dem Rückfall also ohne Denkaufwand
            self.assertEqual(kurzfassung._anfrage("Titel", "Text", "k"),
                             ("Kurz.", {"completion_tokens": 7, "anweisung": kurzfassung.kennung()}))
            self.assertTrue(kurzfassung._ohne_denkaufwand)
            self.assertEqual(kurzfassung._anfrage("Titel", "Text", "k")[0], "Kurz.")
        self.assertEqual([b.get("reasoning_effort") for b in gesendet], [kurzfassung.DENKAUFWAND, None, None])
        self.assertEqual({b["max_tokens"] for b in gesendet}, {kurzfassung.MAX_TOKENS})

    def test_kontoausfall_beendet_den_lauf_ohne_dokumente_zu_sperren(self):
        # Code-Prüfung 24.10.2026: 401 oder eine Serie von Fehlern zählte als Fehler jedes Dokuments; nach drei Tagen
        # Ausfall wurden die Dokumente nie wieder angefragt
        import urllib.error
        with tempfile.TemporaryDirectory() as d:
            n = kurzfassung.SERIE + 3
            texte, papers = Path(d) / "texte.jsonl", Path(d) / "papers.jsonl"
            texte.write_text("\n".join(json.dumps({"uri": f"f{i}", "sha": f"s{i}", "text": TEXT}) for i in range(n)))
            papers.write_text("\n".join(json.dumps({"reference": f"2600{i:02d}", "name": f"Spielplatz Nr{i}",
                                                    "paperType": "Antrag", "mainFile": {"id": f"f{i}"}}) for i in range(n)))
            gut = "Der Spielplatz in Endenich soll neue Geräte und bessere Wege bekommen, bezahlt von der Stadt."
            calls, fehler = [], [urllib.error.HTTPError("u", 401, "Unauthorized", {}, None)]
            def anfrage(titel, text, key):
                calls.append(1)
                if fehler[0]:
                    raise fehler[0]
                return gut, {}
            out = Path(d) / "kurz"
            with mock.patch.dict(os.environ, {"MISTRAL_API_KEY": "test"}), \
                    mock.patch.object(config, "TEXTE", texte), mock.patch.object(config, "PAPERS", papers):
                for _ in range(3):
                    # Prüfung November 2026, Nr. 3: ein Lauf ohne Ergebnis endet mit Fehler, nicht stillschweigend
                    with self.assertRaises(SystemExit) as ende:
                        kurzfassung.erzeugen(out, anfrage=anfrage)
                    self.assertIn("HTTP 401", str(ende.exception))
                self.assertEqual(len(calls), 3)                      # je Lauf eine Anfrage, dann Ende
                self.assertEqual(kurzfassung.laden(out), {})         # kein Dokument als gescheitert vermerkt
                zeilen = (out / "laeufe.tsv").read_text().splitlines()
                self.assertEqual(zeilen[-1].split("\t")[3:7], ["1", "0", "0", "1"])   # 1 gesendet, 0 Tokens, 1 Fehler
                fehler[0] = TimeoutError("Netz")                     # Serie gewöhnlicher Fehler
                calls.clear()
                with self.assertRaises(SystemExit):
                    kurzfassung.erzeugen(out, anfrage=anfrage)
                self.assertEqual(len(calls), kurzfassung.SERIE)
                self.assertEqual(kurzfassung.laden(out), {})
                fehler[0] = None                                     # Schlüssel wieder gültig: alle werden angefragt
                kurzfassung.erzeugen(out, anfrage=anfrage)
            self.assertEqual(sum(1 for r in kurzfassung.laden(out).values() if r["kurzfassung"] == gut), n)

    def test_abbruch_nach_ergebnissen_ist_nur_ein_hinweis(self):
        # Kontingent mitten im Lauf erschöpft (429): Bestand bleibt, der Schritt endet ohne Fehler
        import urllib.error
        with tempfile.TemporaryDirectory() as d:
            texte, papers = Path(d) / "texte.jsonl", Path(d) / "papers.jsonl"
            texte.write_text("\n".join(json.dumps({"uri": f"f{i}", "sha": f"s{i}", "text": TEXT}) for i in range(4)))
            papers.write_text("\n".join(json.dumps({"reference": f"26000{i}", "name": f"Spielplatz Nr{i}",
                                                    "paperType": "Antrag", "mainFile": {"id": f"f{i}"}}) for i in range(4)))
            gut = "Der Spielplatz in Endenich soll neue Geräte und bessere Wege bekommen, bezahlt von der Stadt."
            calls = []
            def anfrage(titel, text, key):
                calls.append(1)
                if len(calls) > 2:
                    raise urllib.error.HTTPError("u", 429, "Too Many Requests", {}, None)
                return gut, {"prompt_tokens": 10, "completion_tokens": 5}
            out = Path(d) / "kurz"
            with mock.patch.dict(os.environ, {"MISTRAL_API_KEY": "test"}), \
                    mock.patch.object(config, "TEXTE", texte), mock.patch.object(config, "PAPERS", papers):
                kurzfassung.erzeugen(out, anfrage=anfrage)
            self.assertEqual(sum(1 for r in kurzfassung.laden(out).values() if r["kurzfassung"] == gut), 2)
            self.assertEqual((out / "laeufe.tsv").read_text().splitlines()[-1].split("\t")[3:7], ["3", "20", "10", "1"])

    def test_zeitbudget_beendet_den_lauf_geordnet(self):
        # 30.11.2026: 500 Anfragen mit Denkschritten liefen in die Grenze des Schritts; nach dem Budget endet der Lauf
        # mit Hinweis, schreibt Bestand und Laufprotokoll und endet ohne Fehler
        with tempfile.TemporaryDirectory() as d:
            texte, papers = Path(d) / "texte.jsonl", Path(d) / "papers.jsonl"
            texte.write_text("\n".join(json.dumps({"uri": f"f{i}", "sha": f"s{i}", "text": TEXT}) for i in range(4)))
            papers.write_text("\n".join(json.dumps({"reference": f"26000{i}", "name": f"Spielplatz Nr{i}",
                                                    "paperType": "Antrag", "mainFile": {"id": f"f{i}"}}) for i in range(4)))
            gut = "Der Spielplatz in Endenich soll neue Geräte und bessere Wege bekommen, bezahlt von der Stadt."
            uhr = iter(range(0, 10_000, 40))   # jeder Blick auf die Uhr: 40 Sekunden später
            out = Path(d) / "kurz"
            with mock.patch.dict(os.environ, {"MISTRAL_API_KEY": "test"}), \
                    mock.patch.object(config, "TEXTE", texte), mock.patch.object(config, "PAPERS", papers), \
                    mock.patch.object(kurzfassung, "ZEITBUDGET", 100), \
                    mock.patch.object(kurzfassung.time, "monotonic", lambda: next(uhr)), \
                    mock.patch.object(kurzfassung.time, "sleep", lambda s: None):
                kurzfassung.erzeugen(out, anfrage=lambda t, x, k: (gut, {"prompt_tokens": 10, "completion_tokens": 5}))
            # Frist bei 100 s: Prüfungen bei 40 und 80 s erlauben zwei Anfragen, bei 120 s ist Schluss
            self.assertEqual(sum(1 for r in kurzfassung.laden(out).values() if r["kurzfassung"] == gut), 2)
            self.assertEqual((out / "laeufe.tsv").read_text().splitlines()[-1].split("\t")[3], "2")

    def test_erzeugen_nur_neue_und_verwirft_auszuege(self):
        with tempfile.TemporaryDirectory() as d:
            texte, papers = Path(d) / "texte.jsonl", Path(d) / "papers.jsonl"
            texte.write_text("\n".join(json.dumps({"uri": f"f{i}", "sha": f"s{i}", "papers": [], "text": TEXT}) for i in range(3)))
            papers.write_text("\n".join(json.dumps({"reference": f"26000{i}", "name": "Spielplatz", "paperType": t,
                                                    "mainFile": {"id": f"f{i}"}})
                                        for i, t in enumerate(["Beschlussvorlage", "Antrag", "Bürgerantrag § 24 GO"])))
            antworten = iter(["Der Spielplatz in Endenich soll neue Geräte und bessere Wege bekommen, bezahlt von der Stadt.",
                              "Dazu sollen neue Geräte aufgestellt und die Wege erneuert werden, sagt der Antrag."])
            calls = []
            def anfrage(titel, text, key):
                calls.append(titel)
                return next(antworten), {"prompt_tokens": 100, "completion_tokens": 30}
            out = Path(d) / "kurz"
            with mock.patch.dict(os.environ, {"MISTRAL_API_KEY": "test"}), \
                    mock.patch.object(config, "TEXTE", texte), mock.patch.object(config, "PAPERS", papers):
                kurzfassung.erzeugen(out, anfrage=anfrage)
                kurzfassung.erzeugen(out, anfrage=anfrage)  # zweiter Lauf: nichts Neues
            rows = kurzfassung.laden(out)
            self.assertEqual(len(calls), 2)  # Bürgerantrag ausgenommen, zweiter Lauf ohne Anfragen
            self.assertEqual(sorted(r["verworfen"] or "ok" for r in rows.values()),
                             ["ok", f"wörtliche Übernahme von mehr als {kurzfassung.UEBERNAHME_WOERTER} Wörtern"])
            with mock.patch.object(kurzfassung, "FREIGEGEBEN", False):
                self.assertEqual(kurzfassung.fuer_seite(out), {})  # ohne Freigabe nichts auf der Seite
            with mock.patch.object(kurzfassung, "FREIGEGEBEN", True):
                self.assertEqual(len(kurzfassung.fuer_seite(out)), 1)  # nur die gültige der aktuellen Fassung
            self.assertEqual(len((out / "laeufe.tsv").read_text().splitlines()), 2)  # Kopf und ein Lauf mit Anfragen
            # ältere Fassung wird neu erzeugt
            rows = kurzfassung.laden(out)
            for r in rows.values():
                r.pop("fassung")
            (out / "kurzfassungen.jsonl").write_text("\n".join(json.dumps(r) for r in rows.values()) + "\n")
            antworten = iter(["Die Verwaltung schlägt vor, den Spielplatz mit neuen Geräten und Wegen auszustatten."] * 2)
            with mock.patch.dict(os.environ, {"MISTRAL_API_KEY": "test"}), \
                    mock.patch.object(config, "TEXTE", texte), mock.patch.object(config, "PAPERS", papers):
                kurzfassung.erzeugen(out, anfrage=anfrage)
            self.assertEqual(len(calls), 4)
            self.assertTrue(all(r["fassung"] == kurzfassung.FASSUNG for r in kurzfassung.laden(out).values()))



class ModellstandTest(unittest.TestCase):
    """Stichprobenphase (Entscheidung des Auftraggebers 22.11.2026): Kurzfassungen eines noch nicht freigegebenen
    Modellstands entstehen nur für die Stichprobe und erscheinen nicht auf der Seite."""

    def _lauf(self, d, n, anfrage, bestand=(), env=None):
        texte, papers = Path(d) / "texte.jsonl", Path(d) / "papers.jsonl"
        texte.write_text("\n".join(json.dumps({"uri": f"f{i}", "sha": f"s{i}", "text": TEXT}) for i in range(n)))
        papers.write_text("\n".join(json.dumps({"reference": f"26{i:04d}", "name": f"Spielplatz Nr{i}",
                                                "paperType": "Antrag", "mainFile": {"id": f"f{i}"}}) for i in range(n)))
        out = Path(d) / "kurz"
        if bestand:
            out.mkdir(exist_ok=True)
            (out / "kurzfassungen.jsonl").write_text("\n".join(json.dumps(r) for r in bestand) + "\n")
        umgebung = {k: v for k, v in os.environ.items() if k != "ANTHROPIC_API_KEY"} | {"MISTRAL_API_KEY": "test"} | (env or {})
        with mock.patch.dict(os.environ, umgebung, clear=True), mock.patch.object(kurzfassung.time, "sleep"), \
                mock.patch.object(config, "TEXTE", texte), mock.patch.object(config, "PAPERS", papers), \
                mock.patch.object(kurzfassung, "MAX_JE_LAUF", 500), mock.patch("builtins.print") as druck:
            kurzfassung.erzeugen(out, anfrage=anfrage)
        return out, " ".join(str(c.args[0]) for c in druck.call_args_list if c.args)

    GUT = "Der Spielplatz in Endenich soll neue Geräte und bessere Wege bekommen, bezahlt von der Stadt."

    def setUp(self):
        # Stichprobenphase: der Modellstand ist noch nicht freigegeben (Stand 2 ist es seit dem 23.11.2026)
        p = mock.patch.object(kurzfassung, "MODELLSTAND_FREIGEGEBEN", (1,))
        p.start()
        self.addCleanup(p.stop)

    def test_claude_ist_ein_eigener_stand(self):
        self.assertNotIn(kurzfassung.AUSWEICHSTAND, (1, 2))   # Claude (Stand 3) bleibt ungeprüft und unveröffentlicht

    def test_nur_die_stichprobe_entsteht_und_erscheint_nicht(self):
        calls = []
        def anfrage(titel, text, key):
            calls.append(titel)
            return self.GUT, {"completion_tokens": 900}
        alt = {"sha": "alt", "datei": "weg", "drucksache": "250001", "kurzfassung": self.GUT, "verworfen": None,
               "entwurf": None, "modell": "mistral-large-latest", "fassung": kurzfassung.FASSUNG, "erzeugt": "2026-11-01"}
        with tempfile.TemporaryDirectory() as d:
            out, _ = self._lauf(d, 100, anfrage, [alt])
            erste = len(calls)
            self.assertEqual(erste, 42)   # 30 für die Stichprobe und ein Zuschlag für Verworfene, nicht alle 100
            rows = kurzfassung.laden(out)
            self.assertEqual({r.get("modellstand") for r in rows.values() if r["sha"] != "alt"}, {kurzfassung.MODELLSTAND})
            self.assertEqual(set(kurzfassung.fuer_seite(out)), {"250001"})   # nur der Bestand des geprüften Modells
            probe = out / f"stichprobe_kurzfassungen_modell{kurzfassung.MODELLSTAND}.tsv"
            self.assertEqual(len(probe.read_text(encoding="utf-8").splitlines()), 31)
            _, text = self._lauf(d, 100, anfrage, list(rows.values()))
            self.assertEqual(len(calls), erste)   # Stichprobe liegt vor: keine weiteren Anfragen
            self.assertIn("keine weiteren Anfragen bis zur Prüfung", text)
            with mock.patch.object(kurzfassung, "MODELLSTAND_FREIGEGEBEN", (1, kurzfassung.MODELLSTAND)):
                self.assertEqual(len(kurzfassung.fuer_seite(out)), 1 + erste)   # nach der Freigabe erscheinen sie

    def test_lauf_ohne_antwort_ist_nur_ein_hinweis(self):
        from pipeline import sprachmodell
        def anfrage(titel, text, key):
            raise sprachmodell.AntwortFormat("Antwort ohne Text (content: Liste mit Teilen thinking)")
        with tempfile.TemporaryDirectory() as d:
            out, text = self._lauf(d, 20, anfrage)   # kein SystemExit
            self.assertIn("::warning::Kurzfassungen: Lauf mit mistral-large-latest ohne Ergebnis beendet", text)
            self.assertIn("ANTHROPIC_API_KEY fehlt", text)   # ohne Schlüssel kein Ausweichweg
            self.assertIn("Liste mit Teilen thinking", text)
            self.assertEqual(kurzfassung.laden(out), {})   # die Serie sperrt kein Dokument
            with mock.patch.object(kurzfassung, "MODELLSTAND_FREIGEGEBEN", (1, kurzfassung.MODELLSTAND)):
                with self.assertRaises(SystemExit) as e:   # im Regelbetrieb fällt derselbe Ausfall als Fehler auf
                    self._lauf(d, 20, anfrage)
            self.assertIn("ohne Text", str(e.exception))

    def test_claude_springt_ein_wenn_mistral_nicht_antwortet(self):
        # Entscheidungen des Auftraggebers 22.11.2026: Claude Sonnet 5.5 nur, wenn ein Lauf mit Mistral keine Antwort
        # liefert; auch dessen Kurzfassungen (Modellstand 3) erscheinen erst nach Prüfung der Stichprobe
        from pipeline import sprachmodell
        def mistral(titel, text, key):
            raise sprachmodell.AntwortFormat("Antwort ohne Text (content: Liste mit Teilen thinking)")
        claude = []
        def anfrage_claude(titel, text, key):
            claude.append(key)
            return self.GUT, {"prompt_tokens": 4000, "completion_tokens": 700}
        with tempfile.TemporaryDirectory() as d, mock.patch.object(kurzfassung, "_anfrage_claude", anfrage_claude):
            out, text = self._lauf(d, 100, mistral, env={"ANTHROPIC_API_KEY": "sk-test"})
            self.assertEqual(len(claude), 42)
            self.assertEqual(set(claude), {"sk-test"})
            rows = list(kurzfassung.laden(out).values())
            self.assertEqual({(r["modell"], r["modellstand"]) for r in rows}, {("claude-sonnet-5-5", 3)})
            self.assertEqual(kurzfassung.fuer_seite(out), {})   # nicht freigegeben: nichts auf der Seite
            self.assertTrue((out / "stichprobe_kurzfassungen_modell3.tsv").exists())
            self.assertFalse((out / "stichprobe_kurzfassungen_modell2.tsv").exists())
            self.assertIn("Ausweichweg mit claude-sonnet-5-5", text)
            self.assertIn("je Antwort im Mittel 700, höchstens 700 Ausgabe-Tokens bei einer Grenze von 16000", text)
            protokoll = (out / "laeufe.tsv").read_text(encoding="utf-8")
            self.assertIn("claude-sonnet-5-5", protokoll)
            # nächster Lauf: Mistral wird wieder versucht, Claude nicht mehr (Stichprobe liegt vor)
            _, text = self._lauf(d, 100, mistral, rows, env={"ANTHROPIC_API_KEY": "sk-test"})
            self.assertEqual(len(claude), 42)
            self.assertIn("Stichprobe zum Modellstand 3 (claude-sonnet-5-5) liegt vor", text)

    def test_claude_springt_auch_im_regelbetrieb_ein_und_der_ausfall_bleibt_ein_fehler(self):
        from pipeline import sprachmodell
        def mistral(titel, text, key):
            raise sprachmodell.AntwortFormat("Antwort ohne Text")
        claude = []
        def anfrage_claude(titel, text, key):
            claude.append(1)
            return self.GUT, {"completion_tokens": 700}
        with tempfile.TemporaryDirectory() as d, mock.patch.object(kurzfassung, "_anfrage_claude", anfrage_claude), \
                mock.patch.object(kurzfassung, "MODELLSTAND_FREIGEGEBEN", (1, 2)):
            with self.assertRaises(SystemExit):
                self._lauf(d, 100, mistral, env={"ANTHROPIC_API_KEY": "sk-test"})
            self.assertEqual(len(claude), 42)   # Stichprobe mit Claude, nicht die volle Menge
            rows = kurzfassung.laden(Path(d) / "kurz").values()
            self.assertEqual({r["modellstand"] for r in rows}, {3})
            self.assertEqual(kurzfassung.fuer_seite(Path(d) / "kurz"), {})

    def test_claude_bleibt_unbenutzt_wenn_mistral_antwortet(self):
        def anfrage_claude(titel, text, key):
            raise AssertionError("Claude darf nicht angefragt werden")
        with tempfile.TemporaryDirectory() as d, mock.patch.object(kurzfassung, "_anfrage_claude", anfrage_claude):
            out, _ = self._lauf(d, 50, lambda t, x, k: (self.GUT, {"completion_tokens": 900}),
                                env={"ANTHROPIC_API_KEY": "sk-test"})
            self.assertEqual({r["modellstand"] for r in kurzfassung.laden(out).values()}, {2})

    def test_anfrage_an_claude(self):
        # Über das SDK: nur Textteile zählen, Denkschritte nie; abgelehnt, leer oder abgeschnitten gilt als gescheitert;
        # keine Angabe zur Temperatur (wird von den aktuellen Modellen abgelehnt)
        from types import SimpleNamespace as N
        from pipeline import sprachmodell
        antworten, gesendet = [], []
        class Messages:
            def create(self, **kw):
                gesendet.append(kw)
                return antworten.pop(0)
        usage = N(input_tokens=4100, output_tokens=650)
        teile = [N(type="thinking", thinking="GEHEIMER GEDANKE"), N(type="text", text=" Die Kurzfassung. ")]
        antworten += [N(content=teile, stop_reason="end_turn", model="claude-sonnet-5-5", usage=usage),
                      N(content=teile, stop_reason="refusal", model="claude-sonnet-5-5", usage=usage),
                      N(content=teile, stop_reason="max_tokens", model="claude-sonnet-5-5", usage=usage),
                      N(content=teile[:1], stop_reason="end_turn", model="claude-sonnet-5-5", usage=usage)]
        with mock.patch.object(kurzfassung, "_claude", N(messages=Messages())):
            self.assertEqual(kurzfassung._anfrage_claude("Titel", "Text", "k"),
                             ("Die Kurzfassung.", {"prompt_tokens": 4100, "completion_tokens": 650,
                                                   "anweisung": kurzfassung.kennung(claude=True)}))
            for _ in range(3):
                with self.assertRaises(sprachmodell.AntwortFormat) as f:
                    kurzfassung._anfrage_claude("Titel", "Text", "k")
                self.assertNotIn("GEHEIM", str(f.exception))
        kw = gesendet[0]
        self.assertEqual((kw["model"], kw["max_tokens"], kw["output_config"]),
                         ("claude-sonnet-5-5", kurzfassung.MAX_TOKENS, {"effort": "medium"}))
        self.assertEqual(kw["system"], kurzfassung.ANWEISUNG)
        self.assertNotIn("temperature", kw)
        self.assertEqual(kurzfassung._status(N(status_code=401)), 401)   # Fehler des SDK: Kontofehler beenden den Lauf
        self.assertIsNone(kurzfassung._status(TimeoutError()))

    def test_stichproben_ohne_hausnummer_im_titel(self):
        # 23.11.2026: Die Stichproben im öffentlichen Branch trugen Titel privater Baugrundstücke mit Hausnummer.
        # Neue Stichproben entstehen ohne, vorhandene werden nachgezogen; nur der Titel ändert sich.
        from pipeline import maske
        with tempfile.TemporaryDirectory() as d, \
                mock.patch.object(maske.config, "STRASSEN", Path(d) / "fehlt.json"):
            base = Path(d)
            alt = base / "stichprobe_kurzfassungen_v7.tsv"
            kopf = "nr\tdrucksache\ttitel\tlink\tkurzfassung (KI)\turteil (zutreffend/teilweise/falsch)\tanmerkung\n"
            alt.write_text(kopf + "1\t252802\tGrundstück in Oberkassel, Musterstraße 781 - Einfamilienhaus\thttps://x/y\t"
                           "Die Verwaltung will den Antrag ablehnen.\tzutreffend\tgeprüft am 22.10.\n", encoding="utf-8")
            self.assertEqual(kurzfassung._stichproben_nachziehen(base), 1)
            zeile = alt.read_text(encoding="utf-8").splitlines()[1].split("\t")
            self.assertNotIn("781", zeile[2])
            self.assertIn(maske.OHNE_NR, zeile[2])
            self.assertEqual(zeile[3:], ["https://x/y", "Die Verwaltung will den Antrag ablehnen.", "zutreffend", "geprüft am 22.10."])
            self.assertEqual(kurzfassung._stichproben_nachziehen(base), 0)   # danach ohne Änderung
            ok = [{"drucksache": f"26{i:04d}", "kurzfassung": self.GUT} for i in range(30)]
            papers = {i: {"reference": f"26{i:04d}", "name": f"Bauvorhaben Musterstraße {i + 1}", "web": "https://x"}
                      for i in range(30)}
            kurzfassung._stichprobe(base, ok, papers, "stichprobe_kurzfassungen_modell9.tsv")
            neu = (base / "stichprobe_kurzfassungen_modell9.tsv").read_text(encoding="utf-8")
            self.assertEqual(neu.count(maske.OHNE_NR), 30)
            self.assertNotRegex(neu, r"Musterstraße \d")

    def test_zu_lange_antwort_wird_verworfen(self):
        lang = " ".join(["Der Spielplatz in Endenich bekommt neue Geräte."] * 20)
        with tempfile.TemporaryDirectory() as d:
            out, _ = self._lauf(d, 1, lambda t, x, k: (lang, {}))
            self.assertEqual(next(iter(kurzfassung.laden(out).values()))["verworfen"],
                             f"zu lang (mehr als {kurzfassung.MAX_WOERTER} Wörter)")


if __name__ == "__main__":
    unittest.main()


class AnweisungUndKostendeckelTest(unittest.TestCase):
    """Kennung der Anweisung und Kostendeckel (16.12.2026, nach dem Vorbild von Tractanda)."""

    def setUp(self):
        p = mock.patch.object(kurzfassung, "MODELLSTAND_FREIGEGEBEN", (1, kurzfassung.MODELLSTAND))
        p.start()
        self.addCleanup(p.stop)

    def _quellen(self, d, n):
        texte, papers = Path(d) / "texte.jsonl", Path(d) / "papers.jsonl"
        texte.write_text("\n".join(json.dumps({"uri": f"f{i}", "sha": f"s{i}", "text": TEXT}) for i in range(n)))
        papers.write_text("\n".join(json.dumps({"reference": f"26{i:04d}", "name": f"Spielplatz Nr{i}",
                                                "paperType": "Antrag", "mainFile": {"id": f"f{i}"}}) for i in range(n)))
        return texte, papers

    GUT = "Der Spielplatz in Endenich soll neue Geräte und bessere Wege bekommen, bezahlt von der Stadt."

    def test_wortlaut_der_anweisung_ist_festgehalten(self):
        import hashlib
        self.assertEqual(hashlib.sha256(kurzfassung.ANWEISUNG.encode("utf-8")).hexdigest()[:12], kurzfassung.WORTLAUT,
                         "Die Anweisung wurde geändert: FASSUNG erhöhen und WORTLAUT neu eintragen")

    def test_kennung_haengt_an_wortlaut_und_einstellungen(self):
        k = kurzfassung.kennung()
        self.assertRegex(k, r"^kf-[0-9a-f]{12}$")
        self.assertEqual(k, kurzfassung.kennung())   # gleich bei gleichen Angaben
        with mock.patch.object(kurzfassung, "MAX_TOKENS", 3000):
            self.assertNotEqual(kurzfassung.kennung(), k)
        with mock.patch.object(kurzfassung, "_ohne_denkaufwand", True):   # Rückfall ohne Denkaufwand: andere Anfrage
            self.assertNotEqual(kurzfassung.kennung(), k)
        with mock.patch.object(kurzfassung, "ANWEISUNG", kurzfassung.ANWEISUNG + " "):
            self.assertNotEqual(kurzfassung.kennung(), k)
        self.assertNotEqual(kurzfassung.kennung(claude=True), k)

    def test_kurzfassung_traegt_kennung_und_wortlaut_liegt_ab(self):
        with tempfile.TemporaryDirectory() as d:
            texte, papers = self._quellen(d, 3)
            out = Path(d) / "kurz"
            with mock.patch.dict(os.environ, {"MISTRAL_API_KEY": "test"}), \
                    mock.patch.object(config, "TEXTE", texte), mock.patch.object(config, "PAPERS", papers), \
                    mock.patch.object(kurzfassung.time, "sleep", lambda s: None):
                kurzfassung.erzeugen(out, anfrage=lambda t, x, k: (self.GUT, {"prompt_tokens": 10, "completion_tokens": 5}))
            k = kurzfassung.kennung()
            self.assertEqual({r["anweisung"] for r in kurzfassung.laden(out).values()}, {k})
            datei = out / "anweisungen" / f"{k}.md"
            text = datei.read_text(encoding="utf-8")
            self.assertIn(kurzfassung.ANWEISUNG, text)
            self.assertIn('"max_tokens": 16000', text)
            self.assertEqual({v["anweisung"] for v in kurzfassung.fuer_seite(out).values()}, {k})
            # eine vorhandene Datei wird nie geändert
            from pipeline import sprachmodell
            self.assertFalse(sprachmodell.anweisung_ablegen(out, k, "kurzfassungen", "anders", {}))
            self.assertEqual(datei.read_text(encoding="utf-8"), text)

    def test_kostendeckel_beendet_den_lauf_geordnet(self):
        with tempfile.TemporaryDirectory() as d:
            texte, papers = self._quellen(d, 6)
            out = Path(d) / "kurz"
            import contextlib, io
            puffer = io.StringIO()
            with mock.patch.dict(os.environ, {"MISTRAL_API_KEY": "test"}), \
                    mock.patch.object(config, "TEXTE", texte), mock.patch.object(config, "PAPERS", papers), \
                    mock.patch.object(kurzfassung, "MAX_AUSGABE", 1200), \
                    mock.patch.object(kurzfassung.time, "sleep", lambda s: None), contextlib.redirect_stdout(puffer):
                kurzfassung.erzeugen(out, anfrage=lambda t, x, k: (self.GUT, {"prompt_tokens": 1000,
                                                                               "completion_tokens": 500}))
            # vor jeder Anfrage geprüft: nach 500 und 1000 Tokens weiter, nach 1500 Schluss
            self.assertEqual(sum(1 for r in kurzfassung.laden(out).values() if r["kurzfassung"]), 3)
            self.assertIn("::notice::Kurzfassungen: Kostendeckel erreicht", puffer.getvalue())
            zeile = (out / "laeufe.tsv").read_text().splitlines()
            self.assertEqual(zeile[0].split("\t")[-1], "kosten_usd_schaetzung")
            self.assertEqual(zeile[-1].split("\t")[3:], ["3", "3000", "1500", "0", "0.01"])

    def test_deckel_mit_null_ist_kein_ausfall(self):
        with tempfile.TemporaryDirectory() as d:
            texte, papers = self._quellen(d, 2)
            out = Path(d) / "kurz"
            calls = []
            with mock.patch.dict(os.environ, {"MISTRAL_API_KEY": "test"}), \
                    mock.patch.object(config, "TEXTE", texte), mock.patch.object(config, "PAPERS", papers), \
                    mock.patch.object(kurzfassung, "MAX_EINGABE", 0):
                kurzfassung.erzeugen(out, anfrage=lambda t, x, k: calls.append(1))   # kein SystemExit
            self.assertEqual(calls, [])


class ProtokollTest(unittest.TestCase):
    def test_frueherer_kopf_wird_ergaenzt(self):
        from pipeline import sprachmodell
        with tempfile.TemporaryDirectory() as d:
            alt = "\t".join(sprachmodell.PROTOKOLL_SPALTEN[:7])
            (Path(d) / "laeufe.tsv").write_text(alt + "\n2026-12-01T06:31Z\tkurzfassungen\tm\t1\t2\t3\t0\n")
            sprachmodell.protokoll(d, "stufe-c", "unbekannt", 1, {"ein": 5, "aus": 6})
            zeilen = (Path(d) / "laeufe.tsv").read_text().splitlines()
            self.assertEqual(zeilen[0].split("\t"), sprachmodell.PROTOKOLL_SPALTEN)
            self.assertEqual(zeilen[1].split("\t")[-1], "")   # frühere Zeilen ohne Schätzung
            self.assertEqual(zeilen[2].split("\t")[3:], ["1", "5", "6", "0", ""])   # Modell ohne Preis: leer

    def test_kostenschaetzung(self):
        from pipeline import sprachmodell
        self.assertEqual(sprachmodell.kosten("mistral-large-latest", 470_000, 690_000), "3.52")
        with mock.patch.dict(os.environ, {"SPRACHMODELL_PREISE": "mistral-large-latest=0.5/1.5"}):
            self.assertEqual(sprachmodell.kosten("mistral-large-latest", 470_000, 690_000), "1.27")



class PruefstandTest(unittest.TestCase):
    """Berichtigte Prüfung (17.12.2026): Zahlen in anderer Schreibweise, Gremien der Beratungsfolge, Nachholen."""

    def setUp(self):
        p = mock.patch.object(kurzfassung, "MODELLSTAND_FREIGEGEBEN", (1, kurzfassung.MODELLSTAND))
        p.start()
        self.addCleanup(p.stop)

    def test_zahlen_in_anderer_schreibweise(self):
        text = "Der Zuschuss beträgt 75.000,00 € im Jahr. Die Sanierung kostet 1.250.000 € und die Planung 1.596.000 €."
        zahl = kurzfassung.fremde_zahl
        self.assertIsNone(zahl("Die Stadt zahlt einen Zuschuss von 75.000 Euro.", text))     # Betrag mit Cent
        self.assertIsNone(zahl("Die Sanierung kostet 1,25 Mio. Euro.", text))                 # genau umgerechnet
        self.assertIsNone(zahl("Für die Planung sind rund 1,6 Millionen Euro vorgesehen.", text))  # richtig gerundet
        self.assertIsNone(zahl("Für die Planung sind rund 1.596 Tsd. Euro vorgesehen.", text))
        self.assertEqual(zahl("Für die Planung sind 1,6 vorgesehen.", text), "1,6")           # ohne Einheit: nur gleich
        self.assertEqual(zahl("Die Planung kostet rund 1,5 Millionen Euro.", text), "1,5")    # falsch gerundet
        self.assertEqual(zahl("Insgesamt kostet das 2,85 Millionen Euro.", text), "2,85")    # Summe, nicht im Text
        lose = "Die Kosten liegen bei 126.950 € und der Rest bei 14.289,50 €."
        self.assertEqual(zahl("Die Kosten liegen bei rund 127.000 Euro.", lose), "127.000")  # lose gerundet
        self.assertEqual(zahl("Der Rest beträgt 14.289 Euro.", lose), "14.289")              # Cent weggelassen
        self.assertEqual(zahl("Am 17.02 tagt der Ausschuss.", "Sitzung am 17.2.2027"), "17.02")   # kein Zahlwert
        lang = "Aktenzeichen 1234567890123456789012345678901 und 1.250.000 €."
        self.assertEqual(zahl("Es geht um 1,2500000000000000000000000001 Millionen Euro.", lang),
                         "1,2500000000000000000000000001")   # zu viele Stellen: kein Absturz, nicht belegt

    def test_gremium_der_beratungsfolge_ist_beleg_fraktion_nicht(self):
        text = "Die Verwaltung schlägt vor, an der Siegburger Straße einen Fußgängerüberweg einzurichten."
        kurz = "Die Bezirksvertretung Beuel soll über einen neuen Überweg an der Siegburger Straße entscheiden."
        self.assertEqual(kurzfassung.fremder_akteur(kurz, text), "Bezirksvertretung")
        self.assertIsNone(kurzfassung.fremder_akteur(kurz, text, "Bezirksvertretung Beuel; Ausschuss für Mobilität"))
        kurz = "Die Grünen möchten einen neuen Überweg an der Siegburger Straße."
        self.assertEqual(kurzfassung.fremder_akteur(kurz, text, "Bündnis 90/Die Grünen; Rat"), "Grüne")
        self.assertEqual(kurzfassung.pruefe("Darüber entscheidet am Ende der Rat der Stadt Bonn nach der Beratung.", text,
                                            "Überweg", "Rat"), None)

    def _orgs(self, d):
        orgs = Path(d) / "organizations.json"
        orgs.write_text(json.dumps([{"id": "o/bv", "name": "Bezirksvertretung Beuel"}, {"id": "o/rat", "name": "Rat"}]))
        kurzfassung._ORGS.clear()
        self.addCleanup(kurzfassung._ORGS.clear)
        return orgs

    def test_gremien_von_und_nachholen(self):
        with tempfile.TemporaryDirectory() as d:
            with mock.patch.object(config, "ORGANIZATIONS", self._orgs(d)):
                p = {"name": "Überweg", "consultation": [{"organization": ["o/bv"]}, {"organization": ["o/unbekannt"]}]}
                self.assertEqual(kurzfassung.gremien_von(p), "Bezirksvertretung Beuel; ")
                text = "Die Planung kostet 1.596.000 €. Der Zuschuss beträgt 75.000,00 €."
                basis = {"fassung": kurzfassung.FASSUNG, "modellstand": kurzfassung.MODELLSTAND, "kurzfassung": None}
                ja = lambda grund, **x: kurzfassung.nachholen({**basis, "verworfen": grund, **x}, text, p)
                self.assertTrue(ja("Zahl nicht im Text: 75.000"))
                self.assertTrue(ja("Zahl nicht im Text: 1,6"))           # Einheit unbekannt: jede gilt
                self.assertFalse(ja("Zahl nicht im Text: 2,85"))
                self.assertTrue(ja("nicht in Titel oder Text: Bezirksvertretung"))
                self.assertFalse(ja("nicht in Titel oder Text: Rat"))    # nicht in der Beratungsfolge dieser Vorlage
                self.assertFalse(ja("nicht in Titel oder Text: SPD"))    # Fraktionen nie über die Beratungsfolge
                self.assertFalse(ja(f"wörtliche Übernahme von mehr als {kurzfassung.UEBERNAHME_WOERTER} Wörtern"))
                self.assertFalse(ja("Zahl nicht im Text: 75.000", pruefstand=kurzfassung.PRUEFSTAND))  # nur einmal
                self.assertFalse(ja("Zahl nicht im Text: 75.000", modellstand=1))   # nur der aktuelle Modellstand

    def test_betroffene_verwerfungen_werden_einmal_neu_angefragt(self):
        with tempfile.TemporaryDirectory() as d:
            text = ("Die Verwaltung schlägt vor, an der Siegburger Straße einen Fußgängerüberweg einzurichten. "
                    "Die Kosten betragen 75.000,00 € und werden aus dem Haushalt getragen.")
            texte, papers = Path(d) / "texte.jsonl", Path(d) / "papers.jsonl"
            texte.write_text("\n".join(json.dumps({"uri": f"f{i}", "sha": f"s{i}", "papers": [], "text": text})
                                       for i in range(3)))
            papers.write_text("\n".join(json.dumps({"reference": f"26000{i}", "name": "Fußgängerüberweg",
                                                    "paperType": "Beschlussvorlage", "mainFile": {"id": f"f{i}"},
                                                    "consultation": [{"organization": ["o/bv"]}]}) for i in range(3)))
            out = Path(d) / "kurz"
            out.mkdir()
            alt = {"fassung": kurzfassung.FASSUNG, "modellstand": kurzfassung.MODELLSTAND, "kurzfassung": None,
                   "entwurf": None, "modell": "m", "erzeugt": "2026-12-01"}
            gueltig = "Die Bezirksvertretung Beuel soll einen neuen Überweg an der Siegburger Straße beschließen."
            (out / "kurzfassungen.jsonl").write_text("\n".join(json.dumps(r) for r in [
                {**alt, "sha": "s0", "datei": "f0", "drucksache": "260000", "verworfen": "Zahl nicht im Text: 75.000"},
                {**alt, "sha": "s1", "datei": "f1", "drucksache": "260001",
                 "verworfen": f"wörtliche Übernahme von mehr als {kurzfassung.UEBERNAHME_WOERTER} Wörtern"},
                {**alt, "sha": "s2", "datei": "f2", "drucksache": "260002", "verworfen": None,
                 "kurzfassung": gueltig}]) + "\n")
            calls = []
            def anfrage(titel, text, key):
                calls.append(titel)
                return "Für den neuen Überweg an der Siegburger Straße rechnet die Verwaltung mit 75.000 Euro.", {}
            with mock.patch.dict(os.environ, {"MISTRAL_API_KEY": "test"}), mock.patch.object(config, "TEXTE", texte), \
                    mock.patch.object(config, "PAPERS", papers), mock.patch.object(config, "ORGANIZATIONS", self._orgs(d)):
                kurzfassung.erzeugen(out, anfrage=anfrage)
                kurzfassung.erzeugen(out, anfrage=anfrage)   # zweiter Lauf: nichts mehr nachzuholen
            rows = kurzfassung.laden(out)
            self.assertEqual(len(calls), 1)                   # nur die Verwerfung wegen der Zahl
            self.assertTrue(rows["s0"]["kurzfassung"])
            self.assertEqual(rows["s0"]["pruefstand"], kurzfassung.PRUEFSTAND)
            self.assertTrue(rows["s1"]["verworfen"])           # wörtliche Übernahme: nicht nachgeholt
            self.assertEqual(rows["s2"]["kurzfassung"], gueltig)   # Gremium der Beratungsfolge: bleibt gültig


class ZweiterVersuchTest(unittest.TestCase):
    """Zweiter Versuch nach wörtlicher Übernahme (17.12.2026): eigene Anfrage, eigene Kennung, erst nach Freigabe sichtbar."""

    TEXT = ("Die Verwaltung schlägt vor, an der Siegburger Straße einen Fußgängerüberweg einzurichten. "
            "Dazu werden zwei Bordsteine abgesenkt und eine Mittelinsel mit Beleuchtung gebaut.")
    KOPIE = "Dazu werden zwei Bordsteine abgesenkt und eine Mittelinsel mit Beleuchtung gebaut, schlägt die Verwaltung vor."
    EIGEN = "Die Verwaltung möchte an der Siegburger Straße einen sicheren Überweg mit Insel und Licht anlegen."

    def setUp(self):
        for name, wert in (("MODELLSTAND_FREIGEGEBEN", (1, kurzfassung.MODELLSTAND)), ("_ohne_denkaufwand", True)):
            p = mock.patch.object(kurzfassung, name, wert)
            p.start()
            self.addCleanup(p.stop)

    def _lauf(self, d, antworten, nach, vorher=(), n=2, freigegeben=False):
        texte, papers = Path(d) / "texte.jsonl", Path(d) / "papers.jsonl"
        texte.write_text("\n".join(json.dumps({"uri": f"f{i}", "sha": f"s{i}", "papers": [], "text": self.TEXT})
                                   for i in range(n)))
        papers.write_text("\n".join(json.dumps({"reference": f"26000{i}", "name": "Fußgängerüberweg",
                                                "paperType": "Beschlussvorlage", "mainFile": {"id": f"f{i}"}})
                                    for i in range(n)))
        out = Path(d) / "kurz"
        out.mkdir(exist_ok=True)
        if vorher:
            (out / "kurzfassungen.jsonl").write_text("\n".join(json.dumps(r) for r in vorher) + "\n")
        erste, zweite = [], []
        def anfrage(titel, text, key):
            erste.append(titel)
            return next(antworten), {"prompt_tokens": 10, "completion_tokens": 5}
        def nachbessern(titel, text, kurz, stelle, key):
            zweite.append(stelle)
            return next(nach), {"prompt_tokens": 20, "completion_tokens": 6, "anweisung": kurzfassung.kennung(nachbesserung=True)}
        with mock.patch.dict(os.environ, {"MISTRAL_API_KEY": "test"}), mock.patch.object(config, "TEXTE", texte), \
                mock.patch.object(config, "PAPERS", papers), mock.patch("builtins.print"):
            kurzfassung.erzeugen(out, anfrage=anfrage, nachbessern=nachbessern)
        return out, erste, zweite

    def test_stelle_in_der_schreibweise_der_kurzfassung(self):
        w = kurzfassung.uebernahme(self.KOPIE, self.TEXT)
        self.assertEqual(kurzfassung._stelle(self.KOPIE, w),
                         "Dazu werden zwei Bordsteine abgesenkt und eine Mittelinsel mit Beleuchtung gebaut")

    def test_zweite_anfrage_im_selben_gespraech(self):
        import io
        gesendet = []
        def urlopen(req, timeout=0):
            gesendet.append(json.loads(req.data))
            return io.BytesIO(json.dumps({"choices": [{"message": {"content": "Neu."}}], "usage": {}}).encode())
        with mock.patch.object(kurzfassung.urllib.request, "urlopen", urlopen):
            antwort, usage = kurzfassung._nachbessern("Titel", "Text", "Alt.", "eine Stelle", "k")
        self.assertEqual(antwort, "Neu.")
        self.assertEqual(usage["anweisung"], kurzfassung.kennung(nachbesserung=True))
        self.assertNotEqual(usage["anweisung"], kurzfassung.kennung())
        rollen = [m["role"] for m in gesendet[0]["messages"]]
        self.assertEqual(rollen, ["system", "user", "assistant", "user"])
        self.assertEqual(gesendet[0]["messages"][2]["content"], "Alt.")
        self.assertIn("„eine Stelle“", gesendet[0]["messages"][3]["content"])

    def test_gelungen_verworfen_und_erst_nach_freigabe_sichtbar(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(kurzfassung, "NACHBESSERUNG_FREIGEGEBEN", False):
            out, erste, zweite = self._lauf(d, iter([self.KOPIE, self.KOPIE]), iter([self.EIGEN, self.KOPIE]))
            rows = kurzfassung.laden(out)
            self.assertEqual(len(erste), 2)
            self.assertEqual(zweite, ["Dazu werden zwei Bordsteine abgesenkt und eine Mittelinsel mit Beleuchtung gebaut"] * 2)
            self.assertEqual(rows["s0"]["kurzfassung"], self.EIGEN)
            self.assertEqual(rows["s0"]["zweiter_versuch"], "gelungen")
            self.assertEqual(rows["s0"]["anweisung"], kurzfassung.kennung(nachbesserung=True))
            self.assertTrue((out / "anweisungen" / f"{kurzfassung.kennung(nachbesserung=True)}.md").exists())
            self.assertEqual(rows["s1"]["zweiter_versuch"], "verworfen")
            self.assertTrue(rows["s1"]["verworfen"].startswith("wörtliche Übernahme"))
            self.assertIsNone(rows["s1"]["kurzfassung"])
            zeile = (out / "laeufe.tsv").read_text().splitlines()[1].split("\t")
            self.assertEqual(zeile[3], "4")   # zwei erste und zwei zweite Anfragen
            self.assertEqual(kurzfassung.fuer_seite(out), {})   # nachgebessert: erst nach Freigabe
            with mock.patch.object(kurzfassung, "NACHBESSERUNG_FREIGEGEBEN", True):
                self.assertEqual(list(kurzfassung.fuer_seite(out)), ["260000"])
                self.assertIs(kurzfassung.fuer_seite(out)["260000"]["nachgebessert"], True)

    def test_ohne_uebernahme_kein_zweiter_versuch(self):
        with tempfile.TemporaryDirectory() as d:
            out, erste, zweite = self._lauf(d, iter([self.EIGEN]), iter([]), n=1)
            self.assertEqual(zweite, [])
            r = kurzfassung.laden(out)["s0"]
            self.assertIsNone(r["zweiter_versuch"])
            self.assertEqual(list(kurzfassung.fuer_seite(out)), ["260000"])
            self.assertIsNone(kurzfassung.fuer_seite(out)["260000"]["nachgebessert"])

    def test_kostendeckel_laesst_den_zweiten_versuch_aus(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(kurzfassung, "MAX_AUSGABE", 5):
            out, erste, zweite = self._lauf(d, iter([self.KOPIE]), iter([]), n=1)
            self.assertEqual(zweite, [])
            self.assertEqual(kurzfassung.laden(out)["s0"]["zweiter_versuch"], "ausgelassen")

    def test_stichprobe_aus_bisher_verworfenen_bis_genug_nachgebessert(self):
        alt = {"fassung": kurzfassung.FASSUNG, "modellstand": kurzfassung.MODELLSTAND, "kurzfassung": None,
               "entwurf": None, "modell": "m", "erzeugt": "2026-12-01",
               "verworfen": f"wörtliche Übernahme von mehr als {kurzfassung.UEBERNAHME_WOERTER} Wörtern"}
        vorher = [{**alt, "sha": f"s{i}", "datei": f"f{i}", "drucksache": f"26000{i}"} for i in range(3)]
        vorher[2]["modellstand"] = 1   # älterer Modellstand: nicht in der Stichprobe
        with tempfile.TemporaryDirectory() as d, mock.patch.object(kurzfassung, "STICHPROBE_NACHBESSERUNG", 1), \
                mock.patch.object(kurzfassung, "NACHBESSERUNG_FREIGEGEBEN", False):
            out, erste, zweite = self._lauf(d, iter([self.KOPIE] * 5), iter([self.EIGEN] * 5), vorher=vorher, n=3)
            self.assertEqual(len(erste), 2)            # s0 und s1 (Modellstand 2), nicht s2
            self.assertEqual(len(zweite), 2)
            out, erste, zweite = self._lauf(d, iter([self.KOPIE] * 5), iter([self.EIGEN] * 5), n=3)
            self.assertEqual(erste, [])                # genug nachgebessert: keine weiteren Anfragen
        with tempfile.TemporaryDirectory() as d, mock.patch.object(kurzfassung, "NACHBESSERUNG_FREIGEGEBEN", True):
            out, erste, zweite = self._lauf(d, iter([]), iter([]), vorher=vorher, n=3)
            self.assertEqual(erste, [])                # nach der Freigabe: keine Stichprobe mehr
