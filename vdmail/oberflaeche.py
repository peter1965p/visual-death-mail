"""Qt-Oberfläche: drei Spalten (Ordner, Liste, Leser), Suche beim Tippen, KI-Tagesübersicht. Kein Web, keine Browser-Engine."""
import sys
import os
import html
import re
import subprocess
import time
from pathlib import Path
from datetime import datetime

from PyQt6.QtCore import QSettings, QAbstractListModel, QModelIndex, QRect, QRectF, QSize, Qt, QThread, QTimer, QUrl, pyqtSignal
from PyQt6.QtGui import QImage, QTextDocument, QIcon, QLinearGradient, QPainterPath, QPixmap, QColor, QDesktopServices, QFont, QFontMetrics, QKeySequence, QPainter, QPen, QShortcut
from PyQt6.QtWidgets import (QSystemTrayIcon, QApplication, QComboBox, QDialog, QFrame, QHBoxLayout, QLabel, QLineEdit, QListView, QListWidget, QListWidgetItem,
                             QMainWindow, QMessageBox, QPlainTextEdit, QPushButton, QSplitter, QStyledItemDelegate, QTextBrowser,
                             QVBoxLayout, QWidget, QFormLayout, QFileDialog, QCheckBox, QStackedWidget)

import json

from . import VERSION, ablage, abruf, aufruf, bilder, einladung, gkalender, google, kalender, kalender_ansicht, karte, ki, mailleser, schluessel, thunderbird, todespost, update_ui

BLAU, ORANGE, GRUEN = "#5aa0e6", "#f5a623", "#39ff14"  # Grün nur für „NEU“
ICON = Path(__file__).parent / "assets" / "vdmail.svg"
SPLASH_BILD = Path(__file__).parent / "assets" / "splash_pinguin.jpg"


class Splash(QWidget):
    """Startbild: der Pinguin mit der Brille rechts, links Name und was gerade passiert."""
    def __init__(self):
        super().__init__()
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.SplashScreen)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setFixedSize(600, 340)
        self.bild = QPixmap(str(SPLASH_BILD))
        self.status = "Starte …"
        self.anteil = 0.0
        screen = QApplication.primaryScreen().availableGeometry()
        self.move(screen.center() - self.rect().center())

    def melde(self, text, anteil):
        self.status, self.anteil = text, anteil
        self.repaint()
        QApplication.processEvents()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        form = QPainterPath()
        form.addRoundedRect(QRectF(self.rect()).adjusted(1, 1, -1, -1), 18, 18)
        p.fillPath(form, QColor("#14161c"))
        p.save()
        p.setClipPath(form)
        p.drawPixmap(QRectF(290, 0, 310, 340), self.bild, QRectF(self.bild.rect()))
        verlauf = QLinearGradient(290, 0, 390, 0)
        verlauf.setColorAt(0, QColor(20, 22, 28, 255))
        verlauf.setColorAt(1, QColor(20, 22, 28, 0))
        p.fillRect(QRectF(290, 0, 100, 340), verlauf)
        p.restore()
        p.setPen(QPen(QColor("#2f3340"), 1))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(form)
        f = QFont()
        f.setPixelSize(34)
        f.setBold(True)
        p.setFont(f)
        p.setPen(QColor("#e7e8ec"))
        p.drawText(QRectF(32, 78, 270, 46), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, "Visual Death")
        p.setPen(QColor("#ff9a2e"))
        p.drawText(QRectF(32, 118, 270, 46), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, "Mail")
        f.setPixelSize(14)
        f.setBold(False)
        p.setFont(f)
        p.setPen(QColor("#9a9eab"))
        p.drawText(QRectF(34, 168, 250, 40), Qt.AlignmentFlag.AlignLeft | Qt.TextFlag.TextWordWrap, "Alle Konten, blitzschnell, kein Web")
        f.setPixelSize(12)
        p.setFont(f)
        p.drawText(QRectF(34, 262, 250, 18), Qt.AlignmentFlag.AlignLeft, self.status)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#262a35"))
        p.drawRoundedRect(QRectF(34, 288, 240, 5), 2.5, 2.5)
        p.setBrush(QColor("#3b8cff"))
        p.drawRoundedRect(QRectF(34, 288, 240 * self.anteil, 5), 2.5, 2.5)
STIL = f"""
* {{ font-family: "Noto Sans", sans-serif; font-size: 13px; color: #e7e8ec; }}
QMainWindow, QWidget#grund {{ background: #1a1c22; }}
QWidget#seite {{ background: #1c1e24; border-right: 1px solid #383b47; }}
QLineEdit, QPlainTextEdit {{ background: #1d1f26; border: 1px solid #383b47; border-radius: 8px; padding: 8px 10px; }}
QLineEdit:focus, QPlainTextEdit:focus {{ border-color: {BLAU}; }}
QPushButton {{ background: transparent; border: 1px solid #383b47; border-radius: 8px; padding: 7px 14px; }}
QPushButton:hover {{ border-color: {BLAU}; }}
QPushButton#voll {{ background: {ORANGE}; color: #1a1c22; border-color: {ORANGE}; font-weight: 700; }}
QPushButton#blau {{ border-color: {BLAU}; color: {BLAU}; }}
QListWidget {{ background: transparent; border: 0; outline: 0; }}
QListWidget::item {{ padding: 8px 12px; border-radius: 8px; margin: 1px 6px; }}
QListWidget::item:selected {{ background: #2c303b; color: {ORANGE}; }}
QListView {{ background: #1a1c22; border: 0; outline: 0; }}
QTextBrowser {{ background: #1a1c22; border: 0; padding: 0; }}
QSplitter::handle {{ background: #383b47; width: 1px; }}
QLabel#klein {{ color: #9a9eab; font-size: 11px; }}
QFrame#karte {{ background: #252833; border: 1px solid #383b47; border-radius: 12px; }}
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: #383b47; border-radius: 4px; min-height: 30px; }}
QScrollBar::handle:vertical:hover {{ background: {BLAU}; }}
QScrollBar::add-line, QScrollBar::sub-line, QScrollBar::add-page, QScrollBar::sub-page {{ background: none; height: 0; width: 0; }}
QScrollBar:horizontal {{ height: 0; }}
QStatusBar {{ background: #1c1e24; color: #9a9eab; padding-left: 10px; }}
QStatusBar QLabel {{ color: #9a9eab; }}
"""


def kurz_datum(ts: int | None) -> str:
    if not ts:
        return ""
    d = datetime.fromtimestamp(ts)
    jetzt = datetime.now()
    if d.date() == jetzt.date():
        return d.strftime("%H:%M")
    if (jetzt.date() - d.date()).days < 7:
        return ("Mo", "Di", "Mi", "Do", "Fr", "Sa", "So")[d.weekday()] + d.strftime(" %H:%M")
    return d.strftime("%d.%m.%y")


class ListenModell(QAbstractListModel):
    def __init__(self):
        super().__init__()
        self.zeilen = []

    def setzen(self, zeilen):
        self.beginResetModel()
        self.zeilen = list(zeilen)
        self.endResetModel()

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.zeilen)

    def data(self, index, rolle=Qt.ItemDataRole.DisplayRole):
        if rolle == Qt.ItemDataRole.UserRole and index.isValid():
            return self.zeilen[index.row()]
        return None


class Zeile(QStyledItemDelegate):
    HOEHE = 74

    def sizeHint(self, option, index):
        return QSize(option.rect.width(), self.HOEHE)

    def paint(self, p: QPainter, option, index):
        z = index.data(Qt.ItemDataRole.UserRole)
        p.save()
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = option.rect.adjusted(6, 2, -6, -2)
        gewaehlt = bool(option.state & option.state.__class__.State_Selected)
        if gewaehlt:
            p.setBrush(QColor("#2c303b"))
            p.setPen(QPen(QColor(ORANGE), 1.4))
            p.drawRoundedRect(r, 9, 9)
        elif option.state & option.state.__class__.State_MouseOver:
            p.setBrush(QColor("#22252d"))
            p.setPen(Qt.PenStyle.NoPen)
            p.drawRoundedRect(r, 9, 9)
        ungelesen = not z["gelesen"]
        if ungelesen:
            p.setBrush(QColor(BLAU))
            p.setPen(Qt.PenStyle.NoPen)
            p.drawEllipse(r.left() + 9, r.top() + 14, 8, 8)
        x, breite = r.left() + 26, r.width() - 36
        fett, normal = QFont(option.font), QFont(option.font)
        fett.setBold(True)
        fett.setPointSizeF(10.2)
        normal.setPointSizeF(9.6)
        datum = kurz_datum(z["datum"])
        p.setFont(normal)
        dw = QFontMetrics(normal).horizontalAdvance(datum)
        p.setPen(QColor("#9a9eab"))
        p.drawText(QRect(r.right() - dw - 10, r.top() + 8, dw, 20), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, datum)
        p.setFont(fett if ungelesen else normal)
        p.setPen(QColor(ORANGE if ungelesen else "#c9ccd6"))
        p.drawText(QRect(x, r.top() + 8, breite - dw - 14, 20), Qt.AlignmentFlag.AlignVCenter,
                   QFontMetrics(p.font()).elidedText(z["von"] or "", Qt.TextElideMode.ElideRight, breite - dw - 14))
        zeile2 = QFont(fett if ungelesen else normal)
        p.setFont(zeile2)
        p.setPen(QColor("#e7e8ec" if ungelesen else "#aeb1bd"))
        icons = (" 📎" if z["anhang"] else "") + (" 🛡" if z["tracker"] else "")
        p.drawText(QRect(x, r.top() + 29, breite, 20), Qt.AlignmentFlag.AlignVCenter,
                   QFontMetrics(p.font()).elidedText((z["betreff"] or "") + icons, Qt.TextElideMode.ElideRight, breite))
        p.setFont(normal)
        kn = z["konto_name"] if "konto_name" in z.keys() else None
        if kn:  # in der gemeinsamen Ansicht: aus welchem Konto die Mail kommt
            tag = kn.split("@")[-1]
            tw = QFontMetrics(normal).horizontalAdvance(tag) + 12
            p.setBrush(QColor("#1f3350"))
            p.setPen(Qt.PenStyle.NoPen)
            p.drawRoundedRect(QRect(r.right() - tw - 8, r.top() + 49, tw, 17), 6, 6)
            p.setPen(QColor("#6fa8ff"))
            p.drawText(QRect(r.right() - tw - 8, r.top() + 49, tw, 17), Qt.AlignmentFlag.AlignCenter, tag)
            breite -= tw + 10
        p.setPen(QColor("#7d8190"))
        vorschau = " ".join((z["vorschau"] or "").split())
        p.drawText(QRect(x, r.top() + 49, breite, 18), Qt.AlignmentFlag.AlignVCenter,
                   QFontMetrics(normal).elidedText(vorschau, Qt.TextElideMode.ElideRight, breite))
        p.restore()


class KiThread(QThread):
    fertig = pyqtSignal(str, str)

    def __init__(self, speicher_pfad, anbieter):
        super().__init__()
        self.pfad, self.anbieter = speicher_pfad, anbieter

    def run(self):
        from .speicher import Speicher  # eigene Verbindung im Thread
        s = Speicher(self.pfad)
        text, quelle = ki.tagesuebersicht(s, self.anbieter)
        self.fertig.emit(text, quelle)


def imap_fuer(k):
    """Öffnet die IMAP-Verbindung eines Kontos (Kennwort oder Google-Token aus dem Schlüsselbund)."""
    if k["art"] == "google":
        return abruf.imap_verbinden(k["imap_server"], k["benutzer"] or k["adresse"], token=google.zugriff(k["adresse"], schluessel.holen))
    kennwort = schluessel.holen(k["adresse"])
    if not kennwort:
        raise RuntimeError("Kein Kennwort im Schlüsselbund. Bitte das Konto neu einrichten.")
    return abruf.imap_verbinden(k["imap_server"], k["benutzer"] or k["adresse"], kennwort, port=k["imap_port"] or 993)


class AnhangThread(QThread):
    """Holt eine Mail vom Server und zieht einen Anhang heraus."""
    fertig = pyqtSignal(str, bytes, str)

    def __init__(self, pfad, nid, nummer):
        super().__init__()
        self.pfad, self.nid, self.nummer = pfad, nid, nummer

    def run(self):
        from .speicher import Speicher
        try:
            s = Speicher(self.pfad)
            n = s.db.execute("select n.uid, n.konto, o.name from nachrichten n join ordner o on o.id = n.ordner where n.id=?", (self.nid,)).fetchone()
            k = s.db.execute("select * from konten where id=?", (n["konto"],)).fetchone()
            imap = imap_fuer(k)
            try:
                roh = abruf.roh_holen(imap, n["name"], n["uid"])
            finally:
                imap.logout()
            name, inhalt = mailleser.anhang_holen(roh, self.nummer)
            self.fertig.emit(name, inhalt, "")
        except Exception as e:  # noqa: BLE001
            self.fertig.emit("", b"", str(e)[:200])


class BilderThread(QThread):
    """Holt die Mail, bereinigt das HTML und lädt die Bilder (nur auf Wunsch oder bei vertrauten Absendern)."""
    fertig = pyqtSignal(int, str, object, int, str)

    def __init__(self, pfad, nid):
        super().__init__()
        self.pfad, self.nid = pfad, nid

    def run(self):
        from .speicher import Speicher
        try:
            s = Speicher(self.pfad)
            n = s.db.execute("select n.uid, n.konto, o.name from nachrichten n join ordner o on o.id = n.ordner where n.id=?", (self.nid,)).fetchone()
            k = s.db.execute("select * from konten where id=?", (n["konto"],)).fetchone()
            imap = imap_fuer(k)
            try:
                roh = abruf.roh_holen(imap, n["name"], n["uid"])
            finally:
                imap.logout()
            html_, quellen, cids, tracker = bilder.aufbereiten(roh)
            if html_ is None:
                return self.fertig.emit(self.nid, "", {}, 0, "Diese Mail hat nur Text, es gibt keine Bilder.")
            self.fertig.emit(self.nid, html_, bilder.bilder_holen(quellen, cids), tracker, "")
        except Exception as e:  # noqa: BLE001
            self.fertig.emit(self.nid, "", {}, 0, str(e)[:200])


class NachladeThread(QThread):
    """Holt in kleinen Stücken die älteren Mails nach, bis alle Konten vollständig sind; neue Mails haben immer Vorrang."""
    stand = pyqtSignal(str)

    def __init__(self, pfad):
        super().__init__()
        self.pfad, self.halt = pfad, False

    def run(self):
        from .speicher import Speicher
        s = Speicher(self.pfad)
        for k in [dict(r) for r in s.db.execute("select * from konten where imap_server is not null").fetchall()]:
            imap = None
            try:
                imap = imap_fuer(k)
                for o in s.db.execute("select id, name from ordner where konto=? order by name != 'INBOX'", (k["id"],)).fetchall():
                    runde = 0
                    while not self.halt:
                        offen = abruf.alte_holen(imap, s, k["id"], o["name"], o["id"])
                        if not offen:
                            break
                        self.stand.emit(f"Ältere Mails: {k['adresse']} · {abruf.utf7_dekodieren(o['name'])} · noch {offen:,}".replace(",", "."))
                        self.msleep(300)
                        runde += 1
                        if runde % 30 == 0:  # Verbindung (und Google-Token) auffrischen
                            imap.logout()
                            imap = imap_fuer(k)
                    if self.halt:
                        return
            except Exception as e:  # noqa: BLE001 – ein Konto darf die anderen nicht aufhalten; nächster Lauf macht weiter
                self.stand.emit(f"Nachladen {k['adresse']} pausiert: {str(e)[:80]}")
            finally:
                try:
                    if imap:
                        imap.logout()
                except Exception:  # noqa: BLE001
                    pass


class SchalterDialog(QDialog):
    """Pro Konto: im gemeinsamen Posteingang zeigen? Von der KI lesen lassen?"""
    def __init__(self, parent, speicher):
        super().__init__(parent)
        self.setWindowTitle("Konten-Schalter")
        self.resize(560, 300)
        lay = QVBoxLayout(self)
        for k in speicher.konten():
            z = QHBoxLayout()
            z.addWidget(QLabel(k["adresse"]), 1)
            for feld, name in (("gemeinsam", "In „Alle Konten“"), ("ki", "KI darf lesen")):
                c = QCheckBox(name)
                c.setChecked(bool(k[feld]))
                c.toggled.connect(lambda w, kid=k["id"], f=feld: speicher.schalter_setzen(kid, f, w))
                z.addWidget(c)
            if k["art"] == "google":
                kb = QPushButton("Kalender ✓" if k["kalender"] else "📅 Kalender verbinden")
                kb.clicked.connect(lambda _=False, konto=dict(k), knopf=kb: self.kalender_verbinden(speicher, konto, knopf))
                z.addWidget(kb)
            lay.addLayout(z)
        self.meldung = QLabel("")
        self.meldung.setWordWrap(True)
        lay.addWidget(self.meldung)
        lay.addStretch()
        fertig = QPushButton("Fertig")
        fertig.clicked.connect(self.accept)
        lay.addWidget(fertig)


class KalenderThread(QThread):
    """Gleicht die Google-Kalender aller verbundenen Konten ab."""
    fertig = pyqtSignal(str)

    def __init__(self, pfad):
        super().__init__()
        self.pfad = pfad

    def run(self):
        from .speicher import Speicher
        s = Speicher(self.pfad)
        texte = []
        for k in s.db.execute("select * from konten where kalender=1").fetchall():
            try:
                z = gkalender.abgleichen(s.db, k["id"], gkalender.anfrage_mit(google.zugriff(k["adresse"], schluessel.holen)))
                texte.append(f"Kalender abgeglichen: {z['neu']} neu, {z['geaendert']} geändert, {z['weg']} entfernt, {z['hoch']} zu Google")
            except Exception as e:  # noqa: BLE001
                texte.append(str(e)[:200])
        self.fertig.emit(" · ".join(texte) or "Noch kein Google-Kalender verbunden.")

    def kalender_verbinden(self, speicher, konto, knopf):
        roh = schluessel.holen(google.CLIENT_SCHLUESSEL)
        if not roh:
            return self.meldung.setText("Erst den Google-Client laden („Konto hinzufügen“).")
        c = json.loads(roh)
        knopf.setEnabled(False)
        self.gthread = GoogleThread(c["id"], c["secret"], konto["adresse"], zusatz=gkalender.SCOPE)

        def fertig(d):
            try:
                kalender_zugang_speichern(speicher, konto, d)
                knopf.setText("Kalender ✓")
                self.meldung.setText("Verbunden. Der Abgleich läuft beim nächsten Takt oder über „Google abgleichen“.")
            except Exception as e:  # noqa: BLE001
                fehler(str(e))

        def fehler(text):
            knopf.setEnabled(True)
            self.meldung.setText(text)

        self.gthread.fertig.connect(fertig)
        self.gthread.fehler.connect(fehler)
        self.gthread.start()


def kalender_zugang_speichern(speicher, konto: dict, d: dict):
    """Nach der Zustimmung mit Kalender-Recht: Token ersetzen und das Konto für den Abgleich vormerken."""
    if d["mail"].lower() != konto["adresse"].lower():
        raise google.GoogleFehler("Angemeldet wurde ein anderes Konto, nichts gespeichert.")
    schluessel.speichern("google:" + konto["adresse"], d["refresh_token"])
    google._zwischen[konto["adresse"]] = (d["access_token"], d["ablauf"])
    speicher.db.execute("update konten set kalender=1 where id=?", (konto["id"],))
    speicher.db.commit()


class AbrufThread(QThread):
    """Holt neue Mails aller Ordner aller Konten im Hintergrund; hat eine eigene Datenbankverbindung."""
    stand = pyqtSignal(str)
    neues = pyqtSignal()
    fertig = pyqtSignal(int, str)

    def __init__(self, pfad, konto_ids):
        super().__init__()
        self.pfad, self.ids = pfad, list(konto_ids)

    def run(self):
        from .speicher import Speicher
        s = Speicher(self.pfad)
        neu, fehler = 0, []
        for kid in self.ids:
            k = s.db.execute("select * from konten where id=?", (kid,)).fetchone()
            if not k or not k["imap_server"]:
                continue
            try:
                neu += self.konto_holen(s, k)
            except Exception as e:  # noqa: BLE001 – ein kaputtes Konto darf die anderen nicht aufhalten
                fehler.append(f"{k['adresse']}: {str(e)[:120]}")
        self.fertig.emit(neu if not fehler or neu else -1, "; ".join(fehler))

    def konto_holen(self, s, k):
        imap = imap_fuer(k)
        neu = 0
        try:
            for name in abruf.ordner_reihenfolge(abruf.ordner_namen(imap)):
                self.stand.emit(f"Abruf {k['adresse']}: {abruf.utf7_dekodieren(name)} …")
                oid = s.ordner_id(k["id"], name)
                neu += abruf.neue_holen(imap, s, k["id"], name, oid, fortschritt=lambda n, v, a=k["adresse"], o=name:
                                        (self.stand.emit(f"Abruf {a}: {abruf.utf7_dekodieren(o)} {n} von {v}"), self.neues.emit()))
                self.neues.emit()
        finally:
            try:
                imap.logout()
            except Exception:  # noqa: BLE001
                pass
        return neu


class GoogleThread(QThread):
    stand = pyqtSignal(str)
    fertig = pyqtSignal(dict)
    fehler = pyqtSignal(str)

    def __init__(self, client_id, client_secret, mail="", zusatz=""):
        super().__init__()
        self.c, self.mail, self.zusatz = (client_id, client_secret), mail, zusatz

    def run(self):
        try:
            self.fertig.emit(google.anmelden(*self.c, mail=self.mail, melden=self.stand.emit, zusatz=self.zusatz,
                                             oeffnen=lambda u: QDesktopServices.openUrl(QUrl(u))))
        except Exception as e:  # noqa: BLE001
            self.fehler.emit(str(e)[:300])


class GoogleZugang(QDialog):
    """Einmalig: Client-ID und Geheimnis aus dem eigenen Google-Cloud-Projekt. Landen im Schlüsselbund."""
    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle("Google-Zugang einrichten")
        self.resize(560, 380)
        lay = QVBoxLayout(self)
        t = QLabel("Damit sich das Programm mit Google anmelden darf, braucht es einen eigenen Zugang aus deinem Google-Cloud-Projekt:<br><br>"
                   "1. console.cloud.google.com → APIs &amp; Dienste → Anmeldedaten → <b>OAuth-Client-ID erstellen</b><br>"
                   "2. Anwendungstyp <b>Desktop-App</b><br>"
                   "3. Gmail-Zugriff erlauben (Zustimmungsbildschirm: dich als Testnutzer eintragen)<br>"
                   "4. Client-ID und Geheimnis hier einfügen<br><br>"
                   "Beides landet im Schlüsselbund des Systems, nicht in einer Datei.")
        t.setWordWrap(True)
        t.setTextFormat(Qt.TextFormat.RichText)
        lay.addWidget(t)
        f = QFormLayout()
        self.cid, self.geheim = QLineEdit(), QLineEdit()
        self.geheim.setEchoMode(QLineEdit.EchoMode.Password)
        f.addRow("Client-ID", self.cid)
        f.addRow("Geheimnis", self.geheim)
        lay.addLayout(f)
        lay.addStretch()
        leiste = QHBoxLayout()
        leiste.addStretch()
        ab = QPushButton("Abbrechen")
        ab.clicked.connect(self.reject)
        ok = QPushButton("Speichern")
        ok.setObjectName("voll")
        ok.clicked.connect(self.speichern)
        leiste.addWidget(ab)
        leiste.addWidget(ok)
        lay.addLayout(leiste)

    def speichern(self):
        i, g = self.cid.text().strip(), self.geheim.text().strip()
        if not i.endswith(".apps.googleusercontent.com") or not g:
            QMessageBox.warning(self, "Google", "Die Client-ID endet auf .apps.googleusercontent.com. Bitte beides vollständig einfügen.")
            return
        try:
            schluessel.speichern(google.CLIENT_SCHLUESSEL, json.dumps({"id": i, "secret": g}))
        except schluessel.SchluesselFehler as e:
            QMessageBox.warning(self, "Schlüsselbund", str(e))
            return
        self.accept()


class ThunderbirdImport(QDialog):
    """Konten aus Thunderbird übernehmen. Konten mit Kennwort werden samt Kennwort (lokal ausgelesen) angelegt; Google-Konten
    werden nur vorgemerkt, denn der Google-Zugang von Thunderbird gehört Thunderbird."""
    ART = {"imap": "mit Kennwort", "google": "Google", "oauth": "OAuth (nicht unterstützt)"}

    def __init__(self, parent, speicher):
        super().__init__(parent)
        self.s, self.google_adressen = speicher, []
        self.setWindowTitle("Aus Thunderbird übernehmen")
        self.resize(560, 420)
        lay = QVBoxLayout(self)
        self.liste = QListWidget()
        lay.addWidget(self.liste, 1)
        self.hinweis = QLabel("")
        self.hinweis.setObjectName("klein")
        self.hinweis.setWordWrap(True)
        lay.addWidget(self.hinweis)
        self.konten = []
        for pfad in thunderbird.profile():
            try:
                self.konten += [(pfad, k) for k in thunderbird.konten_lesen(thunderbird.prefs_lesen(pfad / "prefs.js"))]
            except OSError:
                continue
        bekannt = {k["adresse"] for k in self.s.konten()}
        for pfad, k in self.konten:
            it = QListWidgetItem(f"{k['adresse']}   ·   {k['imap_server']}   ·   {self.ART.get(k['art'], k['art'])}")
            ok = k["imap_sicherung"] == "ssl" and k["art"] != "oauth" and k["smtp_server"] and k["adresse"] not in bekannt
            it.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsUserCheckable if ok else Qt.ItemFlag.NoItemFlags)
            it.setCheckState(Qt.CheckState.Checked if ok else Qt.CheckState.Unchecked)
            it.setData(Qt.ItemDataRole.UserRole, len(self.liste_daten()))
            self.liste.addItem(it)
        self.hinweis.setText("Nicht auswählbar sind Konten, die es hier schon gibt, ohne TLS oder mit fremdem OAuth. "
                             "Die Kennwörter liest das Programm lokal aus Thunderbird (nur ohne Hauptkennwort) und legt sie im Schlüsselbund ab. "
                             "Thunderbird selbst bleibt unverändert." if self.konten else "Es wurde kein Thunderbird-Profil gefunden.")
        leiste = QHBoxLayout()
        leiste.addStretch()
        ab = QPushButton("Abbrechen")
        ab.clicked.connect(self.reject)
        self.ok = QPushButton("Auswahl übernehmen")
        self.ok.setObjectName("voll")
        self.ok.clicked.connect(self.uebernehmen)
        leiste.addWidget(ab)
        leiste.addWidget(self.ok)
        lay.addLayout(leiste)

    def liste_daten(self):
        return [i for i in range(self.liste.count())]

    def uebernehmen(self):
        gewaehlt = [self.konten[i] for i in range(self.liste.count())
                    if self.liste.item(i).checkState() == Qt.CheckState.Checked]
        pw, fehler, angelegt = {}, "", 0
        profile = {p for p, _ in gewaehlt}
        for p in profile:
            try:
                pw.update(thunderbird.kennwoerter_lesen(p))
            except thunderbird.ThunderbirdFehler as e:
                fehler = str(e)
        ohne = []
        for _, k in gewaehlt:
            if k["art"] == "google":
                self.google_adressen.append(k["adresse"])
                continue
            kennwort = pw.get(("imap", k["imap_server"], k["benutzer"]))
            if not kennwort:
                ohne.append(k["adresse"])
                continue
            try:
                schluessel.speichern(k["adresse"], kennwort)
            except schluessel.SchluesselFehler as e:
                return QMessageBox.warning(self, "Schlüsselbund", str(e))
            self.s.konto_einrichten(k["name"] or k["adresse"], k["adresse"], k["benutzer"], k["imap_server"], k["smtp_server"],
                                    k["imap_port"], k["smtp_port"])
            angelegt += 1
        meldung = f"{angelegt} Konto/Konten übernommen."
        if self.google_adressen:
            meldung += f"\n\nGoogle-Konten ({', '.join(self.google_adressen)}): bitte über „Mit Google anmelden“ verbinden."
        if ohne or fehler:
            meldung += "\n\nOhne Kennwort geblieben: " + (", ".join(ohne) or "–") + (f"\n{fehler}" if fehler else "") + "\nDas Kennwort kannst du im Konto-Dialog nachtragen."
        QMessageBox.information(self, "Thunderbird", meldung)
        self.accept() if angelegt else self.reject()


class KontoDialog(QDialog):
    ANBIETER = {"gmail.com": ("imap.gmail.com", "smtp.gmail.com"), "googlemail.com": ("imap.gmail.com", "smtp.gmail.com"),
                "gmx.de": ("imap.gmx.net", "mail.gmx.net"), "gmx.net": ("imap.gmx.net", "mail.gmx.net"),
                "web.de": ("imap.web.de", "smtp.web.de"), "outlook.com": ("outlook.office365.com", "smtp.office365.com"),
                "icloud.com": ("imap.mail.me.com", "smtp.mail.me.com")}

    def __init__(self, parent, speicher):
        super().__init__(parent)
        self.s = speicher
        self.setWindowTitle("Konto hinzufügen")
        self.resize(540, 440)
        f = QFormLayout()
        self.name, self.adresse, self.kennwort = QLineEdit(), QLineEdit(), QLineEdit()
        self.imap, self.smtp = QLineEdit(), QLineEdit()
        self.kennwort.setEchoMode(QLineEdit.EchoMode.Password)
        self.adresse.setPlaceholderText("du@beispiel.de")
        self.kennwort.setPlaceholderText("Kennwort oder App-Kennwort")
        for z, w in (("Name", self.name), ("Adresse", self.adresse), ("Kennwort", self.kennwort), ("IMAP-Server", self.imap), ("SMTP-Server", self.smtp)):
            f.addRow(z, w)
        hinweis = QLabel("Das Kennwort landet im Schlüsselbund des Systems, nicht in einer Datei. Bei Gmail, GMX und iCloud brauchst du ein App-Kennwort.")
        hinweis.setObjectName("klein")
        hinweis.setWordWrap(True)
        lay = QVBoxLayout(self)
        self.g_knopf = QPushButton("G   Mit Google anmelden")
        self.g_knopf.setObjectName("blau")
        self.g_knopf.clicked.connect(self.google_anmelden)
        lay.addWidget(self.g_knopf)
        j_knopf = QPushButton("Google-Client aus JSON-Datei laden …")
        j_knopf.clicked.connect(self.json_laden)
        lay.addWidget(j_knopf)
        if thunderbird.profile():
            tb = QPushButton("Konten aus Thunderbird übernehmen")
            tb.clicked.connect(self.aus_thunderbird)
            lay.addWidget(tb)
        self.g_status = QLabel("Für Gmail ohne App-Kennwort. Oder unten per Kennwort:")
        self.g_status.setObjectName("klein")
        lay.addWidget(self.g_status)
        lay.addLayout(f)
        lay.addWidget(hinweis)
        lay.addStretch()
        leiste = QHBoxLayout()
        leiste.addStretch()
        ab = QPushButton("Abbrechen")
        ab.clicked.connect(self.reject)
        ok = QPushButton("Konto speichern")
        ok.setObjectName("voll")
        ok.clicked.connect(self.speichern)
        leiste.addWidget(ab)
        leiste.addWidget(ok)
        lay.addLayout(leiste)
        self.adresse.textChanged.connect(self.vorschlag)

    def aus_thunderbird(self):
        d = ThunderbirdImport(self, self.s)
        d.exec()
        if d.google_adressen:
            self.adresse.setText(d.google_adressen[0])
            self.g_status.setText(f"Google-Konto {d.google_adressen[0]}: oben „Mit Google anmelden“ klicken.")
        if self.s.konten() and d.result() == QDialog.DialogCode.Accepted:
            self.accept()

    def json_laden(self):
        """Die von Google heruntergeladene Datei wählen; ID und Geheimnis kommen in den Schlüsselbund."""
        pfad, _ = QFileDialog.getOpenFileName(self, "Google-Client-Datei", str(Path.home() / "Downloads"), "Google-Client (client_secret*.json);;JSON (*.json)")
        if not pfad:
            return
        try:
            schluessel.speichern(google.CLIENT_SCHLUESSEL, json.dumps(google.client_aus_json(pfad)))
        except (google.GoogleFehler, schluessel.SchluesselFehler) as e:
            return self.g_status.setText(str(e))
        self.g_status.setText("Google-Client gespeichert. Die heruntergeladene Datei kannst du jetzt löschen.")

    def google_anmelden(self):
        if not schluessel.holen(google.CLIENT_SCHLUESSEL):
            if not GoogleZugang(self).exec():
                return
        c = json.loads(schluessel.holen(google.CLIENT_SCHLUESSEL))
        self.g_knopf.setEnabled(False)
        self.g_knopf.setText("Warte auf den Browser …")
        self.gthread = GoogleThread(c["id"], c["secret"], self.adresse.text().strip())
        self.gthread.stand.connect(self.g_status.setText)
        self.gthread.fertig.connect(self.google_fertig)
        self.gthread.fehler.connect(self.google_fehler)
        self.gthread.start()

    def google_fertig(self, d):
        mail = d["mail"] or self.adresse.text().strip()
        if "@" not in mail:
            return self.google_fehler("Google hat keine Adresse geliefert. Bitte oben die Adresse eintragen und noch einmal versuchen.")
        try:
            schluessel.speichern("google:" + mail, d["refresh_token"])
        except schluessel.SchluesselFehler as e:
            return self.google_fehler(str(e))
        google._zwischen[mail] = (d["access_token"], d["ablauf"])
        self.s.konto_einrichten(self.name.text().strip() or mail, mail, mail, "imap.gmail.com", "smtp.gmail.com", art="google")
        self.accept()

    def google_fehler(self, text):
        self.g_knopf.setEnabled(True)
        self.g_knopf.setText("G   Mit Google anmelden")
        self.g_status.setText("Anmeldung fehlgeschlagen.")
        QMessageBox.warning(self, "Google", text)

    def vorschlag(self, text):
        d = text.split("@")[-1].lower() if "@" in text else ""
        if d in self.ANBIETER and not self.imap.text():
            self.imap.setText(self.ANBIETER[d][0])
            self.smtp.setText(self.ANBIETER[d][1])
        elif d and not self.imap.text():
            self.imap.setPlaceholderText(f"imap.{d}")
            self.smtp.setPlaceholderText(f"smtp.{d}")

    def speichern(self):
        a, k = self.adresse.text().strip(), self.kennwort.text()
        imap = self.imap.text().strip() or self.imap.placeholderText()
        smtp = self.smtp.text().strip() or self.smtp.placeholderText()
        if "@" not in a or not k or not imap or not smtp:
            QMessageBox.warning(self, "Konto", "Bitte Adresse, Kennwort und Server ausfüllen.")
            return
        try:
            schluessel.speichern(a, k)
        except schluessel.SchluesselFehler as e:
            QMessageBox.warning(self, "Schlüsselbund", str(e))
            return
        self.s.konto_einrichten(self.name.text().strip() or a, a, a, imap, smtp)
        self.accept()


def punkt_symbol(farbe: str) -> QIcon:
    """Statuspunkt wie auf den Karten im Netzplan."""
    bild = QPixmap(24, 24)
    bild.fill(Qt.GlobalColor.transparent)
    p = QPainter(bild)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(farbe))
    p.drawEllipse(5, 5, 14, 14)
    p.end()
    return QIcon(bild)


def smtp_fuer(k):
    if k["art"] == "google":
        return abruf.smtp_verbinden_oauth(k["smtp_server"], k["benutzer"] or k["adresse"], google.zugriff(k["adresse"], schluessel.holen), k["smtp_port"] or 465)
    kennwort = schluessel.holen(k["adresse"])
    if not kennwort:
        raise RuntimeError("Kein Kennwort im Schlüsselbund.")
    return abruf.smtp_verbinden(k["smtp_server"], k["benutzer"] or k["adresse"], kennwort, k["smtp_port"] or 465)


class NeueMail(QDialog):
    def __init__(self, parent, an="", betreff="", text="", demo=True, konto=None):
        super().__init__(parent)
        self.konto = konto
        self.setWindowTitle("Neue Mail")
        self.resize(640, 520)
        self.demo = demo
        form = QFormLayout()
        self.an, self.betreff = QLineEdit(an), QLineEdit(betreff)
        form.addRow("An", self.an)
        form.addRow("Betreff", self.betreff)
        self.text = QPlainTextEdit(text)
        lay = QVBoxLayout(self)
        lay.addLayout(form)
        lay.addWidget(self.text, 1)
        leiste = QHBoxLayout()
        leiste.addStretch()
        ab = QPushButton("Abbrechen")
        ab.clicked.connect(self.reject)
        senden = QPushButton("Senden")
        senden.setObjectName("voll")
        senden.clicked.connect(self.senden)
        leiste.addWidget(ab)
        leiste.addWidget(senden)
        lay.addLayout(leiste)
        self.text.setFocus()

    def senden(self):
        if not self.an.text().strip() or "@" not in self.an.text():
            QMessageBox.warning(self, "Senden", "Bitte eine gültige Empfängeradresse eingeben.")
            return
        if self.demo or not self.konto or not self.konto["smtp_server"]:
            QMessageBox.information(self, "Demo", "Im Beispielpostfach wird nichts verschickt.\nMit einem echten Konto geht die Mail über SMTP raus.")
            return self.accept()
        k = self.konto
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            msg = abruf.nachricht_bauen(k["adresse"], self.an.text().strip(), self.betreff.text().strip(), self.text.toPlainText())
            smtp = smtp_fuer(k)
            try:
                abruf.senden(smtp, msg)
            finally:
                smtp.quit()
        except Exception as e:  # noqa: BLE001
            QApplication.restoreOverrideCursor()
            QMessageBox.warning(self, "Senden fehlgeschlagen", str(e)[:300])
            return
        QApplication.restoreOverrideCursor()
        self.accept()


class Hauptfenster(QMainWindow):
    def __init__(self, speicher, pfad, demo=False):
        super().__init__()
        self.s, self.pfad, self.demo = speicher, pfad, demo
        self.setWindowTitle(f"Visual Death Mail {VERSION}")
        self.resize(1360, 820)
        self.setStyleSheet(STIL)
        self.konto = (speicher.konten() or [None])[0]
        self.alle = len(speicher.konten()) > 1  # gemeinsamer Posteingang ist die Startansicht, sobald es mehrere Konten gibt
        if self.alle:
            self.konto = None
        self.ordner = None
        self.modell = ListenModell()
        self.ki_text = ""
        self.kopf_html = ""
        self.html_id = None
        self.letzte = None
        self.bilder_thread = None
        grund = QWidget()
        grund.setObjectName("grund")
        self.seiten = QStackedWidget()  # Mails und Planung im selben Fenster
        self.seiten.addWidget(grund)
        self.setCentralWidget(self.seiten)
        self.planung = None
        wurzel = QHBoxLayout(grund)
        wurzel.setContentsMargins(0, 0, 0, 0)
        wurzel.setSpacing(0)

        # Seitenleiste
        seite = QWidget()
        seite.setObjectName("seite")
        seite.setFixedWidth(232)
        sl = QVBoxLayout(seite)
        sl.setContentsMargins(0, 14, 0, 12)
        titel = QLabel(f'<span style="font-size:17px;font-weight:700;color:{BLAU}">Visual Death</span> '
                       f'<span style="font-size:17px;font-weight:700;color:{ORANGE}">Mail</span>')
        titel.setContentsMargins(16, 0, 0, 0)
        sl.addWidget(titel)
        self.kontowahl = QComboBox()
        self.kontowahl.setStyleSheet("QComboBox { margin: 4px 14px 10px 14px; padding: 6px 10px; border: 1px solid #383b47; border-radius: 8px; background: #1d1f26; }"
                                     "QComboBox QAbstractItemView { background: #1d1f26; selection-background-color: #2c303b; }")
        self.kontowahl.currentIndexChanged.connect(self.konto_gewaehlt)
        sl.addWidget(self.kontowahl)
        neu = QPushButton("＋  Neue Mail")
        neu.setObjectName("voll")
        neu.clicked.connect(lambda _=False: self.neue_mail())
        neu.setContentsMargins(12, 0, 12, 0)
        box = QHBoxLayout()
        box.setContentsMargins(14, 0, 14, 8)
        box.addWidget(neu)
        sl.addLayout(box)
        self.ordnerliste = QListWidget()
        self.ordnerliste.currentRowChanged.connect(self.ordner_gewaehlt)
        sl.addWidget(self.ordnerliste, 1)
        ab = QPushButton("⟳  Jetzt abrufen")
        ab.clicked.connect(self.abrufen)
        ko = QPushButton("＋  Konto hinzufügen")
        ko.clicked.connect(self.konto_hinzufuegen)
        for b_ in (ab, ko):
            bx = QHBoxLayout()
            bx.setContentsMargins(14, 0, 14, 6)
            bx.addWidget(b_)
            sl.addLayout(bx)
        kb = QPushButton("✦  KI-Tagesübersicht")
        kb.setObjectName("blau")
        kb.clicked.connect(self.ki_starten)
        box2 = QHBoxLayout()
        box2.setContentsMargins(14, 0, 14, 0)
        box2.addWidget(kb)
        sl.addLayout(box2)
        for text, ziel in (("📅  Kalender && Planer", self.kalender_zeigen), ("⚙  Konten-Schalter", self.schalter_zeigen)):
            knopf = QPushButton(text)
            knopf.clicked.connect(lambda _=False, z=ziel: z())
            bx = QHBoxLayout()
            bx.setContentsMargins(14, 6, 14, 0)
            bx.addWidget(knopf)
            sl.addLayout(bx)

        # Mitte
        mitte = QWidget()
        ml = QVBoxLayout(mitte)
        ml.setContentsMargins(10, 12, 10, 0)
        self.suche = QLineEdit()
        self.suche.setPlaceholderText("Suchen: Wörter, Absender, Rechnungsnummern …   (Strg+K)")
        self.suche.setClearButtonEnabled(True)
        ml.addWidget(self.suche)
        self.liste = QListView()
        self.liste.setModel(self.modell)
        self.liste.setItemDelegate(Zeile())
        self.liste.setUniformItemSizes(True)
        self.liste.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.liste.setMouseTracking(True)
        self.liste.setVerticalScrollMode(QListView.ScrollMode.ScrollPerPixel)
        ml.addWidget(self.liste, 1)
        self.liste.selectionModel().currentChanged.connect(self.mail_gewaehlt)

        # Leser
        rechts = QWidget()
        rl = QVBoxLayout(rechts)
        rl.setContentsMargins(0, 0, 0, 0)
        leiste = QHBoxLayout()
        leiste.setContentsMargins(18, 12, 18, 4)
        self.b_antwort = QPushButton("↩  Antworten")
        self.b_antwort.clicked.connect(self.antworten)
        self.b_stern = QPushButton("★  Markieren")
        self.b_stern.clicked.connect(self.markieren)
        self.b_ungelesen = QPushButton("●  Ungelesen")
        self.b_ungelesen.clicked.connect(self.ungelesen)
        self.b_bilder = QPushButton("🖼  Mit Bildern")
        self.b_bilder.setToolTip("Lädt die Bilder dieser Mail und zeigt sie an (Tracking-Pixel bleiben blockiert)")
        self.b_bilder.clicked.connect(lambda _=False: self.bilder_laden())
        self.einst = QSettings("visual-death", "mail")
        self.hell = self.einst.value("hell", "0") in ("1", 1, True, "true")
        self.b_modus = QPushButton()
        self.b_modus.setToolTip("Mails mit Bildern hell oder dunkel anzeigen")
        self.b_modus.clicked.connect(self.modus_umschalten)
        self.modus_text()
        self.b_termin = QPushButton("📅  Termin")
        self.b_termin.setToolTip("Termin aus dieser Mail anlegen")
        self.b_termin.clicked.connect(lambda _=False: self.termin_aus_mail())
        self.b_traut = QPushButton("🛡  Vertrauen")
        self.b_traut.setToolTip("Bilder dieses Absenders künftig automatisch zeigen")
        self.b_traut.clicked.connect(self.vertrauen_umschalten)
        for b in (self.b_antwort, self.b_stern, self.b_ungelesen, self.b_bilder, self.b_traut, self.b_modus, self.b_termin):
            b.setEnabled(False)
            leiste.addWidget(b)
        leiste.addStretch()
        rl.addLayout(leiste)
        # Leiste für Termineinladungen
        self.einl_box = QFrame()
        self.einl_box.setObjectName("einladung")
        # Karte wie im Netzplan: dunkle Fläche, blauer Rand, Knöpfe mit Statuspunkt
        self.einl_box.setStyleSheet(
            f"QFrame#einladung {{ background: #1e2028; border: 1px solid {BLAU}; border-radius: 12px; }}"
            "QLabel { border: 0; background: transparent; color: #e7e8ec; }"
            "QPushButton { background: #252832; color: #e7e8ec; border: 1px solid #383b47; border-radius: 9px; padding: 7px 16px; }"
            f"QPushButton:hover {{ border-color: {BLAU}; color: {BLAU}; }}"
            "QPushButton:disabled { color: #6b6f7c; border-color: #2d303a; }")
        eb = QVBoxLayout(self.einl_box)
        eb.setContentsMargins(16, 12, 16, 12)
        eb.setSpacing(6)
        self.einl_titel = QLabel()
        self.einl_titel.setWordWrap(True)
        self.einl_titel.setTextFormat(Qt.TextFormat.PlainText)
        self.einl_titel.setStyleSheet(f"color: {ORANGE}; font-weight: 700;")
        eb.addWidget(self.einl_titel)
        self.einl_text = QLabel()
        self.einl_text.setWordWrap(True)
        self.einl_text.setTextFormat(Qt.TextFormat.PlainText)
        eb.addWidget(self.einl_text)
        ez = QHBoxLayout()
        self.einl_knoepfe = {}
        for status, text, farbe in (("ACCEPTED", "Zusagen", "#3ecf8e"), ("TENTATIVE", "Vielleicht", ORANGE),
                                    ("DECLINED", "Absagen", "#f0716f"), ("NUR", "In den Kalender", BLAU)):
            kn = QPushButton("  " + text)
            kn.setIcon(punkt_symbol(farbe))
            kn.setCursor(Qt.CursorShape.PointingHandCursor)
            kn.clicked.connect(lambda _=False, st=status: self.einladung_antworten(st))
            ez.addWidget(kn)
            self.einl_knoepfe[status] = kn
        ez.addStretch()
        eb.addLayout(ez)
        self.einl_box.hide()
        rahmen = QHBoxLayout()
        rahmen.setContentsMargins(18, 4, 18, 0)
        rahmen.addWidget(self.einl_box)
        rl.addLayout(rahmen)
        self.einl = None
        self.einl_lader = []
        self.leser = QTextBrowser()
        self.leser.setOpenLinks(False)
        self.leser.anchorClicked.connect(self.link_geklickt)
        rl.addWidget(self.leser, 1)

        teiler = QSplitter()
        teiler.addWidget(mitte)
        teiler.addWidget(rechts)
        teiler.setSizes([470, 660])
        teiler.setChildrenCollapsible(False)
        wurzel.addWidget(seite)
        wurzel.addWidget(teiler, 1)

        self.statuszeile = QLabel("")
        self.statusBar().addWidget(self.statuszeile, 1)
        self.zeitgeber = QTimer(self, singleShot=True, interval=140)
        self.zeitgeber.timeout.connect(self.suchen)
        self.suche.textChanged.connect(lambda _: self.zeitgeber.start())
        QShortcut(QKeySequence("Ctrl+K"), self, self.suche.setFocus)
        QShortcut(QKeySequence("Ctrl+R"), self, self.abrufen)
        self.abruf_thread = None
        self.auffrisch_zeit = QTimer(self, singleShot=True, interval=1500)
        self.auffrisch_zeit.timeout.connect(self.auffrischen)
        self.auto = QTimer(self, interval=120_000)
        self.auto.timeout.connect(self.abrufen)
        if not demo:
            self.auto.start()
            QTimer.singleShot(400, self.abrufen)
        QShortcut(QKeySequence("Ctrl+N"), self, lambda: self.neue_mail())
        QShortcut(QKeySequence("Ctrl+T"), self, lambda: self.kalender_zeigen())
        self.nachlade_thread = None
        self.kalender_thread, self.kalender_nochmal = None, False
        self.kalender_takt = QTimer(self, interval=300_000)
        self.kalender_takt.timeout.connect(self.kalender_abgleichen)
        if not demo:
            self.kalender_takt.start()
            QTimer.singleShot(2000, self.kalender_abgleichen)
        self.erinnerung = QTimer(self, interval=30_000)
        self.erinnerung.timeout.connect(self.erinnern)
        if not demo:
            self.erinnerung.start()
        QApplication.instance().aboutToQuit.connect(self.aufraeumen)
        self.konten_laden()
        self.ordner_laden()
        self.start_ansicht()
        if not demo and not self.s.konten():  # erster Start: gleich beim Konto anfangen
            QTimer.singleShot(300, self.konto_hinzufuegen)

    # ---------- Daten ----------
    def konten_laden(self, waehle=None):
        self.kontowahl.blockSignals(True)
        self.kontowahl.clear()
        if len(self.s.konten()) > 1:
            self.kontowahl.addItem("✦  Alle Konten", 0)
        for k in self.s.konten():
            self.kontowahl.addItem(k["adresse"], k["id"])
        if waehle:
            i = self.kontowahl.findData(waehle)
        elif self.alle or (self.konto is None and len(self.s.konten()) > 1):
            i = 0
        else:
            i = self.kontowahl.findData(self.konto["id"] if self.konto else -1)
        self.kontowahl.setCurrentIndex(max(0, i))
        self.kontowahl.blockSignals(False)
        self.alle = self.kontowahl.currentData() == 0
        self.konto = None if self.alle else next((k for k in self.s.konten() if k["id"] == self.kontowahl.currentData()), None)

    def konto_gewaehlt(self, _):
        self.alle = self.kontowahl.currentData() == 0
        self.ordner = None
        self.konto = None if self.alle else next((k for k in self.s.konten() if k["id"] == self.kontowahl.currentData()), None)
        self.ordner_laden()

    def _nachrichten(self, ordner):
        """Mails der Ansicht: ein Ordner eines Kontos oder eine gemeinsame Ansicht über alle Konten."""
        if ordner == "still":
            return self.s.stille(None if self.alle or not self.konto else self.konto["id"])
        if isinstance(ordner, str):
            return self.s.sammel(ordner)
        return self.s.nachrichten(ordner)

    def _ordner_fuellen(self, waehle=None):
        """Baut die Ordnerliste neu auf; `waehle` ist die Ordner-ID, die markiert bleiben soll (sonst der Posteingang)."""
        self.ordnerliste.blockSignals(True)
        self.ordnerliste.clear()
        zeile = 0
        if self.alle:
            sym = {"inbox": "📥", "ungelesen": "●", "markiert": "★", "gesendet": "📤"}
            for n, (art, (gesamt, ungel)) in enumerate(self.s.sammel_zaehler().items()):
                it = QListWidgetItem(f"{sym[art]}  {self.s.ALLE[art][1]}" + (f"    {ungel}" if ungel and art != "gesendet" else ""))
                it.setData(Qt.ItemDataRole.UserRole, art)
                if ungel and art != "gesendet":
                    f = it.font()
                    f.setBold(True)
                    it.setFont(f)
                self.ordnerliste.addItem(it)
                if waehle is not None and art == waehle:
                    zeile = n
        elif self.konto:
            for n, o in enumerate(self.s.ordner_liste(self.konto["id"])):
                sym = {"INBOX": "📥", "Gesendet": "📤", "Rechnungen": "🧾"}.get(o["name"], "📁")
                name = "Posteingang" if o["name"] == "INBOX" else abruf.utf7_dekodieren(o["name"])
                it = QListWidgetItem(f"{sym}  {name}" + (f"    {o['ungelesen']}" if o["ungelesen"] else ""))
                it.setData(Qt.ItemDataRole.UserRole, o["id"])
                if o["ungelesen"]:
                    f = it.font()
                    f.setBold(True)
                    it.setFont(f)
                self.ordnerliste.addItem(it)
                if waehle is not None and o["id"] == waehle:
                    zeile = n
        if self.ordnerliste.count():
            it = QListWidgetItem("🔇  Still gestellt")
            it.setData(Qt.ItemDataRole.UserRole, "still")
            it.setToolTip("Mails im Posteingang, bei denen die Todespost schweigt, mit dem auslösenden Wort")
            self.ordnerliste.addItem(it)
            if waehle == "still":
                zeile = self.ordnerliste.count() - 1
        self.ordnerliste.setCurrentRow(zeile if self.ordnerliste.count() else -1)
        self.ordnerliste.blockSignals(False)

    def ordner_laden(self):
        self._ordner_fuellen()
        if self.ordnerliste.count():
            self.ordner_gewaehlt(self.ordnerliste.currentRow())

    def auffrischen_planen(self):
        if not self.auffrisch_zeit.isActive():
            self.auffrisch_zeit.start()

    def auffrischen(self):
        """Wird während des Abrufs alle 1,5 Sekunden aufgerufen: Zähler und Liste wachsen mit, Auswahl und Suche bleiben."""
        if not self.konto and not self.alle:
            return
        z = self.aktuelle()
        gewaehlt_id = z["id"] if z else None
        self._ordner_fuellen(self.ordner)
        if self.ordnerliste.count() and self.ordner is None:
            return self.ordner_laden()
        if self.suche.text().strip() or self.ordner is None:
            return
        self.modell.setzen(self._nachrichten(self.ordner))
        if gewaehlt_id is not None:
            for r, zeile in enumerate(self.modell.zeilen):
                if zeile["id"] == gewaehlt_id:
                    self.liste.blockSignals(True)
                    self.liste.selectionModel().blockSignals(True)
                    self.liste.setCurrentIndex(self.modell.index(r))
                    self.liste.selectionModel().blockSignals(False)
                    self.liste.blockSignals(False)
                    break
        self.status(self.statuszeile.text())

    def ordner_gewaehlt(self, zeile):
        if zeile < 0:
            return
        self.ordner = self.ordnerliste.item(zeile).data(Qt.ItemDataRole.UserRole)
        self.suche.clear()
        t = time.perf_counter()
        self.modell.setzen(self._nachrichten(self.ordner))
        self.status(f"{len(self.modell.zeilen)} Mails angezeigt · lokal gespeichert · geladen in {(time.perf_counter() - t) * 1000:.0f} ms")
        self.start_ansicht()

    def suchen(self):
        text = self.suche.text().strip()
        if not text:
            self.modell.setzen(self._nachrichten(self.ordner) if self.ordner else [])
            return self.status("Suche gelöscht")
        t = time.perf_counter()
        treffer = self.s.suchen(text, None if self.alle or not self.konto else self.konto["id"])
        self.modell.setzen(treffer)
        self.status(f"{len(treffer)} Treffer in {"allen Konten" if self.alle else "allen Ordnern"} · {(time.perf_counter() - t) * 1000:.1f} ms · ohne Netz")

    def status(self, t):
        self.statuszeile.setText(t)

    def aktuelle(self):
        i = self.liste.currentIndex()
        return self.modell.zeilen[i.row()] if i.isValid() else None

    # ---------- Leser ----------
    def kopf(self, titel, unter=""):
        return (f'<body style="background:#1a1c22;color:#e7e8ec;margin:0"><div style="margin:8px 22px 0 22px">'
                f'<div style="font-size:21px;font-weight:600;color:#e7e8ec">{titel}</div>{unter}</div>')

    def start_ansicht(self):
        z = ""
        if self.ki_text:
            import re
            inhalt = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", html.escape(self.ki_text)).replace("\n", "<br>")
            z = (f'<table width="100%" cellpadding="16" cellspacing="0" style="margin-top:16px"><tr><td bgcolor="#252833" style="border:1px solid #383b47">'
                 f'<div style="color:{BLAU};font-weight:600">✦ Tagesübersicht</div><div style="margin-top:8px;line-height:1.55">{inhalt}</div></td></tr></table>')
        z = f'<div style="margin:0 22px">{z}</div>' if z else ""
        n = sum(1 for _ in self.modell.zeilen)
        self.leser.setHtml(self.kopf("Willkommen zurück", f'<div style="color:#9a9eab;margin-top:6px">{n} Mails in dieser Ansicht. '
                                     f'{"Gemeinsame Ansicht über alle Konten. " if self.alle else ""}Wähle links eine Mail oder suche mit Strg+K. Mit „KI-Tagesübersicht“ fasst der Assistent den Tag zusammen.</div>') + z + "</body>")

    def mail_gewaehlt(self, aktuell, _alt):
        if not aktuell.isValid():
            return
        z = self.modell.zeilen[aktuell.row()]
        n = self.s.nachricht(z["id"])
        if not n["gelesen"]:
            self.s.lesen_setzen(n["id"], True)
        for b in (self.b_antwort, self.b_stern, self.b_ungelesen):
            b.setEnabled(True)
        vertraut = self.s.ist_vertraut(n["von_adresse"])
        self.b_bilder.setEnabled(not self.demo)
        self.b_modus.setEnabled(True)
        self.b_traut.setEnabled(bool(n["von_adresse"]))
        self.b_traut.setText("🛡  Vertraut ✓" if vertraut else "🛡  Vertrauen")
        self.b_termin.setEnabled(True)
        self.einladung_pruefen(n)
        warn = ""
        if n["tracker"]:
            warn = ('<div style="margin:12px 22px 0 22px;padding:8px 14px;background:#3f2a12;border-radius:8px;color:#f5a623">'
                    '🛡 Dieser Absender wollte mit einem Tracking-Pixel prüfen, ob du die Mail öffnest. Es wurde nichts geladen.</div>')
        anh = ""
        if n["anhaenge"]:
            links = " ".join(f'<a href="anhang:{i}" style="color:{BLAU};text-decoration:none">📎 {html.escape(a)}</a>'
                             for i, a in enumerate(n["anhaenge"].split("\n")))
            anh = f'<div style="margin-top:8px">{links}</div><div style="color:#7d8190;margin-top:3px">Anklicken zum Speichern</div>'
        d = datetime.fromtimestamp(n["datum"]).strftime("%A, %d. %B %Y, %H:%M") if n["datum"] else ""
        unter = (f'<div style="margin-top:10px;color:#9a9eab"><b style="color:{ORANGE}">{html.escape(n["von"] or "")}</b> '
                 f'&lt;{html.escape(n["von_adresse"] or "")}&gt;<br>an {html.escape(n["an"] or "")} · {d}</div>{anh}')
        roh_text = (n["text"] or "(kein Text)").replace("\r\n", "\n").replace("\r", "\n").replace("\xa0", " ")
        roh_text = re.sub(r"[\u200b\u200c\u200d\u034f\u00ad\ufeff]", "", roh_text)
        text = html.escape(re.sub(r"\n[ \t]*(?:\n[ \t]*)+", "\n\n", roh_text).strip())
        text = self.links(text)
        self.html_id = None
        self.kopf_html = self.kopf(html.escape(n["betreff"] or ""), unter) + warn
        self.leser.setHtml(self.kopf_html + f'<div style="margin:14px 22px 30px 22px;line-height:1.6;white-space:pre-wrap">{text}</div></body>')
        self.ordner_titel_aktualisieren()
        if vertraut and not self.demo:
            self.bilder_laden(still=True)

    def bilder_laden(self, still=False):
        z = self.aktuelle()
        if not z or self.demo:
            return
        self.status("Bilder werden geholt …")
        self.bilder_thread = BilderThread(self.pfad, z["id"])
        self.bilder_thread.fertig.connect(lambda *a, st=still: self.bilder_fertig(*a, still=st))
        self.bilder_thread.start()

    def bilder_fertig(self, nid, html_, daten, tracker, fehler, still=False):
        z = self.aktuelle()
        if not z or z["id"] != nid:
            return  # inzwischen eine andere Mail geöffnet
        if fehler:
            return self.status(fehler if not still else f"Bilder nicht geholt: {fehler}")
        self.letzte = (nid, html_, daten, tracker)
        doc = self.leser.document()
        for i, d in daten.items():
            img = QImage()
            if img.loadFromData(d):
                if img.width() > 640:
                    img = img.scaledToWidth(640, Qt.TransformationMode.SmoothTransformation)
                doc.addResource(QTextDocument.ResourceType.ImageResource, QUrl(f"vdbild:{i}"), img)
        hinweis = f" · {tracker} Tracking-Pixel blockiert" if tracker else ""
        self.html_zeigen()
        self.status(f"{len(daten)} Bilder geladen{hinweis}")

    def html_zeigen(self):
        """Zeigt die bereinigte HTML-Mail hell oder dunkel."""
        nid, html_, daten, tracker = self.letzte
        self.html_id = nid
        if self.hell:
            grund, schrift, link = "#ffffff", "#202124", "#0b57d0"
        else:
            grund, schrift, link = "#1d1f26", "#e7e8ec", "#6fa8ff"
            html_ = bilder.dunkel_machen(html_)
        self.leser.document().setDefaultStyleSheet(f"a {{ color: {link}; }}")
        self.leser.setHtml(self.kopf_html + '<div style="margin:14px 22px 30px 22px"><table width="100%" cellpadding="14" cellspacing="0">'
                           f'<tr><td bgcolor="{grund}" style="color:{schrift}">{html_}</td></tr></table></div></body>')
        self.leser.verticalScrollBar().setValue(0)

    def modus_text(self):
        self.b_modus.setText("☀  Hell" if not self.hell else "🌙  Dunkel")

    def modus_umschalten(self):
        self.hell = not self.hell
        self.einst.setValue("hell", "1" if self.hell else "0")
        self.modus_text()
        z = self.aktuelle()
        if self.html_id is not None and z and z["id"] == self.html_id:
            self.html_zeigen()
        self.status("Mails mit Bildern erscheinen " + ("hell" if self.hell else "dunkel"))

    def vertrauen_umschalten(self):
        z = self.aktuelle()
        if not z or not z["von_adresse"]:
            return
        neu = not self.s.ist_vertraut(z["von_adresse"])
        self.s.vertrauen_setzen(z["von_adresse"], neu)
        self.b_traut.setText("🛡  Vertraut ✓" if neu else "🛡  Vertrauen")
        self.status(f"Bilder von {z['von_adresse']} werden künftig automatisch gezeigt" if neu else "Vertrauen entzogen")
        if neu:
            self.bilder_laden()

    @staticmethod
    def links(text: str) -> str:
        import re
        return re.sub(r"(https?://[^\s<>()]+)", rf'<a style="color:{BLAU}" href="\1">\1</a>', text)

    def anhang_speichern(self, nummer):
        z = self.aktuelle()
        if not z or self.demo:
            return self.status("Im Beispielpostfach gibt es keine echten Anhänge.")
        self.status("Anhang wird geholt …")
        self.anhang_thread = AnhangThread(self.pfad, z["id"], nummer)
        self.anhang_thread.fertig.connect(self.anhang_fertig)
        self.anhang_thread.start()

    def anhang_fertig(self, name, inhalt, fehler):
        if fehler:
            return self.status(f"Anhang nicht geholt: {fehler}")
        ordner = Path.home() / "Downloads"
        ziel, _ = QFileDialog.getSaveFileName(self, "Anhang speichern", str((ordner if ordner.is_dir() else Path.home()) / name))
        if ziel:
            Path(ziel).write_bytes(inhalt)
            self.status(f"Gespeichert: {ziel}")
        else:
            self.status("Abgebrochen")

    def link_geklickt(self, url: QUrl):
        ziel = url.toString()
        if ziel.startswith("anhang:"):
            return self.anhang_speichern(int(ziel.split(":")[1]))
        if QMessageBox.question(self, "Link öffnen?", f"Dieser Link führt zu:\n\n{ziel}\n\nWirklich im Browser öffnen?") == QMessageBox.StandardButton.Yes:
            QDesktopServices.openUrl(url)

    def ordner_titel_aktualisieren(self):
        zeile = self.ordnerliste.currentRow()
        if self.alle:
            return self._ordner_fuellen(self.ordner)
        if zeile < 0 or not self.konto:
            return
        for o in self.s.ordner_liste(self.konto["id"]):
            if o["id"] == self.ordner:
                sym = {"INBOX": "📥", "Gesendet": "📤", "Rechnungen": "🧾"}.get(o["name"], "📁")
                name = "Posteingang" if o["name"] == "INBOX" else abruf.utf7_dekodieren(o["name"])
                it = self.ordnerliste.item(zeile)
                it.setText(f"{sym}  {name}" + (f"    {o['ungelesen']}" if o["ungelesen"] else ""))

    # ---------- Aktionen ----------
    def antworten(self):
        z = self.aktuelle()
        if z:
            n = self.s.nachricht(z["id"])
            e = mailleser.antwort_entwurf(n)
            absender = next((k for k in self.s.konten() if k["id"] == n["konto"]), None)  # Antwort geht vom Konto, das die Mail bekam
            self.neue_mail(e["an"], e["betreff"], e["text"], konto=absender)

    def oeffnen(self, ziele):
        """Von außen übergeben: mailto:-Link öffnet eine neue Mail (gesendet wird erst per Knopf), .ics den Termin-Dialog."""
        for z in aufruf.ziele(ziele):
            if z.lower().startswith("mailto:"):
                self.neue_mail(**aufruf.mailto(z))
                continue
            try:
                with open(z, "rb") as d:
                    termine = kalender.ics_lesen(d.read(2_000_000).decode("utf-8", "replace"))
            except OSError as e:
                self.status(f"Datei nicht lesbar: {e}")
                continue
            if not termine:
                self.status("In der Datei steht kein Termin.")
            haupt = next((k["id"] for k in self.s.termine.kalender_liste() if k["haupt"]), None)
            for t in termine[:5]:
                if kalender_ansicht.TerminDialog(self, self.s.termine, dict(t, gkal=haupt)).exec():
                    self.status("Termin gespeichert")
                    self.kalender_abgleichen()

    def neue_mail(self, an="", betreff="", text="", konto=None):
        konto = konto or self.konto or next((k for k in self.s.konten() if k["smtp_server"]), None)
        NeueMail(self, an, betreff, text, demo=self.demo, konto=konto).exec()

    def markieren(self):
        z = self.aktuelle()
        if z:
            n = self.s.nachricht(z["id"])
            self.s.markieren(n["id"], not n["markiert"])
            self.status("Markiert" if not n["markiert"] else "Markierung entfernt")

    def ungelesen(self):
        z = self.aktuelle()
        if z:
            self.s.lesen_setzen(z["id"], False)
            self.ordner_titel_aktualisieren()
            self.status("Als ungelesen markiert")

    def konto_hinzufuegen(self):
        vorher = {k["id"] for k in self.s.konten()}
        if KontoDialog(self, self.s).exec():
            neu = [k["id"] for k in self.s.konten() if k["id"] not in vorher]
            self.demo = False
            self.konten_laden(neu[0] if neu else None)
            self.ordner_laden()
            self.auto.start()
            self.abrufen()

    def abrufen(self):
        ids = [k["id"] for k in self.s.konten() if k["imap_server"]]
        if self.demo or not ids or (self.abruf_thread and self.abruf_thread.isRunning()):
            return
        self.vor_abruf = todespost.hoechste_id(self.s.db)
        self.abruf_thread = AbrufThread(self.pfad, ids)
        self.abruf_thread.stand.connect(self.status)
        self.abruf_thread.neues.connect(self.auffrischen_planen)
        self.abruf_thread.fertig.connect(self.abruf_fertig)
        self.abruf_thread.start()
        self.status("Abruf läuft …")

    def abruf_fertig(self, neu, fehler):
        if neu < 0:
            return self.status(f"Abruf fehlgeschlagen: {fehler}")
        self.status((f"Abruf fertig: {neu} neue Mails" if neu else "Abruf fertig: nichts Neues") + (f" · Probleme: {fehler}" if fehler else ""))
        self.auffrischen()
        if neu and self.einst.value("todespost", "1") == "1" and todespost.anlass(self.s.db, self.vor_abruf):
            todespost.spielen()
        if not (self.nachlade_thread and self.nachlade_thread.isRunning()):
            self.nachlade_thread = NachladeThread(self.pfad)
            self.nachlade_thread.stand.connect(self.status)
            self.nachlade_thread.finished.connect(self.auffrischen_planen)
            self.nachlade_thread.start()

    def aufraeumen(self):
        if self.nachlade_thread and self.nachlade_thread.isRunning():
            self.nachlade_thread.halt = True
            self.nachlade_thread.wait(5000)

    def kalender_zeigen(self):
        if self.planung is None:
            self.planung = karte.Planung(self.s, lambda: self.seiten.setCurrentIndex(0), self.kalender_abgleichen)
            self.seiten.addWidget(self.planung)
        self.seiten.setCurrentWidget(self.planung)
        self.planung.laden()

    def kalender_abgleichen(self):
        if self.demo:
            return
        if self.kalender_thread and self.kalender_thread.isRunning():
            self.kalender_nochmal = True  # Änderung während eines Laufs: danach noch einmal
            return
        self.kalender_nochmal = False
        self.kalender_thread = KalenderThread(self.pfad)
        self.kalender_thread.fertig.connect(self.kalender_fertig)
        self.kalender_thread.start()

    def kalender_fertig(self, text):
        self.status(text)
        if self.planung and self.seiten.currentWidget() is self.planung and not QApplication.activeModalWidget():
            if not QApplication.mouseButtons():
                self.planung.laden()
        if self.kalender_nochmal:
            QTimer.singleShot(500, self.kalender_abgleichen)

    def schalter_zeigen(self):
        SchalterDialog(self, self.s).exec()
        self.ordner_laden()

    def termin_aus_mail(self):
        """Einladung im Anhang übernehmen, sonst Datum und Uhrzeit aus Betreff und Text vorschlagen."""
        z = self.aktuelle()
        if not z:
            return
        n = self.s.nachricht(z["id"])
        namen = (n["anhaenge"] or "").split("\n")
        ics = next((i for i, a in enumerate(namen) if a.lower().endswith(".ics") or "text/calendar" in a), None)
        if ics is not None and not self.demo:
            self.status("Einladung wird geholt …")
            self.einladung_thread = AnhangThread(self.pfad, n["id"], ics)
            self.einladung_thread.fertig.connect(self.einladung_fertig)
            return self.einladung_thread.start()
        bezug = datetime.fromtimestamp(n["datum"]).date() if n["datum"] else None
        tag, zeit = kalender.datum_finden(f"{n['betreff']}\n{(n['text'] or '')[:3000]}", bezug)
        tag = tag or datetime.now().date()
        b = int(datetime(tag.year, tag.month, tag.day, *(zeit or (9, 0))).timestamp())
        vorgabe = {"titel": n["betreff"] or "", "beginn": b, "ende": b + 3600, "mail": n["id"], "notiz": f"Aus der Mail von {n['von']}"}
        if kalender_ansicht.TerminDialog(self, self.s.termine, vorgabe).exec():
            self.status("Termin gespeichert")

    def einladung_pruefen(self, n):
        """Hat die Mail einen Termin im Anhang, erscheint die Leiste mit Zusagen/Absagen."""
        self.einl = None
        self.einl_box.hide()
        namen = (n["anhaenge"] or "").split("\n")
        ics = next((i for i, a in enumerate(namen) if a.lower().endswith(".ics") or "text/calendar" in a), None)
        if ics is None or self.demo:
            return
        t = AnhangThread(self.pfad, n["id"], ics)
        t.fertig.connect(lambda _name, inhalt, fehler, mid=n["id"], konto=n["konto"]: self.einladung_zeigen(mid, konto, inhalt, fehler))
        self.einl_lader = [x for x in self.einl_lader if x.isRunning()] + [t]
        t.start()

    def einladung_zeigen(self, mid, konto_id, inhalt, fehler):
        z = self.aktuelle()
        if fehler or not z or z["id"] != mid:
            return
        e = einladung.lesen(inhalt.decode("utf-8", "replace"))
        if not e:
            return
        konto = next((dict(k) for k in self.s.konten() if k["id"] == konto_id), None)
        self.einl = {"e": e, "konto": konto, "mail": mid}
        t = e["termin"]
        wann = datetime.fromtimestamp(t["beginn"]).strftime("%d.%m.%Y" if t.get("ganztag") else "%d.%m.%Y, %H:%M")
        bis = "" if t.get("ganztag") else datetime.fromtimestamp(t["ende"]).strftime(" – %H:%M")
        self.einl_titel.setText(t["titel"])
        zeile = f"{wann}{bis}" + (f"  ·  {t['ort']}" if t.get("ort") else "")
        abgesagt = e["methode"] == "CANCEL"
        antwortbar = e["methode"] == "REQUEST" and bool(e["organisator"]) and bool(konto and konto["smtp_server"])
        if abgesagt:
            zeile += "\nDieser Termin wurde abgesagt."
        elif einladung.vorhanden(self.s.db, t):
            zeile += "\nSteht schon im Kalender."
        self.einl_text.setText(zeile)
        for status, kn in self.einl_knoepfe.items():
            kn.setEnabled(True)
            kn.setVisible(not abgesagt and (antwortbar if status != "NUR" else not antwortbar))
        self.einl_box.show()

    def einladung_antworten(self, status):
        if not self.einl:
            return
        e, konto = self.einl["e"], self.einl["konto"]
        texte = []
        if status != "DECLINED":
            liste = self.s.termine.kalender_liste()
            haupt = next((k["id"] for k in liste if k["haupt"]), None)
            neu = einladung.eintragen(self.s.termine, e, haupt, self.einl["mail"], status == "TENTATIVE")
            texte.append("In den Kalender eingetragen" if neu else "Stand schon im Kalender")
            if neu:
                self.kalender_abgleichen()
        elif einladung.vorhanden(self.s.db, e["termin"]):
            texte.append("Der Termin steht noch im Kalender, bitte dort löschen")
        if status != "NUR":
            QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
            try:
                smtp = smtp_fuer(konto)
                try:
                    abruf.senden(smtp, einladung.antwort(e, konto["adresse"], status))
                finally:
                    smtp.quit()
                texte.append(f"{einladung.ANTWORTEN[status]} an {e['organisator']} gesendet")
            except Exception as x:  # noqa: BLE001
                texte.append(f"Antwort NICHT gesendet: {str(x)[:200]}")
            finally:
                QApplication.restoreOverrideCursor()
        self.einl_text.setText(self.einl_text.text().split("\nSteht schon")[0] + "\n✓ " + " · ".join(texte))
        for kn in self.einl_knoepfe.values():
            kn.setEnabled(False)
        self.status(" · ".join(texte))

    def einladung_fertig(self, name, inhalt, fehler):
        if fehler:
            return self.status(f"Einladung nicht geholt: {fehler}")
        for t in kalender.ics_lesen(inhalt.decode("utf-8", "replace")):
            if kalender_ansicht.TerminDialog(self, self.s.termine, t).exec():
                self.status("Termin aus der Einladung gespeichert")

    def erinnern(self):
        for t in self.s.termine.faellige():
            text = f"{datetime.fromtimestamp(t['beginn']):%d.%m. %H:%M} · {t['ort']}".strip(" ·")
            try:
                subprocess.Popen(["notify-send", "-a", "Visual Death Mail", "-i", str(ICON), "-u", "critical", "--", t["titel"], text])
            except OSError:
                QMessageBox.information(self, "Erinnerung", f"{t['titel']}\n{text}")

    def ki_starten(self):
        self.status("✦ Der Assistent liest den Tag …")
        self.ki_thread = KiThread(self.pfad, "claude-code")
        self.ki_thread.fertig.connect(self.ki_fertig)
        self.ki_thread.start()

    def ki_fertig(self, text, quelle):
        self.ki_text = f"{text}\n\n— {quelle}"
        self.status(f"Tagesübersicht fertig ({quelle})")
        self.liste.clearSelection()
        self.start_ansicht()


def starten(speicher, pfad, demo=False, aufnahme=None, still=False, ziele=()):
    app = QApplication.instance() or QApplication([])
    app.setApplicationName("Visual Death Mail")
    app.setDesktopFileName("visual-death-mail")  # damit Taskleiste und Starter dasselbe Symbol zeigen
    app.setWindowIcon(QIcon(str(ICON)))
    echt = not demo and not aufnahme
    still = still and not ziele
    if echt and ablage.schon_offen(ziele):
        return 0
    splash = None
    DAUER = 3.5
    if not aufnahme and not still:  # Autostart: ohne Splash, nur der Pinguin in der Leiste
        splash = Splash()
        splash.show()
        t0 = time.time()
        splash.melde("Öffne Postfächer …", 0.05)
    f = Hauptfenster(speicher, pfad, demo)
    if splash:
        schritte = ((0.0, "Öffne Postfächer …"), (0.3, "Lade Mails aus dem lokalen Speicher …"),
                    (0.6, "Baue den Suchindex auf …"), (0.85, "Fast fertig …"))
        while (t := (time.time() - t0) / DAUER) < 1.0:  # Balken läuft gleichmäßig über die ganze Startzeit
            splash.melde([x for ab, x in schritte if t >= ab][-1], t)
            time.sleep(0.02)
        splash.melde("Bereit.", 1.0)
        time.sleep(0.25)
        splash.close()
    if aufnahme:  # Bildschirmfoto für die Doku, ohne Fenster auf dem Schirm
        f.show()
        app.processEvents()
        for _ in range(3):
            app.processEvents()
        if aufnahme[1] == "mail":
            f.liste.setCurrentIndex(f.modell.index(0))
        elif aufnahme[1] == "suche":
            f.suche.setText("rechnung")
            f.zeitgeber.stop()
            f.suchen()
            f.liste.setCurrentIndex(f.modell.index(0))
        elif aufnahme[1] == "ki":
            f.ki_fertig(ki.einfache_uebersicht(speicher.heute(int(time.time()) - 86400)), "Beispiel")
        app.processEvents()
        f.grab().save(aufnahme[0])
        return 0
    if echt and still:
        for _ in range(60):  # beim Anmelden kommt die Systemleiste manchmal erst nach dem Programm
            if QSystemTrayIcon.isSystemTrayAvailable():
                break
            time.sleep(0.5)
    if echt:
        f.ablage = ablage.Ablage(f, str(ICON))
        if f.ablage.tray:
            QShortcut(QKeySequence("Ctrl+Q"), f, f.ablage.beenden)
    if ziele:
        QTimer.singleShot(200, lambda: f.oeffnen(ziele))
    if not (still and echt and f.ablage.tray):
        f.show()  # ohne Leiste lieber ein sichtbares Fenster als ein unsichtbares Programm
    if echt and f.einst.value("update_pruefen", "1") == "1":
        QTimer.singleShot(5000, lambda: update_ui.suchen(f))
    ergebnis = app.exec()
    if getattr(f, "neustart", False):  # nach dem Update: denselben Start mit dem neuen Code
        os.environ["PYTHONPATH"] = str(Path(__file__).resolve().parent.parent)
        os.execv(sys.executable, [sys.executable, "-m", "vdmail", *(["--tray"] if still else [])])
    return ergebnis
