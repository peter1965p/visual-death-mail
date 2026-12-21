"""Datenbank gesperrt (Abruf im Hintergrund schreibt gerade): Klicks der Oberfläche dürfen weder hängen noch abstürzen."""
import tempfile
import time
import unittest
from pathlib import Path

from vdmail.speicher import Speicher


class Sperre(unittest.TestCase):
    def setUp(self):
        self.pfad = str(Path(tempfile.mkdtemp()) / "m.db")
        self.gui = Speicher(self.pfad, timeout=0.3)
        self.gui.db.execute("insert into konten(name, adresse) values ('T','t@example.org')")
        self.gui.db.execute("insert into ordner(konto, name) values (1,'INBOX')")
        self.gui.db.execute("insert into nachrichten(konto, ordner, uid, betreff, text) values (1,1,1,'x','y')")
        self.gui.db.commit()
        self.hintergrund = Speicher(self.pfad)  # eigene Verbindung wie der Abruf-Thread

    def test_gelesen_setzen_waehrend_der_abruf_schreibt(self):
        self.hintergrund.db.execute("begin immediate")           # Abruf hält die Schreibsperre
        t0 = time.time()
        ok = self.gui.lesen_setzen(1, True)
        self.assertFalse(ok)                                    # übersprungen, aber keine Ausnahme
        self.assertLess(time.time() - t0, 2)                    # und kein 30-Sekunden-Einfrieren
        self.assertFalse(self.gui.markieren(1, True))
        self.hintergrund.db.commit()
        self.assertTrue(self.gui.lesen_setzen(1, True))         # danach geht es wieder
        self.assertEqual(self.gui.nachricht(1)["gelesen"], 1)

    def test_normales_setzen_klappt(self):
        self.assertTrue(self.gui.lesen_setzen(1, True))
        self.assertTrue(self.gui.markieren(1, True))
        self.assertEqual(self.gui.nachricht(1)["markiert"], 1)


if __name__ == "__main__":
    unittest.main()
