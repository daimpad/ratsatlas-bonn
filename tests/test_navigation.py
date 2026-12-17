"""Hauptleiste (Entscheidung 13.11.2026, vereinfacht 17.12.2026 nach Vorschlag B): Fenster und Menüs getrennt,
das Menü „Themen“ nennt genau die veröffentlichten Themenseiten, Zeichen für Seite, andere Website und Download."""
import re
import unittest
from pathlib import Path

from pipeline.themenseiten import ALLE

INDEX = Path(__file__).resolve().parent.parent / "site" / "index.html"


def abschnitt(html, ident):
    m = re.search(rf'<section class="mega glass[^"]*" id="{ident}".*?</section>', html, re.S)
    return m.group(0) if m else None


class Navigation(unittest.TestCase):
    def setUp(self):
        self.html = INDEX.read_text(encoding="utf-8")
        self.menu = abschnitt(self.html, "mega-themen")
        self.assertIsNotNone(self.menu)

    def test_themenseiten_vollstaendig_und_in_reihenfolge(self):
        links = re.findall(r'<li><a href="(thema/[^"]+)">.*?</svg>([^<]+)</a></li>', self.menu)
        self.assertEqual(links, [(t.pfad, t.titel) for t in ALLE])

    def test_fenster_und_menues(self):
        """„Wer entscheidet“ und „Mitmachen“ öffnen ein Fenster, „Themen“ und „Über“ sind Menüs mit Seiten."""
        self.assertEqual(re.findall(r'class="menu-btn" data-mega="([^"]+)"', self.html), ["mega-themen", "mega-ueber"])
        self.assertEqual(re.findall(r'class="menu-btn" data-panel="([^"]+)"', self.html), ["panel-prozesse", "panel-mitmachen"])
        for alt in ("mega-auswertung", "mega-daten", "mega-verstehen", "mega-entscheiden", "mega-mitmachen",
                    'id="panel-auswertung"', 'id="panel-termine"', 'data-panel="panel-detail"'):
            self.assertNotIn(alt, self.html)

    def test_mitmachen_reiter(self):
        self.assertEqual(re.findall(r'data-mm="([^"]+)"', self.html), ["sitzungen", "wege", "feeds"])
        for ident in ("termine", "mm-wege", "mm-feeds", "bt-body", "cta-feed"):
            self.assertIn(f'id="{ident}"', self.html)

    def test_zeichen_in_den_menues(self):
        """Externe Links tragen ↗ (ziel-extern, neuer Tab), Downloads ⤓ mit Format, Seiten → (ziel-seite)."""
        for ident in ("mega-themen", "mega-ueber"):
            teil = abschnitt(self.html, ident)
            for tag in re.findall(r"<a [^>]*>", teil):
                href = re.search(r'href="([^"]+)"', tag).group(1)
                if href.startswith("http"):
                    self.assertIn("ziel-extern", tag)
                    self.assertIn('target="_blank"', tag)
                elif " download" in tag:
                    self.assertIn("ziel-download", tag)
                    self.assertRegex(tag, r'data-format="[^"]+"')
        self.assertIn("mega-zeichen", abschnitt(self.html, "mega-ueber"))

    def test_rat_im_video(self):
        """Seite „Rat im Video“ (24.11.2026): seit 17.12.2026 unter „Auswertungen“ im Menü „Themen“."""
        self.assertIn('href="rat-im-video/"', self.menu)
        self.assertIn('href="https://bonn.biz/ratstranskripte"', self.html)


if __name__ == "__main__":
    unittest.main()
