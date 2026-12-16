"""Phase 0 „Ratsgeschehen in Zahlen“: Kennzahlen aus einem Datenpaket nachrechnen (ohne Produktionscode).

Aufruf: python3 inzahlen/phase0/zaehlung.py <Verzeichnis export/bonn oder allris-bonn/bonn des Datenpakets> <Datenstand JJJJ-MM-TT>
Schreibt inzahlen/phase0/kennzahlen_phase0.tsv. Zeitraum „12 Monate“ wie die Karte (gebietszahlen.window_start):
Datum der Vorlage nach dem Datenstand minus 365 Tage. Gezählt wird je Vorlage; eine Vorlage kann mehrere Themen,
Gremien, Fraktionen und Ortsteile haben (Mehrfachzählung, im Hinweis genannt)."""
import csv
import glob
import json
import sys
from collections import Counter
from datetime import date, timedelta
from pathlib import Path

SCHLEIFE = ("vertagt", "verwiesen", "nicht aufgenommen", "weitere Lesung")   # wie pipeline/process.py
KEIN_BESCHLUSS = ("nicht abgestimmt", "ohne Votum", "zurückgezogen")
POLITIK = {"Antrag", "Änderungsantrag", "Dringlichkeitsantrag", "Große Anfrage", "Kleine Anfrage"}
VERWALTUNG = {"Beschlussvorlage", "Beschlussvorlage: Einleitung", "Beschlussvorlage: Auftrag", "Mitteilungsvorlage",
              "Stellungnahme der Verwaltung", "Informationsbrief", "Bürgerbrief", "Dringlichkeitsentscheidung OB"}
WP12 = "2025-11-01"
CC0, LITE, OSM = "CC0 1.0 (Stadt Bonn)", "CC BY 4.0 (OParl-Lite Bonn, machdenstaat)", "ODbL 1.0 (© OpenStreetMap-Mitwirkende)"


def ergebnisgruppe(r):
    """Gruppe eines Ergebnisses für die Darstellung (abgeleitet); der Wortlaut bleibt in der Tabelle."""
    if "abgelehnt" in r:
        return "abgelehnt"
    if "beschlossen" in r or "Annahme" in r:
        return "beschlossen oder angenommen"
    if "erledigt" in r:
        return "erledigt (z. B. durch Stellungnahme)"
    if "Kenntnis" in r:
        return "zur Kenntnis genommen"
    return "sonstiges"


def main(d, stand):
    d = Path(d)
    seit = (date.fromisoformat(stand) - timedelta(days=365)).isoformat()
    papers = {}
    for f in [*glob.glob(f"{d}/ortsteile/*.json"), *glob.glob(f"{d}/bezirke/*.json"), *glob.glob(f"{d}/ohne-ortsbezug/*.json")]:
        for p in json.load(open(f, encoding="utf-8"))["papers"]:
            papers[p["reference"]] = p
    idx = json.load(open(d / "index.json", encoding="utf-8"))
    zeit = json.load(open(d / "zeit.json", encoding="utf-8"))
    such = json.load(open(d / "suche.json", encoding="utf-8"))
    w = [p for p in papers.values() if p["date"] > seit]
    wp = [p for p in papers.values() if p["date"] >= WP12]
    zr12, zrwp = f"{seit} bis {stand} (ohne ersten Tag)", f"seit {WP12} (12. Wahlperiode)"
    rows = []

    def row(k, bereich, zr, wert, definition, quelle, stufe, hinweis=""):
        rows.append([k, bereich, zr, wert, definition, quelle, stufe, hinweis])

    bis = (date.fromisoformat(stand) + timedelta(days=56)).isoformat()
    kommend = [m for m in zeit["meetings"] if stand <= m["date"] <= bis and not m.get("cancelled")]
    row("Sitzungen in den nächsten 8 Wochen", "Bürger:innen", f"{stand} bis {bis}", len(kommend),
        "nicht abgesagte Sitzungen, wie Seite naechste-sitzungen/", CC0, "belastbar", "6 von 6 gegen die OParl-API geprüft")
    gehalten = [m for m in zeit["meetings"] if seit < m["date"] <= stand]
    row("Sitzungen in 12 Monaten", "Fachleute", zr12, f"{sum(not m.get('cancelled') for m in gehalten)} "
        f"(abgesagt {sum(bool(m.get('cancelled')) for m in gehalten)})", "Sitzungen laut OParl-API", CC0, "belastbar")
    neu = sum(1 for p in w if not p["superordinated"])
    row("Vorlagen in 12 Monaten", "Bürger:innen", zr12, f"{len(w)} (davon {neu} neue Vorgänge, "
        f"{len(w) - neu} Folgevorlagen)", "Datum der Vorlage; Folgevorlage = mit übergeordneter Vorlage "
        "(superordinatedPaper)", CC0, "belastbar",
        "Folgevorlagen sind vor allem Stellungnahmen der Verwaltung und Änderungsanträge; beide Zahlen nennen")
    row("Vorlagen insgesamt", "Fachleute", f"seit {min(p['date'] for p in papers.values())}", len(papers),
        "alle Vorlagen der OParl-API", CC0, "belastbar", "gleich pagination.totalElements der OParl-API")

    ent, gr = Counter(), Counter()
    ohne_tag = 0
    for p in papers.values():
        for s in p["steps"]:
            r = s.get("result") or ""
            if s["typ"] != "entscheidung" or not r or any(k in r for k in SCHLEIFE + KEIN_BESCHLUSS):
                continue
            if not s.get("date"):
                ohne_tag += 1
            elif seit < s["date"] <= stand:
                ent[ergebnisgruppe(r)] += 1
                gr[s["label"]] += 1
    row("Entscheidungen in 12 Monaten (nach Sitzungstag)", "Bürger:innen", zr12,
        f"{sum(ent.values())} ({'; '.join(f'{k} {v}' for k, v in ent.most_common())})",
        "entscheidende Beratung mit abschließendem Ergebnis (Regel wie Stand „entschieden“), Tag der Sitzung",
        LITE, "nach Korrektur",
        f"{ohne_tag} entscheidende Beratungen mit Ergebnis haben keinen Sitzungstag (OParl-Lite: Sitzung nur am "
        "Tagesordnungspunkt); bis zur Korrektur zu niedrig")
    row("Stand „entschieden“ der Vorlagen aus 12 Monaten", "–", zr12,
        sum(1 for p in w if p["stand"] == "entschieden"), "Stand nach pipeline/process.py, Datum der Vorlage", LITE,
        "entfällt als Kennzahl", "hängt vom Alter der Vorlage ab und zählt „zur Kenntnis genommen“ und „erledigt“ mit; "
        "ersetzt durch Entscheidungen nach Sitzungstag")
    row("Entscheidungen nach Gremium", "Fachleute", zr12, "; ".join(f"{k} {v}" for k, v in gr.most_common(6)),
        "wie oben", LITE, "nach Korrektur")

    th = Counter(t["theme"] for p in w for t in p["themes"])
    row("Themen (allgemeine Zuordnung der Karte)", "Fachleute", zr12,
        f"{sum(th.values())} Nennungen; ohne Thema {sum(1 for p in w if not p['themes'])}; mehr als ein Thema "
        f"{sum(1 for p in w if len(p['themes']) > 1)}", "pipeline/topics.py (Amt, Gremium, Stichwort)", CC0,
        "mit Hinweis", "Mehrfachzählung; Zuschnitt weicht von den Themenseiten ab (z. B. „Kultur und Sport“, "
        "„Wirtschaft und Finanzen“)")
    tsz = []
    for f in sorted(glob.glob(f"{d}/dossiers/*.json")):
        x = json.load(open(f, encoding="utf-8"))
        tsz.append((Path(f).stem, len({v["reference"] for s in x["straenge"] for v in s.get("vorlagen", [])})))
    row("Vorlagen je Themenseite", "Bürger:innen", zrwp, "; ".join(f"{k} {v}" for k, v in sorted(tsz, key=lambda x: -x[1])),
        "eigene Regeln je Themenseite, im Gespräch geprüft (Prüfbögen)", CC0, "belastbar",
        "eine Vorlage kann auf mehreren Themenseiten stehen; Zeitraum wie die Themenseiten")

    row("Vorlagen je Stadtbezirk", "Bürger:innen", zr12, "; ".join(f"{b['name']} {b['jahr']}" for b in idx["bezirke"]),
        "wie Flächen der Karte (index.json, jahr)", f"{CC0}; Ortsbezüge aus OSM: {OSM}", "mit Hinweis",
        "Ort teils erkannt; eine Vorlage kann in mehreren Gebieten liegen")
    top = sorted(idx["ortsteile"], key=lambda o: -o["jahr"])[:5]
    row("Ortsteile mit den meisten Vorlagen", "Bürger:innen", zr12, "; ".join(f"{o['name']} {o['jahr']}" for o in top),
        "wie oben", f"{CC0}; {OSM}", "mit Hinweis", "wie oben")
    beste = Counter()
    for p in w:
        if not p["locations"]:
            beste["ohne Ortsbezug"] += 1
            continue
        b = max(p["locations"], key=lambda loc: {"hoch": 3, "mittel": 2, "niedrig": 1}.get(loc.get("confidence"), 0))
        beste[{"hoch": "Ort belegt", "mittel": "Ort erkannt", "niedrig": "Ort unklar"}.get(b.get("confidence"), "?")] += 1
    row("Verlässlichkeit der Orte", "Fachleute", zr12, "; ".join(f"{k} {v}" for k, v in beste.most_common()),
        "beste Angabe je Vorlage, Legende der Karte", f"{CC0}; {OSM}", "belastbar", "Prüfungen von Hand: Dialog „Über“")

    kat = Counter()
    for p in w:
        ps = set(p["parties"])
        kat["Verwaltung" if "Verwaltung" in ps else "Einwohner:innen" if "Einwohner:innen" in ps
            else "Fraktionen und Gruppen" if ps else "ohne Angabe"] += 1
    ohne = Counter(p["paper_type"] for p in w if not p["parties"])
    row("Wer Themen einbringt", "Bürger:innen", zr12, "; ".join(f"{k} {v}" for k, v in kat.most_common()),
        "pipeline/actors.py: aus Vorlagenart und Titel abgeleitet", CC0, "mit Hinweis",
        "„ohne Angabe“: " + "; ".join(f"{k} {v}" for k, v in ohne.most_common(4)))

    fr = {}
    for p in wp:
        if p["paper_type"] not in POLITIK:
            continue
        acts = [o for o in p["originators"] if o["actor_type"] in ("Fraktion/Gruppe", "Bezirksfraktion")]
        namen = {o["actor"].split("-Bezirksfraktion")[0] for o in acts}
        for n in namen:
            t = fr.setdefault(n, Counter())
            t["gesamt"] += 1
            t["allein" if len(namen) == 1 else "gemeinsam"] += 1
            t["Bezirksvertretung" if any(o["actor_type"] == "Bezirksfraktion" and o["actor"].startswith(n) for o in acts)
              else "Rat und Ausschüsse"] += 1
    pol = [p for p in wp if p["paper_type"] in POLITIK]
    row("Anträge und Anfragen nach Fraktion (Tabelle)", "Fachleute", zrwp,
        "; ".join(f"{k} {v['gesamt']} (allein {v['allein']}, gemeinsam {v['gemeinsam']}, Bezirksvertretung "
                  f"{v['Bezirksvertretung']})" for k, v in sorted(fr.items(), key=lambda x: -x[1]["gesamt"])),
        "Anträge, Änderungsanträge, Dringlichkeitsanträge, Anfragen; Fraktion aus dem Titel abgeleitet", CC0,
        "mit Hinweis", f"{len(pol)} Vorlagen, ohne erkennbare Fraktion "
        f"{sum(1 for p in pol if not any(o['actor_type'] in ('Fraktion/Gruppe', 'Bezirksfraktion') for o in p['originators']))}; "
        "gemeinsame Anträge zählen bei jeder Fraktion; nur die laufende Wahlperiode")

    row("Vorlagenarten", "Fachleute", zr12, "; ".join(f"{k} {v}" for k, v in Counter(p["paper_type"] for p in w).most_common(6)),
        "paperType", CC0, "belastbar", "20 von 20 gegen die OParl-API geprüft")
    am = Counter(p["amt"] for p in w if p["paper_type"] in VERWALTUNG and p["amt"])
    row("Federführende Ämter (nur Vorlagen der Verwaltung)", "Fachleute", zr12, "; ".join(f"{k} {v}" for k, v in am.most_common(6)),
        "underDirectionOf", CC0, "belastbar",
        f"Anträge und Anfragen führt formal das Ratsbüro "
        f"({sum(1 for p in w if p['paper_type'] in POLITIK and p['amt'] == '01-2 Ratsbüro')} in 12 Monaten); getrennt nennen")
    gm = Counter(g for p in w for g in {c["gremium"] for c in p["process"] if c["gremium"]})
    row("Gremien mit den meisten Beratungen", "Fachleute", zr12, "; ".join(f"{k} {v}" for k, v in gm.most_common(6)),
        "Beratungsfolge (consultation.organization)", CC0, "belastbar", "eine Vorlage wird oft in mehreren Gremien beraten")
    jahre = {}
    for p in papers.values():
        jahre.setdefault(p["date"][:4], Counter())[p["stand"]] += 1
    row("Stand der Verfahren nach Jahr der Vorlage", "Fachleute", "seit 2019",
        "; ".join(f"{y}: offen oder in Beratung {round(100 * (c['offen'] + c['in Beratung']) / sum(c.values()))} %"
                  for y, c in sorted(jahre.items())),
        "Stand nach pipeline/process.py", LITE, "mit Hinweis",
        "jüngere Vorlagen sind häufiger noch offen; „entschieden“ schließt „erledigt“ und „zur Kenntnis genommen“ ein")
    row("Vorlagen je Monat", "Fachleute", f"seit {zeit['data_start']}", f"{len(zeit['months'])} Monate",
        "Datum der Vorlage, Marken der Wahlperioden aus legislativeTerms", CC0, "belastbar",
        "laufender Monat unvollständig")
    kurz = d / "kurzfassungen.tsv"
    n = max(0, len(kurz.read_text(encoding="utf-8").splitlines()) - 1) if kurz.exists() else 0
    row("Vorlagen mit KI-Kurzfassung", "Fachleute", "alle", f"{n} von {len(papers)}", "kurzfassungen.tsv",
        "abgeleitet (Mistral), gekennzeichnet", "belastbar")
    row("Suchindex (Kontrolle)", "–", "alle", len(such["rows"]), "Zeilen in suche.json", CC0, "belastbar",
        "gleich der Zahl der Vorlagen")

    out = Path(__file__).with_name("kennzahlen_phase0.tsv")
    with open(out, "w", newline="", encoding="utf-8") as f:
        wr = csv.writer(f, delimiter="\t", lineterminator="\n")
        wr.writerow(["kennzahl", "bereich", "zeitraum", "wert", "definition", "quelle_lizenz", "einstufung", "hinweis"])
        wr.writerows(rows)
    print(f"{len(rows)} Kennzahlen → {out}")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
