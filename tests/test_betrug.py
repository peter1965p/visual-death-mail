import tempfile
import time
import unittest
from pathlib import Path

from vdmail import betrug, mailleser
from vdmail.speicher import Speicher

ICH = {"peter@example.org"}


def mail(**k):
    m = {"von": "Anna Beispiel", "von_adresse": "anna@firma.de", "an": "peter@example.org", "betreff": "Angebot", "text": "Hallo Peter, anbei das Angebot.", "anhaenge": []}
    m.update(k)
    if isinstance(m["anhaenge"], list):
        m["anhaenge"] = "\n".join(m["anhaenge"])
    return m


KHLOE = dict(von="Khloe", von_adresse="x@ultra.example", an="", text="Mein Name ist Khloe, ich bin !AGE. Ich lasse mein Foto. Ich suche eine ernsthafte Beziehung.")


class Betrug(unittest.TestCase):
    def test_normale_mail_bleibt_unbehelligt(self):
        self.assertEqual(betrug.urteil(mail(), ICH)[0], 0)

    def test_lockmail_ohne_bekannte_adresse(self):
        for adresse in ("x@ultra.example", "ganz.anders@neu.example"):
            self.assertGreaterEqual(betrug.urteil(mail(**{**KHLOE, "von_adresse": adresse}), ICH)[1], betrug.VERSCHIEBEN)

    def test_marke_und_druck(self):
        m = mail(von="PayPal Service", von_adresse="info@irgendwo.example", text="Ihr Konto gesperrt. Verifizieren Sie: [hier](http://203.0.113.9/login)")
        self.assertGreaterEqual(betrug.urteil(m, ICH)[1], betrug.VERSCHIEBEN)

    def test_umlaut_domain_ist_kein_betrug(self):
        m = mail(text="[www.gebührenfrei.de](https://xn--gebhrenfrei-vhb.de/a)")
        self.assertEqual(betrug.urteil(m, ICH)[0], 0)

    def test_falsches_linkziel_bleibt_sichtbar(self):
        text, _ = mailleser.html_zu_text('<a href="https://boese.example/x">www.sparkasse.de</a>')
        self.assertIn("boese.example", text)
        self.assertTrue(any("boese.example" in g for g in betrug.urteil(mail(text=text), ICH)[2]))

    def test_aussortieren_erst_alles_dann_neues_und_nie_bekannte(self):
        with tempfile.TemporaryDirectory() as d:
            s = Speicher(Path(d) / "m.db")
            k = s.konto_anlegen("Ich", "peter@example.org")
            inbox, _spam, sent = s.ordner_id(k, "INBOX"), s.ordner_id(k, "Spam"), s.ordner_id(k, "Sent")
            jetzt = int(time.time())
            basis = dict(KHLOE, datum=jetzt, anhaenge=[])
            s.speichern(k, inbox, 1, dict(basis, msgid="a"))
            s.speichern(k, inbox, 2, dict(basis, msgid="b", datum=jetzt - 30 * 86400))
            s.speichern(k, inbox, 3, dict(basis, msgid="c", von_adresse="freund@example.net"))
            s.speichern(k, sent, 4, dict(basis, msgid="d", an="freund@example.net"))
            geschoben = []
            n = betrug.aussortieren(None, s, k, "INBOX", inbox, 0, lambda imap, quelle, uid, ziel: geschoben.append((uid, ziel)))
            self.assertEqual((n, sorted(geschoben)), (2, [(1, "Spam"), (2, "Spam")]))      # auch die alte
            s.speichern(k, inbox, 9, dict(basis, msgid="e"))
            geschoben.clear()
            n = betrug.aussortieren(None, s, k, "INBOX", inbox, 9, lambda imap, quelle, uid, ziel: geschoben.append(uid))
            self.assertEqual((n, geschoben), (0, []))      # danach nur noch, was nach ab_uid kommt
            s.schliessen()


class PrivatpostAlsSupport(unittest.TestCase):
    def punkte(self, von, adresse):
        m = {"von": von, "von_adresse": adresse, "an": "ich@beispiel.de", "betreff": "Nie wieder teuer", "text": "", "anhaenge": ""}
        return betrug.urteil(m, {"ich@beispiel.de"})[1]

    def test_magazin_von_support_bei_msn_fliegt(self):
        self.assertGreaterEqual(self.punkte("Der Haut-Report", "support@msn.com"), betrug.VERSCHIEBEN)

    def test_echte_leute_und_echte_absender_bleiben(self):
        for von, adresse in (("Anna Muster", "anna@msn.com"), ("Microsoft Support", "support@outlook.com"),
                             ("Haut-Report", "support@beispiel.de")):
            self.assertLess(self.punkte(von, adresse), betrug.VERSCHIEBEN, adresse)


if __name__ == "__main__":
    unittest.main()
