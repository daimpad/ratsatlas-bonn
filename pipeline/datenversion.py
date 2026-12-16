"""Datenversionen (16.12.2026, nach dem Vorbild der Datenversionen von Tractanda).

Eine Datenversion ist ein Stand der Daten, der dauerhaft abrufbar bleibt: das Datenpaket und die DCAT-Beschreibung
eines Laufs als GitHub-Release mit dem Tag `daten-<version>`. Sie heißt nach dem Tag, an dem sie entsteht
(`2027.01.01`, eine zweite am selben Tag `2027.01.01.2`), und entsteht am 1. jedes Monats im täglichen Lauf und auf
Knopfdruck (`workflow_dispatch` mit `datenversion`). Die Seite selbst zeigt täglich den neuesten Stand; nur der Lauf,
der eine Version anlegt, trägt sie in DCAT (`dcat:version`, DCAT-AP.de 3.0) und in den strukturierten Daten.

Das Verzeichnis der Versionen (`versionen/versionen.tsv` im Branch `archiv`) erhält je Version eine Zeile; Zeilen
werden nur angehängt, nie geändert. Diese Datei bereitet die Zeile vor (Schritt `datenversion` nach `package`); der
Job `version` in `pages.yml` legt das Release an und hängt die Zeile an.
"""
import csv
import hashlib
import json
import os
import re
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from . import config

TAG = "daten-"
SPALTEN = ["version", "datum", "vorlagen", "mit_ortsbezug", "kurzfassungen", "anweisung", "commit", "zip_sha256"]
NAME = re.compile(r"^\d{4}\.\d{2}\.\d{2}(\.\d+)?$")
ZIP = "allris-bonn-export.zip"
AUSGABE = config.ROOT / "_datenversion"   # Dateien für den Job version (Artefakt)


def aktuell():
    """Version dieses Laufs (Umgebungsvariable DATENVERSION) oder None; nur gültige Namen."""
    v = os.environ.get("DATENVERSION", "").strip()
    return v if NAME.match(v) else None


def name(tag, vorhandene):
    """Name der Version für einen Tag (date): `JJJJ.MM.TT`, gibt es ihn schon, `JJJJ.MM.TT.2` usw."""
    basis = tag.strftime("%Y.%m.%d")
    if basis not in vorhandene:
        return basis
    n = 2
    while f"{basis}.{n}" in vorhandene:
        n += 1
    return f"{basis}.{n}"


def bestimmen(anlass, tags, heute=None):
    """Name der Version dieses Laufs oder "" ohne Version. anlass: Ereignis des Workflows ("schedule",
    "workflow_dispatch", "push"); tags: vorhandene Tags (Text aus git ls-remote oder Liste). Am 1. des Monats im
    täglichen Lauf und auf Knopfdruck (Aufrufer prüft die Eingabe)."""
    heute = heute or datetime.now(timezone.utc).date()
    if anlass == "schedule" and heute.day != 1:
        return ""
    if anlass not in ("schedule", "workflow_dispatch"):
        return ""
    if isinstance(tags, str):
        tags = re.findall(r"refs/tags/" + re.escape(TAG) + r"([0-9.]+)\b", tags)
    return name(heute, {t.removeprefix(TAG) for t in tags})


def verzeichnis(path=None):
    """Zeilen des Verzeichnisses (Liste von dict) aus dem Branch archiv; leer, wenn es fehlt."""
    path = Path(path or os.environ.get("DATENVERSIONEN") or "_archiv/versionen/versionen.tsv")
    if not path.exists():
        return []
    with open(path, encoding="utf-8", newline="") as f:
        r = csv.DictReader(f, delimiter="\t")
        if r.fieldnames != SPALTEN:
            raise ValueError(f"{path}: Spalten müssen {', '.join(SPALTEN)} sein")
        return [z for z in r if NAME.match(z["version"] or "")]


def geladen(path=None):
    """True, wenn das Verzeichnis gelesen werden kann (Branch archiv in diesem Lauf geladen oder Pfad angegeben)."""
    if path or os.environ.get("DATENVERSIONEN"):
        return True
    return Path("_archiv/.git").exists()


def liste(path=None):
    """Versionen für die Seite, neueste zuerst; die Version dieses Laufs steht vorn, auch bevor ihre Zeile im
    Verzeichnis steht."""
    zeilen = verzeichnis(path)
    v = aktuell()
    if v and v not in {z["version"] for z in zeilen}:
        zeilen = zeilen + [{"version": v, "datum": datetime.now(timezone.utc).date().isoformat()}]
    return sorted(zeilen, key=lambda z: [int(t) for t in z["version"].split(".")], reverse=True)


def release_url(version):
    return f"https://github.com/daimpad/ratsatlas-bonn/releases/tag/{TAG}{version}"


def zitierhinweis(version=None, datum=None):
    """Zitierhinweis (Festlegung des Auftraggebers 16.12.2026)."""
    stand = f"Datenversion {version}" if version else f"Datenstand {datum}"
    return (f"Ratsatlas Bonn, {stand}. Daten: Stadt Bonn (CC0), OParl-Lite Bonn (CC BY 4.0), OpenStreetMap (ODbL). "
            f"{config.SITE_URL}")


def _zahlen():
    """Vorlagen, Vorlagen mit Ortsbezug, Kurzfassungen auf der Seite (aus Datenbank und Export dieses Laufs)."""
    db = sqlite3.connect(config.DB)
    try:
        vorlagen = db.execute("SELECT COUNT(*) FROM paper").fetchone()[0]
        mit_ort = db.execute("SELECT COUNT(DISTINCT paper_id) FROM paper_location").fetchone()[0]
    finally:
        db.close()
    kurz = config.EXPORT / "bonn" / "kurzfassungen.tsv"
    n = max(0, len(kurz.read_text(encoding="utf-8").splitlines()) - 1) if kurz.exists() else 0
    anweisungen = set()
    if kurz.exists():
        with open(kurz, encoding="utf-8", newline="") as f:
            anweisungen = {z.get("anweisung") for z in csv.DictReader(f, delimiter="\t") if z.get("anweisung")}
    return vorlagen, mit_ort, n, " ".join(sorted(anweisungen))


def vorbereiten():
    """Schritt `datenversion` (nach package): Zeile des Verzeichnisses, Text des Release und die Dateien des Release
    unter _datenversion/. Ohne Version dieses Laufs nichts."""
    v = aktuell()
    if not v:
        print("Datenversion: in diesem Lauf keine")
        return None
    zip_ = config.EXPORT / ZIP
    if not zip_.exists():
        raise SystemExit(f"Datenversion {v}: Datenpaket {zip_} fehlt")
    sha = hashlib.sha256(zip_.read_bytes()).hexdigest()
    vorlagen, mit_ort, kurz, anweisungen = _zahlen()
    datum = datetime.now(timezone.utc).date().isoformat()
    commit = os.environ.get("GITHUB_SHA", "")
    zeile = {"version": v, "datum": datum, "vorlagen": vorlagen, "mit_ortsbezug": mit_ort, "kurzfassungen": kurz,
             "anweisung": anweisungen, "commit": commit, "zip_sha256": sha}
    AUSGABE.mkdir(parents=True, exist_ok=True)
    (AUSGABE / "kopf.tsv").write_text("\t".join(SPALTEN) + "\n", encoding="utf-8")
    (AUSGABE / "zeile.tsv").write_text("\t".join(str(zeile[s]) for s in SPALTEN) + "\n", encoding="utf-8")
    (AUSGABE / f"ratsatlas-bonn-daten-{v}.zip").write_bytes(zip_.read_bytes())
    dcat = config.EXPORT / "bonn" / "dcat.jsonld"
    if dcat.exists():
        (AUSGABE / f"dcat-{v}.jsonld").write_bytes(dcat.read_bytes())
    (AUSGABE / "notiz.md").write_text(notiz(zeile), encoding="utf-8")
    (AUSGABE / "version.json").write_text(json.dumps(zeile, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Datenversion {v}: {vorlagen} Vorlagen, {mit_ort} mit Ortsbezug, {kurz} Kurzfassungen, Zip {sha[:12]}")
    return zeile


def _de(n):
    return f"{int(n):,}".replace(",", ".")


def notiz(z):
    """Text des Release (Markdown)."""
    return (f"Datenversion {z['version']} des Ratsatlas Bonn, erzeugt am {z['datum']} aus dem Code {z['commit'][:7]}.\n\n"
            f"- Vorlagen: {_de(z['vorlagen'])}, davon mit Ortsbezug: {_de(z['mit_ortsbezug'])} "
            "(Verortung teils abgeleitet)\n"
            f"- KI-Kurzfassungen: {_de(z['kurzfassungen'])} (gekennzeichnet, abgeleitet; Einzelheiten können ungenau "
            "sein, maßgeblich ist das Original)\n"
            f"- Datenpaket: `ratsatlas-bonn-daten-{z['version']}.zip`, SHA-256 `{z['zip_sha256']}`\n"
            f"- DCAT-Beschreibung: `dcat-{z['version']}.jsonld`\n\n"
            f"Zitierhinweis: {zitierhinweis(z['version'])}\n\n"
            "Lizenzen der Daten: `allris-bonn/LICENSE-DATA.md` im Paket. Diese Version bleibt unverändert; die Seite "
            "zeigt täglich den neuesten Stand. Verzeichnis aller Versionen: `versionen/versionen.tsv` im Branch "
            "`archiv`.\n")
