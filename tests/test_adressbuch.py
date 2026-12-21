"""Adressbuch: speichern, suchen, aus Mails und vCard übernehmen, Vorschläge."""
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from vdmail.speicher import Speicher  # noqa: E402


def neu():
    return Speicher(os.path.join(tempfile.mkdtemp(), "m.db"))


class Adressbuch(unittest.TestCase):
    def test_speichern_aendern_loeschen(self):
        a = neu().adressbuch
        kid = a.speichern({"name": " Anna  Beispiel ", "adresse": "Anna@Beispiel.DE", "telefon": "0151 123"})
        k = a.liste()[0]
        self.assertEqual((k["name"], k["adresse"], k["telefon"]), ("Anna  Beispiel".replace("  ", " "), "anna@beispiel.de", "0151 123"))
        a.speichern({"name": "Anna B.", "adresse": "anna@beispiel.de", "firma": "Firma"}, kid)
        self.assertEqual(a.liste()[0]["firma"], "Firma")
        a.loeschen(kid)
        self.assertEqual(a.liste(), [])

    def test_ungueltig_und_doppelt(self):
        a = neu().adressbuch
        for schlecht in ("", "ohne-at", "a@b", "a b@c.de", "a@b.de, c@d.de", "a@b.de>"):
            with self.assertRaises(ValueError):
                a.speichern({"adresse": schlecht})
        a.speichern({"adresse": "x@y.de"})
        with self.assertRaisesRegex(ValueError, "schon"):
            a.speichern({"adresse": "X@Y.de"})

    def test_zeilenumbruch_in_name_wird_geglaettet(self):
        a = neu().adressbuch
        a.speichern({"name": "Anna\r\nBcc: boese@x.de", "adresse": "a@b.de"})
        self.assertNotIn("\n", a.liste()[0]["name"])
        self.assertNotIn("\n", a.vorschlaege()[0])

    def test_suche(self):
        a = neu().adressbuch
        a.speichern({"name": "Anna", "adresse": "anna@x.de", "firma": "Tischlerei"})
        a.speichern({"name": "Bert", "adresse": "bert@y.de"})
        self.assertEqual([k["name"] for k in a.liste("tischl")], ["Anna"])
        self.assertEqual([k["name"] for k in a.liste("@y.de")], ["Bert"])
        self.assertEqual(len(a.liste("")), 2)

    def test_aus_mails_nur_menschen_mit_mehrfacher_post(self):
        s = neu()
        kid = s.konto_anlegen("T", "t@example.org")
        oid = s.ordner_id(kid, "INBOX")
        zeilen = [("Anna", "anna@x.de")] * 3 + [("Shop", "noreply@shop.de")] * 5 + [("Bert", "bert@y.de")] + [("News", "newsletter@z.de")] * 4
        for i, (n, adr) in enumerate(zeilen):
            s.db.execute("insert into nachrichten(konto, ordner, uid, von, von_adresse, an, betreff, datum, gelesen, text) values (?,?,?,?,?,'','x',1,1,'')", (kid, oid, i + 1, n, adr))
        s.db.commit()
        self.assertEqual(s.adressbuch.aus_mails_uebernehmen(), 1)
        self.assertEqual(s.adressbuch.liste()[0]["adresse"], "anna@x.de")
        self.assertEqual(s.adressbuch.aus_mails_uebernehmen(), 0)      # nochmal: nichts doppelt

    def test_vcard(self):
        a = neu().adressbuch
        n = a.aus_vcard("BEGIN:VCARD\r\nVERSION:3.0\r\nFN:Cora Muster\r\nEMAIL;TYPE=INTERNET:cora@x.de\r\nTEL;TYPE=CELL:0170 99\r\nORG:Muster GmbH;\r\nEND:VCARD\r\n"
                        "BEGIN:VCARD\r\nFN:Ohne Mail\r\nEND:VCARD\r\nBEGIN:VCARD\r\nN:Dorn;Dirk;;;\r\nEMAIL:dirk@x.de\r\nEND:VCARD\r\n")
        self.assertEqual(n, 2)
        k = {x["adresse"]: x for x in a.liste()}
        self.assertEqual((k["cora@x.de"]["name"], k["cora@x.de"]["telefon"], k["cora@x.de"]["firma"]), ("Cora Muster", "0170 99", "Muster GmbH"))
        self.assertEqual(k["dirk@x.de"]["name"], "Dirk Dorn")

    def test_vorschlaege_nehmen_kontakte_zuerst(self):
        s = neu()
        kid = s.konto_anlegen("T", "t@example.org")
        oid = s.ordner_id(kid, "INBOX")
        for i, (n, adr) in enumerate([("Zed", "zed@x.de"), ("Anna", "anna@x.de")]):
            s.db.execute("insert into nachrichten(konto, ordner, uid, von, von_adresse, an, betreff, datum, gelesen, text) values (?,?,?,?,?,'','x',1,1,'')", (kid, oid, i + 1, n, adr))
        s.db.commit()
        s.adressbuch.speichern({"name": "Anna Beispiel", "adresse": "anna@x.de"})
        self.assertEqual(s.adressen(), ["Anna Beispiel <anna@x.de>", "Zed <zed@x.de>"])


if __name__ == "__main__":
    unittest.main()
