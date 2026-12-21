"""Datenbank gesperrt (Abruf im Hintergrund schreibt gerade): Klicks der Oberfläche dürfen weder hängen noch abstürzen."""
import gc
import sqlite3
import tempfile
import threading
import time
import unittest
from pathlib import Path

from vdmail.speicher import Speicher, schliessen_eigene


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


class Verbindungen(unittest.TestCase):
    """Der Fehler aus dem Alltag: ein Hintergrund-Thread endet mit offener Transaktion, die Verbindung lebt als Müll weiter und hält die Sperre."""
    def setUp(self):
        self.pfad = str(Path(tempfile.mkdtemp()) / "m.db")
        s = Speicher(self.pfad)
        s.db.execute("insert into konten(name, adresse) values ('T','t@example.org')")
        s.db.execute("insert into ordner(konto, name) values (1,'INBOX')")
        s.db.commit()
        s.schliessen()
        schliessen_eigene()

    def pruefen_frei(self):
        c = sqlite3.connect(self.pfad, timeout=0.3)
        try:
            c.execute("begin immediate")
            c.rollback()
            return True
        except sqlite3.OperationalError:
            return False
        finally:
            c.close()

    def test_thread_ende_gibt_die_sperre_frei(self):
        gehalten = []

        def arbeit(aufraeumen):
            s = Speicher(self.pfad)
            s.db.execute("update ordner set tief=5 where id=1")     # Transaktion bleibt offen
            gehalten.append(s)                                      # und die Verbindung lebt weiter (wie im Programm)
            if aufraeumen:
                schliessen_eigene()
        t = threading.Thread(target=arbeit, args=(False,))
        t.start(); t.join()
        self.assertFalse(self.pruefen_frei())                       # so war es: gesperrt, obwohl der Thread längst fertig ist
        gehalten[0].schliessen()
        schliessen_eigene()
        t = threading.Thread(target=arbeit, args=(True,))
        t.start(); t.join()
        self.assertTrue(self.pruefen_frei())                        # so ist es jetzt: Thread-Ende räumt auf

    def test_oberflaeche_laesst_nie_eine_transaktion_offen(self):
        gui = Speicher(self.pfad, timeout=0.3, autocommit=True)
        gui.db.execute("update ordner set tief=7 where id=1")      # kein commit nötig
        self.assertFalse(gui.db.in_transaction)
        self.assertTrue(self.pruefen_frei())
        gui.schliessen()

    def test_tief_setzen_committet_selbst(self):
        s = Speicher(self.pfad)
        s.tief_setzen(1, 3)
        self.assertFalse(s.db.in_transaction)
        s.schliessen()


if __name__ == "__main__":
    unittest.main()
