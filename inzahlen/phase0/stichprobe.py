"""Phase 0 „Ratsgeschehen in Zahlen“: Stichprobe gegen die Quellen (ohne Produktionscode).

Aufruf: python3 inzahlen/phase0/stichprobe.py <Verzeichnis export/bonn des Datenpakets> <Datenstand JJJJ-MM-TT>
- Gesamtzahl der Vorlagen gegen pagination.totalElements der OParl-API der Stadt
- 20 Vorlagen der letzten 12 Monate (10 Anträge und Anfragen, 10 übrige; Zufall mit Startwert 2026) gegen die
  OParl-API: Art, Datum, federführendes Amt, Zahl der Beratungen, Gremien, Orte der Stadt; bei Anträgen und Anfragen
  die aus dem Titel abgeleitete Fraktion zur Prüfung von Hand
- 10 Entscheidungen mit Sitzungstag in den letzten 12 Monaten gegen OParl-Lite (Tag und Ergebnis wörtlich)
- 6 Sitzungen der nächsten 8 Wochen gegen die OParl-API (Tag, Gremium im Namen der Sitzung, abgesagt)
Höflich: eine Anfrage je Sekunde. Schreibt inzahlen/phase0/stichprobe_kennzahlen.tsv."""
import csv
import glob
import json
import random
import sys
import time
import urllib.request
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

UA = {"User-Agent": "ratsatlas-bonn Phase0 (+https://bonn.ratsatlas.de)", "Content-Type": "application/json"}
LITE = "https://oparl.bonn.machdenstaat.de/graphql"
PAPERS = "https://www.bonn.sitzung-online.de/oparl/bodies/1/papers?page=1&size=1"
POLITIK = {"Antrag", "Änderungsantrag", "Dringlichkeitsantrag", "Große Anfrage", "Kleine Anfrage"}
Q = "query($u:String!){ consultations(limit:1, where:{uri:{equals:$u}}){ items{ meeting{ startDate } agendaItem{ result } } } }"


def get(url, body=None):
    time.sleep(1)
    req = urllib.request.Request(url, data=json.dumps(body).encode() if body else None, headers=UA)
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)


def tag(ts):
    return datetime.fromisoformat(ts.replace("Z", "+00:00")).astimezone(ZoneInfo("Europe/Berlin")).date().isoformat()


def norm(s):
    return "".join(ch for ch in s.lower() if ch.isalnum())


def main(d, stand):
    seit = (date.fromisoformat(stand) - timedelta(days=365)).isoformat()
    papers = {}
    for f in [*glob.glob(f"{d}/ortsteile/*.json"), *glob.glob(f"{d}/bezirke/*.json"), *glob.glob(f"{d}/ohne-ortsbezug/*.json")]:
        for p in json.load(open(f, encoding="utf-8"))["papers"]:
            papers[p["reference"]] = p
    rows = []
    total = get(PAPERS)["pagination"]["totalElements"]
    rows.append(["(alle)", "vorlagen_gesamt", len(papers), f"{total} (pagination.totalElements)",
                 "ok" if total == len(papers) else "abweichend"])

    orgs = {}

    def org(url):
        if url not in orgs:
            orgs[url] = get(url)
        return orgs[url]

    def amt(o):
        cls = o.get("classification")
        return o["name"] if cls == "Co-Dezernat" or not cls else cls

    w = sorted((p for p in papers.values() if p["date"] > seit), key=lambda p: p["reference"])
    rnd = random.Random(2026)
    auswahl = rnd.sample([p for p in w if p["paper_type"] in POLITIK], 10)
    auswahl += rnd.sample([p for p in w if p["paper_type"] not in POLITIK], 10)
    for p in auswahl:
        src = get(p["source_object"])
        lead = (src.get("underDirectionOf") or [None])[0]
        cons = src.get("consultation") or []
        gremien = sorted({org(c["organization"][0])["name"] for c in cons if c.get("organization")})
        checks = [("art", p["paper_type"], src.get("paperType")), ("datum", p["date"], src.get("date")),
                  ("amt", p["amt"], amt(org(lead)) if lead else None), ("beratungen", len(p["process"]), len(cons)),
                  ("gremien", "; ".join(sorted({c["gremium"] for c in p["process"] if c["gremium"]})), "; ".join(gremien)),
                  ("orte_stadt", sum(1 for loc in p["locations"] if loc.get("stage") == "A"), len(src.get("location") or []))]
        for f, a, b in checks:
            rows.append([p["reference"], f, a, b, "ok" if str(a or "") == str(b or "") else "abweichend"])
        if p["paper_type"] in POLITIK:
            rows.append([p["reference"], "einreichende (abgeleitet, Titel)", "; ".join(p["parties"]) or "—",
                         "Titel: " + p["name"][:110], "von Hand"])

    def entscheidungen(p):
        return [s for s in p["steps"] if s["typ"] == "entscheidung" and s.get("result") and seit < (s.get("date") or "") <= stand]

    kandidaten = sorted(r for r, p in papers.items() if entscheidungen(p))
    for ref in random.Random(2026).sample(kandidaten, 10):
        p = papers[ref]
        st = entscheidungen(p)[0]
        lite = []
        for c in (c for c in get(p["source_object"]).get("consultation") or [] if c.get("authoritative")):
            it = get(LITE, {"query": Q, "variables": {"u": c["id"]}})["data"]["consultations"]["items"]
            if it and it[0]["meeting"] and it[0]["agendaItem"]:
                lite.append((tag(it[0]["meeting"]["startDate"]), it[0]["agendaItem"]["result"]))
        treffer = next((x for x in lite if x[0] == st["date"]), None)
        rows.append([ref, "entscheidung: gremium, tag, ergebnis", f'{st["label"]}, {st["date"]}, {st["result"]}',
                     "; ".join(f"{a}, {b}" for a, b in lite) or "—",
                     "ok" if treffer and treffer[1] == st["result"] else "abweichend"])

    zeit = json.load(open(Path(d) / "zeit.json", encoding="utf-8"))
    bis = (date.fromisoformat(stand) + timedelta(days=56)).isoformat()
    kommend = [m for m in zeit["meetings"] if stand <= m["date"] <= bis and not m.get("cancelled")]
    for m in random.Random(2026).sample(kommend, 6):
        src = get(m["source_object"])
        t = tag(src["start"]) if src.get("start") else None
        name = src.get("name") or ""
        # der Name der Sitzung steht im Genitiv („Sitzung des Ausschusses …“): erstes Wort nur über den Wortstamm
        erstes, *rest = m["gremium"].split()
        gleich = (t == m["date"] and not src.get("cancelled") and norm(erstes)[:6] in norm(name)
                  and norm(" ".join(rest)) in norm(name))
        rows.append([m["source_object"].rsplit("/", 1)[-1], "sitzung: tag, gremium (im Namen), abgesagt",
                     f'{m["date"]}, {m["gremium"]}, {bool(m.get("cancelled"))}', f'{t}, {name}, {bool(src.get("cancelled"))}',
                     "ok" if gleich else "abweichend"])

    out = Path(__file__).with_name("stichprobe_kennzahlen.tsv")
    with open(out, "w", newline="", encoding="utf-8") as f:
        wr = csv.writer(f, delimiter="\t", lineterminator="\n")
        wr.writerow(["drucksache", "feld", "ratsatlas", "quelle", "ergebnis"])
        wr.writerows(rows)
    print(f"{len(rows)} Zeilen → {out}")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
