"""Strg+V im Schreibfenster: Bilder landen im Text, Dateien als Anhang, Text bleibt Text."""
import email
import os
import tempfile
import unittest
from email import policy

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PyQt6.QtCore import QMimeData, Qt, QUrl
from PyQt6.QtGui import QColor, QImage
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication

from vdmail import abruf
from vdmail.oberflaeche import NeueMail

app = QApplication.instance() or QApplication([])


def bild(farbe="red"):
    b = QImage(120, 60, QImage.Format.Format_RGB32)
    b.fill(QColor(farbe))
    return b


class Einfuegen(unittest.TestCase):
    def setUp(self):
        self.d = NeueMail(None)
        self.d.show()
        self.d.text.setFocus()

    def tearDown(self):
        self.d.hide()

    def strg_v(self, mime):
        QApplication.clipboard().setMimeData(mime)
        QTest.keyClick(self.d.text, Qt.Key.Key_V, Qt.KeyboardModifier.ControlModifier)

    def strg_v_bild(self, farbe="red"):
        m = QMimeData()
        m.setImageData(bild(farbe))
        self.strg_v(m)

    def mail(self, sig=""):
        m = abruf.nachricht_bauen("a@example.org", "b@example.org", "Test", self.d.text.toPlainText(), anhaenge=self.d.anhaenge,
                                  signatur_html=sig, bilder=self.d.bilder_im_text())
        return email.message_from_bytes(m.as_bytes(), policy=policy.default)

    def test_bild_steht_an_seiner_stelle_in_der_mail(self):
        QTest.keyClicks(self.d.text, "Oben ")
        self.strg_v_bild()
        QTest.keyClicks(self.d.text, " unten")
        self.assertEqual(self.d.text.toPlainText(), "Oben [Bild 1] unten")
        self.assertEqual(self.d.liste.count(), 1)
        for sig in ("", "<p>Gruß</p>"):
            m = self.mail(sig)
            h = m.get_body(("html",)).get_content()
            self.assertNotIn("[Bild 1]", h)
            self.assertLess(h.index("Oben"), h.index("<img"))
            self.assertLess(h.index("<img"), h.index("unten"))
            img, = [t for t in m.walk() if t.get_content_type() == "image/png"]
            self.assertIn("cid:" + img["Content-ID"].strip("<>"), h)
            b = QImage.fromData(img.get_content())
            self.assertEqual((b.width(), b.height(), b.pixelColor(5, 5).name()), (120, 60, "#ff0000"))
            self.assertIn("[Bild 1]", m.get_body(("plain",)).get_content())

    def test_zwei_bilder_und_eins_wieder_weg(self):
        self.strg_v_bild()
        self.strg_v_bild("blue")
        self.assertEqual(self.d.liste.count(), 2)
        self.d.anhang_entfernen(self.d.liste.item(0))
        self.assertEqual(self.d.text.toPlainText(), "[Bild 2]")
        self.assertEqual(self.d.liste.count(), 1)
        self.assertEqual(len([t for t in self.mail().walk() if t.get_content_type() == "image/png"]), 1)

    def test_datei_wird_anhang(self):
        p = os.path.join(tempfile.mkdtemp(), "beleg.pdf")
        open(p, "wb").write(b"%PDF-1.4")
        m = QMimeData()
        m.setUrls([QUrl.fromLocalFile(p)])
        m.setText(p)
        self.strg_v(m)
        self.assertEqual((self.d.anhaenge, self.d.text.toPlainText()), ([p], ""))

    def test_text_bleibt_text(self):
        m = QMimeData()
        m.setText("Hallo")
        m.setImageData(bild())
        self.strg_v(m)
        self.assertEqual((self.d.text.toPlainText(), self.d.bilder), ("Hallo", {}))
        self.assertEqual(self.mail().get_content_type(), "text/plain")


if __name__ == "__main__":
    unittest.main()
