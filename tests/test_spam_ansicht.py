import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from vdmail import spam_ansicht
from vdmail.speicher import Speicher


class Durchsehen(unittest.TestCase):
    def test_verdaechtiges_vorausgewaehlt_und_nur_angehaktes_wandert(self):
        with tempfile.TemporaryDirectory() as d:
            s = Speicher(Path(d) / "m.db")
            k = s.konto_anlegen("Ich", "peter@example.org")
            inbox = s.ordner_id(k, "INBOX")
            s.ordner_id(k, "Spam")
            basis = dict(an="peter@example.org", betreff="Hallo", text="Hallo Peter", anhaenge=[], datum=int(time.time()))
            s.speichern(k, inbox, 1, dict(basis, msgid="a", von="Haut-Report", von_adresse="support@msn.com"))
            s.speichern(k, inbox, 2, dict(basis, msgid="b", von="Anna Muster", von_adresse="anna@firma.de"))
            zeilen = spam_ansicht.kandidaten(s)
            self.assertEqual([(z["von"], z["haken"]) for z in zeilen], [("Haut-Report", True)])
            self.assertEqual(len(spam_ansicht.kandidaten(s, alle=True)), 2)
            geschoben = []
            with mock.patch.object(spam_ansicht.abruf, "verschieben", lambda imap, q, uid, ziel: geschoben.append((uid, ziel))):
                weg, probleme = spam_ansicht.wegraeumen(s, [zeilen[0]["id"]], lambda konto: mock.Mock())
            self.assertEqual((weg, probleme, geschoben), (1, [], [(1, "Spam")]))
            self.assertEqual(spam_ansicht.kandidaten(s), [])
            s.schliessen()


if __name__ == "__main__":
    unittest.main()
