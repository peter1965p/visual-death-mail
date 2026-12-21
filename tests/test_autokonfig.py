"""Server automatisch finden (ohne Netz: gefälschte Abrufe)."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from vdmail import autokonfig as ak  # noqa: E402

GMX = """<clientConfig version="1.1"><emailProvider id="beispiel.example"><domain>beispiel.example</domain>
 <incomingServer type="pop3"><hostname>pop.beispiel.example</hostname><port>995</port><socketType>SSL</socketType><username>%EMAILADDRESS%</username></incomingServer>
 <incomingServer type="imap"><hostname>imap.beispiel.example</hostname><port>143</port><socketType>STARTTLS</socketType><username>%EMAILLOCALPART%</username></incomingServer>
 <incomingServer type="imap"><hostname>imap.beispiel.example</hostname><port>993</port><socketType>SSL</socketType><username>%EMAILLOCALPART%</username></incomingServer>
 <incomingServer type="imap"><hostname>klartext.beispiel.example</hostname><port>143</port><socketType>plain</socketType></incomingServer>
 <outgoingServer type="smtp"><hostname>smtp.beispiel.example</hostname><port>587</port><socketType>STARTTLS</socketType><username>%EMAILLOCALPART%</username></outgoingServer>
 <outgoingServer type="smtp"><hostname>smtp.beispiel.example</hostname><port>465</port><socketType>SSL</socketType><username>%EMAILLOCALPART%</username></outgoingServer>
</emailProvider></clientConfig>"""


class Lesen(unittest.TestCase):
    def test_mozilla_format_bevorzugt_ssl_und_verwirft_klartext(self):
        k = ak.mozilla_lesen(GMX, "max@beispiel.example")
        self.assertEqual((k.imap_host, k.imap_port, k.imap_sicherheit), ("imap.beispiel.example", 993, "ssl"))
        self.assertEqual((k.smtp_host, k.smtp_port, k.smtp_sicherheit), ("smtp.beispiel.example", 465, "ssl"))
        self.assertEqual(k.benutzer, "max")                       # %EMAILLOCALPART%

    def test_kaputtes_xml_und_fehlende_server(self):
        self.assertIsNone(ak.mozilla_lesen("kein xml <<<", "a@b.example"))
        self.assertIsNone(ak.mozilla_lesen("<clientConfig><emailProvider/></clientConfig>", "a@b.example"))

    def test_domain_von(self):
        self.assertEqual(ak.domain_von(" Max@Beispiel.Example "), "beispiel.example")
        self.assertEqual(ak.domain_von("ohne"), "")


class Finden(unittest.TestCase):
    keinnetz = staticmethod(lambda url: None)
    kein_dig = staticmethod(lambda d: "")
    nichts = staticmethod(lambda h, p: False)

    def test_eingebaute_liste_mit_benutzername(self):
        k = ak.finden("max@gmx.de", holen=self.keinnetz, dig=self.kein_dig, verbindbar=self.nichts)
        self.assertEqual((k.imap_host, k.benutzer), ("imap.gmx.net", "max@gmx.de"))
        self.assertEqual(ak.finden("a@gmail.com", holen=self.keinnetz, dig=self.kein_dig, verbindbar=self.nichts).oauth, "google")

    def test_mozilla_datenbank(self):
        angefragt = []

        def holen(url):
            angefragt.append(url)
            return GMX if "autoconfig.thunderbird.net" in url else None
        k = ak.finden("max@beispiel.example", holen=holen, dig=self.kein_dig, verbindbar=self.nichts)
        self.assertEqual(k.imap_host, "imap.beispiel.example")
        self.assertEqual(k.quelle, "Mozilla-Anbieterdatenbank")
        self.assertTrue(angefragt[0].endswith("/v1.1/beispiel.example"))   # nur die Domain geht raus, nie die Adresse
        self.assertNotIn("max", angefragt[0])

    def test_konfiguration_des_anbieters_selbst(self):
        k = ak.finden("x@firma.example", holen=lambda u: GMX if u.startswith("https://autoconfig.firma.example") else None,
                      dig=self.kein_dig, verbindbar=self.nichts)
        self.assertEqual(k.quelle, "Konfiguration von firma.example")

    def test_google_workspace_ueber_den_mx_eintrag(self):
        k = ak.finden("x@firma.example", holen=self.keinnetz, dig=lambda d: "10 aspmx.l.google.com.\n20 alt1.aspmx.l.google.com.\n", verbindbar=self.nichts)
        self.assertEqual((k.imap_host, k.oauth), ("imap.gmail.com", "google"))

    def test_anbieter_ueber_den_mx_eintrag_in_der_mozilla_datenbank(self):
        k = ak.finden("x@kunde.example", holen=lambda u: GMX if u.endswith("/hoster.example") else None,
                      dig=lambda d: "10 mx1.hoster.example.\n", verbindbar=self.nichts)
        self.assertEqual(k.imap_host, "imap.beispiel.example")
        self.assertIn("hoster.example", k.quelle)

    def test_raten_nur_mit_verschluesselten_ports(self):
        offen = {("mail.klein.example", 993), ("mail.klein.example", 587)}
        k = ak.finden("x@klein.example", holen=self.keinnetz, dig=self.kein_dig, verbindbar=lambda h, p: (h, p) in offen)
        self.assertEqual((k.imap_host, k.smtp_host, k.smtp_port, k.smtp_sicherheit), ("mail.klein.example", "mail.klein.example", 587, "starttls"))
        self.assertIn("geraten", k.quelle)

    def test_nichts_gefunden(self):
        self.assertIsNone(ak.finden("x@gibtsnicht.example", holen=self.keinnetz, dig=self.kein_dig, verbindbar=self.nichts))
        self.assertIsNone(ak.finden("kaputt", holen=self.keinnetz, dig=self.kein_dig, verbindbar=self.nichts))

    def test_nur_https_wird_abgerufen(self):
        self.assertIsNone(ak._http("http://autoconfig.example/mail/config-v1.1.xml"))


if __name__ == "__main__":
    unittest.main()
