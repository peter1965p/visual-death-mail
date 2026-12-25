import json
import os
import sys
import threading
import time
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from vdmail import abruf, demo, google, ki, mailleser, schluessel  # noqa: E402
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
    """Mails auf dem Server; merkt sich, welche Anfragen kamen."""
    def __init__(self, mails):
        self.mails, self.anfragen = mails, []

    def select(self, name, readonly=False):
        return "OK", [b"2"]

    def list(self):
        return "OK", [b'(\\HasNoChildren) "/" "INBOX"', b'(\\Noselect) "/" "[Gmail]"', b'(\\HasNoChildren) "/" "Gesendet"']

    def uid(self, befehl, *a):
        if befehl == "SEARCH":
            return "OK", [b" ".join(str(u).encode() for u in self.mails)]
        uids = [int(u) for u in a[0].split(",")]
        self.anfragen.append(uids)
        teile = []
        for u in uids:
            teile += [(b"%d (UID %d FLAGS (\\Seen) BODY[] {10}" % (u, u), self.mails[u]), b")"]
        return "OK", teile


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
        self.assertEqual(imap2.anfragen, [[3]])

    def test_mehrere_mails_je_anfrage_und_fortschritt(self):
        s = Speicher(":memory:")
        k = s.konto_anlegen("a", "a@b.de")
        o = s.ordner_id(k, "INBOX")
        mails = {u: HTML_MAIL.replace(b"<a@b>", b"<m%d@x>" % u) for u in range(1, 26)}
        imap, stand = FalschesImap(mails), []
        self.assertEqual(abruf.neue_holen(imap, s, k, "INBOX", o, fortschritt=lambda n, v: stand.append((n, v))), 25)
        self.assertEqual([len(a) for a in imap.anfragen], [10, 10, 5])
        self.assertEqual(stand, [(10, 25), (20, 25), (25, 25)])

    def test_posteingang_zuerst_spam_zuletzt(self):
        self.assertEqual(abruf.ordner_reihenfolge(["INBOX.Junk", "INBOX.Sent", "Archiv", "INBOX", "INBOX.Trash", "INBOX.Drafts"]),
                         ["INBOX", "INBOX.Drafts", "INBOX.Sent", "Archiv", "INBOX.Junk", "INBOX.Trash"])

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

class Todespost(unittest.TestCase):
    def test_nur_bei_frischer_post_ohne_rechnung(self):
        import sqlite3
        from vdmail import todespost
        from vdmail.speicher import SCHEMA
        db = sqlite3.connect(":memory:")
        db.executescript(SCHEMA)
        db.execute("insert into konten(id, name, adresse) values (1, 'a', 'a@example.org')")
        db.executemany("insert into ordner(id, konto, name) values (?, 1, ?)", [(1, "INBOX"), (2, "Spam")])

        def mail(uid, ordner, betreff, datum):
            db.execute("insert into nachrichten(konto, ordner, uid, betreff, datum, text) values (1, ?, ?, ?, ?, '')",
                       (ordner, uid, betreff, datum))

        jetzt = 1_000_000
        mail(1, 1, "Ihre Rechnung", jetzt)
        mail(2, 2, "Gewinn!", jetzt)
        mail(3, 1, "alte Post", jetzt - 200_000)
        self.assertFalse(todespost.anlass(db, 0, jetzt))
        mail(4, 1, "Grillen am Samstag?", jetzt)
        self.assertTrue(todespost.anlass(db, 0, jetzt))
        self.assertFalse(todespost.anlass(db, todespost.hoechste_id(db), jetzt))
        self.assertTrue(todespost.TON.is_file())

class TodespostRegeln(unittest.TestCase):
    def test_im_zweifel_laut(self):
        from vdmail.todespost import stumm
        for text in ("Leider schaffe ich es erst um acht",
                     "Leider passt Dienstag bei uns nicht, wie wäre Mittwoch zum Gespräch?",
                     "Wir haben andere Bewerber, laden Sie aber trotzdem zum Interview ein",
                     "x " * 400 + "Einladung",
                     "Ihre Abrechnung", "Nebenkostenabrechnung", "Die Berechnung stimmt"):
            self.assertFalse(stumm("", text), text[:60])
        self.assertFalse(stumm("Einladung", "Wir bedauern die späte Antwort"))

    def test_beispiele_aus_der_besprechung(self):
        from vdmail.todespost import stumm
        self.assertFalse(stumm("", "Leider passt Dienstag nicht, wie wäre Mittwoch zum Gespräch?"))
        # bewusst laut: Sperrwort gewinnt, auch bei Absage oder Rechnung
        self.assertFalse(stumm("Ihre Bewerbung", "Vielen Dank für das Gespräch, leider müssen wir absagen"))
        self.assertFalse(stumm("Ihre Rechnung", "Vertragsnummer 4711"))
        # bekannte Lücke: ein Beleg ohne Stichwort ertönt
        self.assertFalse(stumm("Ihr Beleg", "Der Betrag steht im Anhang"))

    def test_ansicht_still_gestellt(self):
        from vdmail.speicher import Speicher
        s = Speicher(":memory:")
        s.db.execute("insert into konten(id, name, adresse) values (1, 'a', 'a@example.org')")
        s.db.executemany("insert into ordner(id, konto, name) values (?, 1, ?)", [(1, "INBOX"), (2, "Spam")])
        s.db.executemany("insert into nachrichten(konto, ordner, uid, betreff, datum, text) values (1, ?, ?, ?, 1, '')",
                         [(1, 1, "Letzte Mahnung"), (1, 2, "Einladung zum Gespräch"), (2, 3, "Rechnung")])
        self.assertEqual([(z["betreff"], z["vorschau"]) for z in s.stille(1)], [("Letzte Mahnung", "stumm wegen: Mahnung")])

    def test_rechnungen_und_absagen_stumm(self):
        from vdmail.todespost import stumm
        for text in ("Ihre Rechnung", "Stromrechnung Dezember", "Letzte Mahnung",
                     "Wir haben uns für eine andere\nPerson entschieden", "Leider müssen wir Ihnen mitteilen",
                     "Wir bedauern", "Wir können Sie nicht weiter berücksichtigen"):
            self.assertTrue(stumm("", text), text)

class TestUpdate(unittest.TestCase):
    def test_nur_neuere_version(self):
        from vdmail import update
        antwort = lambda _: json.dumps({"tag_name": "v0.10.0", "assets": []}).encode()
        self.assertEqual(update.pruefen(antwort, "0.9.0")["version"], "v0.10.0")
        self.assertIsNone(update.pruefen(antwort, "0.10.0"))

    def test_paket_nur_mit_passender_pruefsumme(self):
        import hashlib, io, tarfile, tempfile
        from pathlib import Path
        from vdmail import update
        puffer = io.BytesIO()
        with tarfile.open(fileobj=puffer, mode="w:gz") as tar:
            info = tarfile.TarInfo("VisualDeathMail/vdmail/__main__.py")
            info.size = 3
            tar.addfile(info, io.BytesIO(b"neu"))
        paket = puffer.getvalue()
        with tempfile.TemporaryDirectory() as tmp:
            ort = Path(tmp)
            (ort / "vdmail").mkdir()
            (ort / "vdmail" / "__main__.py").write_text("alt")
            with self.assertRaises(RuntimeError):
                update.paket_einspielen(paket, "0" * 64 + "  " + update.PAKET, ort)
            self.assertEqual((ort / "vdmail" / "__main__.py").read_text(), "alt")
            update.paket_einspielen(paket, hashlib.sha256(paket).hexdigest() + "  " + update.PAKET, ort)
            self.assertEqual((ort / "vdmail" / "__main__.py").read_text(), "neu")

    def test_git_ordner_nur_vorwaerts_und_ohne_eigene_aenderungen(self):
        import subprocess, tempfile
        from pathlib import Path
        from vdmail import update
        with tempfile.TemporaryDirectory() as tmp:
            quelle, ziel = Path(tmp) / "quelle", Path(tmp) / "ziel"

            def git(ort, *a):
                subprocess.run(["git", "-C", str(ort), "-c", "user.name=t", "-c", "user.email=t@example.org",
                                "-c", "commit.gpgsign=false", "-c", "tag.gpgsign=false", *a], check=True, capture_output=True)

            quelle.mkdir()
            git(quelle, "init", "-q", "-b", "main")
            (quelle / "a").write_text("eins")
            git(quelle, "add", "a")
            git(quelle, "commit", "-qm", "eins")
            git(Path(tmp), "clone", "-q", str(quelle), str(ziel))
            (quelle / "a").write_text("zwei")
            git(quelle, "commit", "-qam", "zwei")
            git(quelle, "tag", "v9.0.0")
            (ziel / "a").write_text("meins")
            with self.assertRaises(RuntimeError):
                update.git_einspielen("v9.0.0", ziel)
            self.assertEqual((ziel / "a").read_text(), "meins")
            git(ziel, "checkout", "-q", "a")
            update.git_einspielen("v9.0.0", ziel)
            self.assertEqual((ziel / "a").read_text(), "zwei")

if __name__ == "__main__":
    unittest.main()


class GoogleTests(unittest.TestCase):
    def test_pkce_nach_rfc7636(self):
        import base64, hashlib
        v, c = google.pkce_paar()
        self.assertTrue(43 <= len(v) <= 128)
        self.assertEqual(c, base64.urlsafe_b64encode(hashlib.sha256(v.encode()).digest()).rstrip(b"=").decode())
        # Beispiel aus dem RFC
        self.assertEqual(google._b64url(hashlib.sha256(b"dBjftJeZ4CVP-mB92K27uhbUJU1p1r_wW1gFWFOEjXk").digest()),
                         "E9Melhoa2OwvFrEMTJguCHaoeK1t8URWbuGJSstw-cM")

    def test_auth_url_hat_pkce_und_keine_geheimnisse(self):
        u = google.auth_url("id.apps.googleusercontent.com", "http://127.0.0.1:5555", "CH", "ST", "a@b.de")
        import urllib.parse as up
        q = dict(up.parse_qsl(up.urlsplit(u).query))
        self.assertEqual((q["code_challenge_method"], q["response_type"], q["access_type"], q["login_hint"]), ("S256", "code", "offline", "a@b.de"))
        self.assertIn("https://mail.google.com/", q["scope"])
        self.assertNotIn("secret", u.lower())

    def _anmelden(self, antwort, post=None):
        """Spielt den Browser: ruft die Rückkehr-Adresse mit der gewünschten Antwort auf."""
        import urllib.request
        import urllib.parse as up

        def oeffnen(url):
            q = dict(up.parse_qsl(up.urlsplit(url).query))
            teile = {"state": q["state"], **antwort(q)}
            threading.Thread(target=lambda: urllib.request.urlopen(q["redirect_uri"] + "/?" + up.urlencode(teile), timeout=5).read(), daemon=True).start()
        return google.anmelden("cid", "geheim", oeffnen=oeffnen, post=post, zeit=10)

    def test_ganze_anmeldung_mit_falschem_browser(self):
        import base64
        gesehen = {}

        def post(url, daten):
            gesehen.update(daten)
            payload = base64.urlsafe_b64encode(json.dumps({"email": "peter@gmail.example"}).encode()).decode().rstrip("=")
            return {"refresh_token": "R", "access_token": "A", "expires_in": 3599, "id_token": f"x.{payload}.y"}
        r = self._anmelden(lambda q: {"code": "C123"}, post)
        self.assertEqual((r["mail"], r["refresh_token"], r["access_token"]), ("peter@gmail.example", "R", "A"))
        self.assertEqual((gesehen["code"], gesehen["grant_type"], gesehen["client_secret"]), ("C123", "authorization_code", "geheim"))
        self.assertTrue(len(gesehen["code_verifier"]) >= 43 and gesehen["redirect_uri"].startswith("http://127.0.0.1:"))

    def test_falscher_state_und_ablehnung(self):
        def nie(url, daten):
            raise AssertionError("darf nicht getauscht werden")
        with self.assertRaises(google.GoogleFehler) as e:
            self._anmelden(lambda q: {"code": "C", "state": "FALSCH"}, nie)
        self.assertIn("falscher Zustand", str(e.exception))
        with self.assertRaises(google.GoogleFehler) as e:
            self._anmelden(lambda q: {"error": "access_denied"}, nie)
        self.assertIn("abgelehnt", str(e.exception))

    def test_ohne_erneuerungstoken_klare_meldung(self):
        with self.assertRaises(google.GoogleFehler) as e:
            self._anmelden(lambda q: {"code": "C"}, lambda u, d: {"access_token": "A", "expires_in": 3600})
        self.assertIn("Erneuerungs-Token", str(e.exception))

    def test_zugriff_wird_zwischengespeichert_und_erneuert(self):
        google._zwischen.clear()
        aufrufe = []
        geheim = {google.CLIENT_SCHLUESSEL: json.dumps({"id": "i", "secret": "s"}), "google:a@b.de": "REFRESH\n"}

        def post(url, daten):
            aufrufe.append(daten["refresh_token"])
            return {"access_token": f"T{len(aufrufe)}", "expires_in": 3600}
        t = [1000.0]
        self.assertEqual(google.zugriff("a@b.de", geheim.get, post, lambda: t[0]), "T1")
        self.assertEqual(google.zugriff("a@b.de", geheim.get, post, lambda: t[0] + 100), "T1")  # noch gültig
        self.assertEqual(google.zugriff("a@b.de", geheim.get, post, lambda: t[0] + 3600), "T2")  # fast abgelaufen
        self.assertEqual(aufrufe, ["REFRESH", "REFRESH"])
        with self.assertRaises(google.GoogleFehler):
            google._zwischen.clear()
            google.zugriff("x@y.de", geheim.get, post)

    def test_xoauth2_und_smtp(self):
        self.assertEqual(google.xoauth2("a@b.de", "T"), "user=a@b.de\x01auth=Bearer T\x01\x01")


PREFS = '''user_pref("mail.accountmanager.accounts", "account1,account2,account3,account4");
user_pref("mail.account.account1.server", "server1");
user_pref("mail.account.account1.identities", "id1");
user_pref("mail.server.server1.type", "imap");
user_pref("mail.server.server1.hostname", "imap.firma.example");
user_pref("mail.server.server1.userName", "peter@firma.example");
user_pref("mail.server.server1.socketType", 2);
user_pref("mail.identity.id1.fullName", "Peter Test");
user_pref("mail.identity.id1.useremail", "peter@firma.example");
user_pref("mail.identity.id1.smtpServer", "smtp1");
user_pref("mail.smtpserver.smtp1.hostname", "smtp.firma.example");
user_pref("mail.smtpserver.smtp1.try_ssl", 3);
user_pref("mail.account.account2.server", "server2");
user_pref("mail.account.account2.identities", "id2");
user_pref("mail.server.server2.type", "imap");
user_pref("mail.server.server2.hostname", "imap.gmail.com");
user_pref("mail.server.server2.userName", "test@gmail.com");
user_pref("mail.server.server2.socketType", 2);
user_pref("mail.server.server2.authMethod", 10);
user_pref("mail.identity.id2.useremail", "test@gmail.com");
user_pref("mail.account.account3.server", "server3");
user_pref("mail.server.server3.type", "pop3");
user_pref("mail.server.server3.hostname", "pop.alt.example");
user_pref("mail.account.account4.server", "server4");
user_pref("mail.server.server4.type", "none");
'''


class ThunderbirdTests(unittest.TestCase):
    def test_konten_aus_prefs(self):
        import tempfile
        from pathlib import Path
        from vdmail import thunderbird
        with tempfile.TemporaryDirectory() as t:
            Path(t, "prefs.js").write_text(PREFS)
            k = thunderbird.konten_lesen(thunderbird.prefs_lesen(Path(t, "prefs.js")))
        self.assertEqual(len(k), 2)  # POP3 und lokale Ordner fallen weg
        a, g = k
        self.assertEqual((a["adresse"], a["imap_server"], a["imap_port"], a["imap_sicherung"], a["smtp_server"], a["smtp_port"], a["art"]),
                         ("peter@firma.example", "imap.firma.example", 993, "ssl", "smtp.firma.example", 465, "imap"))
        self.assertEqual((g["art"], g["adresse"]), ("google", "test@gmail.com"))

    def test_kennwoerter_aus_logins_mit_falscher_entschluesselung(self):
        import base64
        from vdmail import thunderbird
        logins = {"logins": [
            {"hostname": "imap://imap.firma.example", "encryptedUsername": base64.b64encode(b"peter@firma.example").decode(),
             "encryptedPassword": base64.b64encode(b"geheim").decode()},
            {"hostname": "https://webseite.example", "encryptedUsername": "AA==", "encryptedPassword": "AA=="},
            {"hostname": "smtp://smtp.firma.example", "encryptedUsername": "!!", "encryptedPassword": "!!"}]}
        erg = thunderbird.passwoerter_aus_logins(logins, lambda b: b)
        self.assertEqual(erg, {("imap", "imap.firma.example", "peter@firma.example"): "geheim"})  # Webseiten und kaputte Einträge werden ignoriert

    def test_profile_findet_standard_zuerst(self):
        import tempfile
        from pathlib import Path
        from vdmail import thunderbird
        with tempfile.TemporaryDirectory() as t:
            tb = Path(t, ".thunderbird")
            for n in ("a.alt", "b.default-release"):
                (tb / n).mkdir(parents=True)
                (tb / n / "prefs.js").write_text("")
            (tb / "profiles.ini").write_text("[Profile0]\nName=alt\nIsRelative=1\nPath=a.alt\n\n[Profile1]\nName=neu\nIsRelative=1\nPath=b.default-release\nDefault=1\n")
            self.assertEqual([p.name for p in thunderbird.profile(Path(t))], ["b.default-release", "a.alt"])


class TestGemeinsam(unittest.TestCase):
    def test_sammel_ueber_konten(self):
        from vdmail.speicher import Speicher
        s = Speicher(":memory:")
        a, b = s.konto_anlegen("A", "a@x.de"), s.konto_anlegen("B", "b@y.de")
        for k, uid, t in ((a, 1, 100), (b, 1, 200)):
            o = s.ordner_id(k, "INBOX")
            s.speichern(k, o, uid, {"betreff": f"m{k}", "von": "v", "von_adresse": "v@z", "datum": t, "text": "hallo rechnung"})
        s.fertig()
        z = s.sammel("inbox")
        self.assertEqual([r["konto_name"] for r in z], ["b@y.de", "a@x.de"])
        self.assertEqual(s.sammel_zaehler()["ungelesen"], (2, 2))
        self.assertEqual(len(s.suchen("rechnung")), 2)


class TestAnhangUndStarttls(unittest.TestCase):
    def test_anhang_holen(self):
        from email.message import EmailMessage
        from vdmail import mailleser
        m = EmailMessage()
        m["From"], m["To"], m["Subject"] = "a@x.de", "b@y.de", "Rechnung"
        m.set_content("Hallo")
        m.add_attachment(b"%PDF-1.4 test", maintype="application", subtype="pdf", filename="re/chnung.pdf")
        name, inhalt = mailleser.anhang_holen(m.as_bytes(), 0)
        self.assertEqual(inhalt, b"%PDF-1.4 test")
        self.assertNotIn("/", name)

    def test_starttls_ports(self):
        from unittest import mock
        from vdmail import abruf
        with mock.patch.object(abruf.imaplib, "IMAP4") as klar, mock.patch.object(abruf.imaplib, "IMAP4_SSL") as ssl_:
            abruf.imap_verbinden("h", "u", "k", port=143)
            klar.return_value.starttls.assert_called_once()
            ssl_.assert_not_called()
            abruf.imap_verbinden("h", "u", "k", port=993)
            ssl_.assert_called_once()
        with mock.patch.object(abruf.smtplib, "SMTP") as klar, mock.patch.object(abruf.smtplib, "SMTP_SSL") as ssl_:
            abruf.smtp_verbinden("h", "u", "k", port=587)
            klar.return_value.starttls.assert_called_once()
            klar.return_value.login.assert_called_once()
            abruf.smtp_verbinden("h", "u", "k", port=465)
            ssl_.assert_called_once()


class TestBilder(unittest.TestCase):
    def _mail(self):
        from email.message import EmailMessage
        m = EmailMessage()
        m["From"], m["To"], m["Subject"] = "a@x.de", "b@y.de", "Jobs"
        m.set_content("nur text")
        m.add_alternative('<html><head><style>x{}</style></head><body onload="x()"><script>alert(1)</script><p style="background:url(http://e/x)">Hallo</p>'
                          '<img src="cid:logo1" width="100"><img src="http://t.example/pixel.gif" width="1" height="1">'
                          '<img src="https://c.example/a.png"><a href="javascript:x()">böse</a><a href="https://ok.example">gut</a>'
                          '<form action="x"><input></form></body></html>', subtype="html")
        m.get_payload()[1].add_related(b"PNGDATA", maintype="image", subtype="png", cid="<logo1>")
        return m.as_bytes()

    def test_aufbereiten(self):
        from vdmail import bilder
        h, q, cids, tracker = bilder.aufbereiten(self._mail())
        self.assertNotIn("script", h)
        self.assertNotIn("alert", h)
        self.assertNotIn("url(", h)
        self.assertNotIn("javascript", h)
        self.assertNotIn("<form", h)
        self.assertEqual(q, ["cid:logo1", "https://c.example/a.png"])
        self.assertEqual(tracker, 1)
        self.assertEqual(cids["logo1"], b"PNGDATA")
        self.assertIn('href="https://ok.example"', h)
        self.assertEqual(bilder.bilder_holen(["cid:logo1"], cids), {0: b"PNGDATA"})

    def test_nur_text_hat_kein_html(self):
        from email.message import EmailMessage
        from vdmail import bilder
        m = EmailMessage()
        m.set_content("x")
        self.assertIsNone(bilder.aufbereiten(m.as_bytes())[0])

    def test_kein_heimnetz(self):
        from vdmail import bilder
        self.assertIsNone(bilder.herunterladen("http://127.0.0.1:1/a.png"))
        self.assertIsNone(bilder.herunterladen("http://192.168.1.1/a.png"))
        self.assertIsNone(bilder.herunterladen("file:///etc/passwd"))

    def test_vertrauen(self):
        from vdmail.speicher import Speicher
        s = Speicher(":memory:")
        self.assertFalse(s.ist_vertraut("A@x.de"))
        s.vertrauen_setzen("A@x.de", True)
        self.assertTrue(s.ist_vertraut("a@X.de"))
        s.vertrauen_setzen("a@x.de", False)
        self.assertFalse(s.ist_vertraut("a@x.de"))


class TestBilderLayout(unittest.TestCase):
    def test_versteckter_vorschautext_und_stil(self):
        from vdmail import bilder
        b = bilder.Bereiniger()
        b.feed('<div style="display:none;max-height:0">GEHEIM<p>auch weg</p></div><p style="color:#123;position:fixed;background:url(x)">sichtbar</p><td>offen<p>unzu')
        b.close()
        h = "".join(b.aus)
        self.assertNotIn("GEHEIM", h)
        self.assertNotIn("auch weg", h)
        self.assertIn("sichtbar", h)
        self.assertIn("color:#123", h)
        self.assertNotIn("position", h)
        self.assertNotIn("url(", h)


class TestDunkel(unittest.TestCase):
    def test_farben_umkehren(self):
        from vdmail import bilder
        h = bilder.dunkel_machen('<td bgcolor="#ffffff" style="color:#000000;background-color:white">Text #ffffff</td>')
        self.assertNotIn('bgcolor="#ffffff"', h)
        self.assertIn("Text #ffffff", h)  # Text außerhalb von Tags bleibt
        self.assertNotIn("white", h)
        # Blau bleibt blau (Farbton), wird nur heller
        b = bilder._umkehren("#0050d0")
        self.assertTrue(b.startswith("#") and int(b[5:7], 16) > int(b[1:3], 16))


class TestClientDatei(unittest.TestCase):
    def test_nur_desktop(self):
        import json, tempfile
        from vdmail import google
        with tempfile.NamedTemporaryFile("w", suffix=".json") as f:
            json.dump({"installed": {"client_id": "x.apps.googleusercontent.com", "client_secret": "s"}}, f)
            f.flush()
            self.assertEqual(google.client_aus_json(f.name)["id"], "x.apps.googleusercontent.com")
        with tempfile.NamedTemporaryFile("w", suffix=".json") as f:
            json.dump({"web": {"client_id": "x", "client_secret": "s"}}, f)
            f.flush()
            with self.assertRaises(google.GoogleFehler):
                google.client_aus_json(f.name)


class TestKalender(unittest.TestCase):
    def test_datum_finden(self):
        from datetime import date
        from vdmail.kalender import datum_finden
        h = date(2026, 12, 3)
        self.assertEqual(datum_finden("Treffen am 5. Dezember um 14 Uhr", h), (date(2026, 12, 5), (14, 0)))
        self.assertEqual(datum_finden("Termin 12.01. 9:30 Uhr", h), (date(2027, 1, 12), (9, 30)))
        self.assertEqual(datum_finden("Guten Morgen, passt morgen 8.15 Uhr?", h), (date(2026, 12, 4), (8, 15)))
        self.assertEqual(datum_finden("am Montag", h)[0], date(2026, 12, 7))
        self.assertEqual(datum_finden("Version 1.2 ist da", h), (None, None))

    def test_ics_und_speichern(self):
        from vdmail.kalender import ics_lesen
        from vdmail.speicher import Speicher
        ics = ("BEGIN:VCALENDAR\r\nBEGIN:VEVENT\r\nUID:abc\r\nSUMMARY:Zahnarzt\\, Kontrolle\r\nDTSTART:20261210T080000Z\r\n"
               "DTEND:20261210T090000Z\r\nBEGIN:VALARM\r\nDESCRIPTION:weg\r\nEND:VALARM\r\nEND:VEVENT\r\nEND:VCALENDAR\r\n")
        t = ics_lesen(ics)[0]
        self.assertEqual(t["titel"], "Zahnarzt, Kontrolle")
        self.assertNotIn("notiz", t)
        s = Speicher(":memory:")
        a = s.termine.speichern(t)
        self.assertEqual(s.termine.speichern(t), a)  # gleiche Einladung nur einmal
        self.assertEqual(len(s.termine.zwischen(t["beginn"] - 10, t["beginn"] + 10)), 1)
        self.assertEqual(len(s.termine.faellige(t["beginn"] - 600)), 1)
        self.assertEqual(len(s.termine.faellige(t["beginn"] - 600)), 0)


class TestSchalterUndNachladen(unittest.TestCase):
    def test_schalter(self):
        from vdmail.speicher import Speicher
        s = Speicher(":memory:")
        a, b = s.konto_anlegen("A", "a@x.de"), s.konto_anlegen("B", "b@y.de")
        for k in (a, b):
            s.speichern(k, s.ordner_id(k, "INBOX"), 1, {"betreff": "rechnung", "datum": 100, "text": "x"})
        s.fertig()
        s.schalter_setzen(b, "gemeinsam", False)
        s.schalter_setzen(b, "ki", False)
        self.assertEqual(len(s.sammel("inbox")), 1)
        self.assertEqual(len(s.suchen("rechnung")), 1)
        self.assertEqual(len(s.suchen("rechnung", b)), 1)
        self.assertEqual(len(s.heute(0)), 1)

    def test_nachladen_rueckwaerts(self):
        from vdmail import abruf
        from vdmail.speicher import Speicher

        class Imap:
            def select(self, *a, **k):
                return "OK", [b""]

            def uid(self, befehl, *a):
                if befehl == "SEARCH":
                    bis = int(a[1].split(":")[1])
                    return "OK", [" ".join(str(u) for u in range(1, bis + 1)).encode()]
                return "OK", [(f"1 (UID {u} FLAGS () BODY[]".encode(), f"Subject: m{u}\r\n\r\nx".encode()) for u in a[0].split(",")]

        s = Speicher(":memory:")
        k = s.konto_anlegen("A", "a@x.de")
        o = s.ordner_id(k, "INBOX")
        s.speichern(k, o, 50, {"betreff": "neu", "datum": 1, "text": ""})
        offen = abruf.alte_holen(Imap(), s, k, "INBOX", o, stueck=30)
        self.assertEqual((offen, s.tiefste_uid(o)), (19, 20))
        self.assertEqual(abruf.alte_holen(Imap(), s, k, "INBOX", o, stueck=30), 0)
        self.assertEqual(s.db.execute("select count(*) from nachrichten").fetchone()[0], 50)
        self.assertEqual(abruf.alte_holen(Imap(), s, k, "[Gmail]/Spam", o), 0)


class TestPlaner(unittest.TestCase):
    def test_aufgaben_und_folgen(self):
        from vdmail.speicher import Speicher
        s = Speicher(":memory:")
        p = s.planer.projekt_anlegen("Umzug")
        a, b, c = (s.planer.aufgabe_speichern(p, {"titel": t}) for t in "abc")
        self.assertTrue(s.planer.verbinden(a, b))
        self.assertTrue(s.planer.verbinden(b, c))
        self.assertFalse(s.planer.verbinden(c, a))  # Kreis
        self.assertFalse(s.planer.verbinden(a, a))
        self.assertTrue(s.planer.blockiert(b))
        s.planer.status_setzen(a, "fertig")
        self.assertFalse(s.planer.blockiert(b))
        s.planer.aufgabe_loeschen(b)
        self.assertEqual(s.planer.folgen(p), [])
        s.planer.projekt_loeschen(p)
        self.assertEqual(s.db.execute("select count(*) from aufgaben").fetchone()[0], 0)

    def test_verschieben(self):
        from datetime import date, datetime
        from vdmail.kalender import verschieben
        b = int(datetime(2026, 12, 3, 14, 30).timestamp())
        neu = verschieben({"beginn": b, "ende": b + 5400}, date(2026, 12, 7))
        self.assertEqual(datetime.fromtimestamp(neu[0]), datetime(2026, 12, 7, 14, 30))
        self.assertEqual(neu[1] - neu[0], 5400)


class TestUhrzeit(unittest.TestCase):
    def test_lesen_und_mitziehen(self):
        import os
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from datetime import datetime
        from PyQt6.QtWidgets import QApplication
        from vdmail import kalender_ansicht as k
        from vdmail.speicher import Speicher
        self.assertEqual(k.uhrzeit_lesen("1430"), (14, 30))
        self.assertEqual(k.uhrzeit_lesen("9 Uhr"), (9, 0))
        self.assertIsNone(k.uhrzeit_lesen("25:00"))
        TestUhrzeit.app = QApplication.instance() or QApplication([])
        s = Speicher(":memory:")
        b = int(datetime(2026, 12, 3, 9, 0).timestamp())
        d = k.TerminDialog(None, s.termine, {"beginn": b, "ende": b + 3600})
        d.beginn.uhr.setCurrentText("14:20")
        d.beginn.uhr.lineEdit().editingFinished.emit()
        self.assertEqual(d.ende.wert(), datetime(2026, 12, 3, 15, 20))
        d.titel.setText("x")
        d._speichern()
        self.assertEqual(datetime.fromtimestamp(s.termine.naechste(0)[0]["beginn"]), datetime(2026, 12, 3, 14, 20))


class TestKalenderAbgleich(unittest.TestCase):
    def _google(self):
        class G:
            def __init__(self):
                self.events = {"e1": {"id": "e1", "summary": "Aus Google", "description": "<b>fett</b>",
                                      "start": {"dateTime": "2026-12-10T10:00:00+01:00"}, "end": {"dateTime": "2026-12-10T11:00:00+01:00"}}}
                self.rufe = []

            def __call__(self, m, pfad, koerper=None):
                self.rufe.append((m, pfad.split("?")[0], koerper))
                if "calendarList" in pfad:
                    return {"items": [{"id": "k@x", "summary": "ESCN24", "accessRole": "owner"}, {"id": "feier", "summary": "F", "accessRole": "reader"}]}
                if m == "GET":
                    return {"items": list(self.events.values())}
                if m == "POST":
                    self.events["n1"] = dict(koerper, id="n1")
                    return {"id": "n1"}
                if m == "DELETE":
                    self.events.pop(pfad.split("?")[0].rsplit("/", 1)[1], None)
                return {}
        return G()

    def test_beide_richtungen(self):
        from datetime import datetime, timezone
        from vdmail import gkalender
        from vdmail.speicher import Speicher
        s, g, jetzt = Speicher(":memory:"), self._google(), datetime(2026, 12, 3, tzinfo=timezone.utc)
        z = gkalender.abgleichen(s.db, 1, g, jetzt)
        self.assertEqual((z["neu"], z["hoch"]), (1, 0))
        t = s.db.execute("select * from termine").fetchone()
        self.assertEqual((t["wer"], t["notiz"], t["schmutzig"]), ("ESCN24", "fett", 0))
        self.assertEqual(gkalender.abgleichen(s.db, 1, g, jetzt)["geaendert"], 0)
        # nur der Ort wird geändert: die HTML-Beschreibung bei Google bleibt unangetastet
        s.termine.speichern(dict(t, ort="Wittlich"), t["id"])
        g.rufe.clear()
        gkalender.abgleichen(s.db, 1, g, jetzt)
        patch = [r for r in g.rufe if r[0] == "PATCH"]
        self.assertEqual(patch[0][2], {"location": "Wittlich"})
        # neu hier angelegt
        b = int(datetime(2026, 12, 11, 9, 0).timestamp())
        s.termine.speichern({"titel": "Neu hier", "beginn": b, "ende": b + 3600, "gkal": "k@x"})
        gkalender.abgleichen(s.db, 1, g, jetzt)
        self.assertIn("n1", g.events)
        self.assertNotIn(None, g.events["n1"]["start"].values())
        # hier gelöscht → bei Google weg
        tid = s.db.execute("select id from termine where gid='e1'").fetchone()[0]
        s.termine.loeschen(tid)
        gkalender.abgleichen(s.db, 1, g, jetzt)
        self.assertNotIn("e1", g.events)
        # bei Google gelöscht → hier weg; nur-lokale bleiben
        s.termine.speichern({"titel": "privat", "beginn": b, "ende": b + 60})
        g.events.clear()
        gkalender.abgleichen(s.db, 1, g, jetzt)
        self.assertEqual([r["titel"] for r in s.db.execute("select titel from termine")], ["privat"])


class TestEinladung(unittest.TestCase):
    ICS = ("BEGIN:VCALENDAR\r\nMETHOD:REQUEST\r\nBEGIN:VEVENT\r\nUID:abc\r\nDTSTART:20261210T130000Z\r\nDTEND:20261210T140000Z\r\n"
           "ORGANIZER;CN=BA:mailto:chef@example.org\r\nSUMMARY:Videotermin\r\nEND:VEVENT\r\nEND:VCALENDAR\r\n")

    def test_zusage(self):
        from vdmail import einladung, mailleser
        from vdmail.speicher import Speicher
        from email.message import EmailMessage
        e = einladung.lesen(self.ICS)
        self.assertEqual((e["methode"], e["organisator"]), ("REQUEST", "chef@example.org"))
        s = Speicher(":memory:")
        self.assertTrue(einladung.eintragen(s.termine, e, "k@x"))
        self.assertFalse(einladung.eintragen(s.termine, e, "k@x"))
        self.assertEqual(s.db.execute("select schmutzig, gkal from termine").fetchone()[:], (1, "k@x"))
        m = einladung.antwort(e, "ich@example.org", "ACCEPTED")
        kal = m.get_body(preferencelist=("calendar",)) if False else [t for t in m.walk() if t.get_content_type() == "text/calendar"][0]
        self.assertIn("PARTSTAT=ACCEPTED:mailto:ich@example.org", kal.get_content())
        self.assertEqual((m["To"], kal.get_param("method")), ("chef@example.org", "REPLY"))
        # Einladung nur als zweite Darstellung im Text wird auch gefunden
        x = EmailMessage()
        x["From"], x["Subject"] = "a@b.de", "Einladung"
        x.set_content("Hallo")
        x.add_alternative(self.ICS, subtype="calendar")
        self.assertEqual(mailleser.lesen(bytes(x))["anhaenge"], ["einladung.ics"])
        self.assertIn(b"UID:abc", mailleser.anhang_holen(bytes(x), 0)[1])


class TestStartbar(unittest.TestCase):
    def test_alle_module_laden(self):
        import importlib, pkgutil, vdmail
        for m in pkgutil.iter_modules(vdmail.__path__):
            importlib.import_module(f"vdmail.{m.name}")


class TestAufruf(unittest.TestCase):
    def test_mailto_und_ics(self):
        from vdmail import aufruf
        m = aufruf.mailto("mailto:a@b.de?subject=Hallo%20du%0D%0ABcc:x@y.de&body=Zeile1%0D%0AZeile2+2&bcc=boese@x.de&attach=/etc/passwd")
        self.assertEqual(m, {"an": "a@b.de", "betreff": "Hallo du Bcc:x@y.de", "text": "Zeile1\nZeile2+2"})
        self.assertEqual(aufruf.ziele(["--tray", "mailto:a@b.de", "/etc/passwd", "/gibt/es/nicht.ics"]), ["mailto:a@b.de"])


class AufzeichnenderImap:
    """Zeichnet auf, was an den Server geht."""
    def __init__(self, move=True, text=True):
        # echtes imaplib: Fähigkeiten sind Text (str); Bytes nur zur Absicherung
        a = ("IMAP4REV1", "MOVE") if move else ("IMAP4REV1",)
        self.capabilities = a if text else tuple(x.encode() for x in a)
        self.befehle = []

    def select(self, name, readonly=False):
        self.befehle.append(("select", name))
        return "OK", [b"1"]

    def uid(self, *a):
        self.befehle.append(("uid",) + a)
        return "OK", [b""]

    def expunge(self):
        self.befehle.append(("expunge",))
        return "OK", []


class NeueFunktionen(unittest.TestCase):
    def test_text_wird_zu_absaetzen_mit_links_und_zitaten(self):
        h = mailleser.text_zu_html("Hallo\n\n\nLink: <https://a.de/x?y=1>.\nMail peter@b.de\n\n> zitat\n\n-- \nPeter")
        self.assertEqual(h.count("<p "), 4)  # Hallo, Link+Mail, Zitat, Signatur – die doppelte Leerzeile macht keinen Absatz mehr
        self.assertIn('href="https://a.de/x?y=1">https://a.de/x?y=1</a>.', h)  # spitze Klammern weg, Punkt gehört nicht zum Link
        self.assertIn('href="mailto:peter@b.de"', h)
        self.assertIn("margin:0 0 10px 14px;color", h)  # Zitat eingerückt und gedämpft

    def test_mailto_und_tel_reste_fallen_weg(self):
        h = mailleser.text_zu_html("E-Mail: a@b.de <mailto:a@b.de> | Tel: +49 1 <tel:+491>")
        self.assertNotIn("&lt;mailto", h)
        self.assertNotIn("&lt;tel", h)
        self.assertIn('href="mailto:a@b.de"', h)

    def test_text_bleibt_sicher(self):
        h = mailleser.text_zu_html("<script>alert(1)</script> & mehr")
        self.assertNotIn("<script>", h)
        self.assertIn("&lt;script&gt;", h)

    def test_weiterleiten(self):
        e = mailleser.weiterleiten_entwurf({"betreff": "Hallo", "von": "A <a@b.c>", "text": "Inhalt"})
        self.assertEqual(e["betreff"], "Fwd: Hallo")
        self.assertEqual(e["an"], "")
        self.assertIn("Inhalt", e["text"])
        self.assertEqual(mailleser.weiterleiten_entwurf({"betreff": "Fwd: x", "von": "", "text": ""})["betreff"], "Fwd: x")

    def test_zielordner_findet_papierkorb_spam_archiv(self):
        s = Speicher(":memory:")
        k = s.konto_anlegen("x", "x@y.de")
        for n in ("INBOX", "[Gmail]/Papierkorb", "[Gmail]/Spam", "[Gmail]/Alle Nachrichten"):
            s.ordner_id(k, n)
        self.assertEqual(s.ziel_ordner(k, "papierkorb")[0], "[Gmail]/Papierkorb")
        self.assertEqual(s.ziel_ordner(k, "spam")[0], "[Gmail]/Spam")
        self.assertEqual(s.ziel_ordner(k, "archiv")[0], "[Gmail]/Alle Nachrichten")
        self.assertIsNone(Speicher(":memory:").ziel_ordner(s.konto_anlegen("z", "z@y.de"), "spam"))

    def test_verschieben_mit_und_ohne_move(self):
        a = AufzeichnenderImap(move=True)
        abruf.verschieben(a, "INBOX", 7, "Trash")
        self.assertIn(("uid", "MOVE", "7", '"Trash"'), a.befehle)
        b = AufzeichnenderImap(move=False)
        abruf.verschieben(b, "INBOX", 7, "Trash")
        self.assertIn(("uid", "COPY", "7", '"Trash"'), b.befehle)
        self.assertIn(("expunge",), b.befehle)
        c = AufzeichnenderImap()
        abruf.endgueltig_loeschen(c, "Trash", 9)
        self.assertEqual([x[0] for x in c.befehle], ["select", "uid", "expunge"])

    def test_verschieben_versteht_text_und_bytes_als_faehigkeiten(self):
        """Regression: imaplib liefert die Fähigkeiten als str – `b" ".join` warf „expected a bytes-like object, str found“."""
        for text in (True, False):
            for move in (True, False):
                a = AufzeichnenderImap(move=move, text=text)
                abruf.verschieben(a, "INBOX", 7, "Trash")
                self.assertIn(("uid", "MOVE" if move else "COPY", "7", '"Trash"'), a.befehle, (text, move))
        a = AufzeichnenderImap(move=True)
        a.capabilities = ("IMAP4REV1", "REMOVE-ME")                  # „MOVE“ nur als ganzes Wort zählen
        abruf.verschieben(a, "INBOX", 7, "Trash")
        self.assertIn(("uid", "COPY", "7", '"Trash"'), a.befehle)

    def test_sortierung_standard_neueste_zuerst(self):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from vdmail.oberflaeche import ListenModell
        m = ListenModell()
        zeilen = [{"datum": d, "von": v, "von_adresse": "", "betreff": b, "gelesen": g, "markiert": 0}
                  for d, v, b, g in ((100, "Zoe", "b", 1), (300, "Adam", "c", 0), (200, "Mia", "a", 1))]
        m.setzen(zeilen)
        self.assertEqual([z["datum"] for z in m.zeilen], [300, 200, 100])
        m.sortierung = "alt"
        m.setzen(zeilen)
        self.assertEqual([z["datum"] for z in m.zeilen], [100, 200, 300])
        m.sortierung = "absender"
        m.setzen(zeilen)
        self.assertEqual([z["von"] for z in m.zeilen], ["Adam", "Mia", "Zoe"])
        m.sortierung = "ungelesen"
        m.setzen(zeilen)
        self.assertEqual(m.zeilen[0]["von"], "Adam")


class HatHtml(unittest.TestCase):
    """Die Mail merkt sich, ob sie HTML hat – nur solche Mails laden beim Öffnen Bilder."""

    def test_mailleser_erkennt_html_und_nur_text(self):
        from email.message import EmailMessage
        a = EmailMessage()
        a["From"], a["To"], a["Subject"] = "A <a@x.example>", "b@x.example", "t"
        a.set_content("nur Text")
        b = EmailMessage()
        b["From"], b["To"], b["Subject"] = "A <a@x.example>", "b@x.example", "h"
        b.set_content("Text")
        b.add_alternative("<p>Hallo <img src='https://x.example/a.png'></p>", subtype="html")
        self.assertFalse(mailleser.lesen(a.as_bytes())["hat_html"])
        self.assertTrue(mailleser.lesen(b.as_bytes())["hat_html"])

    def test_speicher_legt_flag_ab_aendert_es_und_ruestet_alte_datenbanken_nach(self):
        import sqlite3
        import tempfile
        pfad = os.path.join(tempfile.mkdtemp(), "h.db")
        alt = sqlite3.connect(pfad)   # Datenbank von vor 0.16.2: ohne Spalte hat_html
        alt.executescript("create table nachrichten (id integer primary key, konto integer not null, ordner integer not null, uid integer not null, "
                          "msgid text, von text, von_adresse text, an text, betreff text, datum integer, gelesen integer not null default 0, "
                          "markiert integer not null default 0, text text, anhaenge text default '', tracker integer not null default 0, unique(ordner, uid));")
        alt.commit()
        alt.close()
        s = Speicher(pfad)
        self.assertIn("hat_html", {r[1] for r in s.db.execute("pragma table_info(nachrichten)")})
        k = s.konto_anlegen("K", "k@x.example")
        o = s.db.execute("insert into ordner(konto, name) values (?, 'INBOX')", (k,)).lastrowid
        nid = s.speichern(k, o, 1, {"msgid": "<1@x>", "von": "A", "von_adresse": "a@x.example", "an": "k@x.example", "betreff": "b", "text": "t", "hat_html": True})
        self.assertEqual(s.nachricht(nid)["hat_html"], 1)
        nid2 = s.speichern(k, o, 2, {"msgid": "<2@x>", "von": "A", "von_adresse": "a@x.example", "an": "k@x.example", "betreff": "b", "text": "t"})
        self.assertIsNone(s.nachricht(nid2)["hat_html"])   # unbekannt, bis die Mail einmal geöffnet wurde
        s.html_merken(nid2, False)
        self.assertEqual(s.nachricht(nid2)["hat_html"], 0)
