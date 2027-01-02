"""Empfängerfeld: Vorschläge erscheinen beim Tippen und lassen sich übernehmen (bis 0.20.0 stürzte das Programm dabei ab)."""
import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PyQt6.QtCore import Qt
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication

from vdmail.oberflaeche import NeueMail

app = QApplication.instance() or QApplication([])
ADRESSEN = ["anna@example.org", "anton@example.org", "berta@example.org"]


class Vorschlaege(unittest.TestCase):
    def setUp(self):
        self.d = NeueMail(None, adressen=ADRESSEN)
        self.d.show()
        QTest.qWaitForWindowExposed(self.d)
        self.d.an.setFocus()

    def tearDown(self):
        self.d.an.c.popup().hide()
        self.d.hide()

    def tippen(self, text):
        for z in text:
            QTest.keyClicks(QApplication.activePopupWidget() or self.d.an, z)
            app.processEvents()

    def test_tippen_zeigt_vorschlaege(self):
        self.tippen("ann")
        self.assertEqual(self.d.an.text(), "ann")
        self.assertTrue(self.d.an.c.popup().isVisible())
        self.assertEqual(self.d.an.c.completionCount(), 1)

    def test_auswahl_und_zweiter_empfaenger(self):
        for teil in ("ann", "ber"):
            self.tippen(teil)
            p = self.d.an.c.popup()
            self.assertTrue(p.isVisible())
            QTest.keyClick(p, Qt.Key.Key_Down)
            QTest.keyClick(p, Qt.Key.Key_Return)
            app.processEvents()
        self.assertEqual(self.d.an.text(), "anna@example.org, berta@example.org, ")
        self.assertTrue(self.d.isVisible())

    def test_ohne_treffer_und_loeschen(self):
        self.tippen("anx")
        self.assertFalse(self.d.an.c.popup().isVisible())
        for _ in range(3):
            QTest.keyClick(self.d.an, Qt.Key.Key_Backspace)
        self.assertEqual(self.d.an.text(), "")

    def test_cc_und_bcc(self):
        self.d.cc_zeigen()
        for feld in (self.d.cc, self.d.bcc):
            feld.setFocus()
            for z in "ant":
                QTest.keyClicks(QApplication.activePopupWidget() or feld, z)
            self.assertTrue(feld.c.popup().isVisible())
            feld.c.popup().hide()


if __name__ == "__main__":
    unittest.main()
