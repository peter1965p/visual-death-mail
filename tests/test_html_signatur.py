"""HTML-Signaturen: bereinigen, als HTML-Mail mit eingebettetem Logo senden, aus Thunderbird übernehmen, im Verfassen-Fenster zeigen."""
import base64
import email
import email.policy
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PyQt6.QtGui import QColor, QImage  # noqa: E402
from PyQt6.QtWidgets import QApplication  # noqa: E402

from vdmail import abruf, oberflaeche, signatur, thunderbird  # noqa: E402
from vdmail.speicher import Speicher  # noqa: E402

app = QApplication.instance() or QApplication([])


def logo_daten(art="PNG") -> str:
    from PyQt6.QtCore import QBuffer, QByteArray, QIODevice
    img = QImage(40, 20, QImage.Format.Format_RGB32)
    img.fill(QColor("#3b8cff"))
    ba = QByteArray()
    b = QBuffer(ba)
    b.open(QIODevice.OpenModeFlag.WriteOnly)
    img.save(b, art)
    return base64.b64encode(bytes(ba)).decode()


def sig_html() -> str:
    return ('<table cellpadding="0" style="font-family: Arial; color:#333333"><tr><td style="padding-right:12px;border-right:2px solid #1a7fd4">'
            f'<img src="data:image/png;base64,{logo_daten()}" width="40" alt="Logo"></td>'
            '<td style="padding-left:12px"><div style="font-weight:700;color:#1a7fd4;font-size:16px">Peter Päffgen</div>'
            '<a href="https://paeffgen-it.de" style="color:#1a7fd4">paeffgen-it.de</a></td></tr></table>')


class Bereinigen(unittest.TestCase):
    def test_gefaehrliches_faellt_weg_der_rest_bleibt(self):
        roh = ('<div onclick="x()" style="color:#1a7fd4;position:absolute;background:url(http://evil/x)"><script>alert(1)</script>'
               '<a href="javascript:alert(1)">böse</a><a href="https://ok.de" onclick="y">gut</a><img src="http://evil/t.png">'
               '<iframe src="http://evil"></iframe><form><input></form>Text</div>')
        s = signatur.html_sauber(roh)
        for verboten in ("script", "javascript", "onclick", "position", "url(", "evil", "iframe", "form", "input"):
            self.assertNotIn(verboten, s)
        self.assertIn('href="https://ok.de"', s)
        self.assertIn("color:#1a7fd4", s)
        self.assertIn("Text", s)

    def test_bilder_nur_als_daten_oder_https_und_begrenzt(self):
        gut = f'<img src="data:image/png;base64,{logo_daten()}">'
        self.assertIn("data:image/png", signatur.html_sauber(gut))
        self.assertIn('src="https://x.de/l.png"', signatur.html_sauber('<img src="https://x.de/l.png">'))
        self.assertNotIn("<img", signatur.html_sauber('<img src="data:image/svg+xml;base64,PHN2Zz4=">'))
        self.assertNotIn("<img", signatur.html_sauber('<img src="data:image/png;base64,@@@@">'))
        gross = base64.b64encode(b"x" * (signatur.MAX_BILD_BYTES + 10)).decode()
        self.assertNotIn("<img", signatur.html_sauber(f'<img src="data:image/png;base64,{gross}">'))
        self.assertEqual(signatur.html_sauber(gut * 9).count("<img"), signatur.MAX_BILDER)

    def test_leer_und_kaputt(self):
        self.assertEqual(signatur.html_sauber("   "), "")
        self.assertIsInstance(signatur.html_sauber("<div><<<>>> &&& <td"), str)

    def test_thunderbird_signatur_bleibt_lesbar(self):
        s = signatur.html_sauber(sig_html())
        self.assertIn("<table", s)
        self.assertIn("border-right:2px solid #1a7fd4", s)
        self.assertIn("font-weight:700", s)


class Senden(unittest.TestCase):
    def test_html_mail_mit_logo_als_cid_und_textfassung(self):
        m = abruf.nachricht_bauen("ich@x.example", "a@y.example", "Hallo", "Hi Anna,\nbis bald", signatur_html=signatur.html_sauber(sig_html()))
        roh = m.as_bytes()
        n = email.message_from_bytes(roh, policy=email.policy.default)
        self.assertEqual(n.get_content_type(), "multipart/alternative")
        text = n.get_body(("plain",)).get_content()
        self.assertIn("Hi Anna,", text)
        self.assertIn("-- \nPeter Päffgen", text)
        self.assertIn("paeffgen-it.de", text)
        html = n.get_body(("html",)).get_content()
        self.assertIn("cid:", html)
        self.assertNotIn("data:image", html)
        self.assertIn("Hi Anna,<br>", html)
        bilder = [t for t in n.walk() if t.get_content_maintype() == "image"]
        self.assertEqual(len(bilder), 1)
        self.assertEqual(bilder[0].get_content_type(), "image/png")
        self.assertIn(bilder[0]["Content-ID"].strip("<>"), html)

    def test_mit_anhang_und_antwort_zitat(self):
        d = os.path.join(tempfile.mkdtemp(), "a.pdf")
        open(d, "wb").write(b"%PDF")
        text = "Danke!\n\nAnna schrieb:\n> Hallo Peter\n> wie geht's?"
        m = abruf.nachricht_bauen("ich@x.example", "a@y.example", "Re: Hallo", text, "<id@y>", anhaenge=[d], signatur_html=signatur.html_sauber(sig_html()))
        n = email.message_from_bytes(m.as_bytes(), policy=email.policy.default)
        self.assertEqual([t.get_filename() for t in n.iter_attachments()], ["a.pdf"])
        html = n.get_body(("html",)).get_content()
        self.assertLess(html.index("Danke!"), html.index("Peter Päffgen"))        # Signatur unter dem eigenen Text …
        self.assertLess(html.index("Peter Päffgen"), html.index("Anna schrieb:"))  # … aber über dem Zitat
        self.assertIn("<blockquote", html)

    def test_ohne_html_signatur_bleibt_es_eine_textmail(self):
        m = abruf.nachricht_bauen("ich@x.example", "a@y.example", "Hallo", "Text")
        self.assertEqual(m.get_content_type(), "text/plain")

    def test_text_wird_im_html_maskiert(self):
        m = abruf.nachricht_bauen("ich@x.example", "a@y.example", "s", "<script>alert(1)</script> https://x.de/a?b=1&c=2", signatur_html="<b>Sig</b>")
        html = email.message_from_bytes(m.as_bytes(), policy=email.policy.default).get_body(("html",)).get_content()
        self.assertNotIn("<script>", html)
        self.assertIn("&lt;script&gt;", html)
        self.assertIn('href="https://x.de/a?b=1&amp;c=2"', html)


class ThunderbirdImport(unittest.TestCase):
    PREFS = {"mail.identity.id1.useremail": "a@x.de", "mail.identity.id1.fullName": "Anna",
             "mail.identity.id2.useremail": "B@X.de", "mail.identity.id2.fullName": "Bert", "mail.identity.id2.htmlSigFormat": True,
             "mail.identity.id2.htmlSigText": "<b>Bert</b>",
             "mail.identity.id3.useremail": "c@x.de", "mail.identity.id3.htmlSigFormat": False, "mail.identity.id3.htmlSigText": "Gruß\nCora",
             "mail.identity.id4.useremail": "d@x.de", "mail.identity.id4.htmlSigText": "  "}

    def test_lesen(self):
        s = thunderbird.signaturen_lesen(self.PREFS)
        self.assertEqual(set(s), {"b@x.de", "c@x.de"})
        self.assertEqual(s["b@x.de"]["html"], "<b>Bert</b>")
        self.assertEqual(s["c@x.de"]["text"], "Gruß\nCora")

    def test_aus_prefs_datei(self):
        import json
        d = tempfile.mkdtemp()
        zeilen = [f'user_pref("{k}", {json.dumps(v)});' for k, v in self.PREFS.items()]
        open(os.path.join(d, "prefs.js"), "w").write("\n".join(zeilen).replace("true", "true"))
        s = thunderbird.signaturen_lesen(thunderbird.prefs_lesen(__import__("pathlib").Path(d) / "prefs.js"))
        self.assertEqual(s["b@x.de"]["html"], "<b>Bert</b>")


class Dialog(unittest.TestCase):
    def setUp(self):
        self.s = Speicher(os.path.join(tempfile.mkdtemp(), "m.db"))
        self.k1 = self.s.konto_einrichten("Firma", "peter@x.de", "peter@x.de", "imap.x.de", "smtp.x.de")
        self.k2 = self.s.konto_einrichten("Privat", "anna@x.de", "anna@x.de", "imap.x.de", "smtp.x.de")

    def test_html_speichern_und_laden(self):
        d = oberflaeche.SignaturDialog(None, self.s)
        d.liste.setCurrentRow(0)
        adr = d.konten[0]["adresse"]
        d.quelle.setPlainText(sig_html() + "<script>x</script>")
        d.speichern()
        k = [x for x in self.s.konten() if x["adresse"] == adr][0]
        self.assertIn("<table", k["signatur_html"])
        self.assertNotIn("script", k["signatur_html"])
        self.assertTrue(d.liste.item(0).text().startswith("✓"))
        d2 = oberflaeche.SignaturDialog(None, self.s)
        d2.liste.setCurrentRow(0)
        self.assertIn("Peter Päffgen", d2.vorschau.toPlainText())
        self.assertEqual(d2.reiter.currentIndex(), 1)

    def test_alle_aus_thunderbird(self):
        d = oberflaeche.SignaturDialog(None, self.s)
        fund = {"peter@x.de": {"name": "Peter", "html": sig_html()}, "anna@x.de": {"name": "Anna", "text": "Liebe Grüße\nAnna"}}
        with mock.patch.object(d, "_thunderbird", return_value=fund):
            d.alle_aus_thunderbird()
        k = {x["adresse"]: x for x in self.s.konten()}
        self.assertIn("<table", k["peter@x.de"]["signatur_html"])
        self.assertEqual(k["anna@x.de"]["signatur"], "Liebe Grüße\nAnna")
        self.assertIn("2 Signaturen", d.meldung.text())

    def test_nichts_gefunden(self):
        d = oberflaeche.SignaturDialog(None, self.s)
        with mock.patch.object(d, "_thunderbird", return_value={}):
            d.liste.setCurrentRow(0)
            d.aus_thunderbird()
        self.assertIn("keine Signatur", d.meldung.text())


class Verfassen(unittest.TestCase):
    def test_html_konto_zeigt_vorschau_und_keinen_text(self):
        s = Speicher(os.path.join(tempfile.mkdtemp(), "m.db"))
        k1 = s.konto_einrichten("Firma", "peter@x.de", "peter@x.de", "imap.x.de", "smtp.x.de")
        k2 = s.konto_einrichten("Privat", "anna@x.de", "anna@x.de", "imap.x.de", "smtp.x.de")
        s.signatur_html_setzen(k1, sig_html())
        s.signatur_setzen(k2, "Gruß Anna")
        konten = s.konten()
        firma = next(k for k in konten if k["id"] == k1)
        d = oberflaeche.NeueMail(None, "", "", "", demo=True, konto=firma, absender=konten)
        d.show()
        self.assertTrue(d.sig_vorschau.isVisible())
        self.assertNotIn("Peter Päffgen", d.text.toPlainText())           # kommt nicht in den Text, sondern als HTML dahinter
        self.assertIn("Peter Päffgen", d.sig_vorschau.toPlainText())
        d.von.setCurrentIndex(next(i for i, k in enumerate(d.absender) if k["adresse"] == "anna@x.de"))
        self.assertFalse(d.sig_vorschau.isVisible())
        self.assertIn("Gruß Anna", d.text.toPlainText())                   # Textkonto: Signatur im Text
        d.von.setCurrentIndex(next(i for i, k in enumerate(d.absender) if k["adresse"] == "peter@x.de"))
        self.assertTrue(d.sig_vorschau.isVisible())
        self.assertNotIn("Gruß Anna", d.text.toPlainText())


if __name__ == "__main__":
    unittest.main()
