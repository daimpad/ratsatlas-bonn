# Ratsgeschehen in Zahlen – Phase 1

Stand 16.12.2026 · Seite `in-zahlen/` · Modul `pipeline/inzahlen.py` (Schritt `seo`)

## Entscheidungen des Auftraggebers (16.12.2026)

- Themen im oberen Teil aus den zehn Themenseiten; die allgemeine Zuordnung der Karte nur bei „Für Fachleute“.
- Fraktionstabelle ohne Sitze im Rat (die Zählung schließt die Bezirksvertretungen ein).
- Zeiträume: oben 12 Monate wie die Karte; Themenseiten und Fraktionen seit Beginn der Wahlperiode; Zeitreihe seit 2019.
- Abnahme mit Bildschirmfotos bei 1440 und 390 px vor dem Zusammenführen.

## Umsetzung

| Teil | Inhalt | Zeitraum | CSV, Lizenz |
|---|---|---|---|
| Kacheln | Sitzungen, Vorlagen (davon neue Vorgänge), Entscheidungen | 8 Wochen / 12 Monate | `sitzungen`, `vorlagen` CC0; `entscheidungen` CC BY 4.0 |
| Nächste Sitzungen | vier nächste mit berechneter Frist | 8 Wochen | `sitzungen` CC0 |
| Worüber beraten wird | Vorlagen je Themenseite, verlinkt | seit Beginn der Wahlperiode | `themenseiten` CC0 |
| Wo in Bonn | Stadtbezirke, fünf Ortsteile, verlinkt | 12 Monate | `gebiete` ODbL/CC0 |
| Wer Themen einbringt | Verwaltung, Fraktionen, Einwohner:innen, ohne Angabe | 12 Monate | `einreichende` CC0 |
| Für Fachleute | Vorlagen je Monat; Entscheidungen nach Ergebnis, Gremium und Wortlaut; Arten; Ämter (nur Verwaltung, Ratsbüro getrennt); Gremien; Fraktionen (Tabelle); allgemeine Themen; Orte | 12 Monate, Wahlperiode, seit 2019 | je Karte, dazu `alle.csv` |

- Jede CSV-Datei: lange Form (`kennzahl,kategorie,merkmal,wert,von,bis`), Kopfzeilen mit `#` für Titel, Quelle, Lizenz, Datenstand und Zitierhinweis (mit Datenversion nur, wenn sie zum Datenstand gehört).
- Karten „Für Fachleute“ sind `<details>`: breit offen, auf dem Telefon von `site/inzahlen.js` eingeklappt; ohne Skript offen. Ein Sprung per Anker öffnet die Karte.
- Eingebunden: Kachel im Menü „Themen“, Fuß der statischen Seiten, `llms.txt`, Sitemap, „Was ist neu?“, Verweis im Reiter „Zahlen“ bei ganz Bonn, `.csv` in `deploy/htaccess`, Prüfung in `live.yml`.

## Prüfung

- `tests/test_inzahlen.py`: Fenster, Entscheidungen am Sitzungstag ohne Schleife und Rückzug, Fraktionen nur in der Wahlperiode, Ämter, Einreichende, Orte, CSV-Kopf, stabile Ausgabe.
- `tests/browser/inzahlen.test.mjs`: axe (WCAG 2.1 A und AA) bei 1440 und 390 px ohne Verstöße, kein Querscrollen, eingeklappt auf dem Telefon, Anker öffnet, CSV erreichbar, keine Verstöße gegen die CSP.
- Zahlen mit dem Datenpaket vom 16.12.2026 gleich Phase 0 (z. B. 4.011 Vorlagen, 1.093 Entscheidungen: 812 / 175 / 91 / 15). Die Zahl der Entscheidungen ohne Sitzungstag sinkt mit dem ersten Lauf nach der Korrektur vom 16.12.2026; die Seite nennt den Rest.
