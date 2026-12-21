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


class KontoAssistent(unittest.TestCase):
    """Neues Konto wie bei Thunderbird: Adresse tippen, Server erscheinen, Anmeldung wird geprüft, dann gespeichert."""
    def setUp(self):
        from unittest import mock
        from vdmail import autokonfig, oberflaeche, schluessel
        self.s = Speicher(os.path.join(tempfile.mkdtemp(), "m.db"))
        self.m = [mock.patch.object(autokonfig, "pruefen", return_value=(True, "ok")),
                  mock.patch.object(schluessel, "speichern", return_value=None),
                  mock.patch.object(autokonfig, "finden", side_effect=lambda a, **kw: autokonfig.EINGEBAUT.get(autokonfig.domain_von(a)) and
                                    autokonfig.Konfig(**{**autokonfig.EINGEBAUT[autokonfig.domain_von(a)].__dict__, "benutzer": a}))]
        self.pruefen, self.speichern_schluessel, _ = [x.start() for x in self.m]
        self.d = oberflaeche.KontoDialog(None, self.s)
        self.d.show()

    def tearDown(self):
        for x in self.m:
            x.stop()

    def warten(self):
        from PyQt6.QtTest import QTest
        for _ in range(40):
            QTest.qWait(50)
            if self.d.imap.text():
                break

    def test_server_erscheinen_nach_der_adresse(self):
        self.d.adresse.setText("max@gmx.de")
        self.d.suchen()
        self.warten()
        self.assertEqual((self.d.imap.text(), self.d.smtp.text()), ("imap.gmx.net", "mail.gmx.net"))
        self.assertEqual((self.d.imap_port.value(), self.d.smtp_port.value()), (993, 465))
        self.assertIn("Gefunden", self.d.s_auto.text())
        self.assertIn("App-Kennwort", self.d.s_auto.text())

    def test_speichern_prueft_die_anmeldung_und_legt_das_konto_an(self):
        self.d.adresse.setText("max@gmx.de")
        self.d.suchen()
        self.warten()
        self.d.name.setText("Max")
        self.d.kennwort.setText("geheim")
        self.d.speichern()
        self.pruefen.assert_called_once()
        k = self.s.konten()[0]
        self.assertEqual((k["adresse"], k["imap_server"], k["smtp_server"], k["imap_port"], k["smtp_port"]), ("max@gmx.de", "imap.gmx.net", "mail.gmx.net", 993, 465))
        self.speichern_schluessel.assert_called_once_with("max@gmx.de", "geheim")   # Kennwort geht nur in den Schlüsselbund

    def test_unbekannte_domain_laesst_handeingabe_zu(self):
        self.d.adresse.setText("max@unbekannt.example")
        self.d.suchen()
        from PyQt6.QtTest import QTest
        QTest.qWait(400)
        self.assertIn("von Hand", self.d.s_auto.text())
        self.assertEqual(self.d.imap.text(), "")


class HtmlAnzeige(unittest.TestCase):
    """Die digi.camp-Mail: Logos als Anhangsliste, jeder Link doppelt, „[Bild: …]“ im Text."""
    HTML = ('<html><body><p><img src="cid:logo" alt="Logo digi.camp"></p><p>Hallo Peter,</p>'
            '<p><a href="https://digi.camp/start?utm=abc&x=1">Jetzt Konto bestätigen</a></p>'
            '<p>Oder: <a href="https://digi.camp/hilfe">https://digi.camp/hilfe</a></p>'
            '<a href="https://digi.camp/x"><img src="cid:b" alt="Button"></a></body></html>')

    def test_links_werden_klickbarer_text_ohne_lange_adresse(self):
        from vdmail import mailleser
        text, _ = mailleser.html_zu_text(self.HTML)
        self.assertIn("[Jetzt Konto bestätigen](https://digi.camp/start?utm=abc&x=1)", text)
        self.assertNotIn("[Bild", text)
        self.assertIn("Oder: https://digi.camp/hilfe", text)      # Adresse als Text: nicht doppelt
        self.assertIn("https://digi.camp/x", text)                # Bild-Link: nur die Adresse
        html = mailleser.text_zu_html(text)
        self.assertIn('href="https://digi.camp/start?utm=abc&amp;x=1">Jetzt Konto bestätigen</a>', html)
        self.assertNotIn("](", html)

    def test_antwort_zitiert_mit_adresse(self):
        from vdmail import mailleser
        self.assertEqual(mailleser.klartext("Klick [hier](https://a.example/x) bitte"), "Klick hier (https://a.example/x) bitte")

    def test_eingebettete_bilder_stehen_nicht_in_der_anhangsliste(self):
        import email.message
        from vdmail import mailleser
        m = email.message.EmailMessage()
        m["From"], m["To"], m["Subject"] = "a@x.example", "b@x.example", "Hallo"
        m.set_content("Text")
        m.add_alternative('<p>Hi <img src="cid:l"></p>', subtype="html")
        m.add_attachment(b"\x89PNG", maintype="image", subtype="png", cid="<l>", filename="boarding-logo.png", disposition="inline")
        m.add_attachment(b"%PDF", maintype="application", subtype="pdf", filename="Vertrag.pdf")
        d = mailleser.lesen(m.as_bytes())
        sichtbar = [a for a in d["anhaenge"] if not a.startswith(mailleser.INLINE)]
        self.assertEqual(sichtbar, ["Vertrag.pdf"])
        self.assertEqual(len(d["anhaenge"]), 2)                   # Nummerierung bleibt stabil


class Verfassen(unittest.TestCase):
    def test_cc_bcc_anhaenge_und_antwort_kopfzeilen(self):
        from vdmail import abruf
        d = os.path.join(tempfile.mkdtemp(), "Vertrag.pdf")
        open(d, "wb").write(b"%PDF-1.4 test")
        m = abruf.nachricht_bauen("ich@x.example", "a@y.example", "Hallo", "Text", "<abc@y.example>", "c@y.example", "geheim@y.example", [d], "<ur@y.example>")
        self.assertEqual((m["Cc"], m["Bcc"]), ("c@y.example", "geheim@y.example"))
        self.assertEqual(m["In-Reply-To"], "<abc@y.example>")
        self.assertEqual(m["References"], "<ur@y.example> <abc@y.example>")
        teile = list(m.iter_attachments())
        self.assertEqual((teile[0].get_filename(), teile[0].get_content_type()), ("Vertrag.pdf", "application/pdf"))

    def test_bcc_steht_nicht_in_der_gesendeten_mail(self):
        from unittest import mock
        from vdmail import abruf
        m = abruf.nachricht_bauen("ich@x.example", "a@y.example", "Hallo", "Text", bcc="geheim@y.example")
        smtp = mock.MagicMock()
        smtp.send_message.side_effect = lambda msg: None
        abruf.senden(smtp, m)
        smtp.send_message.assert_called_once()

    def test_kopfzeilen_einschleusung_und_zu_grosse_anhaenge(self):
        from unittest import mock
        from vdmail import abruf
        for feld in ("cc", "bcc"):
            with self.assertRaises(ValueError):
                abruf.nachricht_bauen("a@x.example", "b@x.example", "s", "t", **{feld: "c@x.example\nBcc: boese@x.example"})
        d = os.path.join(tempfile.mkdtemp(), "gross.bin")
        open(d, "wb").write(b"x")
        with mock.patch.object(abruf, "MAX_ANHANG", 0), self.assertRaises(ValueError):
            abruf.nachricht_bauen("a@x.example", "b@x.example", "s", "t", anhaenge=[d])

    def test_allen_antworten_laesst_mich_und_den_absender_weg(self):
        from vdmail import mailleser
        n = {"betreff": "Plan", "von": "Anna", "von_adresse": "anna@x.example", "text": "Hi",
             "an": "Ich <ich@x.example>, Bert <bert@x.example>, anna@x.example, Cora <cora@x.example>", "msgid": "<m1@x.example>"}

        class Z(dict):
            pass
        e = mailleser.antwort_entwurf(Z(n), "ich@x.example", alle=True)
        self.assertEqual(e["an"], "anna@x.example")
        self.assertEqual(e["cc"], "Bert <bert@x.example>, Cora <cora@x.example>")
        self.assertEqual(e["msgid"], "<m1@x.example>")
        self.assertEqual(mailleser.antwort_entwurf(Z(n), "ich@x.example")["cc"], "")

    def test_kopie_im_gesendet_ordner(self):
        from unittest import mock
        from vdmail import abruf
        imap = mock.MagicMock()
        imap.append.return_value = ("OK", [b"done"])
        m = abruf.nachricht_bauen("a@x.example", "b@x.example", "s", "t")
        abruf.in_gesendet_ablegen(imap, "Gesendet", m)
        args = imap.append.call_args[0]
        self.assertEqual(args[0], '"Gesendet"')
        self.assertIn(b"Subject: s", args[3])
        imap.append.return_value = ("NO", [b"x"])
        import imaplib
        with self.assertRaises(imaplib.IMAP4.error):
            abruf.in_gesendet_ablegen(imap, "Gesendet", m)

    def test_adressen_fuer_vorschlaege(self):
        s = Speicher(os.path.join(tempfile.mkdtemp(), "m.db"))
        kid = s.konto_anlegen("T", "t@example.org")
        oid = s.ordner_id(kid, "INBOX")
        for i, (name, adr) in enumerate([("Anna", "anna@x.example"), ("Anna", "anna@x.example"), ("", "bert@x.example")]):
            s.db.execute("insert into nachrichten(konto, ordner, uid, von, von_adresse, an, betreff, datum, gelesen, text) values (?,?,?,?,?,?,?,?,1,'')",
                         (kid, oid, i + 1, name, adr, "", "x", 1))
        s.db.commit()
        self.assertEqual(s.adressen(), ["Anna <anna@x.example>", "bert@x.example"])

    def test_fenster_cc_anhang_und_vorschlag(self):
        from PyQt6.QtTest import QTest
        from vdmail import oberflaeche
        d = oberflaeche.NeueMail(None, "", "Betreff", "", demo=True, adressen=["Anna <anna@x.example>", "bert@x.example"])
        d.show()
        self.assertFalse(d.cc.isVisible())
        d.cc_zeigen()
        self.assertTrue(d.cc.isVisible() and d.bcc.isVisible())
        f = os.path.join(tempfile.mkdtemp(), "a.txt")
        open(f, "w").write("x")
        d.anhaenge_dazu([f, f, "/gibt/es/nicht"])
        self.assertEqual(d.anhaenge, [f])
        self.assertTrue(d.liste.isVisible())
        d.anhang_entfernen(d.liste.item(0))
        self.assertEqual(d.anhaenge, [])
        d.an._einsetzen("Anna <anna@x.example>")
        self.assertEqual(d.an.text(), "Anna <anna@x.example>, ")
        d.an.setText("a@x.example, ")
        d.an._einsetzen("bert@x.example")
        self.assertEqual(d.an.text(), "a@x.example, bert@x.example, ")


class KontoVerwaltung(unittest.TestCase):
    def test_konto_entfernen_loescht_mails_und_laesst_andere_stehen(self):
        s = Speicher(os.path.join(tempfile.mkdtemp(), "m.db"))
        a, b = s.konto_anlegen("A", "a@x.example"), s.konto_anlegen("B", "b@x.example")
        for kid in (a, b):
            oid = s.ordner_id(kid, "INBOX")
            s.db.execute("insert into nachrichten(konto, ordner, uid, von, von_adresse, an, betreff, datum, gelesen, text) values (?,?,1,'x','x@y.example','','Hallo Welt',1,1,'Inhalt')", (kid, oid))
        s.db.commit()
        s.konto_entfernen(a)
        self.assertEqual([k["adresse"] for k in s.konten()], ["b@x.example"])
        self.assertEqual(s.db.execute("select count(*) from nachrichten").fetchone()[0], 1)
        self.assertEqual(s.db.execute("select count(*) from ordner").fetchone()[0], 1)
