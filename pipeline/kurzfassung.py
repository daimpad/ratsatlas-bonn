"""Kurzfassungen der Vorlagen in einfacher Sprache (Sprachmodell Mistral, gekennzeichnet).

Rahmen laut Antwort der Stadt Bonn vom 19.10.2026: Verarbeitung der Texte zulässig, keine Zitate und keine Auszüge;
selbst formulierte, gekennzeichnete Kurzfassungen zulässig. Deshalb:
- Eingabe: Titel und bereinigter Hauptteil des Hauptdokuments (volltext.clean), gekürzt auf MAX_ZEICHEN.
- Prüfung jeder Kurzfassung: verworfen wird sie, wenn sie eine Folge von mehr als UEBERNAHME_WOERTER Wörtern wörtlich
  aus dem Text enthält (Auszug) oder eine Hausnummer nennt (Datenschutz).
- Ablage: kurzfassungen.jsonl im Branch `kurzfassungen` (Verzeichnis KURZFASSUNGEN), je Datei-Hash (`textSha256`)
  einmal erzeugt; der Workflow schreibt den Branch zurück. Auf der Seite erscheinen die Kurzfassungen erst, wenn
  FREIGEGEBEN gesetzt ist (nach Prüfung einer Stichprobe von Hand).
Schlüssel: Umgebungsvariable MISTRAL_API_KEY (Secret im Workflow); ohne Schlüssel wird nichts erzeugt.
"""
import csv
import json
import os
import random
import re
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from pathlib import Path

from . import config, maske, sprachmodell, volltext

API = "https://api.mistral.ai/v1/chat/completions"
# Fassung 2 (21.10.2026): großes Modell und genauere Anweisung nach der KI-Vorprüfung der ersten Stichprobe
# (18 plausibel, 8 teilweise, 2 falsch, 2 unklar; Fehler: falscher Akteur, Vermutungen, falsche Orte, vertauschter
# Kostenträger; data/export/kurzfassungen/vorpruefung_kurzfassungen_v1.tsv)
MODELL = os.environ.get("KURZFASSUNG_MODELL", "mistral-large-latest")
FASSUNG = 7   # 7: Anweisung der Fassung 5 ohne Gegenlesen (Vorprüfung v7 der Fassung 6: 22/8/0, keine Verbesserung,
#               doppelte Kosten, mehr wörtliche Übernahmen); 6: zweiter Aufruf liest gegen (GEGENLESEN_AKTIV);
# 3: ohne Überschrift, Absender im ersten Satz, Kosten nur laut Text (Vorprüfung v2); 4: Fragen von
#               Anfragen nur wie gestellt, Gremium und Fraktion nur laut Text (Vorprüfung v4: 20/10/0); 5: Rolle im
#               Verfahren (Kenntnisnahme), keine erschlossenen Fragen oder Ursachen, Ebene einer Zahl (Vorprüfung v5: 23/7/0)
# Prüfsumme des Wortlauts von ANWEISUNG (sha256, 12 Zeichen). Ein Test vergleicht sie mit dem Text: Ändert sich der
# Wortlaut, muss FASSUNG erhöht und die Prüfsumme neu eingetragen werden (nach dem Vorbild der unveränderlichen
# Prompt-Fassungen von Tractanda; 16.12.2026). Jede Kurzfassung trägt außerdem die Kennung der Anfrage (`anweisung`:
# Wortlaut und Einstellungen, sprachmodell.kennung), deren Wortlaut im Branch unter anweisungen/ liegt.
WORTLAUT = "15dd06d557d1"
GEGENLESEN_AKTIV = False   # Fassung 6: kein messbarer Gewinn, daher abgeschaltet; die Funktion bleibt für Versuche
MAX_JE_LAUF = int(os.environ.get("KURZFASSUNG_MAX", "50"))   # zuerst klein, um Kosten und Güte zu messen
MAX_ZEICHEN = 12000
UEBERNAHME_WOERTER = 6
# Stand der Prüfungen (17.12.2026): Mit Stand 2 gelten Zahlen in anderer Schreibweise und Gremien der Beratungsfolge als
# belegt. Verworfene Kurzfassungen, deren gespeicherter Grund damit entfällt, werden einmal neu angefragt
# (Entscheidung des Auftraggebers 17.12.2026: Prüfung berichtigen und die betroffenen nachholen); gültige nicht.
PRUEFSTAND = 2
MAX_VERSUCHE = 3   # gescheiterte Anfragen werden in späteren Läufen wiederholt, dann übersprungen
# Fehler, die das Konto betreffen (Schlüssel, Zahlung, Rechte, Kontingent), und eine Serie gescheiterter Anfragen
# beenden den Lauf, ohne die Dokumente als gescheitert zu zählen (Code-Prüfung 24.10.2026: ein Ausfall von drei Tagen
# sperrte sonst die betroffenen Dokumente dauerhaft, und jede Anfrage wartete erst die Wiederholungen ab)
KONTO_FEHLER = (401, 402, 403, 429)
SERIE = 5
FREIGEGEBEN = True   # Prüfung von Hand der Stichprobe v7 (22.10.2026): 18 zutreffend, 12 teilweise, keine falsch;
#                       Freigabe durch den Auftraggeber mit geschärftem Hinweis
# Stand des Modells hinter dem Namen MODELL. 1: Mistral Large bis zum 12.11.2026; mit ihm ist die Stichprobe v7 von
# Hand geprüft, für ihn gilt die Freigabe. 2: seit dem 13.11.2026 antwortet hinter demselben Namen ein Modell mit
# Denkschritten (Antwort als Liste von Teilen; bei 220 Tokens kam nur der Denkteil). Entscheidung des Auftraggebers
# 22.11.2026: Anfrage anpassen, 30 Kurzfassungen als Stichprobe mit KI-Vorprüfung, auf die Seite erst nach seiner
# Prüfung. Bis dahin entstehen nur die Kurzfassungen der Stichprobe, und ein Lauf ohne Antwort endet mit einem Hinweis
# statt mit einem Fehler. Freigabe: den Stand in MODELLSTAND_FREIGEGEBEN aufnehmen.
MODELLSTAND = 2
# Stand 2 freigegeben am 23.11.2026: Stichprobe mit KI-Vorprüfung 23 plausibel, 7 teilweise, keine falsch; die sieben
# „teilweise“ lagen dem Auftraggeber einzeln vor, er hat alle Urteile übernommen (pruefung_kurzfassungen_modell2.tsv)
MODELLSTAND_FREIGEGEBEN = (1, 2)
STICHPROBE_MODELL = 30
# Zweiter Versuch (Entscheidung des Auftraggebers 17.12.2026): Wird eine Kurzfassung wegen wörtlicher Übernahme
# verworfen (84 % aller Verwerfungen des Modellstands 2), bittet eine zweite Anfrage, nur diese Stelle neu zu
# formulieren; danach gilt dieselbe Prüfung. Die zweite Anfrage zählt zum Kostendeckel und zu den Anfragen des Laufs.
# Nachgebesserte Kurzfassungen (`zweiter_versuch`: „gelungen“) erscheinen erst, wenn NACHBESSERUNG_FREIGEGEBEN gesetzt
# ist, nach Prüfung einer Stichprobe von 30 (`stichprobe_kurzfassungen_nachbesserung.tsv`) mit KI-Vorprüfung und Prüfung
# durch den Auftraggeber. Für die Stichprobe werden bis dahin Vorlagen erneut angefragt, die bisher wegen Übernahme
# verworfen wurden (höchstens 100 je Lauf).
# Freigegeben 17.12.2026 auf Anweisung des Auftraggebers ohne Rückfrage, nach der KI-Vorprüfung der Stichprobe: 22
# plausibel, 8 teilweise, keine falsch (`data/export/kurzfassungen/vorpruefung_kurzfassungen_nachbesserung.tsv`; Modellstand
# 2 ohne zweiten Versuch: 23, 7, 0). Eine Prüfung von Hand ist danach möglich (`ABNAHME.md` Nr. 9).
NACHBESSERUNG_AKTIV = True
NACHBESSERUNG_FREIGEGEBEN = True
STICHPROBE_NACHBESSERUNG = 30
NACHBESSERUNG = """Deine Kurzfassung übernimmt diese Wortfolge wörtlich aus dem Text: „{stelle}“
Formuliere diese Stelle mit eigenen Worten neu, ohne den Inhalt zu verändern. Übernimm auch sonst keine längere
Wortfolge aus dem Text; Namen von Gremien dürfen bleiben. Ändere nichts anderes und ergänze nichts. Antworte nur mit der
vollständigen Kurzfassung, ohne Kommentar."""
# Denkschritte zählen zur Längengrenze der Antwort; die Kurzfassung selbst bleibt bei höchstens 60 Wörtern (Anweisung).
# Die Grenze ist eine Obergrenze, bezahlt werden die tatsächlich erzeugten Tokens; der Lauf nennt Mittel und Höchstwert
# je Antwort. 3.000 waren dem Auftraggeber zu knapp (22.11.2026), 16.000 lassen auch langen Denkschritten Raum. Der
# Aufwand für Denkschritte wird klein gehalten; nimmt der Anbieter die Angabe nicht an (HTTP 400 oder 422), wird ohne
# sie angefragt.
MAX_TOKENS = 16000
ZEITLIMIT = 300    # Sekunden je Anfrage; eine Anfrage, die so lange braucht, wird nicht wiederholt
# Zeitbudget je Lauf (30.11.2026): Mit Denkschritten passten 500 Anfragen nicht mehr in die 120 Minuten des Schritts;
# der Schritt wurde vom 26. bis 30.11.2026 täglich abgebrochen (Bestand gesichert, Laufprotokoll fehlte, Lauf rot).
# Nach Ablauf des Budgets endet der Lauf geordnet mit einem Hinweis; die übrigen Vorlagen folgen im nächsten Lauf.
# 95 Minuten lassen einer letzten langsamen Anfrage Raum bis zur Grenze des Schritts.
ZEITBUDGET = 60 * float(os.environ.get("KURZFASSUNG_MINUTEN", "95"))
# Kostendeckel je Lauf (16.12.2026, Entscheidung des Auftraggebers): höchstens so viele Eingabe- und Ausgabe-Tokens
# (Denkschritte zählen zur Ausgabe). Geprüft wird vor jeder Anfrage; die letzte Anfrage kann die Grenze um ihre eigene
# Länge überschreiten (höchstens MAX_TOKENS). Danach endet der Lauf geordnet wie beim Zeitbudget. Zum Vergleich: der
# größte Lauf im Dezember 2026 brauchte 0,47 Mio. Eingabe- und 0,69 Mio. Ausgabe-Tokens.
MAX_EINGABE = int(os.environ.get("KURZFASSUNG_MAX_EINGABE", "1000000"))
MAX_AUSGABE = int(os.environ.get("KURZFASSUNG_MAX_AUSGABE", "1000000"))
DENKAUFWAND = "low"
MAX_WOERTER = 90   # ab Modellstand 2: die frühere Grenze von 220 Tokens begrenzte auch die Länge der Kurzfassung
_ohne_denkaufwand = False
# Ausweichweg (Entscheidungen des Auftraggebers 22.11.2026): Liefert ein Lauf mit Mistral keine einzige Antwort, erzeugt
# derselbe Lauf die Stichprobe mit Claude Sonnet 5.5 (Modellstand 3, Secret ANTHROPIC_API_KEY). Antwortet Mistral,
# bleibt Claude unbenutzt. Auch dieser Stand erscheint erst nach Prüfung der Stichprobe und Freigabe. Ein Ausweichmodell
# bei abgelehnten Anfragen ist bewusst nicht eingeschaltet: Die Freigabe gilt je Modell, eine Kurzfassung eines dritten
# Modells unter diesem Namen wäre nicht geprüft; eine abgelehnte Anfrage gilt als gescheitert.
AUSWEICHSTAND = 3
MODELL_CLAUDE = os.environ.get("KURZFASSUNG_MODELL_CLAUDE", "claude-sonnet-5-5")
AUFWAND_CLAUDE = "medium"   # Denkaufwand; bei Claude Sonnet 5.5 ausdrücklich zu setzen (Voreinstellung „high“)
_claude = None
VERZEICHNIS = Path(os.environ.get("KURZFASSUNGEN", config.ROOT / "_kurzfassungen"))
# Absender und Gremien, die in einer Kurzfassung nur stehen dürfen, wenn Titel oder Text sie nennen (KI-Vorprüfung v4:
# „Die Grünen beantragen“ und „dem Rat vorgelegt“ ohne Beleg)
PARTEIEN = {"CDU": r"\bCDU\b", "SPD": r"\bSPD\b", "Grüne": r"\bGrüne|\bGRÜNE|Bündnis 90", "FDP": r"\bFDP\b",
            "Linke": r"\bLinke|\bLINKE", "Volt": r"\bVolt\b", "BBB": r"\bBBB\b|Bürger Bund", "AfD": r"\bAfD\b"}
GREMIEN = {"Rat": r"\b(Rat|Rates|Rats\w*|Stadtrat\w*)\b", "Bezirksvertretung": r"Bezirksvertretung",
           "Ausschuss": r"[Aa]usschuss"}
# Hausnummer hinter einer Straßen-Endung („Hauptstraße 12a“, „Bornheimer Str 5“, „Am Burggraben 3“) oder hinter einem
# Straßennamen aus dem Verzeichnis („Markt 2“); Code-Prüfung 23.10.2026: Buchstabenzusätze und „Str“ ohne Punkt fehlten
_NR = r"\s+(?:Nr\.\s*)?\d{1,3}(?:\s?[a-zA-Z])?\b(?!\s?(?:%|Prozent|Euro|€|Jahre|Meter|m\b|km|[.,]\d))"
HAUSNUMMER = re.compile(r"(?:straße|strasse|str\.?|weg|platz|allee|gasse|ring|ufer|damm|pfad|graben|wall|chaussee|"
                        r"promenade)" + _NR, re.I)
NACH_NAME = re.compile(r"((?:\S+\s+){0,3}\S+?)" + _NR)
_STRASSEN = None


def strassen():
    """Namen der Straßen in Bonn (OpenStreetMap, ODbL), klein geschrieben."""
    global _STRASSEN
    if _STRASSEN is None:
        d = json.loads(config.STRASSEN.read_text()) if config.STRASSEN.exists() else {}
        _STRASSEN = {n.lower() for n in d.get("streets", {})}
    return _STRASSEN


def hausnummer(kurz):
    """True, wenn die Kurzfassung eine Hausnummer nennt (Datenschutz, CLAUDE.md 5.2). Auch „Hausnummer(n) N“,
    „vor den Häusern N“ und Flurstücke wie in maske.py (Prüfung November 2026, Nr. 1: 57 veröffentlichte Kurzfassungen
    mit „zwischen den Hausnummern N und M“ blieben unerkannt)."""
    if HAUSNUMMER.search(kurz or "") or maske.WORT.search(kurz or "") or maske.FLUR.search(kurz or ""):
        return True
    namen = strassen()
    for m in NACH_NAME.finditer(kurz or ""):
        teile = m.group(1).split()
        if teile[-1][-1:] in ",;:":   # „am Holzlarer Weg, 500 Euro …“: Aufzählung, keine Hausnummer
            continue
        if any(" ".join(teile[i:]).lower().strip(",;:()") in namen for i in range(len(teile))):
            return True
    return False

ANWEISUNG = """Du schreibst Kurzfassungen von Vorlagen des Rates der Stadt Bonn für Bürgerinnen und Bürger ohne
Verwaltungswissen. Schreibe zwei bis drei kurze Sätze in einfacher Sprache, höchstens 60 Wörter: worum es geht, was
beantragt, vorgeschlagen, beschlossen oder mitgeteilt wird und, wenn genannt, welcher Ort betroffen ist.
- Nenne den richtigen Absender und die Art der Vorlage: Ein Antrag einer Fraktion ist ein Vorschlag, kein Beschluss;
  eine Beschlussvorlage ist ein Vorschlag der Verwaltung; eine Stellungnahme gibt die Sicht der Verwaltung oder einer
  anderen Stelle wieder; eine Mitteilung informiert nur. Schreibe nicht „die Stadt plant“ oder „der Rat will“, wenn
  das nicht im Text steht.
- Gib Bedingungen wieder („nur wenn der Antrag angenommen wird“) und sage, wer Kosten trägt, nur so, wie es im Text steht.
- Nenne nur Orte, Zahlen und Daten, die im Text stehen; nenne keine Stadtbezirke oder Ortsteile, die der Text nicht nennt.
- Vermute nichts und ergänze nichts („vermutlich“, „oder“-Aufzählungen möglicher Inhalte). Steht wenig im Text, schreibe
  kurz, was dort steht.
- Wer Kosten trägt, schreibst du nur, wenn es im Text ausdrücklich steht.
- Bei einer Anfrage gibst du nur die Fragen wieder, die gestellt werden; füge keine eigenen Fragen hinzu.
- Nenne eine Fraktion oder ein Gremium (Rat, Ausschuss, Bezirksvertretung) nur, wenn Titel oder Text sie nennen.
  Steht dort „Koalition“, schreibe „die Koalition“ und zähle keine Parteien auf.
- Gib die Rolle im Verfahren genau wieder: Soll ein Gremium etwas nur zur Kenntnis nehmen, schreibe das; schreibe dann
  nicht, dass es etwas beschließen oder ablehnen soll. Was ein Antrag fordert, ist eine Forderung, keine Tatsache.
- Gib Fragen so wieder, wie sie gestellt sind; erschließe sie nicht aus der Antwort. Nenne keine Gründe oder
  Ursachen, die der Text nicht nennt.
- Gilt eine Zahl für eine bestimmte Ebene (ganze Stadt, Stadtbezirk, Verwaltung, Beschäftigte), nenne diese Ebene.
Beginne direkt mit dem ersten Satz und nenne den Absender darin („Die Verwaltung schlägt vor …“, „Die CDU-Fraktion
beantragt …“); schreibe keine Überschrift und keine Angaben wie „Absender:“ oder „Art der Vorlage:“.
Formuliere vollständig mit eigenen Worten; übernimm keine Sätze und keine längeren Wortfolgen aus dem Text. Nenne keine
Namen von Privatpersonen und keine Hausnummern. Antworte nur mit der Kurzfassung."""


GEGENLESEN = """Du prüfst eine Kurzfassung einer Vorlage des Rates der Stadt Bonn gegen den Text der Vorlage und
berichtigst sie. Prüfe Satz für Satz:
- Absender und Art der Vorlage (Antrag, Anfrage, Stellungnahme, Mitteilung, Beschlussvorlage) wie im Titel oder Text.
- Rolle im Verfahren: Was vorgeschlagen, beantragt, angekündigt oder nur zur Kenntnis gegeben wird, darf nicht als
  beschlossen, zugesagt oder bereits vorliegend erscheinen.
- Zahlen: Steht jede Zahl so im Text, und gilt sie für die genannte Ebene (Stadt, Bezirk, Verwaltung, Personen)?
- Fragen einer Anfrage: nur die gestellten Fragen, keine hinzugefügten.
- Nichts, was der Text nicht sagt: keine Gründe, Folgerungen, Gremien oder Fraktionen ohne Beleg.
Streiche oder berichtige, was nicht stimmt; ergänze nichts Neues. Behalte einfache Sprache, zwei bis drei kurze Sätze,
höchstens 60 Wörter, keine längeren Wortfolgen aus dem Text. Antworte nur mit der berichtigten Kurzfassung (oder der
unveränderten, wenn alles stimmt), ohne Kommentar."""


def _woerter(text):
    return re.findall(r"\w+", (text or "").lower())


def _folgen(woerter, n):
    return {tuple(woerter[i:i + n]) for i in range(len(woerter) - n + 1)}


_NAMEN = None


def namen():
    """Namen von Gremien und Ämtern (OParl, CC0): lange Eigennamen, kein Text der Dokumente."""
    global _NAMEN
    if _NAMEN is None:
        orgs = json.loads(config.ORGANIZATIONS.read_text()) if config.ORGANIZATIONS.exists() else []
        _NAMEN = [o.get("name") or "" for o in orgs]
    return _NAMEN


def uebernahme(kurz, text, n=UEBERNAHME_WOERTER + 1, erlaubt=()):
    """Erste übernommene Wortfolge mit mehr als UEBERNAHME_WOERTER Wörtern aus dem Text (sonst None). Wörter, mit denen
    die Kurzfassung eine Angabe aus `erlaubt` wiederholt (Titel der Vorlage, Namen von Gremien; ab drei Wörtern),
    zählen nicht: Sie sind öffentliche Angaben aus der OParl-API, kein Auszug aus dem Dokument. Gezählt wird über die
    ganze zusammenhängende Übernahme (Code-Prüfung 24.10.2026: bisher galt jedes Fenster, das eine erlaubte Angabe
    berührte, als frei, so dass sechs Wörter davor und danach unbemerkt blieben)."""
    folgen = _folgen(_woerter(text), n)
    k = _woerter(kurz)
    frei = set()
    for e in erlaubt:
        w = _woerter(e)
        if len(w) >= 3:
            frei |= {j for i in range(len(k) - len(w) + 1) if k[i:i + len(w)] == w for j in range(i, i + len(w))}
    gedeckt = [False] * len(k)   # Wörter, die in einer Folge aus n Wörtern des Textes liegen
    for i in range(len(k) - n + 1):
        if tuple(k[i:i + n]) in folgen:
            gedeckt[i:i + n] = [True] * n
    i = 0
    while i < len(k):
        if not gedeckt[i]:
            i += 1
            continue
        j = i
        while j < len(k) and gedeckt[j]:
            j += 1
        if sum(1 for x in range(i, j) if x not in frei) > UEBERNAHME_WOERTER:
            return " ".join(k[i:j])
        i = j
    return None


KOPFZEILE = re.compile(r"^(Absender|Art der Vorlage)\s*:|:\s*$|^[^.!?]{0,80}$")


def glaetten(kurz):
    """Markdown-Auszeichnungen (*kursiv*, **fett**, `Code`) und vorangestellte Überschriften („Stellungnahme der
    Verwaltung“, „Absender: …“) entfernen; Zeilen werden zu einem Absatz: die Seite zeigt reinen Text."""
    zeilen = [z.strip() for z in re.sub(r"(\*{1,2}|_{2}|`)(.+?)\1", r"\2", kurz or "").split("\n")]
    while len(zeilen) > 1 and (not zeilen[0] or KOPFZEILE.search(zeilen[0])):
        zeilen = zeilen[1:]
    return " ".join(z for z in zeilen if z).strip()


# Prüfungen nach der KI-Vorprüfung von Fassung 3 (21.10.2026): Sätze zum Kostenträger, die der Text nicht stützt,
# werden entfernt; Zahlen, die nicht im Text stehen (falsch errechnete Summen), führen zum Verwerfen
KOSTEN_SATZ = re.compile(r"\bKosten\b.*\b(trägt|tragen|übernimmt|übernehmen|zahlt|zahlen)\b|"
                         r"\b(trägt|tragen|übernimmt|übernehmen|zahlt|zahlen)\b.*\bKosten\b")
KOSTEN_IM_TEXT = re.compile(r"Kostenträger|Kostenübernahme|Übernahme der[^.]{0,60}Kosten|"
                            r"(trägt|tragen|übernimmt|übernehmen)[^.]{0,40}Kosten|Kosten[^.]{0,40}(trägt|tragen|übernimmt|übernehmen)")
ZAHL = re.compile(r"\d+(?:[.,]\d+)*")


def ohne_kostensatz(kurz, text):
    """Sätze zum Kostenträger entfernen, wenn der Text keinen Kostenträger nennt."""
    if KOSTEN_IM_TEXT.search(text or ""):
        return kurz
    saetze = re.split(r"(?<=[.!?])\s+", kurz or "")
    return " ".join(s for s in saetze if not KOSTEN_SATZ.search(s)).strip()


# Zahlen in anderer Schreibweise (Prüfung der verworfenen Kurzfassungen, 17.12.2026: 121 von 168 Verwerfungen wegen
# einer Zahl waren Fehlalarme, etwa „75.000“ für „75.000,00 €“ oder „1,25 Mio.“ für 1.250.000)
EINHEIT = re.compile(r"\s*(Mrd\.?|Milliarden?|Mio\.?|Millionen|Million|Tsd\.?|Tausend)(?!\w)")
FAKTOREN = (10 ** 3, 10 ** 6, 10 ** 9)


def _wert(z):
    """Zahl in deutscher Schreibweise (Tausenderpunkte, Dezimalkomma) als Decimal, sonst None (etwa Datumsteile oder
    lange Ziffernfolgen wie Aktenzeichen, die kein Betrag sind)."""
    if len(re.sub(r"\D", "", z)) <= 15 and re.fullmatch(r"\d{1,3}(?:\.\d{3})+(?:,\d+)?|\d+(?:,\d+)?", z):
        return Decimal(z.replace(".", "").replace(",", "."))
    return None


def _faktor(einheit):
    e = einheit.lower()
    return 10 ** 9 if e.startswith(("mrd", "milliard")) else 10 ** 6 if e.startswith(("mio", "million")) else 10 ** 3


def _gerundet(w, stellen, werte, faktoren):
    """Ist w ein Wert des Textes, geteilt durch einen der Faktoren und richtig gerundet auf `stellen` Nachkommastellen?"""
    q = Decimal(1).scaleb(-stellen)
    try:
        return any((v / f).quantize(q, rounding=ROUND_HALF_UP) == w for v in werte for f in faktoren)
    except InvalidOperation:   # mehr Stellen, als Decimal genau darstellt: nicht belegt
        return False


def _werte(text):
    return {w for w in map(_wert, ZAHL.findall(text or "")) if w is not None}


def anders_geschrieben(z, danach, werte):
    """Gibt die Zahl z der Kurzfassung einen Wert des Textes in anderer Schreibweise wieder? Gleicher Wert („75.000“ für
    „75.000,00“) oder, nur mit „Tsd.“, „Mio.“ oder „Mrd.“ dahinter, eine Umrechnung, genau oder richtig gerundet auf die
    genannten Stellen („1,6 Mio.“ für 1.596.000). Lose Rundungen („127.000“ für 126.950) gelten nicht."""
    w = _wert(z)
    if w is None:
        return False
    if w in werte:
        return True
    e = EINHEIT.match(danach or "")
    return bool(e) and _gerundet(w, len(z.split(",")[1]) if "," in z else 0, werte, (_faktor(e.group(1)),))


def fremde_zahl(kurz, text):
    """Erste Zahl (ab zwei Ziffern) der Kurzfassung, die so nicht im Text steht, sonst None."""
    tausender = lambda t: re.sub(r"(?<=\d)\.(?=\d{3}\b)", "", t)
    quelle = set()
    for z in ZAHL.findall(text or ""):   # auch Teile von Datumsangaben („31.12.2024“ → „2024“)
        quelle |= {tausender(z), *re.split(r"[.,]", z)}
    werte = None
    for m in ZAHL.finditer(kurz or ""):
        z = m.group()
        if len(re.sub(r"\D", "", z)) < 2 or tausender(z) in quelle:
            continue
        werte = _werte(text) if werte is None else werte
        if not anders_geschrieben(z, kurz[m.end():], werte):
            return z
    return None


def fremder_akteur(kurz, quelle, gremien=""):
    """Fraktion oder Gremium, das die Kurzfassung nennt, Titel und Text aber nicht (sonst None). Ein Gremium ist auch
    belegt, wenn die Beratungsfolge es nennt (`gremien`: Namen aus der OParl-API, öffentlich; 17.12.2026), eine
    Fraktion nur durch Titel oder Text."""
    for name, rx in {**PARTEIEN, **GREMIEN}.items():
        beleg = quelle if name in PARTEIEN else f"{quelle or ''} {gremien or ''}"
        if re.search(rx, kurz or "") and not re.search(rx, beleg or ""):
            return name
    return None


_ORGS = {}


def gremien_von(p):
    """Namen der Gremien der Beratungsfolge einer Vorlage (OParl `consultation[].organization`, organizations.json)."""
    path = config.ORGANIZATIONS
    if path not in _ORGS:
        _ORGS[path] = ({o["id"]: o.get("name") or "" for o in json.loads(path.read_text(encoding="utf-8"))}
                       if path.exists() else {})
    return "; ".join(_ORGS[path].get(u, "") for c in p.get("consultation") or [] for u in c.get("organization") or [])


def nachholen(r, text, p):
    """Verworfene Kurzfassung (aktuelle Fassung und aktueller Modellstand), deren gespeicherter Grund nach den Prüfungen
    des PRUEFSTAND entfällt: eine Zahl in anderer Schreibweise oder ein Gremium der Beratungsfolge. Der Entwurf ist nicht
    aufbewahrt, daher fehlt die Einheit hinter einer Zahl; hier gilt jede Einheit. Die neue Kurzfassung durchläuft danach
    die volle Prüfung."""
    v = r.get("verworfen") or ""
    if r.get("pruefstand", 1) >= PRUEFSTAND or r.get("fassung", 1) != FASSUNG or r.get("modellstand", 1) != MODELLSTAND:
        return False
    if v.startswith("Zahl nicht im Text: "):
        z = v.split(": ", 1)[1]
        main = re.sub(r"\s+", " ", volltext.clean(text)[0]).strip()[:MAX_ZEICHEN]
        werte, w = _werte(f"{p.get('name') or ''} {main}"), _wert(z)
        return w is not None and (w in werte or _gerundet(w, len(z.split(",")[1]) if "," in z else 0, werte, FAKTOREN))
    if v.startswith("nicht in Titel oder Text: "):
        name = v.split(": ", 1)[1]
        return name in GREMIEN and bool(re.search(GREMIEN[name], gremien_von(p)))
    return False


def pruefe(kurz, text, titel="", gremien=""):
    """Grund, aus dem eine Kurzfassung verworfen wird, oder None. `gremien`: Namen der Gremien der Beratungsfolge."""
    if not kurz:
        return "zu kurz"
    if uebernahme(kurz, text, erlaubt=[titel, *namen()]):
        return f"wörtliche Übernahme von mehr als {UEBERNAHME_WOERTER} Wörtern"
    if hausnummer(kurz):
        return "Hausnummer genannt"
    if len(_woerter(kurz)) < 8:
        return "zu kurz"
    z = fremde_zahl(kurz, f"{titel} {text}")   # Zahlen im Titel („Controllingbericht 2023“) zählen mit
    if z:
        return f"Zahl nicht im Text: {z}"
    a = fremder_akteur(kurz, f"{titel} {text}", gremien)
    if a:
        return f"nicht in Titel oder Text: {a}"
    return None


def einstellungen(claude=False, nachbesserung=False):
    """Einstellungen der Anfrage, die mit dem Wortlaut die Kennung bilden (wie tatsächlich gesendet). Bei einer
    nachgebesserten Kurzfassung gehört der Wortlaut der zweiten Anfrage dazu."""
    if claude:
        return {"anbieter": "anthropic", "modell": MODELL_CLAUDE, "max_tokens": MAX_TOKENS, "effort": AUFWAND_CLAUDE}
    e = {"anbieter": "mistral", "modell": MODELL, "temperature": 0.2, "max_tokens": MAX_TOKENS}
    if not _ohne_denkaufwand:
        e["reasoning_effort"] = DENKAUFWAND
    if GEGENLESEN_AKTIV:
        e["gegenlesen"] = GEGENLESEN
    if nachbesserung:
        e["nachbesserung"] = NACHBESSERUNG
    return e


def kennung(claude=False, nachbesserung=False):
    return sprachmodell.kennung("kf", ANWEISUNG, einstellungen(claude, nachbesserung))


def _anfrage(titel, text, schluessel, tries=4, system=ANWEISUNG, zusatz="", verlauf=()):
    global _ohne_denkaufwand
    koerper = {"model": MODELL, "temperature": 0.2, "max_tokens": MAX_TOKENS, "messages": [
        {"role": "system", "content": system},
        {"role": "user", "content": f"Titel: {titel}\n\nText der Vorlage:\n{text}{zusatz}"}, *verlauf]}
    for i in range(tries):
        body = koerper if _ohne_denkaufwand else {**koerper, "reasoning_effort": DENKAUFWAND}
        req = urllib.request.Request(API, data=json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json", "Authorization": f"Bearer {schluessel}"})
        try:
            with urllib.request.urlopen(req, timeout=ZEITLIMIT) as r:
                d = json.load(r)
            return sprachmodell.antworttext(d), {**(d.get("usage") or {}), "anweisung": kennung()}
        except (sprachmodell.AntwortFormat, TimeoutError):   # ohne Text oder zu langsam: Wiederholen hilft nicht
            raise
        except urllib.error.HTTPError as e:
            if e.code in (400, 422) and not _ohne_denkaufwand:   # Angabe zum Denkaufwand nicht angenommen
                _ohne_denkaufwand = True
                print(f"  Anbieter nimmt reasoning_effort nicht an (HTTP {e.code}); weiter ohne diese Angabe", flush=True)
                continue
            if e.code in KONTO_FEHLER[:3] or i == tries - 1:   # Schlüssel, Zahlung, Rechte: Wiederholen hilft nicht
                raise
            time.sleep(2 ** (i + 2))
        except Exception:
            if i == tries - 1:
                raise
            time.sleep(2 ** (i + 2))


def _anfrage_claude(titel, text, schluessel, system=ANWEISUNG):
    """Kurzfassung mit Claude über das SDK von Anthropic (Ausweichweg). Der Schlüssel kommt aus ANTHROPIC_API_KEY;
    das SDK wiederholt Netzfehler, 429 und 5xx selbst. Denkschritte gehören nicht zur Antwort: gelesen werden nur die
    Textteile. Eine abgelehnte, leere oder an der Längengrenze abgeschnittene Antwort gilt als gescheitert."""
    global _claude
    if _claude is None:
        import anthropic   # nur für diesen Weg nötig
        _claude = anthropic.Anthropic(timeout=float(ZEITLIMIT), max_retries=2)
    r = _claude.messages.create(
        model=MODELL_CLAUDE, max_tokens=MAX_TOKENS, system=system, output_config={"effort": AUFWAND_CLAUDE},
        messages=[{"role": "user", "content": f"Titel: {titel}\n\nText der Vorlage:\n{text}"}])
    kurz = "".join(b.text for b in r.content if b.type == "text").strip()
    if r.stop_reason != "end_turn" or not kurz:
        raise sprachmodell.AntwortFormat(f"Antwort ohne verwertbaren Text (Modell laut Antwort: {r.model}; "
                                         f"Ende: {r.stop_reason})")
    return kurz, {"prompt_tokens": r.usage.input_tokens, "completion_tokens": r.usage.output_tokens,
                  "anweisung": kennung(claude=True)}


def _status(e):
    """HTTP-Status eines Fehlers der Anfrage (urllib oder SDK von Anthropic), sonst None."""
    return e.code if isinstance(e, urllib.error.HTTPError) else getattr(e, "status_code", None)


def _gegenlesen(titel, text, kurz, schluessel):
    return _anfrage(titel, text, schluessel, system=GEGENLESEN, zusatz=f"\n\nKurzfassung zum Prüfen:\n{kurz}")


def _stelle(kurz, woerter):
    """Übernommene Stelle in der Schreibweise der Kurzfassung (uebernahme liefert die Wörter klein geschrieben)."""
    w = (woerter or "").split()
    m = re.search(r"\W+".join(map(re.escape, w)), kurz or "", re.I) if w else None
    return m.group() if m else " ".join(w)


def _nachbessern(titel, text, kurz, stelle, schluessel):
    """Zweite Anfrage im selben Gespräch: nur die übernommene Stelle neu formulieren. Die Stelle stammt aus der eigenen
    Antwort des Modells; sie wird weder gespeichert noch ausgegeben."""
    antwort, usage = _anfrage(titel, text, schluessel, verlauf=[
        {"role": "assistant", "content": kurz}, {"role": "user", "content": NACHBESSERUNG.format(stelle=stelle)}])
    return antwort, {**usage, "anweisung": kennung(nachbesserung=True)}


def _ergebnis(kurz, grund):
    """Felder eines Ergebnisses. Ein verworfener Entwurf wird nicht mehr aufbewahrt, nur der Grund (Prüfung November
    2026, Nr. 25: der Branch `kurzfassungen` ist öffentlich, 2.861 Entwürfe mit unbelegten Angaben waren dort lesbar).
    Das Feld `entwurf` bleibt leer bestehen; vorhandene Entwürfe werden beim nächsten Lauf ein letztes Mal geprüft
    und dann entfernt. Ändern sich die Regeln, entsteht eine verworfene Kurzfassung erst mit einer neuen Fassung
    (FASSUNG) neu, oder nach einer Berichtigung der Prüfungen, wenn ihr Grund entfällt (PRUEFSTAND, nachholen)."""
    if not grund:
        return {"kurzfassung": kurz, "verworfen": None, "entwurf": None}
    return {"kurzfassung": None, "verworfen": grund, "entwurf": None}


def laden(verzeichnis=None):
    path = Path(verzeichnis or VERZEICHNIS) / "kurzfassungen.jsonl"
    if not path.exists():
        return {}
    return {r["sha"]: r for r in map(json.loads, open(path, encoding="utf-8"))}


def _schreiben(base, have):
    tmp = base / "kurzfassungen.jsonl.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        for sha in sorted(have):
            f.write(json.dumps(have[sha], ensure_ascii=False) + "\n")
    tmp.replace(base / "kurzfassungen.jsonl")


def erzeugen(verzeichnis=None, anfrage=_anfrage, gegenlesen=None, nachbessern=None):
    """Neue Kurzfassungen für Hauptdokumente mit Text (höchstens MAX_JE_LAUF je Lauf); Stichprobe einmalig."""
    if gegenlesen is None and anfrage is _anfrage and GEGENLESEN_AKTIV:
        gegenlesen = _gegenlesen
    if nachbessern is None and anfrage is _anfrage and NACHBESSERUNG_AKTIV:
        nachbessern = _nachbessern
    schluessel = os.environ.get("MISTRAL_API_KEY")
    if not schluessel:
        print("Kurzfassungen: MISTRAL_API_KEY fehlt – nichts erzeugt.")
        return
    base = Path(verzeichnis or VERZEICHNIS)
    base.mkdir(parents=True, exist_ok=True)
    _stichproben_nachziehen(base)
    have = laden(base)
    texts = {}
    if config.TEXTE.exists():
        texts = {r["uri"]: r for r in map(json.loads, open(config.TEXTE, encoding="utf-8"))}
    papers = {}
    for line in open(config.PAPERS, encoding="utf-8"):
        p = json.loads(line)
        uri = (p.get("mainFile") or {}).get("id")
        # Sammellisten nichtöffentlicher Punkte teilen meist nur mit, dass es keine gibt: keine Kurzfassung
        if uri in texts and volltext.allowed(p.get("paperType")) and not volltext.sammelliste(p.get("name")):
            papers.setdefault(uri, p)
    # vorhandene Kurzfassungen der aktuellen Fassung nach den jeweils geltenden Prüfungen neu bewerten; früher
    # aufbewahrte Entwürfe werden dabei ein letztes Mal geprüft und entfernt (_ergebnis)
    for r in have.values():
        kurz = r["kurzfassung"] or r.get("entwurf")
        if r.get("fassung", 1) == FASSUNG and kurz and r.get("datei") in texts and r["datei"] not in papers:
            r.update(kurzfassung=None, entwurf=None, verworfen="keine Kurzfassung für diese Art von Vorlage")
        elif r.get("fassung", 1) == FASSUNG and kurz and r.get("datei") in texts:
            main = re.sub(r"\s+", " ", volltext.clean(texts[r["datei"]]["text"])[0]).strip()[:MAX_ZEICHEN]
            kurz = ohne_kostensatz(glaetten(kurz), main)
            p = papers.get(r["datei"]) or {}
            grund = pruefe(kurz, main, p.get("name") or "", gremien_von(p))
            r.update(_ergebnis(kurz, grund))
    for r in have.values():   # Entwürfe ohne Text im Zwischenspeicher: ebenfalls nicht länger aufbewahren
        if r.get("entwurf"):
            r["entwurf"] = None
    # ältere Fassungen zuerst (so entsteht die neue Stichprobe aus denselben Vorlagen), danach neue Texte, zuletzt
    # gescheiterte Anfragen (höchstens MAX_VERSUCHE; Code-Prüfung 23.10.2026: eine stets scheiternde Anfrage hielt
    # sonst jeden Lauf an derselben Stelle an)
    alt = lambda uri: have[texts[uri]["sha"]].get("fassung", 1) < FASSUNG
    erneut = lambda uri: (have[texts[uri]["sha"]].get("fehler")
                          and have[texts[uri]["sha"]].get("versuche", 1) < MAX_VERSUCHE)
    # nach einer Berichtigung der Prüfungen: betroffene Verwerfungen einmal neu (PRUEFSTAND), mit den älteren Fassungen
    nach = {uri for uri in papers if texts[uri]["sha"] in have and not alt(uri)
            and nachholen(have[texts[uri]["sha"]], texts[uri]["text"], papers[uri])}
    if nach:
        print(f"Kurzfassungen: {len(nach)} verworfene nach berichtigter Prüfung (Stand {PRUEFSTAND}) neu anzufragen")
    # Stichprobe zum zweiten Versuch: bis 30 nachgebesserte vorliegen, Vorlagen erneut anfragen, die bisher wegen
    # Übernahme verworfen wurden (noch ohne zweiten Versuch); gezogen mit festem Startwert
    gelungen = lambda: [r for r in have.values() if r.get("zweiter_versuch") == "gelungen" and r["kurzfassung"]
                        and r.get("fassung", 1) == FASSUNG]
    probe_nb = set()
    rest_nb = STICHPROBE_NACHBESSERUNG - len(gelungen())
    if nachbessern and not NACHBESSERUNG_FREIGEGEBEN and rest_nb > 0:
        v = lambda uri: have[texts[uri]["sha"]]
        pool = sorted(uri for uri in papers if texts[uri]["sha"] in have and not alt(uri) and uri not in nach
                      and (v(uri).get("verworfen") or "").startswith("wörtliche Übernahme")
                      and not v(uri).get("zweiter_versuch") and v(uri).get("modellstand", 1) == MODELLSTAND)
        probe_nb = set(random.Random(20261217).sample(pool, min(len(pool), rest_nb * 3, 100)))
        if probe_nb:
            print(f"Kurzfassungen: {len(probe_nb)} wegen Übernahme verworfene für die Stichprobe zum zweiten Versuch "
                  f"neu anzufragen ({len(gelungen())} von {STICHPROBE_NACHBESSERUNG} nachgebesserten liegen vor)")
    def lauf_mit(stand, modell, key, anfrage):
        """Ein Durchgang mit einem Modellstand; gibt (Zähler des Laufs, Stichprobenphase?) zurück."""
        extra = (nach | probe_nb) if stand == MODELLSTAND else set()   # nicht im Ausweichweg
        todo = ([(uri, p) for uri, p in sorted(papers.items())
                 if texts[uri]["sha"] in have and (alt(uri) or uri in extra)]
                + [(uri, p) for uri, p in sorted(papers.items()) if texts[uri]["sha"] not in have]
                + [(uri, p) for uri, p in sorted(papers.items())
                   if texts[uri]["sha"] in have and not alt(uri) and uri not in extra and erneut(uri)])[:MAX_JE_LAUF]
        # Modellstand noch nicht freigegeben: nur die Stichprobe entsteht (etwas mehr Anfragen, weil ein Teil verworfen wird)
        probe = stand not in MODELLSTAND_FREIGEGEBEN
        neue = lambda: [r for r in have.values() if r.get("modellstand", 1) == stand and r["kurzfassung"]
                        and r.get("fassung", 1) == FASSUNG]
        if probe:
            rest = STICHPROBE_MODELL - len(neue())
            todo = todo[:min(MAX_JE_LAUF, -(-rest * 7 // 5))] if rest > 0 else []
            if rest <= 0:
                print(f"::notice::Kurzfassungen: Stichprobe zum Modellstand {stand} ({modell}) liegt vor ({len(neue())}); "
                      "keine weiteren Anfragen bis zur Prüfung durch den Auftraggeber")
        tokens = [0, 0]
        lauf = {"gesendet": 0, "beantwortet": 0, "gescheitert": 0, "abbruch": None, "max_aus": 0, "frist": frist,
                "verbraucht": verbraucht}
        try:
            _erzeugen_alle(todo, texts, have, base, key, anfrage, gegenlesen, tokens, lauf, stand, modell,
                           nachbessern if stand == MODELLSTAND else None)
        finally:   # bricht der Lauf ab (Zeitgrenze, Fehler), bleibt das Erzeugte erhalten
            _schreiben(base, have)
        ok = [r for r in have.values() if r["kurzfassung"] and r.get("fassung", 1) == FASSUNG]
        # Protokoll: tatsächlich gesendete Anfragen; Fehler = gescheiterte Anfragen und verworfene Kurzfassungen (Prüfung
        # November 2026, Nr. 3: bisher stand dort die Zahl der geplanten Anfragen, auch wenn keine beantwortet wurde)
        verworfen = sum(1 for uri, p in todo if have.get(texts[uri]["sha"], {}).get("verworfen"))
        sprachmodell.protokoll(base, "kurzfassungen", modell, lauf["gesendet"], {"ein": tokens[0], "aus": tokens[1]},
                               lauf["gescheitert"] + verworfen)
        je = f"; je Antwort im Mittel {tokens[1] // lauf['beantwortet']}, höchstens {lauf['max_aus']} Ausgabe-Tokens " \
             f"bei einer Grenze von {MAX_TOKENS}" if lauf["beantwortet"] else ""
        zw = lauf.get("zweite", [0, 0])
        zweite = f"; davon {zw[0]} zweite Versuche nach wörtlicher Übernahme, {zw[1]} gelungen" if zw[0] else ""
        print(f"Kurzfassungen ({modell}): {len(todo)} geplant, {lauf['gesendet']} gesendet{zweite}, {lauf['beantwortet']} "
              f"beantwortet ({tokens[0]} Eingabe-, {tokens[1]} Ausgabe-Tokens{je}), "
              f"{len(ok)} vorhanden, {sum(1 for r in have.values() if r.get('verworfen'))} verworfen, "
              f"{sum(1 for r in have.values() if r.get('fehler'))} gescheitert → {base}")
        _stichprobe(base, ok, papers)
        if stand > 1:
            _stichprobe(base, neue(), papers, f"stichprobe_kurzfassungen_modell{stand}.tsv")
        if stand == MODELLSTAND:
            _stichprobe(base, gelungen(), papers, "stichprobe_kurzfassungen_nachbesserung.tsv")
        return lauf, probe

    frist = time.monotonic() + ZEITBUDGET   # gilt für den ganzen Lauf, auch einen Ausweichweg
    verbraucht = [0, 0]   # Eingabe- und Ausgabe-Tokens des ganzen Laufs (Kostendeckel), auch eines Ausweichwegs
    lauf, probe = lauf_mit(MODELLSTAND, MODELL, schluessel, anfrage)
    ohne = bool(lauf["abbruch"]) and not lauf["beantwortet"] and not lauf.get("deckel")
    if ohne and AUSWEICHSTAND and AUSWEICHSTAND != MODELLSTAND and AUSWEICHSTAND not in MODELLSTAND_FREIGEGEBEN:
        # Ausweichweg: die Stichprobe mit Claude entsteht, sobald ein Lauf mit Mistral ganz ohne Antwort bleibt, auch
        # im Regelbetrieb; der Ausfall selbst wird unten weiter gemeldet
        key = os.environ.get("ANTHROPIC_API_KEY")
        if not key:
            print("::notice::Kurzfassungen: Ausweichweg über Claude nicht möglich – ANTHROPIC_API_KEY fehlt")
        else:
            print(f"Kurzfassungen: Ausweichweg mit {MODELL_CLAUDE} (Modellstand {AUSWEICHSTAND})")
            zweiter, _ = lauf_mit(AUSWEICHSTAND, MODELL_CLAUDE, key, _anfrage_claude)
            if zweiter["abbruch"] and not zweiter["beantwortet"]:
                print(f"::warning::Kurzfassungen: auch der Lauf mit {MODELL_CLAUDE} blieb ohne Ergebnis "
                      f"({zweiter['abbruch']})")
    if ohne and probe:
        # Entscheidung des Auftraggebers 22.11.2026: bis zur Freigabe eines Modellstands kein roter Lauf
        print(f"::warning::Kurzfassungen: Lauf mit {MODELL} ohne Ergebnis beendet ({lauf['abbruch']}); der Modellstand "
              f"{MODELLSTAND} ist noch nicht freigegeben, daher kein Fehler")
        return
    if ohne:
        # Kein einziges Ergebnis: der Schritt endet mit Fehler, damit der Ausfall auffällt (vom 13. bis 20.11.2026
        # blieb er acht Tage unbemerkt, weil der Lauf grün endete). Der Bestand ist gesichert.
        rat = ("der Anbieter antwortet ohne Text; Längengrenze (MAX_TOKENS) und Modell prüfen" if lauf.get("form")
               else "Konto und Schlüssel beim Anbieter prüfen")
        raise SystemExit(f"Kurzfassungen: Lauf ohne Ergebnis beendet ({lauf['abbruch']}); {rat}.")
    if lauf.get("deckel"):
        print(f"::notice::Kurzfassungen: Kostendeckel erreicht ({verbraucht[0]} Eingabe-, {verbraucht[1]} Ausgabe-Tokens; "
              f"Grenzen {MAX_EINGABE} und {MAX_AUSGABE}) nach {lauf['beantwortet']} beantworteten Anfragen; "
              "die übrigen folgen im nächsten Lauf")
    elif lauf.get("zeit"):
        print(f"::notice::Kurzfassungen: Zeitbudget von {ZEITBUDGET / 60:.0f} Minuten erreicht nach "
              f"{lauf['beantwortet']} beantworteten Anfragen; die übrigen folgen im nächsten Lauf")
    elif lauf["abbruch"]:
        print(f"::warning::Kurzfassungen: Lauf vorzeitig beendet ({lauf['abbruch']}) nach "
              f"{lauf['beantwortet']} beantworteten Anfragen")


def _erzeugen_alle(todo, texts, have, base, schluessel, anfrage, gegenlesen, tokens, lauf=None, stand=None,
                   modell=None, nachbessern=None):
    stand, modell = stand or MODELLSTAND, modell or MODELL
    lauf = lauf if lauf is not None else {"gesendet": 0, "beantwortet": 0, "gescheitert": 0, "abbruch": None}
    serie = []   # (sha, Eintrag vorher) der zuletzt in Folge gescheiterten Anfragen
    for i, (uri, p) in enumerate(todo, 1):
        if lauf.get("frist") is not None and time.monotonic() >= lauf["frist"]:
            print(f"  Zeitbudget erreicht nach {i - 1} von {len(todo)} geplanten Anfragen", flush=True)
            lauf["abbruch"], lauf["zeit"] = "Zeitbudget erreicht", True
            return
        verbraucht = lauf.get("verbraucht") or tokens
        if verbraucht[0] >= MAX_EINGABE or verbraucht[1] >= MAX_AUSGABE:
            print(f"  Kostendeckel erreicht nach {i - 1} von {len(todo)} geplanten Anfragen", flush=True)
            lauf["abbruch"], lauf["deckel"] = "Kostendeckel erreicht", True
            return
        main, _ = volltext.clean(texts[uri]["text"])
        main = re.sub(r"\s+", " ", main).strip()[:MAX_ZEICHEN]
        titel = f"{p.get('name') or ''} (Art der Vorlage: {p.get('paperType') or 'unbekannt'})"
        sha = texts[uri]["sha"]
        lauf["gesendet"] += 1
        try:
            kurz, usage = anfrage(titel, main, schluessel)
            kurz = ohne_kostensatz(glaetten(kurz if isinstance(kurz, str) else ""), main)
        except Exception as e:   # ein Fehler beim Anbieter hält den Lauf nicht auf
            lauf["gescheitert"] += 1
            vorher = have.get(sha) or {}
            konto = _status(e) in KONTO_FEHLER
            form = isinstance(e, sprachmodell.AntwortFormat)   # Antwort ohne Text (etwa nur Denkschritte)
            if konto or len(serie) + 1 >= SERIE:
                for alt_sha, v in serie:   # die Serie zählt nicht als Fehler der einzelnen Dokumente
                    if v:
                        have[alt_sha] = v
                    else:
                        have.pop(alt_sha, None)
                grund = f"HTTP {_status(e)}" if konto else f"{SERIE} Anfragen in Folge gescheitert" + (f": {e}" if form else "")
                print(f"  Lauf beendet: {grund} ({type(e).__name__}); die Dokumente werden im nächsten Lauf angefragt", flush=True)
                lauf["abbruch"] = grund
                lauf["form"] = form
                return
            serie.append((sha, dict(vorher) if vorher else None))
            versuche = vorher.get("versuche", 0) + 1 if vorher.get("fassung", 1) == FASSUNG and vorher.get("fehler") else 1
            have[sha] = {**vorher, "sha": sha, "datei": uri, "drucksache": p["reference"], "kurzfassung": None,
                         "verworfen": None, "entwurf": None, "modell": modell, "fassung": FASSUNG,
                         "fehler": f"Anfrage gescheitert: {type(e).__name__}", "versuche": versuche,
                         "erzeugt": datetime.now(timezone.utc).date().isoformat()}
            print(f"  {p['reference']}: Anfrage gescheitert ({type(e).__name__}, Versuch {versuche})", flush=True)
            continue
        serie.clear()
        lauf["beantwortet"] += 1
        tokens[0] += usage.get("prompt_tokens", 0)
        tokens[1] += usage.get("completion_tokens", 0)
        if lauf.get("verbraucht") is not None:
            lauf["verbraucht"][0] += usage.get("prompt_tokens", 0)
            lauf["verbraucht"][1] += usage.get("completion_tokens", 0)
        lauf["max_aus"] = max(lauf.get("max_aus", 0), usage.get("completion_tokens", 0))
        # Kennung der ersten Anfrage (ein Gegenlesen ist über die Einstellungen in ihr enthalten)
        anweisung = usage.get("anweisung") or kennung(claude=modell == MODELL_CLAUDE)
        if anweisung not in lauf.setdefault("anweisungen", set()):
            lauf["anweisungen"].add(anweisung)
            sprachmodell.anweisung_ablegen(base, anweisung, "kurzfassungen", ANWEISUNG,
                                           einstellungen(claude=modell == MODELL_CLAUDE))
        geaendert = False
        if gegenlesen and kurz:
            try:
                neu, usage = gegenlesen(titel, main, kurz, schluessel)
                tokens[0] += usage.get("prompt_tokens", 0)
                tokens[1] += usage.get("completion_tokens", 0)
                if lauf.get("verbraucht") is not None:
                    lauf["verbraucht"][0] += usage.get("prompt_tokens", 0)
                    lauf["verbraucht"][1] += usage.get("completion_tokens", 0)
                neu = ohne_kostensatz(glaetten(neu), main)
                if len(_woerter(neu)) >= 8:   # leere oder abgebrochene Antwort: erste Fassung bleibt
                    geaendert, kurz = neu != kurz, neu
            except Exception:   # Gegenlesen gescheitert: erste Fassung wird wie bisher geprüft
                pass
        grund = pruefe(kurz, main, p.get("name") or "", gremien_von(p))
        if not grund and stand > 1 and len(_woerter(kurz)) > MAX_WOERTER:
            grund = f"zu lang (mehr als {MAX_WOERTER} Wörter)"
        versuch = None
        if nachbessern and grund and grund.startswith("wörtliche Übernahme"):
            kurz, grund, versuch, anweisung = _zweiter_versuch(nachbessern, titel, main, kurz, grund, p, schluessel,
                                                               tokens, lauf, stand, anweisung, base)
        have[sha] = {"sha": sha, "datei": uri, "drucksache": p["reference"],
                     **_ergebnis(kurz, grund), "modell": modell, "modellstand": stand, "fassung": FASSUNG,
                     "pruefstand": PRUEFSTAND, "zweiter_versuch": versuch, "anweisung": anweisung,
                     "gegengelesen": bool(gegenlesen), "beim_gegenlesen_geaendert": geaendert,
                     "erzeugt": datetime.now(timezone.utc).date().isoformat()}
        time.sleep(0.5)
        if i % 25 == 0:   # Zwischenstand sichern: bricht der Lauf ab, bleibt das Erzeugte erhalten
            _schreiben(base, have)


def _zweiter_versuch(nachbessern, titel, main, kurz, grund, p, schluessel, tokens, lauf, stand, anweisung, base):
    """Zweite Anfrage nach wörtlicher Übernahme; gibt (Kurzfassung, Grund, Ergebnis des Versuchs, Kennung) zurück. Nach
    Zeitbudget oder Kostendeckel entfällt sie („ausgelassen“); eine gescheiterte zweite Anfrage lässt die erste
    Verwerfung bestehen."""
    verbraucht = lauf.get("verbraucht") or tokens
    if ((lauf.get("frist") is not None and time.monotonic() >= lauf["frist"])
            or verbraucht[0] >= MAX_EINGABE or verbraucht[1] >= MAX_AUSGABE):
        return kurz, grund, "ausgelassen", anweisung
    stelle = _stelle(kurz, uebernahme(kurz, main, erlaubt=[p.get("name") or "", *namen()]))
    lauf["gesendet"] += 1
    zw = lauf.setdefault("zweite", [0, 0])
    zw[0] += 1
    try:
        neu, usage = nachbessern(titel, main, kurz, stelle, schluessel)
    except Exception:   # Fehler beim Anbieter: die erste Verwerfung bleibt
        return kurz, grund, "gescheitert", anweisung
    lauf["beantwortet"] += 1
    tokens[0] += usage.get("prompt_tokens", 0)
    tokens[1] += usage.get("completion_tokens", 0)
    if lauf.get("verbraucht") is not None:
        lauf["verbraucht"][0] += usage.get("prompt_tokens", 0)
        lauf["verbraucht"][1] += usage.get("completion_tokens", 0)
    lauf["max_aus"] = max(lauf.get("max_aus", 0), usage.get("completion_tokens", 0))
    neu = ohne_kostensatz(glaetten(neu if isinstance(neu, str) else ""), main)
    grund_neu = pruefe(neu, main, p.get("name") or "", gremien_von(p))
    if not grund_neu and stand > 1 and len(_woerter(neu)) > MAX_WOERTER:
        grund_neu = f"zu lang (mehr als {MAX_WOERTER} Wörter)"
    if grund_neu:
        return neu, grund_neu, "verworfen", anweisung
    zw[1] += 1
    kennung_neu = usage.get("anweisung") or kennung(nachbesserung=True)
    if kennung_neu not in lauf.setdefault("anweisungen", set()):
        lauf["anweisungen"].add(kennung_neu)
        sprachmodell.anweisung_ablegen(base, kennung_neu, "kurzfassungen", ANWEISUNG, einstellungen(nachbesserung=True))
    return neu, None, "gelungen", kennung_neu


def _stichproben_nachziehen(base):
    """Hausnummern und Flurstücke in den Titeln vorhandener Stichproben ausblenden (einmalig wirksam, danach ohne
    Änderung); Urteile und Anmerkungen bleiben."""
    m, n = maske.fuer_alle(), 0
    for path in sorted(Path(base).glob("stichprobe_*.tsv")):
        n += maske.tsv_nachziehen(path, m)
    if n:
        print(f"Stichproben: in {n} Zeilen Hausnummer oder Flurstück ausgeblendet")
    return n


def _stichprobe(base, ok, papers, name=None):
    sample = base / (name or f"stichprobe_kurzfassungen_v{FASSUNG}.tsv")   # Fassung 1: stichprobe_kurzfassungen.tsv
    if not sample.exists() and len(ok) >= 30:
        # Titel ohne Hausnummer und Flurstück: der Branch `kurzfassungen` ist öffentlich (23.11.2026: die Stichprobe zum
        # Modellstand 2 und sechs ältere trugen Titel privater Baugrundstücke mit Hausnummer)
        m = maske.fuer_alle()
        titel = {p["reference"]: (m(p.get("name"), p["reference"]), p.get("web")) for p in papers.values()}
        pick = sorted(random.Random(20261020).sample(ok, 30), key=lambda r: r["drucksache"])
        with open(sample, "w", encoding="utf-8", newline="") as f:
            w = csv.writer(f, delimiter="\t", lineterminator="\n")
            w.writerow(["nr", "drucksache", "titel", "link", "kurzfassung (KI)", "urteil (zutreffend/teilweise/falsch)",
                        "anmerkung"])
            for i, r in enumerate(pick, 1):
                t, web = titel.get(r["drucksache"], ("", ""))
                w.writerow([i, r["drucksache"], t, web or "", r["kurzfassung"], "", ""])
        print(f"Stichprobe Kurzfassungen: 30 → {sample}")


def fuer_seite(verzeichnis=None):
    """Drucksache → Kurzfassung für den Export, nur wenn freigegeben (auch der Stand des Modells, mit dem sie entstand)."""
    if not FREIGEGEBEN:
        return {}
    # Hausnummern auch hier prüfen: die übrigen Prüfungen laufen nur beim Erzeugen (mit Schlüssel). Geprüft wird der
    # geglättete Text, der erscheint („Straße **12**“ wird erst durch das Glätten zu „Straße 12“).
    # `nachgebessert` nur bei gelungenem zweitem Versuch (sonst None; der Export lässt leere Angaben weg)
    return {r["drucksache"]: {"text": glaetten(r["kurzfassung"]), "modell": r["modell"], "erzeugt": r["erzeugt"],
                              "fassung": r.get("fassung", 1), "anweisung": r.get("anweisung"),
                              "nachgebessert": True if r.get("zweiter_versuch") == "gelungen" else None}
            for r in laden(verzeichnis).values()
            if r["kurzfassung"] and r.get("fassung", 1) == FASSUNG and not hausnummer(glaetten(r["kurzfassung"]))
            and r.get("modellstand", 1) in MODELLSTAND_FREIGEGEBEN
            and (NACHBESSERUNG_FREIGEGEBEN or r.get("zweiter_versuch") != "gelungen")}
