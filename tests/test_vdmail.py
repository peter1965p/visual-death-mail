import os
import sys
import time
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from vdmail import abruf, demo, ki, mailleser, schluessel  # noqa: E402
from vdmail.speicher import Speicher, suchausdruck  # noqa: E402

HTML_MAIL = (b"From: =?utf-8?q?Max_M=C3=BCller?= <max@beispiel.example>\r\nTo: peter@beispiel.example\r\nSubject: =?utf-8?q?Gr=C3=BC=C3=9Fe?=\r\n"
             b"Date: Tue, 01 Dec 2026 10:00:00 +0100\r\nMessage-ID: <a@b>\r\nMIME-Version: 1.0\r\nContent-Type: text/html; charset=utf-8\r\n\r\n"
             b"<html><head><style>p{color:red}</style></head><body><script>alert(1)</script><p>Hallo <b>Welt</b></p><ul><li>eins</li><li>zwei</li></ul>"
             b"<a href=\"https://beispiel.example/x\">Link</a><img src=\"https://track.example/o/p.gif\" width=\"1\" height=\"1\"></body></html>")


class Leser(unittest.TestCase):
    def test_kopfzeilen_und_html_ohne_skripte(self):
        m = mailleser.lesen(HTML_MAIL)
        self.assertEqual((m["von"], m["von_adresse"], m["betreff"]), ("Max Müller", "max@beispiel.example", "Grüße"))
        self.assertIn("Hallo Welt", m["text"])
        self.assertIn("• eins", m["text"])
        self.assertIn("(https://beispiel.example/x)", m["text"])
        self.assertNotIn("alert", m["text"])
        self.assertNotIn("color:red", m["text"])
        self.assertTrue(m["datum"] and m["tracker"])

    def test_tracking_pixel_nur_bei_fernladung(self):
        text, tr = mailleser.html_zu_text('<p>Hi</p><img src="cid:logo" width="1" height="1">')
        self.assertFalse(tr)
        self.assertTrue(mailleser.html_zu_text('<img src="https://x.example/open.gif">')[1])
        self.assertTrue(mailleser.html_zu_text('<img src="https://x.example/a.png" style="display:none">')[1])

    def test_kaputte_mail_stuerzt_nie(self):
        m = mailleser.lesen(b"Subject: nur ein Kopf\r\n\r\n")
        self.assertEqual(m["betreff"], "nur ein Kopf")
        self.assertEqual(mailleser.lesen(b"\xff\xfe garbage")["betreff"], "(ohne Betreff)")

    def test_antwort(self):
        s = Speicher(":memory:")
        k = s.konto_anlegen("a", "a@b.de")
        nid = s.speichern(k, s.ordner_id(k, "INBOX"), 1, mailleser.lesen(HTML_MAIL))
        e = mailleser.antwort_entwurf(s.nachricht(nid))
        self.assertEqual((e["an"], e["betreff"]), ("max@beispiel.example", "Re: Grüße"))
        self.assertTrue(e["text"].lstrip().startswith("Max Müller schrieb:"))


class SpeicherTests(unittest.TestCase):
    def setUp(self):
        self.s = Speicher(":memory:")
        self.k = demo.fuellen(self.s, 120)

    def test_ordner_und_zaehler(self):
        namen = {o["name"]: o for o in self.s.ordner_liste(self.k)}
        self.assertEqual(set(namen), {"INBOX", "Rechnungen", "Gesendet"})
        self.assertEqual(self.s.ordner_liste(self.k)[0]["name"], "INBOX")

    def test_suche_schnell_und_ohne_einschleusung(self):
        t = time.perf_counter()
        r = self.s.suchen("rechnung")
        self.assertTrue(r and time.perf_counter() - t < 0.2)
        for boese in ('"', "a OR b", "x* NEAR(y)", "'; drop table nachrichten;--", "AND", "()", ""):
            self.s.suchen(boese)  # darf nie eine Ausnahme werfen
        self.assertEqual(self.s.db.execute("select count(*) from nachrichten").fetchone()[0], 120 + 30)

    def test_suchausdruck(self):
        self.assertEqual(suchausdruck("Rechnung 84"), '"Rechnung"* "84"*')
        self.assertEqual(suchausdruck('a" OR "b'), '"a"* "OR"* "b"*')
        self.assertEqual(suchausdruck("---"), "")

    def test_dubletten_und_gelesen(self):
        o = self.s.ordner_id(self.k, "INBOX")
        vorhanden = self.s.db.execute("select uid from nachrichten where ordner=? limit 1", (o,)).fetchone()[0]
        self.assertIsNone(self.s.speichern(self.k, o, vorhanden, {"betreff": "doppelt"}))
        nid = self.s.nachrichten(o)[0]["id"]
        self.s.lesen_setzen(nid, False)
        self.assertEqual(self.s.nachricht(nid)["gelesen"], 0)

    def test_konto_nachruestung(self):
        s = Speicher(":memory:")
        kid = s.konto_einrichten("N", "n@b.de", "n@b.de", "imap.b.de", "smtp.b.de")
        z = s.db.execute("select * from konten where id=?", (kid,)).fetchone()
        self.assertEqual((z["imap_server"], z["imap_port"], z["smtp_port"]), ("imap.b.de", 993, 465))


class FalschesImap:
    """Zwei Mails auf dem Server; merkt sich, was angefordert wurde."""
    def __init__(self, mails):
        self.mails, self.abgerufen = mails, []

    def select(self, name, readonly=False):
        return "OK", [b"2"]

    def list(self):
        return "OK", [b'(\\HasNoChildren) "/" "INBOX"', b'(\\Noselect) "/" "[Gmail]"', b'(\\HasNoChildren) "/" "Gesendet"']

    def uid(self, befehl, *a):
        if befehl == "SEARCH":
            return "OK", [b" ".join(str(u).encode() for u in self.mails)]
        uid = int(a[0])
        self.abgerufen.append(uid)
        return "OK", [(b"1 (UID %d FLAGS (\\Seen) BODY[] {10}" % uid, self.mails[uid]), b")"]


class AbrufTests(unittest.TestCase):
    def test_umlaute_in_ordnernamen(self):
        self.assertEqual(abruf.utf7_dekodieren("Entw&APw-rfe"), "Entwürfe")
        self.assertEqual(abruf.utf7_dekodieren("A &- B"), "A & B")
        self.assertEqual(abruf.utf7_dekodieren("[Gmail]/Gesendet"), "[Gmail]/Gesendet")

    def test_ordnerliste_ohne_noselect(self):
        self.assertEqual(abruf.ordner_namen(FalschesImap({})), ["INBOX", "Gesendet"])

    def test_nur_neue_mails_werden_geholt(self):
        s = Speicher(":memory:")
        k = s.konto_anlegen("a", "a@b.de")
        o = s.ordner_id(k, "INBOX")
        imap = FalschesImap({1: HTML_MAIL, 2: HTML_MAIL.replace(b"<a@b>", b"<c@d>")})
        self.assertEqual(abruf.neue_holen(imap, s, k, "INBOX", o), 2)
        self.assertEqual(s.hoechste_uid(o), 2)
        self.assertEqual(s.nachrichten(o)[0]["gelesen"], 1)  # \Seen vom Server übernommen
        imap2 = FalschesImap({1: HTML_MAIL, 2: HTML_MAIL, 3: HTML_MAIL.replace(b"<a@b>", b"<e@f>")})
        self.assertEqual(abruf.neue_holen(imap2, s, k, "INBOX", o), 1)
        self.assertEqual(imap2.abgerufen, [3])

    def test_senden_lehnt_einschleusung_ab(self):
        with self.assertRaises(ValueError):
            abruf.nachricht_bauen("a@b.de", "x@y.de\r\nBcc: boese@z.de", "Hi", "Text")
        m = abruf.nachricht_bauen("a@b.de", "x@y.de", "Hi", "Text", "<id@x>")
        self.assertEqual((m["To"], m["In-Reply-To"]), ("x@y.de", "<id@x>"))


class KiTests(unittest.TestCase):
    def test_uebersicht_ueber_abo_und_rueckfall(self):
        s = Speicher(":memory:")
        demo.fuellen(s, 60)
        text, quelle = ki.tagesuebersicht(s, fn=lambda p: "FAKE " + str(len(p) > 100))
        self.assertEqual((text, quelle), ("FAKE True", "KI"))

        class R:
            returncode, stdout, stderr = 1, "", "nicht angemeldet"
        text, quelle = ki.tagesuebersicht(s, run=None) if False else (None, None)
        alt = ki.claude_code
        try:
            ki.claude_code = lambda p: (_ for _ in ()).throw(RuntimeError("offline"))
            text, quelle = ki.tagesuebersicht(s)
        finally:
            ki.claude_code = alt
        self.assertEqual(quelle, "ohne KI")
        self.assertIn("KI nicht erreichbar: offline", text)

    def test_claude_code_ruft_ohne_schluessel_auf(self):
        gesehen = {}

        def lauf(args, **kw):
            gesehen.update(args=args, **kw)

            class R:
                returncode, stdout, stderr = 0, "ok\n", ""
            return R()
        self.assertEqual(ki.claude_code("Frage", run=lauf), "ok")
        self.assertEqual(gesehen["args"][:2], ["claude", "-p"])
        self.assertNotIn("api", " ".join(gesehen["args"]).lower())


class SchluesselTests(unittest.TestCase):
    def test_kennwort_geht_nur_ueber_stdin(self):
        gesehen = []

        def lauf(args, input=None, **kw):
            gesehen.append((args, input))

            class R:
                returncode, stdout = 0, "geheim\n"
            return R()
        schluessel.speichern("a@b.de", "geheim", run=lauf)
        self.assertEqual(gesehen[0][1], "geheim")
        self.assertNotIn("geheim", " ".join(gesehen[0][0]))
        self.assertEqual(schluessel.holen("a@b.de", run=lauf), "geheim\n")


if __name__ == "__main__":
    unittest.main()
