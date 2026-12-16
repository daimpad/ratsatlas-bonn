# Ratsgeschehen in Zahlen – Phase 0

Stand 16.12.2026 · Entscheidungen des Auftraggebers vom 16.12.2026:
- Grundlage ist Entwurf C: oben der Teil für Bürger:innen, darunter „Für Fachleute“.
- Fraktionen erscheinen als zugeklappte Tabelle.
- Die Seite heißt „Ratsgeschehen in Zahlen“, liegt unter `in-zahlen/` und steht im Menü „Themen“.

Diese Phase prüft nur; Produktionscode entsteht noch nicht. Die Zahlen stammen aus der Datenversion 2026.12.16 (`zaehlung.py`, `kennzahlen_phase0.tsv`). Die Stichprobe gegen die Quellen steht in `stichprobe.py` und `stichprobe_kennzahlen.tsv`.

## 1. Ergebnis in Kürze

- **Die Grundzahlen stimmen mit den Quellen überein.**
  - 25.715 Vorlagen, gleich der Gesamtzahl der OParl-API.
  - 20 Vorlagen der letzten 12 Monate: Art, Datum, Amt, Beratungen, Gremien und Orte der Stadt gleich der OParl-API (120 von 120 Feldern).
  - 10 Entscheidungen: Sitzungstag und Ergebnis wörtlich gleich OParl-Lite.
  - 6 kommende Sitzungen gleich der OParl-API.
  - Die aus dem Titel abgeleitete Fraktion passt bei 9 von 10 Anträgen und Anfragen. Ein Titel nennt keine Fraktion; die Vorlage steht zu Recht unter „ohne Angabe“. Diese Urteile stammen aus einer KI-Vorprüfung.
- **Eine Lücke betrifft die ganze Seite, nicht nur die neue Übersicht.**
  - 1.060 Beratungen in 875 Vorlagen, fast alle seit Juni 2026, haben einen Tagesordnungspunkt oder ein Ergebnis, aber keinen Sitzungstag.
  - Ursache: OParl-Lite nennt die Sitzung bei diesen Beratungen nur am Tagesordnungspunkt (`agendaItem.meeting`). Die Pipeline liest nur `consultation.meeting`.
  - Folgen:
    - In der Prozesslinie steht „Datum unklar“.
    - Die Zeitleiste nach Sitzungsdatum zeigt zu wenig.
    - In Zählungen nach Sitzungstag fehlen Entscheidungen der letzten Monate.
  - Vorschlag: zuerst eine eigene kleine Korrektur (Abfrage ergänzen, Rückfall im Aufbau der Datenbank).
- **Drei Angaben der Entwürfe sollten sich ändern:**
  - „entschieden“ zählt künftig nach Sitzungstag;
  - die Themen im oberen Teil kommen aus den Themenseiten;
  - die Ämter werden nur für Vorlagen der Verwaltung gezählt (Abschnitt 3).

## 2. Definitionen (wie die Karte)

| Begriff | Regel |
|---|---|
| 12 Monate | Datum der Vorlage nach dem Datenstand minus 365 Tage (`gebietszahlen.window_start`), wie Flächen und 3D |
| Vorgang, Folgevorlage | Folgevorlage = Vorlage mit übergeordneter Vorlage (`superordinatedPaper`, belegt); übrige = neue Vorgänge |
| Entscheidung | entscheidende Beratung mit abschließendem Ergebnis, ohne „vertagt“, „nicht abgestimmt“, „zurückgezogen“ (Regel des Stands „entschieden“), gezählt am Sitzungstag |
| Themen, Fraktionen, Einreichende | je Vorlage abgeleitet (`topics.py`, `actors.py`); eine Vorlage kann mehrfach zählen |
| Orte | wie die Karte; eine Vorlage kann in mehreren Gebieten liegen |

## 3. Befunde je Bereich

- **Vorlagen:** 4.011 in 12 Monaten, davon 2.057 neue Vorgänge und 1.954 Folgevorlagen. Die Folgevorlagen sind vor allem 1.117 Stellungnahmen der Verwaltung und 438 Änderungsanträge. Die Seite sollte beide Zahlen nennen.
- **Entscheidungen:**
  - Die Entwürfe zeigten 1.184 „entschieden“: Vorlagen aus 12 Monaten, die inzwischen entschieden sind. Diese Zahl hängt vom Alter der Vorlagen ab; 2026 sind noch 24 % offen oder in Beratung, frühere Jahre 9 bis 14 %.
  - Nach Sitzungstag gezählt sind es 1.093 Entscheidungen in 12 Monaten: 812 beschlossen oder angenommen, 175 abgelehnt, 91 erledigt, 15 zur Kenntnis genommen.
  - Bis zur Korrektur ist das zu wenig: 316 entscheidende Beratungen haben ein Ergebnis, aber keinen Tag.
  - Die Gruppen sind abgeleitet; die Tabelle nennt die Ergebnisse wörtlich.
- **Themen:**
  - Die allgemeine Zuordnung der Karte (zehn Themen, 649 Vorlagen ohne Thema, 1.074 mit mehreren) hat einen anderen Zuschnitt als die zehn Themenseiten.
  - Beispiele seit 01.11.2025:
    - „Kultur und Sport“ 403 gegenüber „Kunst und Kultur“ 179;
    - „Wirtschaft und Finanzen“ 687 gegenüber „Wirtschaft und Wissenschaft“ 210;
    - „Verkehr und Mobilität“ 1.143 gegenüber 1.209.
  - Vorschlag: Der obere Teil zeigt die Themenseiten (im Gespräch geprüft, je Balken ein Link, seit Beginn der Wahlperiode). Der Teil für Fachleute zeigt die allgemeine Zuordnung mit Hinweis.
- **Orte:**
  - 2.269 von 4.011 Vorlagen haben einen Ortsbezug: 172 „Ort belegt“, 1.705 „Ort erkannt“, 392 „Ort unklar“.
  - Die Zahlen je Stadtbezirk (Bonn 982, Beuel 630, Bad Godesberg 592, Hardtberg 259) summieren sich auf mehr Vorlagen, weil eine Vorlage in mehreren Gebieten liegen kann.
- **Einreichende:**
  - Verwaltung 2.267, Fraktionen und Gruppen 1.217, Einwohner:innen 281, ohne Angabe 246.
  - „ohne Angabe“ sind 156 nichtöffentliche Tagesordnungspunkte, 86 Anträge und Anfragen ohne Fraktion im Titel und 4 Dringlichkeitsentscheidungen einer Bezirksvertretung.
- **Fraktionen (Tabelle):**
  - Nur die laufende Wahlperiode, denn in der 11. Wahlperiode stand „Koalition“ als eigene Kategorie im Titel (544 Vorlagen) und die Zusammensetzung wechselt.
  - Spalten: gesamt, allein, gemeinsam mit anderen, davon in Bezirksvertretungen.
  - Gemeinsame Anträge zählen bei jeder Fraktion. Beispiele: SPD 249 (davon 194 gemeinsam), BSW 54 (alle gemeinsam).
  - 105 von 1.394 Vorlagen haben keine erkennbare Fraktion.
- **Ämter:**
  - Nur Vorlagen der Verwaltung, an der Spitze Stadtplanungsamt 424 und Bürgerdienste 236.
  - Anträge und Anfragen führt formal das Ratsbüro (1.279). Die Seite nennt das getrennt, sonst überdeckt es alles.
- **Abgleich mit der Karte:** Der Reiter „Zahlen zum gewählten Gebiet“ zeigt für ganz Bonn nur einen Hinweis. Die neue Seite schließt diese Lücke mit derselben Zählweise; der Hinweis kann auf sie verlinken.

## 4. Lizenz je CSV-Datei

| CSV | Grundlage | Lizenz |
|---|---|---|
| Vorlagen je Monat, Arten, Ämter, Gremien, Sitzungen, Einreichende, Fraktionen, Themen | OParl-API der Stadt, Ableitung Ratsatlas | CC0 1.0 |
| Entscheidungen, Stand der Verfahren | Ergebnisse und Sitzungstage aus OParl-Lite | CC BY 4.0, Namensnennung „OParl-Lite Bonn, machdenstaat“ |
| Stadtbezirke, Ortsteile, Verlässlichkeit der Orte | Ortsbezüge teils aus OpenStreetMap | ODbL 1.0, „© OpenStreetMap-Mitwirkende“; übrige CC0 1.0 |

Jede Datei nennt im Kopf Quelle, Lizenz, Datenstand und Datenversion.

## 5. Offene Entscheidungen vor Phase 1

1. Soll zuerst der Sitzungstag aus dem Tagesordnungspunkt korrigiert werden, als eigener Pull Request?
2. Sollen im oberen Teil die Themenseiten stehen statt der allgemeinen Zuordnung?
3. Soll die Fraktionstabelle zusätzlich die Sitze im Rat nennen (aus der Besetzung), ohne daraus ein Verhältnis zu bilden?
4. Zeiträume: Für den oberen Teil 12 Monate wie die Karte; Themenseiten und Fraktionen seit Beginn der Wahlperiode; die Zeitreihe seit 2019.

## Nachtrag 16.12.2026

Der Sitzungstag ist korrigiert (Entscheidung des Auftraggebers: vor Phase 1). Eine Beratung erhält die Sitzung ihres Tagesordnungspunkts, ohne Tagesordnungspunkt die der Beratung. Über alle 38.966 Beratungen nennen 1.060 ihre Sitzung nur am Tagesordnungspunkt; bei 617 nennen Beratung und Tagesordnungspunkt verschiedene Sitzungen desselben Gremiums, meist eine spätere (Fortsetzung oder nächste Sitzung), selten eine frühere mit dem Ergebnis „vertagt“. Dort fiel das Ergebnis am Tag des Tagesordnungspunkts.
