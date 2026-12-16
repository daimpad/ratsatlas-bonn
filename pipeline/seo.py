"""Auffindbarkeit der Seite: robots.txt, llms.txt, Sitemaps und absolute Adressen (canonical, Open Graph,
strukturierte Daten, Fehlerseite) für die öffentliche Adresse SITE_URL.

sitemap.xml ist ein Index über sitemap-seiten.xml (Karte und statische Seiten) und sitemap-vorgaenge.xml (Seiten je
Vorgang, mit lastmod aus dem jüngsten Datum der Quelle); so genügt eine eingereichte Adresse in der Search Console.

Die Quelldateien in site/ enthalten die Adresse von GitHub Pages; dieser Schritt ersetzt sie in der
zusammengestellten Seite (_site), damit ein Wechsel auf die eigene Domain nur SITE_URL braucht.
Ohne Erzeugungszeitpunkte, damit sich der Branch deploy nur bei Inhaltsänderungen ändert."""
import json
import re
from pathlib import Path
from xml.sax.saxutils import escape

from . import (aktuellseiten, begriffsseite, teilenseite, config, datenversion, dossier, dreidseite, einfachseite, gebietsseiten, haushaltsseite,
               inzahlen, llmstxt, ratimvideo, rssseite, technikseite, vorgangsseiten, wanderung)
from .themenseiten import ALLE as THEMENSEITEN

DEFAULT_URL = "https://daimpad.github.io/ratsatlas-bonn/"  # Platzhalter in site/, wird durch SITE_URL ersetzt
PAGES = ("index.html", "404.html", "datenschutz.html")
SITEMAP = ("", "datenschutz.html")  # Pfade relativ zu SITE_URL
SITEMAP_SEITEN = "sitemap-seiten.xml"
SITEMAP_VORGAENGE = "sitemap-vorgaenge.xml"
NS = "http://www.sitemaps.org/schemas/sitemap/0.9"


def robots(site_url):
    return f"User-agent: *\nAllow: /\n\nSitemap: {site_url}sitemap.xml\n"


def sitemap(site_url, extra=()):
    urls = "".join(f"  <url><loc>{escape(site_url + path)}</loc>{'' if path else '<changefreq>daily</changefreq>'}</url>\n"
                   for path in (*SITEMAP, *extra))
    return ('<?xml version="1.0" encoding="UTF-8"?>\n'
            f'<urlset xmlns="{NS}">\n'
            f"{urls}</urlset>\n")


def sitemap_vorgaenge(site_url, eintraege):
    """Seiten je Vorgang; lastmod ist das jüngste Datum aus der Quelle, kein Erzeugungszeitpunkt."""
    urls = "".join(f"  <url><loc>{escape(site_url + pfad)}</loc>{f'<lastmod>{datum}</lastmod>' if datum else ''}</url>\n"
                   for pfad, datum in eintraege)
    return f'<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="{NS}">\n{urls}</urlset>\n'


def sitemap_index(site_url, dateien):
    eintraege = "".join(f"  <sitemap><loc>{escape(site_url + d)}</loc></sitemap>\n" for d in dateien)
    return f'<?xml version="1.0" encoding="UTF-8"?>\n<sitemapindex xmlns="{NS}">\n{eintraege}</sitemapindex>\n'


def datensatz(site_url):
    """Knoten „Dataset“ (schema.org) für die strukturierten Daten der Startseite (16.12.2026); die Version nur im Lauf,
    der eine Datenversion anlegt. Das Datenpaket liegt auf GitHub Pages (config.PAKET_URL), nicht auf der Hauptadresse."""
    knoten = {"@type": "Dataset", "@id": f"{site_url}#daten", "url": site_url,
              "name": "Ratsatlas Bonn – Ratsvorlagen räumlich, zeitlich und nach Akteuren",
              "description": ("Vorlagen aus dem Ratsinformationssystem der Stadt Bonn seit Oktober 2019 mit Ortsbezug, "
                              "Beratungsfolge und Ergebnissen, federführendem Amt und abgeleiteten Angaben "
                              "(gekennzeichnet); täglich aktualisiert, monatlich als Datenversion festgehalten."),
              "inLanguage": "de", "isAccessibleForFree": True, "spatialCoverage": {"@type": "City", "name": "Bonn"},
              "license": f"{site_url}data/LICENSE-DATA.md", "creator": {"@type": "Person", "name": "Damian Paderta"},
              "isBasedOn": config.OPARL_BODY,
              "distribution": [
                  {"@type": "DataDownload", "encodingFormat": "application/zip", "contentUrl": config.PAKET_URL},
                  {"@type": "DataDownload", "encodingFormat": "application/geo+json",
                   "contentUrl": f"{site_url}data/export/bonn/vorlagen.geojson"}]}
    if datenversion.aktuell():
        knoten["version"] = datenversion.aktuell()
    return knoten


def _mit_datensatz(html, site_url):
    """Fügt den Knoten „Dataset“ in den Graphen der strukturierten Daten ein (nur wenn es einen gibt)."""
    m = re.search(r'(<script type="application/ld\+json">)(.*?)(</script>)', html, re.S)
    if not m:
        return html
    graph = json.loads(m.group(2))
    graph["@graph"] = [k for k in graph.get("@graph", []) if k.get("@type") != "Dataset"] + [datensatz(site_url)]
    neu = "\n  " + json.dumps(graph, ensure_ascii=False) + "\n  "
    return html[:m.start(2)] + neu + html[m.end(2):]


def _mit_zitat(html, site_url):
    """Zitierhinweis im Dialog „Über“ mit der neuesten Datenversion (16.12.2026); ohne Version bleibt der Platzhalter."""
    neueste = llmstxt._neueste()
    if not neueste:
        return html
    zitat = escape(datenversion.zitierhinweis(neueste).replace(config.SITE_URL, site_url))
    return re.sub(r'(<p class="about-zitat" id="about-zitat">)[^<]*(</p>)', lambda m: m.group(1) + zitat + m.group(2),
                  html, count=1)


def write(site=Path("_site"), site_url=None):
    site_url = site_url or config.SITE_URL
    if not site_url.endswith("/"):
        site_url += "/"
    for name in PAGES:
        page = site / name
        if page.exists():
            html = gebietsseiten.neuer_tab(page.read_text(encoding="utf-8").replace(DEFAULT_URL, site_url))
            if name == "index.html":
                html = _mit_zitat(_mit_datensatz(html, site_url), site_url)
            page.write_text(html, encoding="utf-8")
    (site / "robots.txt").write_text(robots(site_url), encoding="utf-8")
    llmstxt.write(site, site_url)
    areas = gebietsseiten.write(site, site_url)
    themen = [pfad for t in THEMENSEITEN for pfad in dossier.write(t, site, site_url, gebietsseiten._page)]
    themen = dossier.uebersicht(THEMENSEITEN, site, site_url, gebietsseiten._page) + themen
    themen += inzahlen.write(site, site_url, gebietsseiten._page, THEMENSEITEN)
    themen += haushaltsseite.write(site, site_url, gebietsseiten._page)
    themen += rssseite.write(site, site_url, gebietsseiten._page)
    themen += begriffsseite.write(site, site_url, gebietsseiten._page)
    themen += einfachseite.write(site, site_url, gebietsseiten._page)
    themen += technikseite.write(site, site_url, gebietsseiten._page)
    themen += teilenseite.write(site, site_url, gebietsseiten._page)
    themen += ratimvideo.write(site, site_url, gebietsseiten._page)
    themen += aktuellseiten.write(site, site_url, gebietsseiten._page)
    themen += wanderung.write(site, site_url, gebietsseiten._page)
    themen += dreidseite.write(site, site_url, gebietsseiten._page)
    vorgaenge = vorgangsseiten.write(site, site_url, gebietsseiten._page)
    (site / SITEMAP_SEITEN).write_text(sitemap(site_url, [*themen, *areas]), encoding="utf-8")
    dateien = [SITEMAP_SEITEN]
    if vorgaenge:
        (site / SITEMAP_VORGAENGE).write_text(sitemap_vorgaenge(site_url, vorgaenge), encoding="utf-8")
        dateien.append(SITEMAP_VORGAENGE)
    (site / "sitemap.xml").write_text(sitemap_index(site_url, dateien), encoding="utf-8")
    print(f"robots.txt, llms.txt, Sitemaps und Adressen für {site_url}")
