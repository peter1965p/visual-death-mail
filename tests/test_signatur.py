"""Signaturen pro Konto: Text-Hilfen, Speicher, Einstellungsdialog und Verfassen-Fenster (ohne Bildschirm)."""
import os
import sys
import tempfile
import unittest

os.environ["QT_QPA_PLATFORM"] = "offscreen"
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from PyQt6.QtWidgets import QApplication  # noqa: E402

from vdmail import signatur  # noqa: E402
from vdmail.oberflaeche import NeueMail, SignaturDialog  # noqa: E402
from vdmail.speicher import Speicher  # noqa: E402

app = QApplication.instance() or QApplication([])


def speicher_mit_konten():
    s = Speicher(os.path.join(tempfile.mkdtemp(), "m.db"))
    a = s.konto_einrichten("Privat", "peter@privat.example", "peter", "imap.privat.example", "smtp.privat.example")
    b = s.konto_einrichten("Firma", "peter@firma.example", "peter", "imap.firma.example", "smtp.firma.example")
    return s, a, b


class Hilfen(unittest.TestCase):
    def test_block_und_trenner(self):
        self.assertEqual(signatur.block("Peter\nFirma"), "\n\n-- \nPeter\nFirma")
        self.assertEqual(signatur.block("  \n\n"), "")

    def test_sauber(self):
        self.assertEqual(signatur.sauber("Peter  \r\nFirma\r\n\r\n"), "Peter\nFirma")
        self.assertEqual(len(signatur.sauber("x" * 5000)), signatur.MAX_LAENGE)

    def test_einsetzen_bei_neuer_mail_und_bei_antwort(self):
        self.assertEqual(signatur.einsetzen("", "Peter"), "\n\n-- \nPeter")
        antwort = "\n\nMax schrieb:\n> Hallo"
        r = signatur.einsetzen(antwort, "Peter")
        self.assertTrue(r.startswith("\n\n-- \nPeter\n\nMax schrieb:"))      # Signatur steht über dem Zitat
        self.assertEqual(signatur.einsetzen(antwort, ""), antwort)           # ohne Signatur bleibt alles wie vorher

    def test_tauschen(self):
        t = signatur.einsetzen("Hallo Max\n", "Peter privat")
        neu, ok = signatur.tauschen(t, "Peter privat", "Peter Päffgen\nPäffgen IT")
        self.assertTrue(ok)
        self.assertIn("Päffgen IT", neu)
        self.assertNotIn("privat", neu)
        self.assertIn("Hallo Max", neu)
        # von Hand geändert oder gelöscht: nichts anfassen
        self.assertEqual(signatur.tauschen("Hallo\n-- \nAnders", "Peter privat", "X"), ("Hallo\n-- \nAnders", False))


class Speichern(unittest.TestCase):
    def test_jedes_konto_hat_seine_eigene(self):
        s, a, b = speicher_mit_konten()
        s.signatur_setzen(a, "Gruß privat  \n")
        s.signatur_setzen(b, "Gruß Firma")
        sig = {k["adresse"]: k["signatur"] for k in s.konten()}
        self.assertEqual(sig, {"peter@privat.example": "Gruß privat", "peter@firma.example": "Gruß Firma"})

    def test_neue_spalte_in_alter_datenbank(self):
        pfad = os.path.join(tempfile.mkdtemp(), "alt.db")
        import sqlite3
        db = sqlite3.connect(pfad)
        db.execute("create table konten (id integer primary key, name text not null, adresse text not null unique, art text not null default 'imap')")
        db.execute("insert into konten(name, adresse) values ('A','a@x.example')")
        db.commit()
        db.close()
        s = Speicher(pfad)
        self.assertEqual(s.konten()[0]["signatur"], "")


class Dialoge(unittest.TestCase):
    def test_signaturdialog_speichert_pro_konto(self):
        s, a, b = speicher_mit_konten()
        d = SignaturDialog(None, s)
        d.show()
        self.assertEqual(d.liste.count(), 2)
        zeile = {d.liste.item(i).text().strip(" ✓"): i for i in range(d.liste.count())}   # Reihenfolge: nach Name
        d.liste.setCurrentRow(zeile["peter@privat.example"])
        d.text.setPlainText("Privat-Gruß")
        d.liste.setCurrentRow(zeile["peter@firma.example"])      # Wechsel speichert das erste still
        self.assertEqual(d.text.toPlainText(), "")
        d.text.setPlainText("Firmen-Gruß")
        d.fertig()
        sig = {k["adresse"]: k["signatur"] for k in s.konten()}
        self.assertEqual(sig["peter@privat.example"], "Privat-Gruß")
        self.assertEqual(sig["peter@firma.example"], "Firmen-Gruß")

    def test_neue_mail_hat_die_signatur_des_absenders_und_tauscht_beim_wechsel(self):
        s, a, b = speicher_mit_konten()
        s.signatur_setzen(a, "Privat-Gruß")
        s.signatur_setzen(b, "Firmen-Gruß")
        konten = s.konten()
        privat = next(k for k in konten if k["id"] == a)
        n = NeueMail(None, demo=False, konto=privat, absender=konten)
        self.assertEqual(n.von.count(), 2)
        self.assertTrue(n.text.toPlainText().endswith("-- \nPrivat-Gruß"))
        self.assertEqual(n.text.textCursor().position(), 0)         # Cursor oben
        n.text.insertPlainText("Hallo Max")
        n.von.setCurrentIndex(n.von.findText("peter@firma.example"))
        t = n.text.toPlainText()
        self.assertIn("Firmen-Gruß", t)
        self.assertNotIn("Privat-Gruß", t)
        self.assertTrue(t.startswith("Hallo Max"))
        self.assertEqual(n.konto["adresse"], "peter@firma.example")  # gesendet wird vom gewählten Konto

    def test_wechsel_auf_konto_ohne_signatur_und_zurueck(self):
        s, a, b = speicher_mit_konten()
        s.signatur_setzen(a, "Privat-Gruß")
        konten = s.konten()
        n = NeueMail(None, demo=False, konto=next(k for k in konten if k["id"] == b), absender=konten)
        self.assertNotIn("-- ", n.text.toPlainText())                # Firma hat keine
        n.von.setCurrentIndex(n.von.findText("peter@privat.example"))
        self.assertIn("Privat-Gruß", n.text.toPlainText())           # wird an der Cursorstelle eingesetzt
        n.von.setCurrentIndex(n.von.findText("peter@firma.example"))
        self.assertNotIn("Privat-Gruß", n.text.toPlainText())

    def test_antwort_zeigt_signatur_ueber_dem_zitat(self):
        s, a, b = speicher_mit_konten()
        s.signatur_setzen(a, "Privat-Gruß")
        konten = s.konten()
        n = NeueMail(None, "max@x.example", "Re: Hallo", "\n\nMax schrieb:\n> Hi", demo=False,
                     konto=next(k for k in konten if k["id"] == a), absender=konten)
        t = n.text.toPlainText()
        self.assertLess(t.index("Privat-Gruß"), t.index("Max schrieb"))

    def test_ein_konto_zeigt_keine_absenderwahl(self):
        s = Speicher(os.path.join(tempfile.mkdtemp(), "m.db"))
        a = s.konto_einrichten("Nur", "nur@x.example", "n", "imap.x.example", "smtp.x.example")
        n = NeueMail(None, demo=False, konto=s.konten()[0], absender=s.konten())
        n.show()
        self.assertFalse(n.von.isVisible())


if __name__ == "__main__":
    unittest.main()
