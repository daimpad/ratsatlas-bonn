"""Aufruf: python -m pipeline {fetch|fetch-papers|fetch-organizations|fetch-besetzung|fetch-lite|fetch-meetings|fetch-plans|fetch-housenumbers|fetch-objects|fetch-texts|fetch-streets|fetch-aufzeichnungen|transkript-stichworte|teilen-bilder|gazetteer|build|export|check|verify|package|datenversion|seo|indexnow|baustellen|anliegen|anliegen-seite|kandidaten|baustellen-seite|kurzfassungen|stufe-c|soll|kontext-ausschnitte|wahlen-rohdaten|wahlen-ausschnitt|haushalt-ausschnitt|haushalt-pruefbogen|haushalt-ebenen|haushalt-pruefbogen-ebenen|haushalt-ist2024|haushalt-investitionen|haushalt-pruefbogen-erweiterung|haushalt-ist2024-investitionen|haushalt-pruefbogen-erweiterung-finanz|haushalt-ertragsarten|haushalt-pruefbogen-ertragsarten|haushalt-massnahmen|haushalt-pruefbogen-massnahmen|strukturdaten|strukturdaten-seite|strukturdaten-verifikation|fetch-haltestellen|kontext|kultur-stichprobe|verkehr-stichprobe|schule-stichprobe|wohnen-stichprobe|klima-stichprobe|kinder-stichprobe|soziales-stichprobe|sicherheit-stichprobe|wirtschaft-stichprobe|digital-stichprobe|all}"""
import sys

from . import anliegen, aufzeichnungen, baustellen, besetzung, build, check, datenversion, dossier, export, fetch, geocode, indexnow, kandidaten, kontext, haushaltsplan, kurzfassung, massnahmen, seo, soll, strukturdaten, stufe_c, verify, wahlen
from .themenseiten import digital, kinder, klima, kultur, schule, sicherheit, soziales, verkehr, wirtschaft, wohnen

STEPS = {
    "fetch": fetch.fetch_all,
    "fetch-papers": fetch.fetch_papers,
    "fetch-organizations": fetch.fetch_organizations,
    "fetch-besetzung": besetzung.fetch,  # laufende Mitgliedschaften (Auszug ohne Kontaktdaten), nach fetch-organizations
    "fetch-lite": fetch.fetch_consultations_lite,
    "fetch-meetings": fetch.fetch_meetings,
    "fetch-plans": fetch.fetch_plans,
    "fetch-housenumbers": fetch.fetch_housenumbers,
    "fetch-objects": fetch.fetch_objects,
    "fetch-texts": fetch.fetch_texts,
    "fetch-streets": fetch.fetch_streets,
    "fetch-aufzeichnungen": aufzeichnungen.fetch,  # Aufzeichnungen der Sitzungen (Ratstranskripte, nur Angaben zum Video)
    "transkript-stichworte": aufzeichnungen.fetch_stichworte,
    "teilen-bilder": lambda: __import__("pipeline.teilen", fromlist=["bilder"]).bilder(),  # Bilder für teilen/ (auf Knopfdruck)  # geprüftes Stichwort je Beratung (nach build)
    "gazetteer": geocode.write_gazetteer,
    "build": build.build,
    "export": export.export,
    "check": check.check,
    "verify": verify.verify,
    "package": verify.package,
    "datenversion": datenversion.vorbereiten,  # nach package: Dateien einer Datenversion (am 1. des Monats, auf Knopfdruck)
    "seo": seo.write,  # nach dem Zusammenstellen der Seite in _site
    "indexnow": indexnow.schritt,  # IndexNow: geänderte Seiten melden (eigener Job nach dem Schreiben von deploy)
    "baustellen": baustellen.archive,  # Archiv der Baustellen (eigener Workflow, Branch archiv)
    "anliegen": anliegen.archive,  # Archiv des Mängelmelders (Workflow baustellen.yml, Branch archiv, Ordner anliegen)
    "anliegen-seite": anliegen.seite,  # Zahlen je Ortsteil für den Steckbrief (nach dem Auschecken des Archivs)
    "kandidaten": kandidaten.write,  # Kandidaten Beschluss ↔ Baustelle (Audit, Stichprobe)
    "baustellen-seite": kandidaten.write_site,
    "kurzfassungen": kurzfassung.erzeugen,  # Kurzfassungen mit Mistral (Secret MISTRAL_API_KEY), Branch kurzfassungen
    "stufe-c": stufe_c.schritt,  # Stufe C (Sprachmodell, nach build, vor export): Anfragen, Gegenprüfung, Audit
    "haushalt-ausschnitt": haushaltsplan.ausschnitt,  # einmalig, lokal (pdftotext): Beträge je Produktbereich aus den PDFs
    "haushalt-pruefbogen": haushaltsplan.pruefbogen,  # einmalig: Prüfbogen der Werte der Themenseiten
    "haushalt-ebenen": haushaltsplan.ebenen,  # einmalig, lokal (pdftotext -bbox): Aufwandsarten und Produktgruppen
    "haushalt-pruefbogen-ebenen": haushaltsplan.pruefbogen_ebenen,  # einmalig: Prüfbogen der Ebenen 2 und 3
    "haushalt-ist2024": haushaltsplan.ist2024,  # einmalig, lokal (pdftotext -bbox): Ist 2024 aus dem Jahresabschluss 2024
    "haushalt-investitionen": haushaltsplan.investitionen,  # einmalig, lokal (pdftotext -bbox): Teilfinanzplan A
    "haushalt-pruefbogen-erweiterung": haushaltsplan.pruefbogen_erweiterung,  # einmalig: Prüfbogen Ist 2024 und Investitionen
    "haushalt-ist2024-investitionen": haushaltsplan.ist2024_investitionen,  # einmalig, lokal: Ist 2024 der Investitionen
    "haushalt-pruefbogen-erweiterung-finanz": haushaltsplan.pruefbogen_erweiterung_finanz,  # einmalig: Ergänzung des Prüfbogens
    "haushalt-ertragsarten": haushaltsplan.ertragsarten,  # einmalig, lokal (pdftotext -bbox): Ertragsarten (Zeilen 1–10)
    "haushalt-pruefbogen-ertragsarten": haushaltsplan.pruefbogen_ertragsarten,  # einmalig: Prüfbogen der Ertragsarten
    "haushalt-massnahmen": massnahmen.ausschnitt,  # einmalig, lokal (pdftotext -bbox): Einzelmaßnahmen, Teilfinanzplan B
    "haushalt-pruefbogen-massnahmen": massnahmen.pruefbogen,  # einmalig: Prüfbogen der Einzelmaßnahmen
    "wahlen-rohdaten": wahlen.rohdaten,  # auf Knopfdruck (quellen.yml): Quelldateien der Wahl 2025 in den Branch quellen
    "wahlen-ausschnitt": wahlen.ausschnitt,  # einmalig: Wahl 2025 je Stimmbezirk und Zuordnung zum Ortsteil (Übergang)
    "kontext-ausschnitte": kontext.ausschnitte,  # einmalig: Ausschnitte für Bonn (Zensus, Bodenrichtwerte, Klima, ...)
    "wanderung": lambda: __import__("pipeline.wanderung", fromlist=["ausschnitt"]).ausschnitt(),  # auf Knopfdruck: Zu- und Fortzüge (Kreiswanderungsmatrix, Wegweiser, VG2500) nach data/wanderung/
    "strukturdaten": strukturdaten.schritt,  # auf Knopfdruck: Strukturdatenatlas und Wegweiser nach data/strukturdaten/
    "strukturdaten-seite": strukturdaten.seite,  # täglich (nach kontext): kompakte Fassung für die Seite
    "strukturdaten-verifikation": strukturdaten.verifikation,  # einmalig, lokal (pdftotext): Stichprobe von 20 Werten
    "fetch-haltestellen": kontext.fetch_haltestellen,  # monatlich: Haltestellen (VRS-GTFS)
    "kontext": kontext.write,  # Kontextdaten je Ortsteil (nach export)
    "kultur-stichprobe": lambda: dossier.stichprobe(kultur.THEMA),  # einmalig: Prüfbogen zur Themenseite (nach export)
    "verkehr-stichprobe": lambda: dossier.stichprobe(verkehr.THEMA),  # einmalig: Prüfbogen (Entwurf, aus der Datenbank)
    "schule-stichprobe": lambda: dossier.stichprobe(schule.THEMA),  # einmalig: Prüfbogen (Entwurf, aus der Datenbank)
    "wohnen-stichprobe": lambda: dossier.stichprobe(wohnen.THEMA),  # einmalig: Prüfbogen (Entwurf, aus der Datenbank)
    "klima-stichprobe": lambda: dossier.stichprobe(klima.THEMA),  # einmalig: Prüfbogen (Entwurf, aus der Datenbank)
    "kinder-stichprobe": lambda: dossier.stichprobe(kinder.THEMA),  # einmalig: Prüfbogen (Entwurf, aus der Datenbank)
    "soziales-stichprobe": lambda: dossier.stichprobe(soziales.THEMA),  # einmalig: Prüfbogen (Entwurf, aus der Datenbank)
    "sicherheit-stichprobe": lambda: dossier.stichprobe(sicherheit.THEMA),  # einmalig: Prüfbogen (Entwurf, aus der Datenbank)
    "wirtschaft-stichprobe": lambda: dossier.stichprobe(wirtschaft.THEMA),  # einmalig: Prüfbogen (Entwurf, aus der Datenbank)
    "digital-stichprobe": lambda: dossier.stichprobe(digital.THEMA),  # einmalig: Prüfbogen (Entwurf, aus der Datenbank)
    "soll": soll.write,  # Soll-Modell der Prozessebene: Verfahren je Vorgang, Abgleich mit den Beratungen (Audit)  # Baustellen und mögliche Umsetzungen (hoch) für die Seite
}


def main(argv):
    # Optionen einzelner Schritte („fetch-aufzeichnungen --alle“) lesen die Schritte selbst aus sys.argv; bisher wies
    # main jeden zweiten Wert ab, die Option war nicht erreichbar (Prüfung November 2026, Nr. 35)
    schritte = [a for a in argv if not a.startswith("--")]
    if len(schritte) != 1 or schritte[0] not in (*STEPS, "all"):
        raise SystemExit(__doc__)
    for step in (["fetch", "build", "export", "kontext", "check", "verify", "package"] if schritte[0] == "all" else schritte):
        print(f"== {step}", flush=True)
        STEPS[step]()


main(sys.argv[1:])
