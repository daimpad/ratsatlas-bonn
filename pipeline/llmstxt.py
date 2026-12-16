"""llms.txt: kurze Beschreibung der Seite und ihrer Daten für Sprachmodelle und Suchwerkzeuge (16.12.2026).

Format nach dem Vorschlag llmstxt.org (Überschrift, Zusammenfassung als Zitat, Abschnitte mit Linklisten, Abschnitt
„Optional“ für Nachrangiges). Der Vorschlag ist kein Standard und wird bisher wenig abgerufen; die Datei kostet wenig
und nennt an einer Stelle Daten, Lizenzen, Grenzen und den Zitierhinweis. Ohne Erzeugungszeitpunkt: Sie ändert sich
nur, wenn eine neue Datenversion entsteht oder sich SITE_URL ändert."""
from . import config, datenversion

DATEI = "llms.txt"
QUELLCODE = "https://github.com/daimpad/ratsatlas-bonn"
OPARL_LITE_MCP = "https://oparl.bonn.machdenstaat.de/mcp"


def _neueste():
    """Neueste Datenversion aus dem Verzeichnis im Branch archiv, sonst None (auch wenn es nicht lesbar ist)."""
    try:
        zeilen = datenversion.liste()
    except (OSError, ValueError):
        return None
    return zeilen[0]["version"] if zeilen else None


def text(site_url, neueste=None):
    daten = f"{site_url}data/export/bonn/"
    if neueste:
        zitat = datenversion.zitierhinweis(neueste)
        zitat_hinweis = f"Neueste Datenversion: {neueste} ([Release]({datenversion.release_url(neueste)}))."
    else:
        zitat = datenversion.zitierhinweis("JJJJ.MM.TT")
        zitat_hinweis = "Die Versionen stehen unter „Datenversionen“ (Link oben)."
    zitat = zitat.replace(config.SITE_URL, site_url)
    return f"""# Ratsatlas Bonn

> Der Ratsatlas Bonn zeigt, womit sich Rat, Bezirksvertretungen und Ausschüsse der Stadt Bonn beschäftigen: Vorlagen seit Oktober 2019 auf einer Karte (wo?), mit ihrer Beratungsfolge (wann, mit welchem Ergebnis?) und mit federführendem Amt, Gremien und einreichenden Fraktionen (wer?). Grundlage ist die OParl-API der Stadt Bonn; die Seite wird täglich neu erzeugt.

Hinweise zur Verwendung:

- Maßgeblich ist immer das Original im Ratsinformationssystem der Stadt Bonn; jede Vorlage verlinkt dorthin.
- Abgeleitete Angaben (Ort aus Titel oder Text, Thema, Kurzfassungen eines Sprachmodells) sind als solche gekennzeichnet und können ungenau sein. Eine Kurzfassung belegt keinen Beschluss.
- Texte der Dokumente werden weder veröffentlicht noch zitiert. Hausnummern und Flurstücke von Privatpersonen sind ausgeblendet.

## Daten

- [Datenpaket (Zip)]({config.PAKET_URL}): Vorlagen, Beratungen, Ortsbezüge, Prüfprotokolle und Lizenzen des letzten Laufs
- [Vorlagen mit Ortsbezug (GeoJSON)]({daten}vorlagen.geojson)
- [Beschreibung des Datensatzes (DCAT-AP)]({daten}dcat.jsonld)
- [Neue Vorlagen in ganz Bonn (Atom-Feed)]({daten}feeds/ganz-bonn.xml)
- [Sitzungskalender (iCalendar)]({daten}termine.ics)
- [Datenversionen]({site_url}rss/#versionen): monatlich festgehaltene Stände als Release auf GitHub
- [Lizenzen der Daten]({site_url}data/LICENSE-DATA.md): Stadt Bonn CC0, OParl-Lite Bonn CC BY 4.0, OpenStreetMap ODbL

## Seiten

- [Karte]({site_url}): Vorlagen nach Ortsteil und Stadtbezirk, Vorgang mit Prozesslinie
- [Themenseiten]({site_url}thema/): zehn Themen mit Strängen, Sitzungen und Haushalt
- [Ratsgeschehen in Zahlen]({site_url}in-zahlen/): Sitzungen, Vorlagen, Entscheidungen, Themen, Orte, Ämter, Gremien und Fraktionen, mit CSV-Dateien
- [Haushalt auf einen Blick]({site_url}haushalt/)
- [Begriffe]({site_url}begriffe/): Vorlagenarten, Gremien, Ergebnisse und Kürzel mit Fundstelle
- [Der Ratsatlas in Einfacher Sprache]({site_url}einfach/)
- [So funktioniert der Ratsatlas]({site_url}technik/): Quellen, Datenfluss, Zeitplan
- [Inhalte abonnieren und weiterverwenden]({site_url}rss/)
- [Seiten je Vorgang (Sitemap)]({site_url}sitemap-vorgaenge.xml)

## Zitieren

{zitat}

{zitat_hinweis} Für den tagesaktuellen Stand statt der Version das Datum des Abrufs nennen: „Datenstand TT.MM.JJJJ“.

## Optional

- [OParl-API der Stadt Bonn]({config.OPARL_BODY}): Primärquelle, CC0
- [OParl-Lite Bonn, MCP-Zugang]({OPARL_LITE_MCP}): eigener Dienst von machdenstaat (nicht Teil des Ratsatlas), Vorlagen, Sitzungen und Suche für Sprachmodelle; Inhalte CC BY 4.0
- [Quellcode]({QUELLCODE}): MIT
"""


def write(site, site_url):
    (site / DATEI).write_text(text(site_url, _neueste()), encoding="utf-8")
    return DATEI
