"""Hauptfenster mit Leiste, Adressbuch und Einstellungen (Beispielpostfach, ohne Bildschirm und ohne eigene Einstellungsdatei)."""
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PyQt6.QtCore import QSettings  # noqa: E402
from PyQt6.QtTest import QTest  # noqa: E402
from PyQt6.QtWidgets import QApplication  # noqa: E402

from vdmail import demo, einstellungen_ansicht, oberflaeche  # noqa: E402
from vdmail.speicher import Speicher  # noqa: E402

app = QApplication.instance() or QApplication([])
QSettings.setDefaultFormat(QSettings.Format.IniFormat)
QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope, tempfile.mkdtemp())


class Fenster(unittest.TestCase):
    def setUp(self):
        QSettings("visual-death", "mail").clear()
        self.pfad = os.path.join(tempfile.mkdtemp(), "m.db")
        self.s = Speicher(self.pfad)
        demo.fuellen(self.s)
        self.f = oberflaeche.Hauptfenster(self.s, self.pfad, demo=True)
        self.f.show()
        QTest.qWait(50)

    def tearDown(self):
        self.f.close()

    def test_leiste_hat_alle_eintraege_und_schaltet_die_ansichten(self):
        self.assertEqual(list(self.f.leiste.knoepfe), ["mail", "abrufen", "ki", "kalender", "adressbuch", "einstellungen"])
        self.f.adressbuch_zeigen()
        self.assertIs(self.f.seiten.currentWidget(), self.f.adressbuch)
        self.assertTrue(self.f.leiste.knoepfe["adressbuch"][0].property("aktiv"))
        self.f.kalender_zeigen()
        self.assertTrue(self.f.leiste.knoepfe["kalender"][0].property("aktiv"))
        self.f.mail_zeigen()
        self.assertTrue(self.f.leiste.knoepfe["mail"][0].property("aktiv"))

    def test_leiste_klappt_auf_und_zu_ohne_den_inhalt_zu_verschieben(self):
        l = self.f.leiste
        QTest.qWait(250)
        l.anim.stop()                       # der unsichtbare Test-Zeiger hat sie beim Zeigen schon einmal aufgeklappt
        l.offen = False
        l._text()
        l.setGeometry(0, 0, 52, l.parentWidget().height())
        breite_inhalt = self.f.seiten.geometry().x()
        self.assertEqual(l.width(), 52)
        self.assertEqual(l.knoepfe["kalender"][0].text(), "📅")
        l.enterEvent(None)
        QTest.qWait(300)
        self.assertGreater(l.width(), 150)
        self.assertIn("Kalender", l.knoepfe["kalender"][0].text())
        self.assertEqual(self.f.seiten.geometry().x(), breite_inhalt)      # Inhalt bleibt, wo er war
        l.underMouse = lambda: False        # im Test sitzt der unsichtbare Mauszeiger auf der Leiste
        from unittest import mock
        with mock.patch.object(type(l), "enterEvent", lambda self, e: None):   # sonst meldet der Test-Zeiger sofort wieder „drüber“
            l._zuklappen()
            QTest.qWait(300)
        self.assertEqual(l.width(), 52)

    def test_seitenleiste_hat_die_alten_knoepfe_nicht_mehr(self):
        texte = {b.text() for b in self.f.findChildren(oberflaeche.QPushButton)}
        for weg in ("⟳  Abrufen", "＋  Konto", "📅  Kalender", "⚙  Schalter", "✍  Signaturen", "✦  KI-Tagesübersicht"):
            self.assertNotIn(weg, texte)
        self.assertNotIn("＋  Neue Mail", texte)   # steht jetzt im Band
        self.assertEqual(self.f.b_neu.text(), "Neue Mail")

    def test_band_hat_reiter_und_die_knoepfe_der_mail(self):
        self.assertEqual(list(self.f.band.reiter_knoepfe), ["Start", "Ansicht"])
        self.assertTrue(self.f.b_loesch.isVisibleTo(self.f.band))
        self.assertFalse(self.f.b_antwort.isEnabled())      # ohne gewählte Mail
        self.f.liste.setCurrentIndex(self.f.modell.index(0))
        self.assertTrue(self.f.b_antwort.isEnabled())
        self.f.band.waehlen(1)
        self.assertIs(self.f.band.seiten.currentIndex(), 1)

    def test_beschriftung_mit_symbol_bleibt_kompatibel(self):
        self.f.b_traut.setText("🛡  Vertraut ✓")
        self.assertEqual(self.f.b_traut.text().strip(), "Vertraut ✓")

    def test_filter_ungelesen_und_markiert(self):
        alle = len(self.f.modell.zeilen)
        self.f.filtern("ungelesen")
        self.assertTrue(all(not z["gelesen"] for z in self.f.modell.zeilen))
        self.assertLessEqual(len(self.f.modell.zeilen), alle)
        self.f.filtern("markiert")
        self.assertTrue(all(z["markiert"] for z in self.f.modell.zeilen))
        self.f.filtern("alle")
        self.assertEqual(len(self.f.modell.zeilen), alle)
        self.assertTrue(self.f.chips["alle"].isChecked())

    def test_sortieren_behaelt_den_filter(self):
        self.f.filtern("ungelesen")
        n = len(self.f.modell.zeilen)
        self.f.sortieren("alt")
        self.assertEqual(len(self.f.modell.zeilen), n)
        self.assertTrue(self.f.sortknoepfe["alt"].isChecked())
        self.assertFalse(self.f.sortknoepfe["neu"].isChecked())

    def test_lesebereich_rechts_und_unten_wird_gemerkt(self):
        from PyQt6.QtCore import Qt
        self.f.lesebereich("unten")
        self.assertEqual(self.f.teiler.orientation(), Qt.Orientation.Vertical)
        self.assertEqual(QSettings("visual-death", "mail").value("lesebereich"), "unten")
        self.f.lesebereich("rechts")
        self.assertEqual(self.f.teiler.orientation(), Qt.Orientation.Horizontal)

    def test_rechtsklick_menue_waehlt_die_mail_und_bietet_loeschen(self):
        from PyQt6.QtWidgets import QMenu
        gezeigt = {}

        def merke(menue, *a):
            gezeigt["texte"] = [x.text() for x in menue.actions() if not x.isSeparator()]
            gezeigt["aktiv"] = {x.text(): x.isEnabled() for x in menue.actions() if not x.isSeparator()}
        pos = self.f.liste.visualRect(self.f.modell.index(1)).center()
        with mock.patch.object(QMenu, "exec", merke):
            self.f.liste_menue(pos)
        self.assertEqual(self.f.liste.currentIndex().row(), 1)
        self.assertTrue(any("Löschen" in t for t in gezeigt["texte"]))
        self.assertTrue(any("Antworten" in t for t in gezeigt["texte"]))
        self.assertTrue(next(v for t, v in gezeigt["aktiv"].items() if "Antworten" in t and "Allen" not in t))

    def test_bilder_automatisch_ist_standard_und_laesst_sich_abschalten(self):
        self.assertTrue(self.f.bilder_auto)
        self.assertTrue(self.f.b_auto.isChecked())
        self.f.bilder_automatisch(False)
        self.assertFalse(self.f.bilder_auto)
        self.assertEqual(QSettings("visual-death", "mail").value("bilder_auto"), "0")
        self.f.bilder_automatisch(True)
        self.assertTrue(self.f.bilder_auto)

    def test_auto_bilder_laedt_nur_fuer_die_noch_gewaehlte_mail(self):
        self.f.liste.setCurrentIndex(self.f.modell.index(0))
        z = self.f.aktuelle()
        with mock.patch.object(self.f, "bilder_laden") as laden:
            self.f._auto_bilder(z["id"] + 99999)   # inzwischen andere Mail gewählt
            laden.assert_not_called()
            self.f._auto_bilder(z["id"])
            laden.assert_called_once_with(still=True)

    def test_nur_text_mail_wird_gemerkt_und_bleibt_still(self):
        self.f.liste.setCurrentIndex(self.f.modell.index(0))
        nid = self.f.aktuelle()["id"]
        self.f.bilder_fertig(nid, "", {}, 0, oberflaeche.NUR_TEXT, still=True)
        self.assertEqual(self.f.s.nachricht(nid)["hat_html"], 0)
        self.assertNotIn("nur Text", self.f.statuszeile.text())
        self.f.bilder_fertig(nid, "<p>x</p>", {}, 0, "", still=True)
        self.assertEqual(self.f.s.nachricht(nid)["hat_html"], 1)
        self.assertIn(nid, self.f.bilder_cache)

    def test_ordnerleiste_ausblenden(self):
        self.f.ordnerleiste(False)
        self.assertFalse(self.f.seite.isVisible())
        self.f.ordnerleiste(True)
        self.assertTrue(self.f.seite.isVisible())

    def test_avatar_farbe_ist_pro_absender_stabil(self):
        from vdmail.band import avatar_daten
        self.assertEqual(avatar_daten("Marie Köhler", "m@x.example"), avatar_daten("Marie Köhler", "m@x.example"))
        self.assertEqual(avatar_daten("Marie Köhler", "m@x.example")[0], "MK")
        self.assertEqual(avatar_daten("", "jonas.weber@y.example")[0], "JW")
        self.assertEqual(avatar_daten(None, None)[0], "?")

    def test_aussehen_gilt_sofort(self):
        self.f.aussehen_anwenden({**self.f.aussehen, "akzent": "gruen", "schrift": "DejaVu Sans", "groesse": 16, "abruf_minuten": 10, "hell": True})
        st = self.f.styleSheet()
        self.assertIn("#39ff14", st)
        self.assertIn("font-size: 16px", st)
        self.assertIn("DejaVu Sans", st)
        self.assertEqual(self.f.auto.interval(), 600_000)
        self.assertTrue(self.f.hell)

    def test_ordnerbaum_rechtsklick_bietet_je_knoten_passende_aktionen(self):
        konto = self.f.baum_aktionen(("kopf", 1))
        self.assertIn("abrufen", konto[0][0])
        self.assertTrue(any("Kontoeinstellungen" in t for t, _ in konto))
        ordner = self.f.baum_aktionen((1, 7))
        self.assertTrue(any("des Ordners als gelesen" in t for t, _ in ordner))
        self.assertFalse(any("Kontoeinstellungen" in t for t, _ in ordner))
        self.assertEqual(len(self.f.baum_aktionen((1, "still"))), 1)        # nur Abrufen
        self.assertEqual(self.f.baum_aktionen(None), [])

    def test_ordner_gelesen_markiert_nur_den_gewaehlten_ordner(self):
        s = self.f.s
        z = s.db.execute("select konto, ordner, count(*) as n from nachrichten where gelesen=0 group by konto, ordner").fetchall()
        self.assertTrue(z, "die Beispieldaten brauchen ungelesene Mails")
        konto, ordner, n = z[0]["konto"], z[0]["ordner"], z[0]["n"]
        sonst = "select count(*) from nachrichten where gelesen=0 and not (konto=? and ordner=?)"
        vorher = s.db.execute(sonst, (konto, ordner)).fetchone()[0]
        self.assertEqual(s.ordner_gelesen(konto, ordner), n)
        self.assertEqual(s.db.execute(sonst, (konto, ordner)).fetchone()[0], vorher)
        self.assertEqual(s.ordner_gelesen(konto, ordner), 0)
        s.ordner_gelesen(konto)                                              # ohne Ordner: das ganze Konto
        self.assertEqual(s.db.execute("select count(*) from nachrichten where gelesen=0 and konto=?", (konto,)).fetchone()[0], 0)

    def test_adressbuch_und_kalender_haben_ein_menueband(self):
        self.f.adressbuch_zeigen()
        ab = self.f.adressbuch
        self.assertEqual(list(ab.band.reiter_knoepfe), ["Start"])
        for k in (ab.b_neu, ab.b_speichern, ab.b_loeschen, ab.b_mail, ab.b_aus_mails, ab.b_vcard):
            self.assertIsNotNone(k)
        self.f.kalender_zeigen()
        pl = self.f.planung
        self.assertEqual(list(pl.band.reiter_knoepfe), ["Start", "Ansicht"])
        pl.zeigen(1)                                                         # Monat: Zeitraum-Knöpfe aus, Zoom aus
        self.assertFalse(pl.b_heute.isEnabled())
        self.assertFalse(pl.b_zoom_ein.isEnabled())
        pl.zeigen(2)                                                         # Projekte: Aufgabe an, Projektwahl sichtbar
        self.assertTrue(pl.b_aufgabe.isEnabled())
        self.assertFalse(pl.wahl.isHidden())
        pl.zeigen(0)
        self.assertTrue(pl.b_heute.isEnabled())
        self.assertTrue(pl.wahl.isHidden())

    def test_einstellungen_haben_reiter_statt_liste(self):
        e = QSettings("visual-death", "mail")
        d = einstellungen_ansicht.EinstellungenDialog(self.f, e, self.f.aussehen_anwenden, [], "Schrift")
        self.assertEqual(list(d.band.reiter_knoepfe), ["Design", "Schrift", "Allgemein"])
        self.assertEqual(d.stapel.currentIndex(), 1)
        d.band.waehlen(2)
        self.assertEqual(d.stapel.currentIndex(), 2)

    def test_einstellungen_speichern_und_lesen(self):
        e = QSettings("visual-death", "mail")
        d = einstellungen_ansicht.EinstellungenDialog(self.f, e, self.f.aussehen_anwenden, [], None)
        d._akzent("blau")
        d.groesse.setValue(15)
        d.abruf.setCurrentIndex(einstellungen_ansicht.ABRUF_MINUTEN.index(5))
        gelesen = einstellungen_ansicht.lesen(QSettings("visual-death", "mail"))
        self.assertEqual((gelesen["akzent"], gelesen["groesse"], gelesen["abruf_minuten"]), ("blau", 15, 5))
        self.assertEqual(self.f.auto.interval(), 300_000)

    def test_kaputte_werte_fallen_auf_den_standard_zurueck(self):
        e = QSettings("visual-death", "mail")
        e.setValue("akzent", "pink")
        e.setValue("schrift_groesse", "abc")
        e.setValue("abruf_minuten", 7)
        g = einstellungen_ansicht.lesen(e)
        self.assertEqual((g["akzent"], g["groesse"], g["abruf_minuten"]), ("orange", 13, 2))
        e.setValue("schrift_groesse", 99)
        self.assertEqual(einstellungen_ansicht.lesen(e)["groesse"], 20)

    def test_adressbuch_seite_speichert_und_schreibt(self):
        self.f.adressbuch_zeigen()
        a = self.f.adressbuch
        a.felder["name"].setText("Anna")
        a.felder["adresse"].setText("anna@x.de")
        a.speichern()
        self.assertEqual([k["adresse"] for k in self.s.adressbuch.liste()], ["anna@x.de"])
        a.felder["adresse"].setText("kaputt")
        a.speichern()
        self.assertIn("gültige Adresse", a.meldung.text())


if __name__ == "__main__":
    unittest.main()


class Zusammenhalt(unittest.TestCase):
    def test_klassen_und_methoden_sind_da(self):
        """Beim Umbau war einmal die Kalender-Abgleich-Klasse verloren gegangen; das Programm meldete es erst im Log."""
        self.assertTrue(hasattr(oberflaeche, "KalenderThread"))
        for name in ("kalender_verbinden", "pruefen", "entfernen", "aufbauen"):
            self.assertTrue(hasattr(oberflaeche.KontenSeite, name), name)
        self.assertFalse(hasattr(oberflaeche.KalenderThread, "pruefen"))


class Doppelordner(unittest.TestCase):
    """Die Gmail-Altlasten aus dem echten Postfach: je Rolle mehrere Ordner, die zweiten leer."""
    ORDNER = {"INBOX": 5, "[Google Mail]/Entw&APw-rfe": 4, "Drafts": 7, "Entw&APw-rfe": 0, "Trash": 18, "[Gmail]/Trash": 0,
              "[Google Mail]/Papierkorb": 0, "[Google Mail]/Spam": 467, "Junk": 0, "Junk-E-Mail": 0, "[Google Mail]/Gesendet": 3,
              "Notes": 0, "Work": 0}

    def setUp(self):
        QSettings("visual-death", "mail").clear()

    def baue(self, ordner):
        self.pfad = os.path.join(tempfile.mkdtemp(), "m.db")
        s = Speicher(self.pfad)
        kid = s.konto_einrichten("T", "t@gmail.com", "t@gmail.com", "imap.gmail.com", "smtp.gmail.com")
        for name, n in ordner.items():
            oid = s.ordner_id(kid, name)
            for i in range(n):
                s.db.execute("insert into nachrichten(konto, ordner, uid, von, von_adresse, an, betreff, datum, gelesen, text) values (?,?,?,'a','a@b.de','','x',1,1,'')", (kid, oid, i + 1))
        s.db.commit()
        f = oberflaeche.Hauptfenster(s, self.pfad, demo=False)
        f.auto.stop()
        return f

    def namen(self, f):
        liste = []
        def lauf(it):
            for i in range(it.childCount()):
                c = it.child(i)
                liste.append(c.text(0).split("  ", 1)[-1])
                lauf(c)
        for i in range(f.baum.topLevelItemCount()):
            lauf(f.baum.topLevelItem(i))
        return liste

    def test_leere_doppel_sind_weg_gefuellte_zusammengefasst(self):
        f = self.baue(self.ORDNER)
        n = self.namen(f)
        f.close()
        self.assertEqual(n.count("Entwürfe"), 1)        # beide mit Mails (4 und 7) in einem Eintrag
        self.assertEqual(n.count("Papierkorb"), 1)      # nur der mit den 18 Mails
        self.assertEqual(n.count("Spam"), 1)            # Junk und Junk-E-Mail (leer) weg, Spam mit 467 bleibt
        self.assertIn("Notes", n)                        # eigene leere Ordner bleiben
        self.assertIn("Work", n)

    def test_zusammengefasst_zeigt_mails_aus_beiden(self):
        f = self.baue(self.ORDNER)
        (haupt, ids), = [(h, i) for h, i in f.zusammen.items()]
        self.assertEqual(len(ids), 2)
        self.assertEqual(len(f._nachrichten(haupt)), 11)
        konto = f.s.konten()[0]["id"]
        f.sel = (konto, haupt)
        f.ordner_laden()
        f.auffrischen()
        self.assertEqual((f.sel, len(f.modell.zeilen)), ((konto, haupt), 11))
        f.alles_gelesen(konto, haupt)
        self.assertTrue(all(z["gelesen"] for z in f._nachrichten(haupt)))
        f.close()

    def test_einer_je_rolle_bleibt_auch_wenn_alle_leer(self):
        f = self.baue({"INBOX": 1, "Trash": 0, "[Gmail]/Trash": 0, "Drafts": 0})
        n = self.namen(f)
        f.close()
        self.assertEqual(n.count("Papierkorb"), 1)
        self.assertEqual(n.count("Entwürfe"), 1)

    def test_schalter_aus_zeigt_alles_wieder(self):
        f = self.baue(self.ORDNER)
        f.einst.setValue("ordner_leer_aus", "0")
        f._ordner_fuellen()
        n = self.namen(f)
        f.close()
        self.assertEqual(n.count("Papierkorb"), 3)
        self.assertEqual(n.count("Entwürfe"), 3)


class Standardabsender(unittest.TestCase):
    """In „Alle Konten“ startete eine neue Mail mit dem ersten Konto nach Namen, auch wenn nur ein anderes eine Signatur hat."""
    def setUp(self):
        QSettings("visual-death", "mail").clear()
        self.pfad = os.path.join(tempfile.mkdtemp(), "m.db")
        self.s = Speicher(self.pfad)
        self.a = self.s.konto_einrichten("Peter", "a@gmail.com", "a@gmail.com", "imap.x", "smtp.x")
        self.b = self.s.konto_einrichten("Peter Paeffgen", "b@firma.de", "b@firma.de", "imap.y", "smtp.y")
        self.f = oberflaeche.Hauptfenster(self.s, self.pfad, demo=False)
        self.f.auto.stop()

    def tearDown(self):
        self.f.close()

    def test_ohne_wahl_gewinnt_das_konto_mit_signatur(self):
        self.assertEqual(self.f.standard_absender()["adresse"], "a@gmail.com")      # keine Signatur irgendwo: das erste
        self.s.signatur_html_setzen(self.b, "<b>Peter</b>")
        self.assertEqual(self.f.standard_absender()["adresse"], "b@firma.de")

    def test_wahl_aus_den_einstellungen_gewinnt(self):
        self.s.signatur_html_setzen(self.b, "<b>Peter</b>")
        self.f.einst.setValue("standard_absender", "A@Gmail.com")
        self.assertEqual(self.f.standard_absender()["adresse"], "a@gmail.com")
        self.f.einst.setValue("standard_absender", "gibt@es.nicht")
        self.assertEqual(self.f.standard_absender()["adresse"], "b@firma.de")         # unbekannte Wahl fällt zurück

    def test_neue_mail_nimmt_signatur_des_standardkontos(self):
        self.s.signatur_html_setzen(self.b, "<b>Peter</b>")
        self.f.alle = True
        self.f.konto = None
        gesehen = {}
        with mock.patch.object(oberflaeche.NeueMail, "exec", lambda d: gesehen.update(konto=d.konto["adresse"], sig=d.sig_html)):
            self.f.neue_mail()
        self.assertEqual(gesehen["konto"], "b@firma.de")
        self.assertIn("Peter", gesehen["sig"])

    def test_auswahl_in_den_einstellungen(self):
        seite = oberflaeche.KontenSeite(None, self.s, lambda: None, self.f.einst)
        i = seite.standard.findData("b@firma.de")
        seite.standard.setCurrentIndex(i)
        self.assertEqual(str(self.f.einst.value("standard_absender")), "b@firma.de")
