"""Unterseiten zum Block „Aktuell in Bonn“ im Startfenster (Entscheidungen des Auftraggebers 30.11.2026):

- neu-eingereicht/: alle Vorlagen aus ganz Bonn der letzten 30 Tage bis zum Datenstand, neueste zuerst, nach Tag
  gegliedert; je Vorlage Titel (maskiert wie überall), Art, Ort und Drucksache, verlinkt auf die Seite je Vorgang
  oder auf die Karte.
- naechste-sitzungen/: alle angekündigten, nicht abgesagten Sitzungen der nächsten 8 Wochen, nach Tag und Uhrzeit;
  je Sitzung Gremium, Tagesordnung (sobald die Stadt sie veröffentlicht) und die berechnete Frist für Anträge
  (21 Tage vorher, wie im Startfenster und auf den Themenseiten; abgeleitet).

Grundlage sind die Gebietsdateien und zeit.json aus dem Export; „heute“ ist der Tag des Datenstands
(index.json → aktuell.heute). Keine Erzeugungszeitpunkte (stabile Ausgabe)."""
import json
from collections import defaultdict
from datetime import date, timedelta
from html import escape

from . import dossier
from .export import slug
from .gebietsseiten import _date
from .vorgangsseiten import _karte, _vorlagen

ROOT = "../"
NEU_PFAD = "neu-eingereicht/"
SITZUNGEN_PFAD = "naechste-sitzungen/"
NEU_TAGE = 30
SITZUNGEN_TAGE = 56   # 8 Wochen
WOCHENTAG = ("Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag")


def _tag(iso):
    return f"{WOCHENTAG[date.fromisoformat(iso).weekday()]}, {_date(iso)}"


def _ort(key, namen):
    if not key or key.startswith("ohne:"):
        return "stadtweit / ohne Ortsbezug"
    return namen.get(key, key.split(":", 1)[-1])


def neue_vorlagen(base, heute):
    """Vorlagen der letzten NEU_TAGE Tage bis heute, neueste zuerst (wie export._aktuell: Datum, dann Drucksache)."""
    alle, gebiet, _ = _vorlagen(base)
    index = json.loads((base / "index.json").read_text(encoding="utf-8"))
    namen = {f"ortsteil:{o['slug']}": o["name"] for o in index["ortsteile"]}
    namen.update({f"bezirk:{b['slug']}": f"Stadtbezirk {b['name']}" for b in index["bezirke"]})
    ab = (date.fromisoformat(heute) - timedelta(days=NEU_TAGE - 1)).isoformat()
    liste = [{"reference": ref, "date": p["date"], "name": p.get("name"), "paper_type": p.get("paper_type"),
              "seite": bool(p.get("seite")), "gebiet": gebiet[ref], "ort": _ort(gebiet[ref], namen)}
             for ref, p in alle.items() if p.get("date") and ab <= p["date"] <= heute]
    return sorted(liste, key=lambda v: (v["date"], v["reference"]), reverse=True)


def naechste_sitzungen(base, heute):
    """Nicht abgesagte Sitzungen von heute bis SITZUNGEN_TAGE Tage voraus, nach Datum und Uhrzeit."""
    zeit = json.loads((base / "zeit.json").read_text(encoding="utf-8"))
    bis = (date.fromisoformat(heute) + timedelta(days=SITZUNGEN_TAGE)).isoformat()
    liste = [{"date": m["date"], "time": m.get("time"), "gremium": m.get("gremium") or m.get("name") or "Sitzung",
              "web": m.get("web"), "frist": dossier._frist(m["date"])}
             for m in zeit.get("meetings") or [] if heute <= m["date"] <= bis and not m.get("cancelled")]
    return sorted(liste, key=lambda m: (m["date"], m["time"] or "", m["gremium"]))


def _gruppen(eintraege, schluessel):
    gruppen = defaultdict(list)
    for e in eintraege:
        gruppen[schluessel(e["date"])].append(e)
    return gruppen


def _woche(iso):
    """Montag der Kalenderwoche."""
    d = date.fromisoformat(iso)
    return (d - timedelta(days=d.weekday())).isoformat()


# Symbole wie im Startfenster „Los geht's“ (site/index.html), hier eingebettet: Textseiten laden kein Symbolblatt
SYMBOL = {
    "doc": '<path d="M14 3H6.5A2.5 2.5 0 0 0 4 5.5v13A2.5 2.5 0 0 0 6.5 21h11a2.5 2.5 0 0 0 2.5-2.5V9z"/>'
           '<path d="M14 3v6h6M8 13h8M8 17h5"/>',
    "calendar": '<rect x="3.5" y="5" width="17" height="15.5" rx="2.5"/><path d="M3.5 10h17M8 3v4M16 3v4"/>',
    "external": '<path d="M14 4h6v6M20 4l-9 9"/><path d="M18 14v4.5a1.5 1.5 0 0 1-1.5 1.5h-11A1.5 1.5 0 0 1 4 18.5v-11'
                'A1.5 1.5 0 0 1 5.5 6H10"/>',
}


def _symbol(name):
    return (f'<svg class="akts-svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" '
            f'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">{SYMBOL[name]}</svg>')


def _karte_kopf(symbol, titel, zusatz, anker):
    zusatz = f' <span class="akts-zusatz">· {zusatz}</span>' if zusatz else ""
    return f'<h2 class="akts-h" id="{anker}"><span class="akts-icon">{_symbol(symbol)}</span>{titel}{zusatz}</h2>'


def _vorlage(v):
    ziel = f"{ROOT}vorgang/{slug(v['reference'])}/" if v["seite"] else _karte(v["gebiet"], v["reference"]).replace("../../", ROOT)
    ort = "stadtweit" if v["ort"].startswith("stadtweit") else v["ort"]
    return (f'<li><a class="akts-titel" href="{escape(ziel)}">{escape(v["name"] or v["reference"])}</a>'
            f'<span class="akts-chips"><span class="akts-chip">{escape(v["paper_type"] or "Vorlage")}</span>'
            f'<span class="akts-chip akts-chip-ort">{escape(ort)}</span>'
            f'<span class="akts-ref">Drucksache {escape(v["reference"])}</span></span></li>')


def _sitzung(m, heute):
    d = date.fromisoformat(m["date"])
    tag = "heute" if m["date"] == heute else WOCHENTAG[d.weekday()]
    uhr = f' · {escape(m["time"])} Uhr' if m.get("time") else ""
    folgt = "" if m.get("web") else " · Tagesordnung folgt"
    frist = (f'<span class="akts-chips"><span class="akts-chip">Frist für Anträge: {_date(m["frist"])} (berechnet)'
             f'</span></span>' if m["frist"] >= heute else "")
    to = (f'<a class="akts-to" href="{escape(m["web"])}" target="_blank" rel="noopener" title="Tagesordnung">'
          f'{_symbol("external")}<span class="visually-hidden">Tagesordnung {escape(m["gremium"])}, {_date(m["date"])} '
          f'(Ratsinformationssystem, neuer Tab)</span></a>') if m.get("web") else ""
    return (f'<li class="akts-sitzung"><span class="akts-cal" aria-hidden="true"><b>{d.day}</b>'
            f'{WOCHENTAG[d.weekday()][:2]}</span><span class="akts-body"><span class="akts-name">{escape(m["gremium"])}</span>'
            f'<span class="akts-meta"><span class="visually-hidden">{_date(m["date"])}, </span>{tag}{uhr}{folgt}</span>'
            f'{frist}</span>{to}</li>')


def _quellen(text):
    return (f'    <details class="hh-mehr meta-acc"><summary>Quellen</summary><p>{text}</p></details>\n'
            f'    <p><a href="{ROOT}">Zur Karte</a> · <a href="{ROOT}begriffe/">Begriffe</a></p>')


def body_neu(vorlagen, heute):
    tage = _gruppen(vorlagen, lambda d: d)
    teile = "".join(f'    <section class="akts-card akts-card-neu">{_karte_kopf("doc", _tag(d), f"{len(liste)} Vorlagen" if len(liste) != 1 else "1 Vorlage", "t" + d)}'
                    f'<ul class="akts-liste">{"".join(_vorlage(v) for v in liste)}</ul></section>\n'
                    for d, liste in tage.items())
    leer = "    <p>In diesem Zeitraum ist keine Vorlage erschienen.</p>\n" if not vorlagen else ""
    return f"""    <h1>Neu eingereicht</h1>
    <p class="lead">Alle Vorlagen aus ganz Bonn der letzten {NEU_TAGE} Tage, die neuesten zuerst: {len(vorlagen)} Vorlagen bis {_date(heute)}.</p>
    <p><a class="pb-knopf pb-knopf-leise" href="{ROOT}rss/">Neue Vorlagen abonnieren (Feed)</a></p>
{teile}{leer}    <h2 id="grenzen">Grenzen</h2>
    <ul>
      <li>Datum ist das Datum der Vorlage laut Ratsinformationssystem, nicht der Tag, an dem sie dort erschienen ist.</li>
      <li>Nichtöffentliche Vorlagen fehlen. Hausnummern und Flurstücke privater Grundstücke sind in Titeln ausgeblendet.</li>
      <li>Der Ort ist das Gebiet, unter dem die Vorlage auf der Karte steht; er ist teils abgeleitet.</li>
    </ul>
{_quellen("Vorlagen: OParl-Schnittstelle der Stadt Bonn (CC0). Ortsbezüge abgeleitet (Ratsatlas Bonn).")}"""


def body_sitzungen(sitzungen, heute):
    wochen = _gruppen(sitzungen, _woche)
    def kopf(montag, liste):
        sonntag = (date.fromisoformat(montag) + timedelta(days=6)).isoformat()
        titel = f"Woche vom {_date(montag)[:6]} bis {_date(sonntag)}"
        return _karte_kopf("calendar", titel, f"{len(liste)} Sitzungen" if len(liste) != 1 else "1 Sitzung", "w" + montag)
    teile = "".join(f'    <section class="akts-card akts-card-sitzungen">{kopf(w, liste)}'
                    f'<ul class="akts-liste">{"".join(_sitzung(m, heute) for m in liste)}</ul></section>\n'
                    for w, liste in wochen.items())
    leer = "    <p>In diesem Zeitraum ist keine Sitzung angekündigt.</p>\n" if not sitzungen else ""
    return f"""    <h1>Nächste Sitzungen</h1>
    <p class="lead">Alle angekündigten Sitzungen von Rat, Ausschüssen, Bezirksvertretungen und Beiräten der nächsten 8 Wochen: {len(sitzungen)} Sitzungen ab {_date(heute)}.</p>
    <p><a class="pb-knopf" href="{ROOT}data/export/bonn/termine.ics" download>Alle Termine in den Kalender (.ics)</a></p>
{teile}{leer}    <h2 id="grenzen">Grenzen</h2>
    <ul>
      <li>Die Tagesordnung veröffentlicht die Stadt etwa zwei Wochen vor der Sitzung; vorher steht „Tagesordnung folgt“.</li>
      <li>Die Frist für Anträge ist berechnet (21 Tage vor der Sitzung) und unverbindlich. Maßgeblich sind die Geschäftsordnung und die Angaben der Stadt.</li>
      <li>Abgesagte Sitzungen fehlen; kurzfristige Änderungen erscheinen erst mit der nächsten täglichen Aktualisierung.</li>
    </ul>
{_quellen("Sitzungen und Tagesordnungen: OParl-Schnittstelle der Stadt Bonn (CC0). Frist berechnet (Ratsatlas Bonn).")}"""


def write(site, site_url, page):
    """Schreibt neu-eingereicht/ und naechste-sitzungen/; gibt die Pfade für die Sitemap zurück."""
    base = site / "data" / "export" / "bonn"
    if not (base / "zeit.json").exists() or not (base / "index.json").exists():
        return []
    index = json.loads((base / "index.json").read_text(encoding="utf-8"))
    heute = (index.get("aktuell") or {}).get("heute")
    if not heute:
        return []
    seiten = [
        (NEU_PFAD, "Neu eingereicht: Vorlagen der letzten 30 Tage – Ratsatlas Bonn",
         "Alle neuen Vorlagen aus Rat und Bezirksvertretungen der Stadt Bonn der letzten 30 Tage, nach Tag geordnet.",
         body_neu(neue_vorlagen(base, heute), heute)),
        (SITZUNGEN_PFAD, "Nächste Sitzungen: Rat, Ausschüsse, Bezirksvertretungen – Ratsatlas Bonn",
         "Alle angekündigten Sitzungen der Stadt Bonn der nächsten 8 Wochen mit Tagesordnung und berechneter Frist.",
         body_sitzungen(naechste_sitzungen(base, heute), heute)),
    ]
    for pfad, titel, beschreibung, body in seiten:
        out = site / pfad / "index.html"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(page(site_url, pfad, titel, beschreibung, body, ROOT), encoding="utf-8")
    return [pfad for pfad, *_ in seiten]
