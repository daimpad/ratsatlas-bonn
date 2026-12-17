"""Seite „Ratsgeschehen in Zahlen“ (in-zahlen/), Phase 1 (Entscheidungen des Auftraggebers 16.12.2026).

Mischform: oben für Bürgerinnen und Bürger (Sitzungen, Vorlagen, Entscheidungen, Themenseiten, Orte, Einreichende,
Mitmachen), darunter „Für Fachleute“ (Zeitreihe, Arten, Entscheidungen nach Ergebnis und Gremium, Ämter, Gremien,
Fraktionen als zugeklappte Tabelle ohne Sitze, allgemeine Themen, Verlässlichkeit der Orte). Jede Grafik hat eine
Tabelle oder Liste mit Zahlen und eine CSV-Datei.

Zählweise wie Karte und Phase 0 (inzahlen/phase0/BERICHT.md):
- 12 Monate: Datum nach dem Datenstand minus 365 Tage (index.json → zahlen.seit/bis, gebietszahlen.window_start).
- Entscheidung: entscheidende Beratung mit abschließendem Ergebnis ohne Schleife und ohne „nicht abgestimmt“,
  „ohne Votum“, „zurückgezogen“ (Regel des Stands „entschieden“, pipeline/process.py), gezählt am Sitzungstag
  (seit 16.12.2026 die Sitzung des Tagesordnungspunkts, build.sitzung_lite).
- Themen oben aus den Themenseiten (eigene, geprüfte Regeln, seit Beginn der Wahlperiode); die allgemeine
  Zuordnung der Karte nur bei „Für Fachleute“.
- Fraktionen: nur die laufende Wahlperiode, Anträge und Anfragen; gemeinsame zählen bei jeder Fraktion.
- Ämter: nur Vorlagen der Verwaltung; Anträge und Anfragen führt formal das Ratsbüro (getrennt genannt).

Lizenz je CSV wie im Bericht, Abschnitt 4; jede Datei nennt im Kopf (Zeilen mit #) Quelle, Lizenz, Datenstand und
Zitierhinweis. Keine Erzeugungszeitpunkte (stabile Ausgabe)."""
import csv
import io
import json
from collections import Counter
from datetime import date, timedelta
from html import escape

from . import akkordeon, aktuellseiten, begriffsseite, config, datenversion, llmstxt, topics
from .actors import EINWOHNER_TYPES, POLITIK_TYPES, VERWALTUNG_TYPES
from .gebietsseiten import _date
from .process import KEIN_BESCHLUSS, SCHLEIFE
from .vorgangsseiten import _vorlagen

PFAD = "in-zahlen/"
DATEN = "daten/"
TITEL = "Ratsgeschehen in Zahlen"
CC0 = "CC0 1.0 (Stadt Bonn, OParl-API; Ableitung Ratsatlas Bonn)"
LITE = "CC BY 4.0 (OParl-Lite Bonn, machdenstaat: Ergebnisse und Sitzungstage)"
OSM = "ODbL 1.0 (© OpenStreetMap-Mitwirkende: Ortsbezüge teils aus OSM); übrige Angaben CC0 1.0 (Stadt Bonn)"
MONAT = ["Jan.", "Feb.", "März", "Apr.", "Mai", "Juni", "Juli", "Aug.", "Sept.", "Okt.", "Nov.", "Dez."]
ORTE = {"hoch": "Ort belegt", "mittel": "Ort erkannt", "niedrig": "Ort unklar"}
RANG = {"hoch": 3, "mittel": 2, "niedrig": 1}
ERGEBNISGRUPPEN = ("beschlossen oder angenommen", "abgelehnt", "erledigt", "zur Kenntnis genommen", "sonstiges")
EINREICHENDE = ("Verwaltung", "Fraktionen und Gruppen", "Einwohner:innen", "ohne Angabe")


def _n(x):
    return f"{x:,}".replace(",", ".")


def _prozent(teil, ganz):
    return f"{round(100 * teil / ganz)}\u00a0%" if ganz else "–"   # geschütztes Leerzeichen


def ergebnisgruppe(r):
    """Gruppe eines Ergebnisses für die Darstellung (abgeleitet); die Tabelle nennt den Wortlaut der Quelle."""
    if "abgelehnt" in r:
        return "abgelehnt"
    if "beschlossen" in r or "Annahme" in r or "angenommen" in r:
        return "beschlossen oder angenommen"
    if "erledigt" in r:
        return "erledigt"
    if "Kenntnis" in r:
        return "zur Kenntnis genommen"
    return "sonstiges"


def ist_entscheidung(s):
    r = s.get("result") or ""
    return s.get("typ") == "entscheidung" and bool(r) and not any(k in r for k in SCHLEIFE + KEIN_BESCHLUSS)


def einreichende(p):
    """Kategorie der Einreichenden (abgeleitet, pipeline/actors.py über p["parties"])."""
    ps = set(p.get("parties") or [])
    if "Verwaltung" in ps:
        return "Verwaltung"
    if "Einwohner:innen" in ps:
        return "Einwohner:innen"
    return "Fraktionen und Gruppen" if ps else "ohne Angabe"


def fraktionen(papers):
    """Anträge und Anfragen je Fraktion: gesamt, allein, gemeinsam, davon in einer Bezirksvertretung."""
    fr = {}
    for p in papers:
        acts = [o for o in p.get("originators") or [] if o.get("actor_type") in ("Fraktion/Gruppe", "Bezirksfraktion")]
        namen = {o["actor"].split("-Bezirksfraktion")[0] for o in acts}
        for n in namen:
            t = fr.setdefault(n, Counter())
            t["gesamt"] += 1
            t["allein" if len(namen) == 1 else "gemeinsam"] += 1
            if any(o["actor_type"] == "Bezirksfraktion" and o["actor"].startswith(n) for o in acts):
                t["bv"] += 1
    return sorted(fr.items(), key=lambda x: (-x[1]["gesamt"], x[0]))


def _wahlperiode(zeit, stand):
    for t in zeit.get("terms") or []:
        if t["start"] <= stand <= (t.get("end") or "9999"):
            return t
    return {"name": "laufende Wahlperiode", "start": stand}


def kennzahlen(base, themen=()):
    """Alle Zahlen der Seite aus dem Export (base = …/data/export/bonn); themen: Themenseiten (dossier.Thema)."""
    index = json.loads((base / "index.json").read_text(encoding="utf-8"))
    zeit = json.loads((base / "zeit.json").read_text(encoding="utf-8"))
    alle, _, _ = _vorlagen(base)
    seit, bis = index["zahlen"]["seit"], index["zahlen"]["bis"]
    heute = (index.get("aktuell") or {}).get("heute") or bis
    wp = _wahlperiode(zeit, bis)
    w = [p for p in alle.values() if seit < (p.get("date") or "") <= bis]
    k = {"stand": bis, "seit": seit, "von": (date.fromisoformat(seit) + timedelta(days=1)).isoformat(), "bis": bis,
         "wp": {"name": wp["name"], "start": wp["start"]}, "gesamt": len(alle)}
    k["sitzungen"] = aktuellseiten.naechste_sitzungen(base, heute)
    k["sitzungen_bis"] = (date.fromisoformat(heute) + timedelta(days=aktuellseiten.SITZUNGEN_TAGE)).isoformat()
    neu = sum(1 for p in w if not p.get("superordinated"))
    k["vorlagen"] = {"n": len(w), "neu": neu, "folge": len(w) - neu}

    gruppen, gremien, wortlaut, ohne_tag = Counter(), Counter(), Counter(), 0
    for p in alle.values():
        for s in p.get("steps") or []:
            if not ist_entscheidung(s):
                continue
            if not s.get("date"):
                ohne_tag += 1
            elif seit < s["date"] <= bis:
                gruppen[ergebnisgruppe(s["result"])] += 1
                gremien[s.get("label") or "ohne Gremium"] += 1
                wortlaut[s["result"]] += 1
    k["entscheidungen"] = {"n": sum(gruppen.values()), "gruppen": [(g, gruppen[g]) for g in ERGEBNISGRUPPEN if gruppen[g]],
                           "gremien": gremien.most_common(), "wortlaut": sorted(wortlaut.items(), key=lambda x: (-x[1], x[0])),
                           "ohne_tag": ohne_tag}

    seiten = []
    for t in themen:
        src = base / "dossiers" / f"{t.key}.json"
        if src.exists():
            d = json.loads(src.read_text(encoding="utf-8"))
            seiten.append((t.titel, t.pfad, sum(len(s["vorlagen"]) for s in d["straenge"]), t.seit))
    k["themenseiten"] = sorted(seiten, key=lambda x: (-x[2], x[0]))

    k["bezirke"] = sorted(((b["name"], b["slug"], b.get("jahr", 0)) for b in index["bezirke"]), key=lambda x: (-x[2], x[0]))
    k["ortsteile"] = sorted(((o["name"], o["slug"], o.get("jahr", 0), o.get("stadtbezirk")) for o in index["ortsteile"]),
                            key=lambda x: (-x[2], x[0]))

    kat = Counter(einreichende(p) for p in w)
    k["einreichende"] = [(c, kat[c]) for c in EINREICHENDE if kat[c]]
    k["ohne_angabe"] = Counter(p.get("paper_type") or "ohne Art" for p in w if einreichende(p) == "ohne Angabe").most_common()

    monate = Counter((p.get("date") or "")[:7] for p in alle.values() if p.get("date"))
    k["monate"] = [(m, monate[m]) for m in zeit.get("months") or sorted(monate) if m <= bis[:7]]
    k["arten"] = Counter(p.get("paper_type") or "ohne Art" for p in w).most_common()
    k["aemter"] = Counter(p["amt"] for p in w if p.get("paper_type") in VERWALTUNG_TYPES and p.get("amt")).most_common()
    k["amt_politik"] = Counter(p["amt"] for p in w if p.get("paper_type") in POLITIK_TYPES and p.get("amt")).most_common()
    k["gremien"] = Counter(g for p in w for g in {c.get("gremium") for c in p.get("process") or [] if c.get("gremium")}).most_common()

    pol = [p for p in alle.values() if (p.get("date") or "") >= wp["start"] and (p.get("date") or "") <= bis
           and p.get("paper_type") in POLITIK_TYPES]
    k["fraktionen"] = fraktionen(pol)
    k["politik"] = {"n": len(pol), "ohne": sum(1 for p in pol if not any(
        o.get("actor_type") in ("Fraktion/Gruppe", "Bezirksfraktion") for o in p.get("originators") or []))}

    labels = dict(topics.THEMES)
    th = Counter(labels.get(t["theme"], t["theme"]) for p in w for t in p.get("themes") or [])
    k["themen"] = {"liste": [(labels[key], th[labels[key]]) for key, _ in sorted(topics.THEMES, key=lambda x: -th[x[1]])],
                   "ohne": sum(1 for p in w if not p.get("themes")), "mehrere": sum(1 for p in w if len(p.get("themes") or []) > 1)}

    orte = Counter()
    for p in w:
        locs = p.get("locations") or []
        if not locs:
            orte["ohne Ortsbezug"] += 1
        else:
            beste = max(locs, key=lambda x: RANG.get(x.get("confidence"), 0))
            orte[ORTE.get(beste.get("confidence"), "Ort unklar")] += 1
    k["orte"] = [(c, orte[c]) for c in ("Ort belegt", "Ort erkannt", "Ort unklar", "ohne Ortsbezug") if orte[c]]
    k["arten_alle"] = sorted({p.get("paper_type") for p in w if p.get("paper_type")})
    return k


# --- CSV ----------------------------------------------------------------------------------------------------

def _zitat(stand):
    """Zitierhinweis: mit Datenversion, wenn sie zum Datenstand gehört, sonst mit dem Datenstand."""
    v = llmstxt._neueste()
    passt = v and v.replace(".", "-")[:10] == stand
    return datenversion.zitierhinweis(v) if passt else datenversion.zitierhinweis(datum=_date(stand))


def tabellen(k):
    """CSV-Dateien der Seite: Name → (Titel, Lizenz, Zeilen). Spalten je Zeile: kategorie, merkmal, wert, von, bis."""
    v12, wp = (k["von"], k["bis"]), (k["wp"]["start"], k["bis"])
    t = {}

    def add(name, titel, lizenz, zeilen):
        t[name] = (titel, lizenz, list(zeilen))
    add("sitzungen", "Sitzungen der nächsten 8 Wochen (nicht abgesagt)", CC0,
        ((m["gremium"], f'{m["date"]} {m.get("time") or ""}'.strip(), 1, m["date"], m["date"]) for m in k["sitzungen"]))
    v = k["vorlagen"]
    add("vorlagen", "Vorlagen in 12 Monaten", CC0,
        (("alle Vorlagen", "Anzahl", v["n"], *v12), ("neue Vorgänge", "Anzahl", v["neu"], *v12),
         ("Folgevorlagen", "Anzahl", v["folge"], *v12)))
    add("monate", "Vorlagen je Monat (Datum der Vorlage)", CC0,
        ((m, "Anzahl", n, f"{m}-01", k["bis"] if m == k["bis"][:7] else "") for m, n in k["monate"]))
    e = k["entscheidungen"]
    add("entscheidungen", "Entscheidungen in 12 Monaten nach Sitzungstag", LITE,
        [*((g, "Ergebnisgruppe (abgeleitet)", n, *v12) for g, n in e["gruppen"]),
         *((r, "Ergebnis wörtlich", n, *v12) for r, n in e["wortlaut"]),
         *((g, "Gremium", n, *v12) for g, n in e["gremien"])])
    add("themenseiten", "Vorlagen je Themenseite (seit Beginn der Wahlperiode)", CC0,
        ((titel, "Anzahl", n, s, k["bis"]) for titel, _, n, s in k["themenseiten"]))
    add("gebiete", "Vorlagen mit Ortsbezug je Stadtbezirk und Ortsteil, 12 Monate", OSM,
        [*((f"Stadtbezirk {n}", "Anzahl", j, *v12) for n, _, j in k["bezirke"]),
         *((n, "Anzahl", j, *v12) for n, _, j, _ in k["ortsteile"])])
    add("einreichende", "Vorlagen in 12 Monaten nach Einreichenden (abgeleitet)", CC0,
        [*((c, "Anzahl", n, *v12) for c, n in k["einreichende"]),
         *((a, "ohne Angabe: Vorlagenart", n, *v12) for a, n in k["ohne_angabe"])])
    add("arten", "Vorlagen in 12 Monaten nach Vorlagenart", CC0, ((a, "Anzahl", n, *v12) for a, n in k["arten"]))
    add("aemter", "Federführende Ämter, nur Vorlagen der Verwaltung, 12 Monate", CC0,
        [*((a, "Vorlagen der Verwaltung", n, *v12) for a, n in k["aemter"]),
         *((a, "Anträge und Anfragen (formal federführend)", n, *v12) for a, n in k["amt_politik"])])
    add("gremien", "Vorlagen in 12 Monaten je beratendem Gremium", CC0, ((g, "Vorlagen", n, *v12) for g, n in k["gremien"]))
    add("fraktionen", "Anträge und Anfragen je Fraktion, laufende Wahlperiode (abgeleitet)", CC0,
        ((f, m, c[key], *wp) for f, c in k["fraktionen"]
         for key, m in (("gesamt", "gesamt"), ("allein", "allein"), ("gemeinsam", "gemeinsam mit anderen"),
                        ("bv", "davon in einer Bezirksvertretung"))))
    add("themen", "Vorlagen in 12 Monaten nach allgemeiner Themenzuordnung der Karte (abgeleitet)", CC0,
        [*((th, "Anzahl", n, *v12) for th, n in k["themen"]["liste"]),
         ("ohne Thema", "Anzahl", k["themen"]["ohne"], *v12), ("mehr als ein Thema", "Anzahl", k["themen"]["mehrere"], *v12)])
    add("orte", "Vorlagen in 12 Monaten nach bester Ortsangabe", OSM, ((c, "Anzahl", n, *v12) for c, n in k["orte"]))
    return t


def csv_text(name, titel, lizenz, zeilen, stand):
    out = io.StringIO()
    for z in (f"Ratsatlas Bonn: {titel}", f"Quelle: {config.SITE_URL}{PFAD} (Daten aus dem Ratsinformationssystem der Stadt Bonn)",
              f"Lizenz: {lizenz}", f"Datenstand: {stand}", f"Zitieren: {_zitat(stand)}"):
        out.write(f"# {z}\n")
    w = csv.writer(out, lineterminator="\n")
    w.writerow(["kennzahl", "kategorie", "merkmal", "wert", "von", "bis"])
    for z in zeilen:
        w.writerow([name, *z])
    return out.getvalue()


# --- HTML ---------------------------------------------------------------------------------------------------

ABG = '<span class="iz-chip">abgeleitet</span>'


def _balken(items, n=None, klasse="", links=None):
    items = items[:n] if n else items
    mx = max((v for _, v in items), default=0) or 1
    zeilen = []
    for i, (name, v) in enumerate(items):
        text = escape(name)
        if links and links[i]:
            text = f'<a href="{escape(links[i])}">{text}</a>'
        zeilen.append(f'<li><span class="l">{text}</span><span class="b" style="--w:{v / mx * 100:.1f}%"></span>'
                      f'<span class="v">{_n(v)}</span></li>')
    return f'<ul class="iz-bars {klasse}">{"".join(zeilen)}</ul>'


FARBEN = {"Verwaltung": "#6d28d9", "Fraktionen und Gruppen": "#a78bfa", "Einwohner:innen": "#0f766e", "ohne Angabe": "#d4d4d8",
          "beschlossen oder angenommen": "#6d28d9", "abgelehnt": "#be185d", "erledigt": "#a78bfa", "zur Kenntnis genommen": "#0f766e",
          "sonstiges": "#d4d4d8", "Ort belegt": "#0f766e", "Ort erkannt": "#5eead4", "Ort unklar": "#a1a1aa", "ohne Ortsbezug": "#e4e4e7"}


def _stapel(teile, label):
    ges = sum(v for _, v in teile) or 1
    sp = "".join(f'<span style="--w:{v / ges * 100:.2f}%;background:{FARBEN.get(k, "#a1a1aa")}"></span>' for k, v in teile)
    lg = "".join(f'<li><i style="background:{FARBEN.get(k, "#a1a1aa")}"></i>{escape(k)}: {_n(v)} ({_prozent(v, ges)})</li>'
                 for k, v in teile)
    return f'<div class="iz-stapel" aria-hidden="true">{sp}</div><ul class="iz-legende" aria-label="{escape(label)}">{lg}</ul>'


def _tabelle(kopf, zeilen):
    th = "".join(f'<th scope="col">{escape(x)}</th>' for x in kopf)
    tr = "".join("<tr>" + "".join(f"<td>{z}</td>" for z in zeile) + "</tr>" for zeile in zeilen)
    return f'<div class="tab-scroll"><table class="iz-tab"><thead><tr>{th}</tr></thead><tbody>{tr}</tbody></table></div>'


def _csv(name):
    return f'<a class="iz-csv" href="{DATEN}{name}.csv" download>CSV</a>'


def _karte(id_, titel, unter, inhalt, fach=False, chip=False, csv=None, breit=False):
    kopf = f'<h3 id="{id_}">{titel}{ABG if chip else ""}</h3><p class="iz-unter">{unter}</p>'
    fuss = f'<p class="iz-fuss">{_csv(csv)}</p>' if csv else ""
    klasse = "iz-karte" + (" iz-breit" if breit else "")
    if fach:  # auf dem Telefon eingeklappt (site/inzahlen.js); ohne Skript offen
        return (f'<details class="{klasse} iz-fach-karte" id="{id_}" open><summary><h3>{titel}{ABG if chip else ""}</h3></summary>'
                f'<p class="iz-unter">{unter}</p>{inhalt}{fuss}</details>')
    return f'<section class="{klasse}" aria-labelledby="{id_}">{kopf}{inhalt}{fuss}</section>'


def _kal(iso):
    return f'<span class="iz-cal" aria-hidden="true"><b>{int(iso[8:10])}</b>{MONAT[int(iso[5:7]) - 1]}</span>'


def _sitzungen(k, root):
    if not k["sitzungen"]:
        return '<p>In den nächsten 8 Wochen ist keine Sitzung angekündigt.</p>'
    zeilen = []
    for m in k["sitzungen"][:4]:
        frist = f' · Anregungen bis {_date(m["frist"])} (berechnet)' if m.get("frist") and m["frist"] >= k["stand"] else ""
        zeit = f'{m["time"]} Uhr' if m.get("time") else ""
        zeilen.append(f'<li>{_kal(m["date"])}<span><b>{escape(m["gremium"])}</b><span class="iz-frist">'
                      f'<time datetime="{m["date"]}">{_date(m["date"])}</time>{", " + zeit if zeit else ""}{frist}</span></span></li>')
    return (f'<ul class="iz-sitzungen">{"".join(zeilen)}</ul>'
            f'<p><a class="iz-mehr" href="{root}{aktuellseiten.SITZUNGEN_PFAD}">Alle {_n(len(k["sitzungen"]))} Sitzungen der nächsten 8 Wochen</a></p>')


def _saeulen(k):
    ms = k["monate"]
    if not ms:
        return ""
    mx = max(n for _, n in ms) or 1
    laufend = k["bis"][:7]
    sp = "".join(f'<span class="{"teil" if m == laufend else "wp" if m >= k["wp"]["start"][:7] else ""}" '
                 f'style="--h:{n / mx * 100:.1f}%" title="{MONAT[int(m[5:]) - 1]} {m[:4]}: {_n(n)}"></span>' for m, n in ms)
    a, e = ms[0][0], ms[-1][0]
    return (f'<div class="iz-saeulen" aria-hidden="true">{sp}</div>'
            f'<div class="iz-achse" aria-hidden="true"><span>{MONAT[int(a[5:]) - 1]} {a[:4]}</span><span>{MONAT[int(e[5:]) - 1]} {e[:4]}</span></div>'
            f'<ul class="iz-legende"><li><i class="iz-l-alt"></i>frühere Wahlperioden</li>'
            f'<li><i class="iz-l-wp"></i>{escape(k["wp"]["name"])} (seit {_date(k["wp"]["start"])})</li>'
            f'<li><i class="iz-l-teil"></i>laufender Monat (unvollständig)</li></ul>')


def body(k, root, zitat):
    v, e = k["vorlagen"], k["entscheidungen"]
    zr12 = f"{_date(k['von'])} bis {_date(k['bis'])}"
    wpz = f"seit {_date(k['wp']['start'])}"
    ts = k["themenseiten"]
    top_ot = k["ortsteile"][:5]
    eg = dict(e["gruppen"])

    kacheln = f"""    <div class="iz-kpis">
      <p class="iz-kpi"><b>{_n(len(k["sitzungen"]))}</b>öffentliche Sitzungen in den nächsten 8 Wochen<a href="{root}{aktuellseiten.SITZUNGEN_PFAD}">Alle Termine</a></p>
      <p class="iz-kpi"><b>{_n(v["n"])}</b>Vorlagen in den letzten 12 Monaten, davon {_n(v["neu"])} neue Vorgänge<a href="{root}{aktuellseiten.NEU_PFAD}">Neu eingereicht</a></p>
      <p class="iz-kpi iz-kpi-gruen"><b>{_n(e["n"])}</b>Entscheidungen in Sitzungen der letzten 12 Monate, davon {_n(eg.get("beschlossen oder angenommen", 0))} beschlossen oder angenommen<a href="#entscheidungen-t">Nach Ergebnis und Gremium</a></p>
    </div>"""

    themen_karte = _karte(
        "themen-t", "Worüber beraten wird",
        f"Vorlagen je Themenseite {wpz} (Beginn der Wahlperiode); eine Vorlage kann auf mehreren Seiten stehen",
        _balken([(t, n) for t, _, n, _ in ts], links=[f"{root}{p}" for _, p, _, _ in ts])
        + f'<p><a class="iz-mehr" href="{root}thema/">Alle Themenseiten</a></p>', chip=True, csv="themenseiten") if ts else ""
    orte_karte = _karte(
        "wo-t", "Wo in Bonn", f"Vorlagen mit Ortsbezug, {zr12}, nach Stadtbezirk; eine Vorlage kann in mehreren Gebieten liegen",
        _balken([(n, j) for n, _, j in k["bezirke"]], klasse="iz-bars-gruen")
        + '<p class="iz-zwischen">Ortsteile mit den meisten Vorlagen</p>'
        + _balken([(n, j) for n, _, j, _ in top_ot], klasse="iz-bars-gruen", links=[f"{root}ortsteil/{s}/" for _, s, _, _ in top_ot])
        + f'<p><a class="iz-mehr" href="{root}gebiete/">Alle Ortsteile und Stadtbezirke</a></p>', chip=True, csv="gebiete")
    wer_karte = _karte(
        "wer-t", "Wer Themen einbringt", f"Vorlagen {zr12} nach Einreichenden",
        _stapel(k["einreichende"], "Vorlagen nach Einreichenden")
        + '<p class="iz-hinweis">Die Verwaltung legt Beschlussvorlagen, Mitteilungen und Stellungnahmen vor. Fraktionen und Gruppen '
          'stellen Anträge und Anfragen. Einwohnerinnen und Einwohner reichen Anregungen und Beschwerden ein oder stellen Fragen.</p>',
        chip=True, csv="einreichende")

    mitmachen = f"""    <h2 id="mitmachen">Selbst mitmachen</h2>
    <div class="iz-ctas">
      <a class="iz-cta" href="{root}?mitmachen=1"><b>Frage stellen</b><span>in der Einwohnerfragestunde des Rates oder Ihrer Bezirksvertretung</span></a>
      <a class="iz-cta" href="{root}?mitmachen=1"><b>Anregung einreichen</b><span>nach § 24 GO NRW, mit Fristen je Sitzung</span></a>
      <a class="iz-cta" href="{root}rss/"><b>Ortsteil abonnieren</b><span>neue Vorlagen als Feed</span></a>
      <a class="iz-cta" href="{root}rat-im-video/"><b>Rat im Video</b><span>Aufzeichnungen der Ratssitzungen</span></a>
    </div>"""

    # Für Fachleute
    tab_monate = _tabelle(["Monat", "Vorlagen"], [[f"{MONAT[int(m[5:]) - 1]} {m[:4]}", _n(n)] for m, n in k["monate"]])
    monate_karte = _karte("monate-t", "Vorlagen je Monat", f"Alle Vorlagenarten nach Datum der Vorlage, seit {MONAT[int(k['monate'][0][0][5:]) - 1]} {k['monate'][0][0][:4]}" if k["monate"] else "",
                          _saeulen(k) + akkordeon.mehr("Als Tabelle", tab_monate, einzug="", klasse="hh-mehr"),
                          fach=True, csv="monate", breit=True)
    arten_karte = _karte("arten-t", "Vorlagenarten", zr12,
                         _balken(k["arten"], n=8) + akkordeon.mehr("Alle Arten als Tabelle", _tabelle(
                             ["Vorlagenart", "Anzahl"], [[escape(a), _n(n)] for a, n in k["arten"]]), einzug="", klasse="hh-mehr"),
                         fach=True, csv="arten")
    tab_ent = _tabelle(["Ergebnis (wörtlich)", "Gruppe", "Anzahl"],
                       [[escape(r), escape(ergebnisgruppe(r)), _n(n)] for r, n in e["wortlaut"]])
    ohne_tag = (f'<p class="iz-hinweis">{_n(e["ohne_tag"])} entscheidende Beratungen mit Ergebnis nennen keinen Sitzungstag '
                f'und fehlen hier.</p>' if e["ohne_tag"] else "")
    ent_karte = _karte("entscheidungen-t", "Entscheidungen", f"Sitzungen {zr12}; Ergebnis der entscheidenden Beratung, gezählt am Sitzungstag",
                       _stapel(e["gruppen"], "Entscheidungen nach Ergebnis")
                       + '<p class="iz-zwischen">Nach Gremium</p>' + _balken(e["gremien"], n=8)
                       + ohne_tag
                       + akkordeon.mehr("Ergebnisse im Wortlaut der Quelle", tab_ent, einzug="", klasse="hh-mehr"),
                       fach=True, chip=True, csv="entscheidungen")
    rb_amt, rb = k["amt_politik"][0] if k["amt_politik"] else ("das Ratsbüro", 0)
    aemter_karte = _karte("aemter-t", "Federführende Ämter", f"Nur Vorlagen der Verwaltung, {zr12}",
                          _balken(k["aemter"], n=10)
                          + f'<p class="iz-hinweis">Anträge und Anfragen der Fraktionen führt formal {escape(rb_amt)} ({_n(rb)} in 12 Monaten); sie sind hier nicht mitgezählt.</p>'
                          + akkordeon.mehr("Alle Ämter als Tabelle", _tabelle(["Amt", "Vorlagen der Verwaltung"],
                                                                              [[escape(a), _n(n)] for a, n in k["aemter"]]), einzug="", klasse="hh-mehr"),
                          fach=True, csv="aemter")
    gremien_karte = _karte("gremien-t", "Gremien nach Beratungen", f"Vorlagen {zr12} je beratendem Gremium; eine Vorlage geht oft durch mehrere",
                           _balken(k["gremien"], n=10)
                           + akkordeon.mehr("Alle Gremien als Tabelle", _tabelle(["Gremium", "Vorlagen"],
                                                                                 [[escape(g), _n(n)] for g, n in k["gremien"]]), einzug="", klasse="hh-mehr"),
                           fach=True, csv="gremien")
    pol = k["politik"]
    tab_fr = _tabelle(["Fraktion oder Gruppe", "gesamt", "allein", "gemeinsam mit anderen", "davon in einer Bezirksvertretung"],
                      [[escape(f), _n(c["gesamt"]), _n(c["allein"]), _n(c["gemeinsam"]), _n(c["bv"])] for f, c in k["fraktionen"]])
    ohne_angabe = "; ".join(f"{escape(a)} {_n(n)}" for a, n in k["ohne_angabe"][:4])
    fr_karte = _karte("fraktionen-t", "Anträge und Anfragen der Fraktionen", f"{escape(k['wp']['name'])}, {wpz}",
                      f'<p>{_n(pol["n"])} Anträge, Änderungsanträge, Dringlichkeitsanträge und Anfragen; bei {_n(pol["ohne"])} nennt der Titel keine Fraktion. '
                      f'Gemeinsame Anträge zählen bei jeder beteiligten Fraktion.</p>'
                      + akkordeon.mehr("Tabelle nach Fraktion und Gruppe", tab_fr, einzug="", klasse="hh-mehr")
                      + (f'<p class="iz-hinweis">Einreichende „ohne Angabe“ in 12 Monaten: {ohne_angabe}.</p>' if ohne_angabe else ""),
                      fach=True, chip=True, csv="fraktionen")
    th = k["themen"]
    themen_allg = _karte("themen-allg-t", "Themen nach allgemeiner Zuordnung", f"{zr12}; dieselbe Zuordnung wie der Filter „Thema“ und die Flächenfarbe der Karte",
                         _balken(th["liste"])
                         + f'<p class="iz-hinweis">{_n(th["ohne"])} Vorlagen ohne Thema, {_n(th["mehrere"])} mit mehr als einem. '
                           'Der Zuschnitt weicht von den Themenseiten ab; gleiche Namen bedeuten nicht dieselbe Auswahl.</p>',
                         fach=True, chip=True, csv="themen")
    n_orte = sum(n for _, n in k["orte"])
    orte_fach = _karte("orte-t", "Wie verlässlich die Orte sind", f"Vorlagen {zr12} nach ihrer besten Ortsangabe",
                       _stapel(k["orte"], "Vorlagen nach bester Ortsangabe")
                       + f'<p class="iz-hinweis">„Ort belegt“: von der Stadt angegeben; „erkannt“ und „unklar“: aus Titel oder Text abgeleitet, wie die Legende der Karte. '
                         f'Ergebnisse der Prüfungen von Hand: auf der Karte im Menü „Über“, „Wie verlässlich sind die Angaben?“. Zusammen {_n(n_orte)} Vorlagen.</p>',
                       fach=True, chip=True, csv="orte")

    begriffe = begriffsseite.akkordeon({*k["arten_alle"], *(r for r, _ in e["wortlaut"])}, root)
    methode = akkordeon.mehr("Zählweise und Grenzen", f"""<ul>
        <li><strong>12 Monate:</strong> Vorlagen mit Datum nach dem {_date(k['seit'])} bis zum Datenstand {_date(k['bis'])}, wie die Flächen der Karte.</li>
        <li><strong>Neue Vorgänge und Folgevorlagen:</strong> Eine Folgevorlage hat eine übergeordnete Vorlage, etwa eine Stellungnahme der Verwaltung oder einen Änderungsantrag.</li>
        <li><strong>Entscheidung:</strong> Ergebnis der entscheidenden Beratung, ohne „vertagt“, „verwiesen“, „nicht abgestimmt“ und „zurückgezogen“, gezählt am Tag der Sitzung. Die Gruppen sind abgeleitet; die Tabelle nennt den Wortlaut der Quelle.</li>
        <li><strong>Themen, Einreichende, Fraktionen und Orte</strong> sind aus Titel, Art, Amt und Gremium abgeleitet. Eine Vorlage kann mehrfach zählen.</li>
        <li><strong>Fraktionen:</strong> nur die laufende Wahlperiode; die Fraktion steht im Titel. Die Zahl sagt nichts über Inhalt oder Erfolg eines Antrags.</li>
        <li>Nichtöffentliche Beratungen erscheinen nur, soweit die Quelle sie nennt. Maßgeblich sind die Originale im Ratsinformationssystem.</li>
      </ul>""")
    quellen = akkordeon.mehr("Quellen und Lizenzen", f"""<p>Vorlagen, Sitzungen, Gremien und Ämter: Stadt Bonn, OParl-API des Ratsinformationssystems (CC0 1.0). Ergebnisse und Sitzungstage der Beratungen: OParl-Lite Bonn, machdenstaat (CC BY 4.0). Ortsbezüge teils aus OpenStreetMap (ODbL 1.0, © OpenStreetMap-Mitwirkende). Jede CSV-Datei nennt im Kopf (Zeilen mit #) Quelle, Lizenz und Datenstand; zum Einlesen etwa <code>pandas.read_csv(…, comment="#")</code>.</p>""")

    return f"""    <h1>{TITEL}</h1>
    <p class="lead">Was Rat, Ausschüsse und Bezirksvertretungen in Bonn beraten: In den letzten 12 Monaten kamen {_n(v["n"])} Vorlagen hinzu. Hier sehen Sie, worum es ging, wo in Bonn und wann Sie sich einbringen können. Stand {_date(k["bis"])}.</p>
{kacheln}
    <nav class="thema-sprung" aria-labelledby="sprung-h"><h2 id="sprung-h">Auf dieser Seite</h2><p><a href="#sitzungen-t">Nächste Sitzungen</a> · <a href="#themen-t">Themen</a> · <a href="#wo-t">Orte</a> · <a href="#wer-t">Einreichende</a> · <a href="#mitmachen">Mitmachen</a> · <a href="#fachleute">Für Fachleute</a></p></nav>
    <div class="iz-grid">
{_karte("sitzungen-t", "Nächste Sitzungen", "Öffentlich, mit berechneter Frist für Anregungen", _sitzungen(k, root), csv="sitzungen")}
{themen_karte}
{orte_karte}
{wer_karte}
    </div>
{mitmachen}
    <section class="iz-fach" aria-labelledby="fachleute">
    <h2 id="fachleute">Für Fachleute</h2>
    <p>Für Redaktionen, Forschung und alle, die genauer hinsehen wollen: Zeitreihe, Verteilungen und Verlässlichkeit, je Grafik mit Zahlen und CSV-Datei.</p>
    <p class="iz-knoepfe"><a class="iz-knopf" href="{DATEN}alle.csv" download>Alle Zahlen dieser Seite (CSV)</a> <a class="iz-knopf" href="{root}rss/#versionen">Datenversionen</a> <a class="iz-knopf" href="{root}data/export/bonn/dcat.jsonld">DCAT-Beschreibung</a></p>
    <p class="iz-zitat">{escape(zitat)}</p>
    <div class="iz-grid">
{monate_karte}
{ent_karte}
{arten_karte}
{aemter_karte}
{gremien_karte}
{fr_karte}
{themen_allg}
{orte_fach}
    </div>
{begriffe}{methode}{quellen}    <p><a href="{root}">Zur Karte</a> · <a href="{root}thema/">Themen</a> · <a href="{root}haushalt/">Haushalt auf einen Blick</a></p>
    </section>"""


def write(site, site_url, page, themen=None):
    """Schreibt in-zahlen/index.html und die CSV-Dateien; leer ohne Export."""
    base = site / "data" / "export" / "bonn"
    if not (base / "index.json").exists() or not (base / "zeit.json").exists():
        return []
    if themen is None:
        from .themenseiten import ALLE as themen
    k = kennzahlen(base, themen)
    out = site / PFAD
    (out / DATEN).mkdir(parents=True, exist_ok=True)
    t = tabellen(k)
    gesamt = io.StringIO()
    for name, (titel, lizenz, zeilen) in t.items():
        (out / DATEN / f"{name}.csv").write_text(csv_text(name, titel, lizenz, zeilen, k["stand"]), encoding="utf-8")
    alle = [(f"{name}", *z) for name, (_, _, zeilen) in t.items() for z in zeilen]
    w = csv.writer(gesamt, lineterminator="\n")
    gesamt.write(f"# Ratsatlas Bonn: {TITEL}, alle Zahlen der Seite\n# Quelle: {config.SITE_URL}{PFAD}\n"
                 f"# Lizenz: je Kennzahl wie in der Einzeldatei; {LITE} für „entscheidungen“, {OSM} für „gebiete“ und „orte“, sonst {CC0}\n"
                 f"# Datenstand: {k['stand']}\n# Zitieren: {_zitat(k['stand'])}\n")
    w.writerow(["kennzahl", "kategorie", "merkmal", "wert", "von", "bis"])
    w.writerows(alle)
    (out / DATEN / "alle.csv").write_text(gesamt.getvalue(), encoding="utf-8")
    zitat = _zitat(k["stand"]).replace(config.SITE_URL, site_url)
    (out / "index.html").write_text(page(
        site_url, PFAD, f"{TITEL} – Ratsatlas Bonn",
        f"Was Rat, Ausschüsse und Bezirksvertretungen in Bonn beraten: Sitzungen, Vorlagen, Entscheidungen, Themen und "
        f"Orte der letzten 12 Monate, mit Zahlen für Fachleute als CSV.", body(k, "../", zitat), "../",
        '\n  <script src="../inzahlen.js" defer></script>'), encoding="utf-8")
    return [PFAD]
