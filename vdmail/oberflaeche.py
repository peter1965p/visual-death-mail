"""Qt-Oberfläche: drei Spalten (Ordner, Liste, Leser), Suche beim Tippen, KI-Tagesübersicht. Kein Web, keine Browser-Engine."""
import sys
import os
import html
import re
import subprocess
import tempfile
import time
from pathlib import Path
from datetime import datetime

from PyQt6.QtCore import QSettings, QAbstractListModel, QModelIndex, QRect, QRectF, QSize, Qt, QThread, QTimer, QUrl, pyqtSignal
from PyQt6.QtGui import QImage, QTextDocument, QIcon, QLinearGradient, QPainterPath, QPixmap, QColor, QDesktopServices, QFont, QFontMetrics, QKeySequence, QPainter, QPen, QShortcut
from PyQt6.QtWidgets import (QSystemTrayIcon, QApplication, QComboBox, QDialog, QFrame, QHBoxLayout, QLabel, QLineEdit, QListView, QListWidget, QListWidgetItem, QTreeWidget, QTreeWidgetItem,
                             QMainWindow, QMessageBox, QPlainTextEdit, QPushButton, QSplitter, QStyledItemDelegate, QTextBrowser,
                             QVBoxLayout, QWidget, QFormLayout, QFileDialog, QCheckBox, QStackedWidget, QHeaderView, QMenu, QToolButton, QSpinBox)

import json

from .band import Band, BandKnopf, avatar_bild, avatar_daten
from . import spam_ansicht
from . import betrug, VERSION, adressbuch_ansicht, einstellungen_ansicht, leiste as seitenleiste, autokonfig, signatur, ablage, abruf, aufruf, bilder, einladung, gkalender, google, kalender, kalender_ansicht, karte, ki, mailleser, schluessel, thunderbird, todespost, update_ui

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
def stil(blau=BLAU, orange=ORANGE, schrift="Noto Sans", groesse=13):
    return f"""
* {{ font-family: "{schrift}", "Noto Sans", sans-serif; font-size: {groesse}px; color: #e7e8ec; }}
QMainWindow, QDialog, QWidget#grund {{ background: #1a1c22; }}
QWidget#seite {{ background: #1c1e24; border-right: 1px solid #383b47; }}
QLineEdit, QPlainTextEdit {{ background: #1d1f26; border: 1px solid #383b47; border-radius: 8px; padding: 8px 10px; }}
QLineEdit:focus, QPlainTextEdit:focus {{ border-color: {blau}; }}
QSpinBox {{ background: #1d1f26; border: 1px solid #383b47; border-radius: 8px; padding: 7px 8px; color: #e7e8ec; }}
QSpinBox::up-button, QSpinBox::down-button {{ width: 0; border: 0; }}
QPushButton {{ background: transparent; border: 1px solid #383b47; border-radius: 8px; padding: 7px 14px; }}
QPushButton:hover {{ border-color: {blau}; }}
QPushButton#voll {{ background: {orange}; color: #1a1c22; border-color: {orange}; font-weight: 700; }}
QPushButton#blau {{ border-color: {blau}; color: {blau}; }}
QListWidget {{ background: transparent; border: 0; outline: 0; }}
QListWidget::item {{ padding: 8px 12px; border-radius: 8px; margin: 1px 6px; }}
QListWidget::item:selected {{ background: #2c303b; color: {orange}; }}
QTreeWidget {{ background: transparent; border: 0; outline: 0; }}
QTreeWidget::item {{ padding: 5px 4px; margin: 0; }}
QTreeWidget::item:hover {{ background: #232630; }}
QTreeWidget::item:selected {{ background: #1f2e4d; color: #e7e8ec; }}
QTreeWidget::branch {{ background: transparent; }}
QTreeWidget::branch:selected {{ background: #1f2e4d; }}
QListView {{ background: #1a1c22; border: 0; outline: 0; }}
QTextBrowser {{ background: #1a1c22; border: 0; padding: 0; }}
QSplitter::handle {{ background: #383b47; width: 1px; height: 1px; }}
QFrame#band {{ background: #1c1e24; border-bottom: 1px solid #383b47; }}
QFrame#bandkopf {{ background: #15171c; border-bottom: 1px solid #2a2d38; }}
QWidget#bandseite {{ background: #1c1e24; }}
QPushButton#reiter {{ border: 0; border-bottom: 2px solid transparent; border-radius: 0; padding: 9px 16px 7px 16px; color: #9a9eab; background: transparent; }}
QPushButton#reiter:hover {{ color: #e7e8ec; }}
QPushButton#reiter:checked {{ color: #e7e8ec; border-bottom: 2px solid {orange}; }}
QToolButton#bandknopf {{ background: transparent; border: 1px solid transparent; border-radius: 6px; padding: 3px 6px; color: #e7e8ec; font-size: 12px; }}
QToolButton#bandknopf:hover {{ background: #252833; border-color: #383b47; }}
QToolButton#bandknopf:checked {{ background: #1f2e4d; border-color: {blau}; }}
QToolButton#bandknopf:disabled {{ color: #5d6170; }}
QLabel#gruppenname {{ color: #7d8190; font-size: 11px; }}
QFrame#bandtrenner {{ background: #383b47; margin: 4px 6px 14px 6px; }}
QPushButton#chip {{ border: 0; border-radius: 13px; padding: 4px 13px; color: #9a9eab; background: transparent; }}
QPushButton#chip:hover {{ background: #252833; color: #e7e8ec; }}
QPushButton#chip:checked {{ background: #1f2e4d; color: {blau}; font-weight: 600; }}
QLabel#klein {{ color: #9a9eab; font-size: 11px; }}
QFrame#karte {{ background: #252833; border: 1px solid #383b47; border-radius: 12px; }}
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: #383b47; border-radius: 4px; min-height: 30px; }}
QScrollBar::handle:vertical:hover {{ background: {blau}; }}
QScrollBar::add-line, QScrollBar::sub-line, QScrollBar::add-page, QScrollBar::sub-page {{ background: none; height: 0; width: 0; }}
QScrollBar:horizontal {{ height: 0; }}
QFrame#leiste, QWidget#leiste {{ background: #15171c; border-right: 1px solid #383b47; }}
QPushButton#leistenknopf {{ border: 0; border-radius: 10px; font-size: 17px; padding: 0; background: transparent; }}
QPushButton#leistenknopf:hover {{ background: #232630; }}
QPushButton#leistenknopf[aktiv="true"] {{ background: #2c303b; color: {orange}; }}
QListWidget#einstnav {{ background: #1c1e24; border-right: 1px solid #383b47; padding-top: 12px; }}
QComboBox {{ background: #1d1f26; border: 1px solid #383b47; border-radius: 8px; padding: 7px 10px; }}
QComboBox QAbstractItemView {{ background: #1d1f26; selection-background-color: #2c303b; }}
QCheckBox {{ padding: 4px 0; }}
QStatusBar {{ background: #1c1e24; color: #9a9eab; padding-left: 10px; }}
QStatusBar QLabel {{ color: #9a9eab; }}
"""


STIL = stil()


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


SORTIERUNGEN = {  # Schlüssel: (Anzeigename, Sortierfunktion, absteigend?)
    "neu": ("Neueste zuerst", lambda z: z["datum"] or 0, True),
    "alt": ("Älteste zuerst", lambda z: z["datum"] or 0, False),
    "absender": ("Absender A–Z", lambda z: (z["von"] or z["von_adresse"] or "").lower(), False),
    "betreff": ("Betreff A–Z", lambda z: (z["betreff"] or "").lower(), False),
    "ungelesen": ("Ungelesene zuerst", lambda z: (not z["gelesen"], z["datum"] or 0), True),
    "markiert": ("Markierte zuerst", lambda z: (bool(z["markiert"]), z["datum"] or 0), True),
}


class ListenModell(QAbstractListModel):
    def __init__(self):
        super().__init__()
        self.zeilen = []   # was die Liste zeigt (sortiert, gefiltert)
        self.roh = []      # alle Mails der Ansicht, ungefiltert
        self.sortierung = "neu"
        self.filter = "alle"   # alle | ungelesen | markiert

    def sortiert(self, zeilen):
        _, schluessel, absteigend = SORTIERUNGEN[self.sortierung]
        try:
            return sorted(zeilen, key=schluessel, reverse=absteigend)
        except (KeyError, IndexError, TypeError):
            return list(zeilen)  # Ansicht ohne diese Spalte (z. B. KI-Übersicht): Reihenfolge der Abfrage lassen

    def setzen(self, zeilen):
        self.roh = list(zeilen)
        self.neu_ordnen()

    def _passt(self, z) -> bool:
        try:
            return (not z["gelesen"]) if self.filter == "ungelesen" else bool(z["markiert"])
        except (KeyError, IndexError):
            return True  # Ansicht ohne diese Spalte (z. B. KI-Übersicht)

    def neu_ordnen(self):
        """Sortierung oder Filter haben sich geändert: Liste aus `roh` neu aufbauen."""
        self.beginResetModel()
        zeilen = self.sortiert(self.roh)
        if self.filter != "alle":
            zeilen = [z for z in zeilen if self._passt(z)]
        self.zeilen = zeilen
        self.endResetModel()

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.zeilen)

    def data(self, index, rolle=Qt.ItemDataRole.DisplayRole):
        if rolle == Qt.ItemDataRole.UserRole and index.isValid():
            return self.zeilen[index.row()]
        return None


class Zeile(QStyledItemDelegate):
    HOEHE = 74
    avatare: dict = {}   # (Buchstaben, Farbe) -> fertiges Kreisbild

    def sizeHint(self, option, index):
        return QSize(option.rect.width(), self.HOEHE)

    def paint(self, p: QPainter, option, index):
        z = index.data(Qt.ItemDataRole.UserRole)
        p.save()
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = option.rect.adjusted(6, 2, -6, -2)
        gewaehlt = bool(option.state & option.state.__class__.State_Selected)
        ungelesen = not z["gelesen"]
        if gewaehlt:
            p.setBrush(QColor("#1f2e4d"))
            p.setPen(Qt.PenStyle.NoPen)
            p.drawRoundedRect(r, 8, 8)
        elif option.state & option.state.__class__.State_MouseOver:
            p.setBrush(QColor("#22252d"))
            p.setPen(Qt.PenStyle.NoPen)
            p.drawRoundedRect(r, 8, 8)
        if ungelesen:  # blauer Balken am linken Rand, wie bei Outlook
            p.setBrush(QColor(BLAU))
            p.setPen(Qt.PenStyle.NoPen)
            p.drawRoundedRect(QRectF(r.left(), r.top() + 8, 3.5, r.height() - 16), 1.75, 1.75)
        ini, farbe = avatar_daten(z["von"], z["von_adresse"] if "von_adresse" in z.keys() else "")
        schluessel = (ini, farbe)
        if schluessel not in self.avatare:
            self.avatare[schluessel] = QPixmap.fromImage(avatar_bild(ini, farbe, 38))
        p.drawPixmap(r.left() + 12, r.top() + (r.height() - 38) // 2, self.avatare[schluessel])
        x, breite = r.left() + 60, r.width() - 70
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


def _aufraeumen(lauf):
    """Für die `run`-Methode jedes Hintergrund-Threads: die Datenbankverbindungen des Threads werden am Ende garantiert geschlossen."""
    from .speicher import schliessen_eigene

    def umhuellt(self):
        try:
            return lauf(self)
        finally:
            schliessen_eigene()
    umhuellt.__name__ = lauf.__name__
    return umhuellt


class KiThread(QThread):
    fertig = pyqtSignal(str, str)

    def __init__(self, speicher_pfad, anbieter):
        super().__init__()
        self.pfad, self.anbieter = speicher_pfad, anbieter

    @_aufraeumen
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

    @_aufraeumen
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


class VerschiebeThread(QThread):
    """Verschiebt oder löscht eine Mail auf dem Server; erst danach verschwindet sie aus dem lokalen Speicher."""
    fertig = pyqtSignal(int, str, str)  # Mail-ID, Meldung, Fehler

    def __init__(self, pfad, nid, art):
        super().__init__()
        self.pfad, self.nid, self.art = pfad, nid, art

    @_aufraeumen
    def run(self):
        from .speicher import Speicher
        try:
            s = Speicher(self.pfad)
            n = s.db.execute("select n.uid, n.konto, o.name from nachrichten n join ordner o on o.id = n.ordner where n.id=?", (self.nid,)).fetchone()
            k = s.db.execute("select * from konten where id=?", (n["konto"],)).fetchone()
            papierkorb = s.ziel_ordner(k["id"], "papierkorb")
            imap = imap_fuer(k)
            try:
                if self.art == "loeschen":
                    if papierkorb and papierkorb[0] != n["name"]:
                        abruf.verschieben(imap, n["name"], n["uid"], papierkorb[0])
                        meldung = "In den Papierkorb verschoben"
                    elif papierkorb:
                        abruf.endgueltig_loeschen(imap, n["name"], n["uid"])
                        meldung = "Endgültig gelöscht"
                    else:
                        raise RuntimeError("Dieses Konto hat keinen Papierkorb-Ordner.")
                else:
                    ziel = s.ziel_ordner(k["id"], self.art)
                    if not ziel:
                        raise RuntimeError("Dieses Konto hat keinen Ordner für " + ("Spam." if self.art == "spam" else "das Archiv."))
                    if ziel[0] == n["name"]:
                        raise RuntimeError("Die Mail liegt schon dort.")
                    abruf.verschieben(imap, n["name"], n["uid"], ziel[0])
                    meldung = "Als Spam gemeldet und verschoben" if self.art == "spam" else "Archiviert"
            finally:
                try:
                    imap.logout()
                except Exception:  # noqa: BLE001
                    pass
            s.nachricht_entfernen(self.nid)
            self.fertig.emit(self.nid, meldung, "")
        except Exception as e:  # noqa: BLE001
            self.fertig.emit(self.nid, "", str(e)[:200])


NUR_TEXT = "Diese Mail hat nur Text, es gibt keine Bilder."


class BilderThread(QThread):
    """Holt die Mail, bereinigt das HTML und lädt die Bilder (nur auf Wunsch oder bei vertrauten Absendern)."""
    fertig = pyqtSignal(int, str, object, int, str)

    def __init__(self, pfad, nid):
        super().__init__()
        self.pfad, self.nid = pfad, nid

    @_aufraeumen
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
                return self.fertig.emit(self.nid, "", {}, 0, NUR_TEXT)
            self.fertig.emit(self.nid, html_, bilder.bilder_holen(quellen, cids), tracker, "")
        except Exception as e:  # noqa: BLE001
            self.fertig.emit(self.nid, "", {}, 0, str(e)[:200])


class NachladeThread(QThread):
    """Holt in kleinen Stücken die älteren Mails nach, bis alle Konten vollständig sind; neue Mails haben immer Vorrang."""
    stand = pyqtSignal(str)

    def __init__(self, pfad):
        super().__init__()
        self.pfad, self.halt = pfad, False

    @_aufraeumen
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


class SignaturDialog(QDialog):
    """Pro Konto eine eigene Signatur: einfacher Text oder HTML (Tabellen, Farben, Links, Logo). Steht HTML drin, geht die Mail als HTML mit
    Textfassung raus. Aus Thunderbird lässt sich die Signatur je Konto oder für alle Konten auf einmal übernehmen."""
    def __init__(self, parent, speicher, eingebettet=False):
        super().__init__(parent)
        from PyQt6.QtWidgets import QTabWidget
        self.s = speicher
        self.setWindowTitle("Signaturen")
        self.resize(900, 620)
        if eingebettet:                      # als Seite im Einstellungsfenster, nicht als eigenes Fenster
            self.setWindowFlags(Qt.WindowType.Widget)
        self.konten = [dict(k) for k in speicher.konten()]
        self.aktuell = None
        lay = QVBoxLayout(self)
        lay.addWidget(QLabel("Jedes Konto hat seine eigene Signatur, als einfacher Text oder als HTML mit Logo, Farben und Links."))
        mitte = QHBoxLayout()
        links = QVBoxLayout()
        self.liste = QListWidget()
        self.liste.setFixedWidth(250)
        for k in self.konten:
            self.liste.addItem(QListWidgetItem(self._marke(k) + k["adresse"]))
        self.liste.currentRowChanged.connect(self.wechseln)
        links.addWidget(self.liste, 1)
        alle = QPushButton("Alle aus Thunderbird holen")
        alle.setToolTip("Übernimmt die Signaturen aller Konten, die in Thunderbird eine haben")
        alle.clicked.connect(self.alle_aus_thunderbird)
        links.addWidget(alle)
        mitte.addLayout(links)
        rechts = QVBoxLayout()
        self.titel = QLabel("")
        rechts.addWidget(self.titel)
        self.reiter = QTabWidget()
        # Reiter 1: einfacher Text
        r1 = QWidget()
        l1 = QVBoxLayout(r1)
        self.text = QPlainTextEdit()
        self.text.setPlaceholderText("Mit freundlichen Grüßen …")
        self.text.textChanged.connect(self.zaehlen)
        l1.addWidget(self.text, 1)
        self.zaehler = QLabel("")
        l1.addWidget(self.zaehler)
        self.reiter.addTab(r1, "Einfacher Text")
        # Reiter 2: HTML mit Vorschau
        r2 = QWidget()
        l2 = QVBoxLayout(r2)
        werkzeug = QHBoxLayout()
        for text_, fn in (("Aus Thunderbird übernehmen", self.aus_thunderbird), ("🖼  Bild einfügen …", self.bild_einfuegen), ("Leeren", self.html_leeren)):
            b = QPushButton(text_)
            b.clicked.connect(lambda _=False, f=fn: f())
            werkzeug.addWidget(b)
        werkzeug.addStretch()
        l2.addLayout(werkzeug)
        self.quelle = QPlainTextEdit()
        self.quelle.setPlaceholderText("HTML der Signatur – hier einfügen oder aus Thunderbird übernehmen")
        self.quelle.setFont(QFont("monospace", 10))
        self.quelle.setMaximumHeight(170)
        self.quelle.textChanged.connect(self.vorschau_aktualisieren)
        l2.addWidget(self.quelle)
        self.vorschau = QTextBrowser()
        self.vorschau.setOpenLinks(False)
        self.vorschau.setObjectName("sigvorschau")
        l2.addWidget(self.vorschau, 1)
        self.reiter.addTab(r2, "HTML (Logo, Farben, Links)")
        rechts.addWidget(self.reiter, 1)
        mitte.addLayout(rechts, 1)
        lay.addLayout(mitte, 1)
        leiste = QHBoxLayout()
        self.meldung = QLabel("")
        self.meldung.setWordWrap(True)
        leiste.addWidget(self.meldung, 1)
        self.speichern_knopf = QPushButton("Speichern")
        self.speichern_knopf.setObjectName("voll")
        self.speichern_knopf.clicked.connect(self.speichern)
        fertig = QPushButton("Fertig")
        fertig.clicked.connect(self.fertig)
        leiste.addWidget(self.speichern_knopf)
        if not eingebettet:
            leiste.addWidget(fertig)
        else:
            fertig.hide()
        lay.addLayout(leiste)
        if self.konten:
            self.liste.setCurrentRow(0)
        else:
            self.text.setEnabled(False)
            self.quelle.setEnabled(False)
            self.speichern_knopf.setEnabled(False)
            self.titel.setText("Noch kein Konto eingerichtet.")

    @staticmethod
    def _marke(k) -> str:
        return "✓  " if (k.get("signatur_html") or k.get("signatur")) else "     "

    def wechseln(self, zeile: int):
        if self.aktuell is not None:
            self.speichern(still=True)
        if zeile < 0:
            return
        self.aktuell = zeile
        k = self.konten[zeile]
        self.titel.setText(f"Signatur für {k['adresse']}")
        self.text.setPlainText(k["signatur"] or "")
        self.quelle.setPlainText(k.get("signatur_html") or "")
        self.reiter.setCurrentIndex(1 if k.get("signatur_html") else 0)
        self.meldung.setText("")

    def zaehlen(self):
        n = len(self.text.toPlainText())
        self.zaehler.setText(f"{n} von {signatur.MAX_LAENGE} Zeichen")
        self.zaehler.setStyleSheet("color:#f0716a" if n > signatur.MAX_LAENGE else "")

    def vorschau_aktualisieren(self):
        sauber = signatur.html_sauber(self.quelle.toPlainText())
        html_, res = signatur.vorschau(sauber)
        self.vorschau.document().clear()
        for name, roh in res.items():
            img = QImage()
            if img.loadFromData(roh):
                self.vorschau.document().addResource(QTextDocument.ResourceType.ImageResource, QUrl(name), img)
        self.vorschau.setHtml(f'<body style="background:#ffffff;color:#202124">{html_}</body>' if sauber else "")

    def speichern(self, _=False, still=False):
        if self.aktuell is None:
            return
        k = self.konten[self.aktuell]
        neu = signatur.sauber(self.text.toPlainText())
        if neu != (k["signatur"] or ""):
            self.s.signatur_setzen(k["id"], neu)
            k["signatur"] = neu
        roh = self.quelle.toPlainText()
        if signatur.html_sauber(roh) != (k.get("signatur_html") or ""):
            k["signatur_html"] = self.s.signatur_html_setzen(k["id"], roh)
            if not still and roh.strip() and not k["signatur_html"]:
                self.meldung.setText("Das HTML war leer oder unbrauchbar und wurde nicht gespeichert.")
                return
        self.liste.item(self.aktuell).setText(self._marke(k) + k["adresse"])
        if not still:
            self.meldung.setText("Gespeichert." + (" Die HTML-Signatur gilt, solange sie ausgefüllt ist." if k.get("signatur_html") else ""))

    # ----- HTML: Thunderbird, Bild, leeren -----
    def _thunderbird(self) -> dict:
        return thunderbird.signaturen_aller_profile()

    def aus_thunderbird(self):
        if self.aktuell is None:
            return
        k = self.konten[self.aktuell]
        gefunden = self._thunderbird()
        if not gefunden:
            return self.meldung.setText("In Thunderbird wurde keine Signatur gefunden.")
        sig = gefunden.get(k["adresse"].lower())
        if sig is None:
            from PyQt6.QtWidgets import QInputDialog
            namen = [f"{a}  ({v['name']})" for a, v in gefunden.items()]
            wahl, ok = QInputDialog.getItem(self, "Signatur wählen", f"Für {k['adresse']} gibt es in Thunderbird keine eigene.\nWelche übernehmen?", namen, 0, False)
            if not ok:
                return
            sig = gefunden[wahl.split("  (")[0]]
        self._setzen(sig)
        self.meldung.setText("Aus Thunderbird übernommen. Mit „Speichern“ bestätigen.")

    def _setzen(self, sig: dict):
        if "html" in sig:
            self.quelle.setPlainText(sig["html"])
            self.reiter.setCurrentIndex(1)
        else:
            self.text.setPlainText(signatur.sauber(sig.get("text", "")))
            self.reiter.setCurrentIndex(0)

    def alle_aus_thunderbird(self):
        gefunden = self._thunderbird()
        passend = [k for k in self.konten if k["adresse"].lower() in gefunden]
        if not passend:
            return self.meldung.setText("In Thunderbird gibt es für diese Konten keine Signatur.")
        belegt = [k["adresse"] for k in passend if k["signatur"] or k.get("signatur_html")]
        if belegt and QMessageBox.question(
                self, "Signaturen überschreiben?", "Diese Konten haben schon eine Signatur, sie würde ersetzt:\n\n" + "\n".join(belegt),
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes:
            return
        aktuell = self.aktuell
        self.aktuell = None           # sonst würde das Umschalten die Eingabefelder zurückschreiben
        for k in passend:
            sig = gefunden[k["adresse"].lower()]
            if "html" in sig:
                k["signatur_html"] = self.s.signatur_html_setzen(k["id"], sig["html"])
            else:
                k["signatur"] = signatur.sauber(sig.get("text", ""))
                self.s.signatur_setzen(k["id"], k["signatur"])
        for i, k in enumerate(self.konten):
            self.liste.item(i).setText(self._marke(k) + k["adresse"])
        self.liste.setCurrentRow(-1)
        self.liste.setCurrentRow(aktuell if aktuell is not None else 0)
        self.meldung.setText(f"{len(passend)} Signaturen aus Thunderbird übernommen.")

    def bild_einfuegen(self):
        pfad, _ = QFileDialog.getOpenFileName(self, "Bild für die Signatur", str(Path.home()), "Bilder (*.png *.jpg *.jpeg *.gif)")
        if not pfad:
            return
        from PyQt6.QtCore import QBuffer, QByteArray, QIODevice
        import base64 as b64
        img = QImage(pfad)
        if img.isNull():
            return self.meldung.setText("Das Bild konnte nicht gelesen werden.")
        breite = min(img.width(), 300)
        while True:       # so lange verkleinern, bis es in die Grenze passt
            klein = img.scaledToWidth(breite, Qt.TransformationMode.SmoothTransformation) if img.width() > breite else img
            daten, art = QByteArray(), ("png" if klein.hasAlphaChannel() else "jpeg")
            puffer = QBuffer(daten)
            puffer.open(QIODevice.OpenModeFlag.WriteOnly)
            klein.save(puffer, art.upper(), 85)
            if len(daten) <= signatur.MAX_BILD_BYTES or breite <= 60:
                break
            breite = int(breite * 0.8)
        if len(daten) > signatur.MAX_BILD_BYTES:
            return self.meldung.setText("Das Bild ist zu groß für eine Signatur.")
        tag = f'<img src="data:image/{art};base64,{b64.b64encode(bytes(daten)).decode()}" width="{klein.width()}" alt="Logo">'
        self.quelle.textCursor().insertText(tag)
        self.meldung.setText(f"Bild eingefügt ({klein.width()} px breit, {len(daten) // 1024} KB).")

    def html_leeren(self):
        self.quelle.clear()

    def fertig(self):
        self.speichern(still=True)
        self.accept()


class KalenderThread(QThread):
    """Gleicht die Google-Kalender aller verbundenen Konten ab."""
    fertig = pyqtSignal(str)

    def __init__(self, pfad):
        super().__init__()
        self.pfad = pfad

    @_aufraeumen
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


class KontenSeite(QWidget):
    """Konten im Einstellungsfenster: je Konto Server, Schalter („In Alle Konten“, „KI darf lesen“), Prüfen, Entfernen; oben „Konto hinzufügen“."""
    geaendert = pyqtSignal()

    def __init__(self, parent, speicher, hinzufuegen, einst=None):
        super().__init__(parent)
        self.s, self.hinzufuegen, self.einst = speicher, hinzufuegen, einst
        self.lay = QVBoxLayout(self)
        self.lay.setContentsMargins(0, 6, 0, 0)
        self.aufbauen()

    def aufbauen(self):
        while self.lay.count():
            it = self.lay.takeAt(0)
            if it.widget():
                it.widget().deleteLater()
            elif it.layout():
                self._leeren(it.layout())
        kopf = QHBoxLayout()
        neu = QPushButton("＋  Konto hinzufügen")
        neu.setObjectName("voll")
        neu.clicked.connect(self._neu)
        kopf.addWidget(neu)
        kopf.addStretch()
        self.lay.addLayout(kopf)
        sende = [k for k in self.s.konten() if k["smtp_server"]]
        if self.einst is not None and len(sende) > 1:
            zeile = QHBoxLayout()
            zeile.addWidget(QLabel("Neue Mails schreiben von"))
            self.standard = QComboBox()
            self.standard.addItem("Automatisch (Konto mit Signatur)", "")
            for k in sende:
                self.standard.addItem(k["adresse"], k["adresse"])
            i = self.standard.findData(str(self.einst.value("standard_absender", "")))
            self.standard.setCurrentIndex(max(i, 0))
            self.standard.currentIndexChanged.connect(lambda _i: self.einst.setValue("standard_absender", self.standard.currentData() or ""))
            zeile.addWidget(self.standard, 1)
            self.lay.addLayout(zeile)
        for k in self.s.konten():
            karte = QFrame()
            karte.setObjectName("karte")
            kl = QVBoxLayout(karte)
            kl.setContentsMargins(16, 12, 16, 12)
            kopfzeile = QHBoxLayout()
            titel = QLabel(f"<b>{html.escape(k['adresse'])}</b>")
            kopfzeile.addWidget(titel, 1)
            if k["art"] == "google":
                kb = QPushButton("Kalender ✓" if k["kalender"] else "📅 Kalender verbinden")
                kb.clicked.connect(lambda _=False, konto=dict(k), knopf=kb: self.kalender_verbinden(self.s, konto, knopf))
                kopfzeile.addWidget(kb)
            else:
                pb = QPushButton("Prüfen")
                pb.setToolTip("Meldet sich mit dem gespeicherten Kennwort an Eingangs- und Ausgangsserver an")
                pb.clicked.connect(lambda _=False, konto=dict(k): self.pruefen(konto))
                kopfzeile.addWidget(pb)
            eb = QPushButton("Entfernen")
            eb.clicked.connect(lambda _=False, konto=dict(k): self.entfernen(self.s, konto))
            kopfzeile.addWidget(eb)
            kl.addLayout(kopfzeile)
            server = ("Google (OAuth)" if k["art"] == "google" else "Kein Server hinterlegt (Beispielkonto)" if not k["imap_server"] else
                      f"Eingang {k['imap_server']}:{k['imap_port'] or 993} · Ausgang {k['smtp_server'] or '–'}:{k['smtp_port'] or 465}")
            info = QLabel(html.escape(server))
            info.setObjectName("klein")
            kl.addWidget(info)
            z = QHBoxLayout()
            for feld, name in (("gemeinsam", "In „Alle Konten“"), ("ki", "KI darf lesen")):
                c = QCheckBox(name)
                c.setChecked(bool(k[feld]))
                c.toggled.connect(lambda w, kid=k["id"], f=feld: self.s.schalter_setzen(kid, f, w))
                z.addWidget(c)
            z.addStretch()
            kl.addLayout(z)
            self.lay.addWidget(karte)
        if not self.s.konten():
            self.lay.addWidget(QLabel("Noch kein Konto eingerichtet."))
        self.meldung = QLabel("")
        self.meldung.setWordWrap(True)
        self.lay.addWidget(self.meldung)
        self.lay.addStretch()

    def _leeren(self, lay):
        while lay.count():
            it = lay.takeAt(0)
            if it.widget():
                it.widget().deleteLater()

    def _neu(self):
        self.hinzufuegen()     # kümmert sich selbst um Ansicht und Abruf
        self.aufbauen()

    def pruefen(self, konto):
        kennwort = schluessel.holen(konto["adresse"])
        if not kennwort:
            return self.meldung.setText(f"{konto['adresse']}: kein Kennwort im Schlüsselbund. Bitte das Konto neu einrichten.")
        k = autokonfig.Konfig(konto["imap_server"], konto["imap_port"] or 993, "starttls" if (konto["imap_port"] or 993) == 143 else "ssl",
                              konto["smtp_server"] or "", konto["smtp_port"] or 465, "ssl" if (konto["smtp_port"] or 465) == 465 else "starttls")
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            ok, text = autokonfig.pruefen(k, konto["adresse"], kennwort, konto["benutzer"] or konto["adresse"])
        finally:
            QApplication.restoreOverrideCursor()
        self.meldung.setText(f"{konto['adresse']}: {'✓ ' if ok else '✗ '}{text}")

    def entfernen(self, speicher, konto):
        if QMessageBox.question(
                self, "Konto entfernen?", f"{konto['adresse']} und alle lokal gespeicherten Mails dieses Kontos entfernen?\n\n"
                "Auf dem Server bleibt alles, wie es ist. Das gespeicherte Kennwort wird aus dem Schlüsselbund gelöscht.",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes:
            return
        speicher.konto_entfernen(konto["id"])
        for name in (konto["adresse"], "google:" + konto["adresse"]):
            try:
                schluessel.loeschen(name)
            except Exception:  # noqa: BLE001 – ein fehlender Eintrag ist kein Problem
                pass
        self.aufbauen()
        self.geaendert.emit()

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

    def __init__(self, pfad, konto_ids, betrug_schieben=False):
        super().__init__()
        self.pfad, self.ids, self.betrug_schieben = pfad, list(konto_ids), betrug_schieben
        self.verschoben = 0

    @_aufraeumen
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
                vorher = s.hoechste_uid(oid)
                neu += abruf.neue_holen(imap, s, k["id"], name, oid, fortschritt=lambda n, v, a=k["adresse"], o=name:
                                        (self.stand.emit(f"Abruf {a}: {abruf.utf7_dekodieren(o)} {n} von {v}"), self.neues.emit()))
                if self.betrug_schieben and name.upper() == "INBOX":
                    try:
                        self.verschoben += betrug.aussortieren(imap, s, k["id"], name, oid, vorher, abruf.verschieben)
                    except Exception:  # noqa: BLE001 – der Filter darf den Abruf nie abbrechen
                        pass
                self.neues.emit()
        finally:
            s.fertig()   # nichts offen lassen, bevor wir wieder aufs Netz warten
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


class AutoThread(QThread):
    """Sucht zur Adresse die Server (eingebaute Liste, Mozilla-Datenbank, Anbieter, MX, Ausprobieren)."""
    fertig = pyqtSignal(str, object)

    def __init__(self, adresse):
        super().__init__()
        self.adresse = adresse

    def run(self):
        try:
            self.fertig.emit(self.adresse, autokonfig.finden(self.adresse))
        except Exception:  # noqa: BLE001 – die Suche darf nie etwas kaputtmachen
            self.fertig.emit(self.adresse, None)


class KontoDialog(QDialog):
    def __init__(self, parent, speicher):
        super().__init__(parent)
        self.s = speicher
        self.setWindowTitle("Konto hinzufügen")
        self.resize(540, 440)
        f = QFormLayout()
        self.name, self.adresse, self.kennwort = QLineEdit(), QLineEdit(), QLineEdit()
        self.imap, self.smtp, self.benutzer = QLineEdit(), QLineEdit(), QLineEdit()
        self.imap_port, self.smtp_port = QSpinBox(), QSpinBox()
        for sp, std in ((self.imap_port, 993), (self.smtp_port, 465)):
            sp.setRange(1, 65535)
            sp.setValue(std)
        self.konfig = None
        self.gesucht = ""
        self.kennwort.setEchoMode(QLineEdit.EchoMode.Password)
        self.adresse.setPlaceholderText("du@beispiel.de")
        self.kennwort.setPlaceholderText("Kennwort oder App-Kennwort")
        self.benutzer.setPlaceholderText("wie die Adresse")
        self.s_auto = QLabel("")
        self.s_auto.setObjectName("klein")
        self.s_auto.setWordWrap(True)
        for z, w in (("Name", self.name), ("Adresse", self.adresse), ("Kennwort", self.kennwort)):
            f.addRow(z, w)
        f.addRow("", self.s_auto)
        zi, zs = QHBoxLayout(), QHBoxLayout()
        zi.addWidget(self.imap, 1)
        zi.addWidget(QLabel("Port"))
        zi.addWidget(self.imap_port)
        zs.addWidget(self.smtp, 1)
        zs.addWidget(QLabel("Port"))
        zs.addWidget(self.smtp_port)
        f.addRow("Eingang (IMAP)", zi)
        f.addRow("Ausgang (SMTP)", zs)
        f.addRow("Benutzername", self.benutzer)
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
        self.adresse.editingFinished.connect(self.suchen)
        self.kennwort.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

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

    def suchen(self):
        """Server zur Adresse suchen, sobald sie fertig getippt ist (nur die Domain geht ins Netz)."""
        a = self.adresse.text().strip()
        if "@" not in a or a == self.gesucht:
            return
        self.gesucht = a
        self.s_auto.setText("Server werden gesucht …")
        self.athread = AutoThread(a)
        self.athread.fertig.connect(self.gefunden)
        self.athread.start()

    def gefunden(self, adresse, k):
        if adresse != self.adresse.text().strip():
            return  # inzwischen eine andere Adresse
        self.konfig = k
        if not k:
            self.s_auto.setText("Die Server konnten nicht gefunden werden. Bitte unten von Hand eintragen (steht beim Anbieter unter „IMAP“).")
            return
        self.imap.setText(k.imap_host)
        self.imap_port.setValue(k.imap_port)
        self.smtp.setText(k.smtp_host)
        self.smtp_port.setValue(k.smtp_port)
        self.benutzer.setText(k.benutzer if k.benutzer != adresse else "")
        sicher = "verschlüsselt" if k.imap_sicherheit == "ssl" else "verschlüsselt (STARTTLS)"
        self.s_auto.setText(f"Gefunden ({k.quelle}): {k.imap_host} / {k.smtp_host}, {sicher}. " + (k.hinweis or ""))

    def speichern(self):
        a, k = self.adresse.text().strip(), self.kennwort.text()
        imap = self.imap.text().strip()
        smtp = self.smtp.text().strip()
        if "@" not in a or not k or not imap or not smtp:
            QMessageBox.warning(self, "Konto", "Bitte Adresse und Kennwort eintragen; die Server werden automatisch gesucht, sonst bitte von Hand ausfüllen.")
            return
        benutzer = self.benutzer.text().strip() or a
        konfig = autokonfig.Konfig(imap, self.imap_port.value(), "starttls" if self.imap_port.value() == 143 else "ssl",
                                   smtp, self.smtp_port.value(), "ssl" if self.smtp_port.value() == 465 else "starttls", benutzer)
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            ok, meldung = autokonfig.pruefen(konfig, a, k, benutzer)
        finally:
            QApplication.restoreOverrideCursor()
        if not ok:
            r = QMessageBox.question(self, "Anmeldung prüfen", meldung + "\n\nTrotzdem speichern?",
                                     QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, QMessageBox.StandardButton.No)
            if r != QMessageBox.StandardButton.Yes:
                return
        try:
            schluessel.speichern(a, k)
        except schluessel.SchluesselFehler as e:
            QMessageBox.warning(self, "Schlüsselbund", str(e))
            return
        self.s.konto_einrichten(self.name.text().strip() or a, a, benutzer, imap, smtp, self.imap_port.value(), self.smtp_port.value())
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


class MailText(QPlainTextEdit):
    """Textfeld der neuen Mail: Strg+V fügt auch Bilder aus der Zwischenablage ein, kopierte oder hereingezogene Dateien werden Anhänge."""
    bild = pyqtSignal(QImage)
    dateien = pyqtSignal(list)

    @staticmethod
    def _art(d) -> str:
        if d.hasUrls() and all(u.isLocalFile() and Path(u.toLocalFile()).is_file() for u in d.urls()):
            return "dateien"
        # Textprogramme legen zum Text oft noch ein Bild davon ab; dann ist der Text gemeint
        return "bild" if d.hasImage() and not d.text().strip() else ""

    def canInsertFromMimeData(self, d):
        return bool(self._art(d)) or super().canInsertFromMimeData(d)

    def insertFromMimeData(self, d):
        art = self._art(d)
        if art == "dateien":
            return self.dateien.emit([u.toLocalFile() for u in d.urls()])
        if art == "bild":
            b = d.imageData()
            b = b.toImage() if isinstance(b, QPixmap) else b
            if isinstance(b, QImage) and not b.isNull():
                return self.bild.emit(b)
        super().insertFromMimeData(d)


class AdressEingabe(QLineEdit):
    """Adressfeld mit Vorschlägen wie bei Thunderbird: nach dem Tippen erscheinen bekannte Absender, mehrere Empfänger mit Komma."""
    def __init__(self, text="", adressen=()):
        super().__init__(text)
        from PyQt6.QtCore import QStringListModel
        from PyQt6.QtWidgets import QCompleter
        self.c = QCompleter(QStringListModel(list(adressen), self), self)
        self.c.setWidget(self)  # ohne zugehöriges Feld stürzt Qt ab, sobald es die Vorschläge zeigen will
        self.c.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        self.c.setFilterMode(Qt.MatchFlag.MatchContains)
        self.c.setCompletionMode(QCompleter.CompletionMode.PopupCompletion)
        self.c.setMaxVisibleItems(8)
        self.c.activated.connect(self._einsetzen)
        self.textEdited.connect(self._vorschlagen)

    def _stueck(self) -> tuple[str, int]:
        """Der Teil hinter dem letzten Komma (und wo er beginnt)."""
        t = self.text()
        start = t.rfind(",") + 1
        return t[start:].strip(), start

    def _vorschlagen(self, _):
        teil, _s = self._stueck()
        if len(teil) < 2:
            return self.c.popup().hide()
        self.c.setCompletionPrefix(teil)
        self.c.complete()

    def _einsetzen(self, wahl: str):
        _teil, start = self._stueck()
        self.setText((self.text()[:start].rstrip() + " " if start else "") + wahl + ", ")


class NeueMail(QDialog):
    def __init__(self, parent, an="", betreff="", text="", demo=True, konto=None, absender=None, cc="", adressen=(), antwort_auf="", references=""):
        super().__init__(parent)
        self.konto = konto
        self.antwort_auf, self.references = antwort_auf, references
        self.anhaenge: list[str] = []
        self.bilder: dict[str, str] = {}   # Platzhalter im Text („[Bild 1]“) → PNG-Datei
        self._gezeigt: list[str] = []
        self._ablage = tempfile.TemporaryDirectory(prefix="vdmail-bilder-")
        self.finished.connect(lambda _: self._ablage.cleanup())
        self.setAcceptDrops(True)
        self.setWindowTitle("Neue Mail")
        self.resize(680, 600)
        self.demo = demo
        # Absender zur Wahl: alle Konten, über die gesendet werden kann; die Signatur folgt dem gewählten Konto
        self.von = QComboBox()
        self.absender = [dict(k) for k in (absender or []) if k["smtp_server"]]
        for k in self.absender:
            self.von.addItem(k["adresse"])
        if konto is not None and self.absender:
            i = next((i for i, k in enumerate(self.absender) if k["id"] == konto["id"]), 0)
            self.von.setCurrentIndex(i)
            self.konto = self.absender[i]
        # Hat das Konto eine HTML-Signatur (Logo, Farben, Links), steht sie unter dem Text als Vorschau und geht als HTML mit; sonst gilt die Textsignatur
        self.sig_html = self._sig_html(self.konto)
        self.sig_alt = "" if self.sig_html else ((self.konto["signatur"] if self.konto is not None and "signatur" in self.konto.keys() else "") or "")
        form = QFormLayout()
        self.an, self.betreff = AdressEingabe(an, adressen), QLineEdit(betreff)
        self.cc, self.bcc = AdressEingabe(cc, adressen), AdressEingabe("", adressen)
        if len(self.absender) > 1:
            form.addRow("Von", self.von)
        self.b_cc = QPushButton("Cc / Bcc")
        self.b_cc.setFlat(True)
        self.b_cc.clicked.connect(self.cc_zeigen)
        zeile_an = QHBoxLayout()
        zeile_an.addWidget(self.an, 1)
        zeile_an.addWidget(self.b_cc)
        form.addRow("An", zeile_an)
        self.l_cc, self.l_bcc = QLabel("Cc"), QLabel("Bcc")
        form.addRow(self.l_cc, self.cc)
        form.addRow(self.l_bcc, self.bcc)
        for w in (self.l_cc, self.cc, self.l_bcc, self.bcc):
            w.setVisible(bool(cc) and w in (self.l_cc, self.cc))
        self.b_cc.setVisible(not cc)
        form.addRow("Betreff", self.betreff)
        self.text = MailText(signatur.einsetzen(text, self.sig_alt))
        self.text.bild.connect(self.bild_einfuegen)
        self.text.dateien.connect(self.anhaenge_dazu)
        self.text.textChanged.connect(self.bilder_pruefen)
        self.von.currentIndexChanged.connect(self.absender_gewechselt)
        lay = QVBoxLayout(self)
        lay.addLayout(form)
        lay.addWidget(self.text, 1)
        self.sig_vorschau = QTextBrowser()
        self.sig_vorschau.setMaximumHeight(190)
        self.sig_vorschau.setOpenLinks(False)
        self.sig_vorschau.setObjectName("sigvorschau")
        lay.addWidget(self.sig_vorschau)
        self.sig_zeigen()
        self.liste = QListWidget()
        self.liste.setMaximumHeight(84)
        self.liste.setVisible(False)
        self.liste.setIconSize(QSize(64, 40))
        self.liste.setToolTip("Doppelklick entfernt den Anhang oder das Bild")
        self.liste.itemDoubleClicked.connect(self.anhang_entfernen)
        lay.addWidget(self.liste)
        leiste = QHBoxLayout()
        anh = QPushButton("📎  Anhängen")
        anh.clicked.connect(self.anhang_waehlen)
        leiste.addWidget(anh)
        self.s_anhang = QLabel("")
        self.s_anhang.setObjectName("klein")
        leiste.addWidget(self.s_anhang)
        leiste.addStretch()
        ab = QPushButton("Abbrechen")
        ab.clicked.connect(self.reject)
        senden = QPushButton("Senden")
        senden.setObjectName("voll")
        senden.clicked.connect(self.senden)
        leiste.addWidget(ab)
        leiste.addWidget(senden)
        lay.addLayout(leiste)
        self.text.moveCursor(self.text.textCursor().MoveOperation.Start)  # geschrieben wird oben, die Signatur steht darunter
        self.text.setFocus()

    def cc_zeigen(self):
        for w in (self.l_cc, self.cc, self.l_bcc, self.bcc):
            w.setVisible(True)
        self.b_cc.setVisible(False)
        self.cc.setFocus()

    def anhang_waehlen(self):
        pfade, _ = QFileDialog.getOpenFileNames(self, "Dateien anhängen", str(Path.home()))
        self.anhaenge_dazu(pfade)

    def anhaenge_dazu(self, pfade):
        for p in pfade:
            if p and Path(p).is_file() and p not in self.anhaenge:
                self.anhaenge.append(p)
        self.anhang_anzeigen()

    def bild_einfuegen(self, bild: QImage):
        """Ein Bild aus der Zwischenablage: im Text steht „[Bild 1]“, in der gesendeten Mail an dieser Stelle das Bild."""
        text, n = self.text.toPlainText(), 1
        while f"[Bild {n}]" in text or f"[Bild {n}]" in self.bilder:
            n += 1
        pfad = os.path.join(self._ablage.name, f"Bild {n}.png")
        if not bild.save(pfad, "PNG"):
            return QMessageBox.warning(self, "Bild einfügen", "Das Bild aus der Zwischenablage ließ sich nicht übernehmen.")
        self.bilder[f"[Bild {n}]"] = pfad
        self.text.textCursor().insertText(f"[Bild {n}]")

    def bilder_im_text(self) -> dict[str, str]:
        """Nur Bilder, deren Platzhalter noch im Text steht; wer ihn löscht, nimmt das Bild heraus."""
        text = self.text.toPlainText()
        return {m: p for m, p in self.bilder.items() if m in text}

    def bilder_pruefen(self):
        if list(self.bilder_im_text()) != self._gezeigt:
            self.anhang_anzeigen()

    def anhang_entfernen(self, item):
        p = item.data(Qt.ItemDataRole.UserRole)
        if p in self.bilder:
            c = self.text.document().find(p)
            while not c.isNull():
                c.removeSelectedText()
                c = self.text.document().find(p)
            return
        if p in self.anhaenge:
            self.anhaenge.remove(p)
        self.anhang_anzeigen()

    def anhang_anzeigen(self):
        self.liste.clear()
        gesamt = 0
        drin = self.bilder_im_text()
        self._gezeigt = list(drin)
        for marke, p in drin.items():
            groesse = Path(p).stat().st_size
            gesamt += groesse
            it = QListWidgetItem(QIcon(p), f"{marke[1:-1]} im Text   ({groesse / 1024:,.0f} KB)".replace(",", "."))
            it.setData(Qt.ItemDataRole.UserRole, marke)
            self.liste.addItem(it)
        for p in self.anhaenge:
            groesse = Path(p).stat().st_size
            gesamt += groesse
            it = QListWidgetItem(f"📎 {Path(p).name}   ({groesse / 1024:,.0f} KB)".replace(",", "."))
            it.setData(Qt.ItemDataRole.UserRole, p)
            self.liste.addItem(it)
        self.liste.setVisible(bool(self.anhaenge or drin))
        zu_gross = gesamt > abruf.MAX_ANHANG
        zahl = [f"{len(drin)} Bild" + ("" if len(drin) == 1 else "er")] if drin else []
        zahl += [f"{len(self.anhaenge)} " + ("Anhang" if len(self.anhaenge) == 1 else "Anhänge")] if self.anhaenge else []
        self.s_anhang.setText("" if not zahl else "⚠ zusammen über 25 MB, wird abgelehnt" if zu_gross else " · ".join(zahl + [f"{gesamt / 1048576:.1f} MB"]))

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dropEvent(self, e):
        self.anhaenge_dazu([u.toLocalFile() for u in e.mimeData().urls()])

    @staticmethod
    def _sig_html(konto) -> str:
        return (konto["signatur_html"] if konto is not None and "signatur_html" in konto.keys() else "") or ""

    def sig_zeigen(self):
        """Die HTML-Signatur des gewählten Kontos unter dem Text (nur ansehen; bearbeitet wird sie in den Einstellungen)."""
        self.sig_vorschau.setVisible(bool(self.sig_html))
        if not self.sig_html:
            return
        html_, res = signatur.vorschau(self.sig_html)
        self.sig_vorschau.document().clear()
        for name, roh in res.items():
            img = QImage()
            if img.loadFromData(roh):
                self.sig_vorschau.document().addResource(QTextDocument.ResourceType.ImageResource, QUrl(name), img)
        self.sig_vorschau.setHtml(f'<body style="background:#ffffff;color:#202124">{html_}</body>')
        self.sig_vorschau.setToolTip("Signatur dieses Kontos. Sie steht in der gesendeten Mail unter deinem Text. Ändern: Einstellungen → Signaturen")

    def absender_gewechselt(self, i: int):
        if not (0 <= i < len(self.absender)):
            return
        self.konto = self.absender[i]
        self.sig_html = self._sig_html(self.konto)
        self.sig_zeigen()
        neu = "" if self.sig_html else (self.konto.get("signatur") or "")
        text, ersetzt = signatur.tauschen(self.text.toPlainText(), self.sig_alt, neu)
        if ersetzt:
            cur = self.text.textCursor().position()
            self.text.setPlainText(text)
            c = self.text.textCursor()
            c.setPosition(min(cur, len(text)))
            self.text.setTextCursor(c)
        elif not self.sig_alt.strip() and neu.strip():  # bisher keine Signatur: dort einsetzen, wo der Cursor steht
            self.text.textCursor().insertText(signatur.block(neu))
        self.sig_alt = neu

    def kopie_ablegen(self, k, msg):
        """Gmail legt Gesendetes selbst ab; bei allen anderen Konten kommt die Kopie per IMAP in den Gesendet-Ordner (wie bei Thunderbird)."""
        if k["art"] == "google" or not self.parent() or not hasattr(self.parent(), "s"):
            return
        ziel = self.parent().s.ziel_ordner(k["id"], "gesendet")
        if not ziel:
            return
        try:
            imap = imap_fuer(k)
            try:
                abruf.in_gesendet_ablegen(imap, ziel[0], msg)
            finally:
                imap.logout()
        except Exception as e:  # noqa: BLE001 – die Mail ist raus; die Kopie darf das nicht kippen
            self.parent().status(f"Gesendet, aber die Kopie im Gesendet-Ordner fehlt: {str(e)[:120]}")

    def senden(self):
        if (not self.an.text().strip() or "@" not in self.an.text()) and "@" not in self.cc.text() + self.bcc.text():
            QMessageBox.warning(self, "Senden", "Bitte eine gültige Empfängeradresse eingeben.")
            return
        if not self.betreff.text().strip() and QMessageBox.question(
                self, "Ohne Betreff senden?", "Die Mail hat keinen Betreff. Trotzdem senden?") != QMessageBox.StandardButton.Yes:
            return
        if re.search(r"(?i)\b(anbei|angehängt|im anhang|attached|attachment)\b", self.text.toPlainText().split("\n-- ")[0]) and not self.anhaenge and not self.bilder_im_text() and QMessageBox.question(
                self, "Anhang vergessen?", "Im Text steht etwas von einem Anhang, aber es ist nichts angehängt.\n\nTrotzdem senden?") != QMessageBox.StandardButton.Yes:
            return
        if self.demo or not self.konto or not self.konto["smtp_server"]:
            QMessageBox.information(self, "Demo", "Im Beispielpostfach wird nichts verschickt.\nMit einem echten Konto geht die Mail über SMTP raus.")
            return self.accept()
        k = self.konto
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            msg = abruf.nachricht_bauen(k["adresse"], self.an.text().strip().rstrip(","), self.betreff.text().strip(), self.text.toPlainText(),
                                        self.antwort_auf or None, self.cc.text().strip().rstrip(","), self.bcc.text().strip().rstrip(","),
                                        self.anhaenge, self.references, self.sig_html, self.bilder_im_text())
            smtp = smtp_fuer(k)
            try:
                abruf.senden(smtp, msg)
            finally:
                smtp.quit()
            if hasattr(self.parent(), "status"):
                self.parent().status(f"✓ Gesendet um {datetime.now():%H:%M} an {msg['To'] or msg['Cc'] or msg['Bcc']}")
            self.kopie_ablegen(k, msg)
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
        self.einst = QSettings("visual-death", "mail")
        self.aussehen = einstellungen_ansicht.lesen(self.einst)
        self.setStyleSheet(self.stil_jetzt())
        self.konto = (speicher.konten() or [None])[0]
        self.alle = len(speicher.konten()) > 1  # gemeinsamer Posteingang ist die Startansicht, sobald es mehrere Konten gibt
        if self.alle:
            self.konto = None
        self.ordner = None
        self.zusammen = {}   # Ordner-ID → alle IDs, die unter diesem Eintrag zusammengefasst sind
        self.sel = None      # (Konto-ID oder 0 für „Alle Konten“, Ordner-ID oder Sammelansicht)
        self.vorzug = None   # Konto, dessen Posteingang beim nächsten Aufbau markiert werden soll
        self._zu = set()     # eingeklappte Konten
        self.modell = ListenModell()
        self.ki_text = ""
        self._bayes = None      # Betrugsfilter lernt beim ersten Lesen aus dem Spam-Ordner
        self.kopf_html = ""
        self.html_id = None
        self.letzte = None
        self.bilder_thread = None
        grund = QWidget()
        grund.setObjectName("grund")
        self.seiten = QStackedWidget()  # Mails und Planung im selben Fenster
        self.seiten.addWidget(grund)
        zentrum = QWidget()   # links die schmale Leiste (liegt beim Aufklappen über dem Inhalt), rechts die Ansichten
        zl = QHBoxLayout(zentrum)
        zl.setContentsMargins(0, 0, 0, 0)
        zl.setSpacing(0)
        zl.addWidget(seitenleiste.Leiste.platzhalter())
        zl.addWidget(self.seiten, 1)
        self.setCentralWidget(zentrum)
        self.leiste = seitenleiste.Leiste(zentrum)
        self.adressbuch = None
        self.planung = None
        aussen = QVBoxLayout(grund)
        aussen.setContentsMargins(0, 0, 0, 0)
        aussen.setSpacing(0)
        self.band = Band(f'<span style="font-size:15px;font-weight:700;color:{BLAU}">Visual Death</span> '
                         f'<span style="font-size:15px;font-weight:700;color:{ORANGE}">Mail</span>')
        aussen.addWidget(self.band)
        koerper = QWidget()
        aussen.addWidget(koerper, 1)
        wurzel = QHBoxLayout(koerper)
        wurzel.setContentsMargins(0, 0, 0, 0)
        wurzel.setSpacing(0)

        # Seitenleiste
        seite = self.seite = QWidget()
        seite.setObjectName("seite")
        seite.setFixedWidth(270)
        sl = QVBoxLayout(seite)
        sl.setContentsMargins(0, 10, 0, 12)
        self.baum = QTreeWidget()  # wie bei Thunderbird: Konten mit ihren Ordnern und den Zahlen der ungelesenen Mails
        self.baum.setHeaderHidden(True)
        self.baum.setColumnCount(2)
        self.baum.setIndentation(14)
        self.baum.setExpandsOnDoubleClick(False)
        self.baum.setUniformRowHeights(True)
        self.baum.setAllColumnsShowFocus(True)
        self.baum.header().setStretchLastSection(False)
        self.baum.header().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.baum.header().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.baum.currentItemChanged.connect(self.baum_gewaehlt)
        self.baum.itemClicked.connect(self.baum_geklickt)
        self.baum.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.baum.customContextMenuRequested.connect(self.baum_menue)
        self.baum.itemCollapsed.connect(lambda it: self._zu.add(it.data(0, Qt.ItemDataRole.UserRole)))
        self.baum.itemExpanded.connect(lambda it: self._zu.discard(it.data(0, Qt.ItemDataRole.UserRole)))
        sl.addWidget(self.baum, 1)
        self.leiste.eintrag("mail", "✉", "Mail", self.mail_zeigen)
        self.leiste.eintrag("abrufen", "⟳", "Abrufen", self.abrufen, "Neue Post abrufen (Strg+R)")
        self.leiste.eintrag("ki", "✦", "KI-Tagesübersicht", self.ki_starten)
        self.leiste.eintrag("kalender", "📅", "Kalender", self.kalender_zeigen, "Kalender (Strg+T)")
        self.leiste.eintrag("adressbuch", "👥", "Adressbuch", self.adressbuch_zeigen)
        self.leiste.eintrag("einstellungen", "⚙", "Einstellungen", self.einstellungen_zeigen, unten=True)
        self.leiste.markieren("mail")
        self.seiten.currentChanged.connect(self.leiste_markieren)

        # Mitte
        mitte = QWidget()
        ml = QVBoxLayout(mitte)
        ml.setContentsMargins(10, 12, 10, 0)
        self.suche = QLineEdit()
        self.suche.setPlaceholderText("Suchen: Wörter, Absender, Rechnungsnummern …   (Strg+K)")
        self.suche.setClearButtonEnabled(True)
        suchzeile = QHBoxLayout()
        suchzeile.setSpacing(6)
        suchzeile.addWidget(self.suche, 1)
        self.sortknopf = QToolButton()
        self.sortknopf.setText("⇅")
        self.sortknopf.setToolTip("Sortieren")
        self.sortknopf.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.sortknopf.setStyleSheet("QToolButton { padding: 7px 10px; border: 1px solid #383b47; border-radius: 8px; font-size: 15px; }"
                                     "QToolButton::menu-indicator { image: none; }")
        menue = QMenu(self.sortknopf)
        self.sortaktionen = {}
        gespeichert = QSettings("visual-death", "mail").value("sortierung", "neu")
        self.modell.sortierung = gespeichert if gespeichert in SORTIERUNGEN else "neu"
        for schl, (name, _, _) in SORTIERUNGEN.items():
            akt = menue.addAction(name + ("  (Standard)" if schl == "neu" else ""))
            akt.setCheckable(True)
            akt.setChecked(schl == self.modell.sortierung)
            akt.triggered.connect(lambda _=False, k=schl: self.sortieren(k))
            self.sortaktionen[schl] = akt
        self.sortknopf.setMenu(menue)
        suchzeile.addWidget(self.sortknopf)
        ml.addLayout(suchzeile)
        chips = QHBoxLayout()
        chips.setContentsMargins(0, 2, 0, 2)
        chips.setSpacing(4)
        self.chips = {}
        for schl, name in (("alle", "Alle"), ("ungelesen", "Ungelesen"), ("markiert", "Markiert")):
            c = QPushButton(name)
            c.setObjectName("chip")
            c.setCheckable(True)
            c.setChecked(schl == "alle")
            c.setCursor(Qt.CursorShape.PointingHandCursor)
            c.clicked.connect(lambda _=False, k=schl: self.filtern(k))
            chips.addWidget(c)
            self.chips[schl] = c
        chips.addStretch(1)
        ml.addLayout(chips)
        self.liste = QListView()
        self.liste.setModel(self.modell)
        self.liste.setItemDelegate(Zeile())
        self.liste.setUniformItemSizes(True)
        self.liste.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.liste.setMouseTracking(True)
        self.liste.setVerticalScrollMode(QListView.ScrollMode.ScrollPerPixel)
        ml.addWidget(self.liste, 1)
        self.liste.selectionModel().currentChanged.connect(self.mail_gewaehlt)
        self.liste.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.liste.customContextMenuRequested.connect(self.liste_menue)

        # Leser
        rechts = QWidget()
        rl = QVBoxLayout(rechts)
        rl.setContentsMargins(0, 0, 0, 0)
        self.b_neu = BandKnopf("✉", "Neue Mail", farbe=ORANGE, tipp="Neue Mail schreiben (Strg+N)")
        self.b_neu.clicked.connect(lambda _=False: self.neue_mail())
        self.b_antwort = BandKnopf("↩", "Antworten")
        self.b_antwort.clicked.connect(lambda _=False: self.antworten())
        self.b_alle = BandKnopf("↩↩", "Allen antworten", klein=True, tipp="Antwort an alle Empfänger der Mail")
        self.b_alle.clicked.connect(lambda _=False: self.antworten(alle=True))
        self.b_weiter = BandKnopf("➦", "Weiterleiten", klein=True)
        self.b_weiter.clicked.connect(self.weiterleiten)
        self.b_stern = BandKnopf("★", "Markieren", klein=True)
        self.b_stern.clicked.connect(self.markieren)
        self.b_ungelesen = BandKnopf("●", "Ungelesen", klein=True)
        self.b_ungelesen.clicked.connect(self.ungelesen)
        self.b_termin = BandKnopf("📅", "Termin", klein=True, tipp="Termin aus dieser Mail anlegen")
        self.b_termin.clicked.connect(lambda _=False: self.termin_aus_mail())
        self.b_bilder = BandKnopf("🖼", "Mit Bildern", klein=True, tipp="Lädt die Bilder dieser Mail und zeigt sie an (Tracking-Pixel bleiben blockiert)")
        self.b_bilder.clicked.connect(lambda _=False: self.bilder_laden())
        self.b_traut = BandKnopf("🛡", "Vertrauen", klein=True, tipp="Bilder dieses Absenders künftig automatisch zeigen")
        self.b_traut.clicked.connect(self.vertrauen_umschalten)
        self.bilder_auto = self.einst.value("bilder_auto", "1") in ("1", 1, True, "true")
        self.bilder_cache = {}
        self.hell = self.aussehen["hell"]
        self.b_modus = BandKnopf("☀", "Hell", klein=True, tipp="Mails mit Bildern hell oder dunkel anzeigen")
        self.b_modus.clicked.connect(self.modus_umschalten)
        self.modus_text()
        self.b_archiv = BandKnopf("🗄", "Archivieren", klein=True, tipp="Verschiebt die Mail ins Archiv des Kontos (bei Gmail „Alle Nachrichten“)")
        self.b_archiv.clicked.connect(lambda _=False: self.verschieben("archiv"))
        self.b_spam = BandKnopf("🚫", "Spam", klein=True, tipp="Verschiebt die Mail in den Spam-Ordner des Kontos")
        self.b_spam.clicked.connect(lambda _=False: self.verschieben("spam"))
        self.b_loesch = BandKnopf("🗑", "Löschen", tipp="In den Papierkorb (Entf); liegt die Mail schon dort, wird sie endgültig gelöscht")
        self.b_loesch.clicked.connect(lambda _=False: self.verschieben("loeschen"))
        self.b_abrufen = BandKnopf("⟳", "Abrufen", tipp="Neue Post abrufen (Strg+R)")
        self.b_abrufen.clicked.connect(lambda _=False: self.abrufen())
        self.b_ki = BandKnopf("✦", "KI-Tages-\nübersicht", farbe=BLAU)
        self.b_ki.clicked.connect(lambda _=False: self.ki_starten())
        for b in (self.b_antwort, self.b_alle, self.b_weiter, self.b_archiv, self.b_spam, self.b_loesch,
                  self.b_stern, self.b_ungelesen, self.b_bilder, self.b_traut, self.b_modus, self.b_termin):
            b.setEnabled(False)
        start = self.band.reiter("Start")
        self.band.gruppe(start, "Neu", self.b_neu)
        self.band.gruppe(start, "Löschen", self.b_loesch, [self.b_archiv, self.b_spam])
        self.band.gruppe(start, "Antworten", self.b_antwort, [self.b_alle, self.b_weiter])
        self.band.gruppe(start, "Kennzeichen", [self.b_stern, self.b_ungelesen, self.b_termin])
        self.band.gruppe(start, "Bilder", [self.b_bilder, self.b_traut, self.b_modus])
        self.band.gruppe(start, "Senden/Empfangen", self.b_abrufen, self.b_ki)
        start.addStretch(1)
        ansicht = self.band.reiter("Ansicht")
        self.sortknoepfe = {}
        spalten = ([], [])
        for i, (schl, (name, _, _)) in enumerate(SORTIERUNGEN.items()):
            k = BandKnopf(("↓", "↑", "👤", "Aa", "●", "★")[i], name, klein=True, umschaltbar=True)
            k.setChecked(schl == self.modell.sortierung)
            k.clicked.connect(lambda _=False, sk=schl: self.sortieren(sk))
            self.sortknoepfe[schl] = k
            spalten[i // 3].append(k)
        self.band.gruppe(ansicht, "Anordnen nach", *spalten)
        self.b_rechts = BandKnopf("◧", "Rechts", umschaltbar=True, tipp="Lesebereich rechts neben der Liste")
        self.b_rechts.clicked.connect(lambda _=False: self.lesebereich("rechts"))
        self.b_unten = BandKnopf("⬒", "Unten", umschaltbar=True, tipp="Lesebereich unter der Liste")
        self.b_unten.clicked.connect(lambda _=False: self.lesebereich("unten"))
        self.band.gruppe(ansicht, "Lesebereich", self.b_rechts, self.b_unten)
        self.b_ordner = BandKnopf("▤", "Ordner", umschaltbar=True, tipp="Ordnerleiste ein- oder ausblenden")
        self.b_ordner.setChecked(True)
        self.b_ordner.clicked.connect(lambda _=False: self.ordnerleiste(self.b_ordner.isChecked()))
        self.band.gruppe(ansicht, "Ordnerleiste", self.b_ordner)
        self.b_auto = BandKnopf("🖼", "Bilder\nautomatisch", umschaltbar=True, tipp="HTML-Mails zeigen ihre Bilder gleich beim Öffnen (Tracking-Pixel bleiben blockiert)")
        self.b_auto.setChecked(self.bilder_auto)
        self.b_auto.clicked.connect(lambda _=False: self.bilder_automatisch(self.b_auto.isChecked()))
        self.band.gruppe(ansicht, "HTML-Mails", self.b_auto)
        ansicht.addStretch(1)
        QShortcut(QKeySequence(Qt.Key.Key_Delete), self.liste, activated=lambda: self.verschieben("loeschen"))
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

        teiler = self.teiler = QSplitter()
        teiler.addWidget(mitte)
        teiler.addWidget(rechts)
        teiler.setSizes([470, 660])
        teiler.setChildrenCollapsible(False)
        wurzel.addWidget(seite)
        wurzel.addWidget(teiler, 1)
        self.lesebereich(self.einst.value("lesebereich", "rechts") if self.einst.value("lesebereich", "rechts") in ("rechts", "unten") else "rechts", speichern=False)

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
        self.auto = QTimer(self, interval=self.aussehen["abruf_minuten"] * 60_000)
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
        """Nach dem Hinzufügen eines Kontos: dessen Posteingang wird beim nächsten Aufbau markiert."""
        self.sel, self.vorzug = None, waehle
        konten = self.s.konten()
        self.alle = not waehle and len(konten) > 1
        self.konto = None if self.alle else next((k for k in konten if k["id"] == waehle), None) or (konten or [None])[0]

    def _nachrichten(self, ordner):
        """Mails der Ansicht: ein Ordner eines Kontos oder eine gemeinsame Ansicht über alle Konten."""
        if ordner == "still":
            return self.s.stille(None if self.alle or not self.konto else self.konto["id"])
        if isinstance(ordner, str):
            return self.s.sammel(ordner)
        return self.s.nachrichten(self.zusammen.get(ordner, ordner))

    SONDER = (  # (Merkmal im Ordnernamen, Symbol, Rang) – so ordnet auch Thunderbird: Posteingang, Entwürfe, Gesendet …
        ("inbox", "📥", 0), ("draft", "📝", 1), ("entw", "📝", 1), ("sent", "📤", 2), ("gesendet", "📤", 2),
        ("all mail", "🗄", 3), ("alle nachrichten", "🗄", 3), ("archiv", "🗄", 3), ("starred", "★", 4), ("markiert", "★", 4),
        ("spam", "🚫", 5), ("junk", "🚫", 5), ("trash", "🗑", 6), ("papierkorb", "🗑", 6), ("deleted", "🗑", 6))

    DEUTSCH = {"drafts": "Entwürfe", "draft": "Entwürfe", "sent": "Gesendet", "sent items": "Gesendet", "sent mail": "Gesendet",
               "trash": "Papierkorb", "deleted items": "Papierkorb", "deleted": "Papierkorb", "junk": "Spam", "junk e-mail": "Spam",
               "all mail": "Alle Nachrichten", "starred": "Markiert"}

    @staticmethod
    def ohne_leere_doppel(eintraege):
        """Entwürfe, Gesendet, Spam, Papierkorb: gibt es dieselbe Rolle mehrfach (Altlasten von Gmail, Thunderbird, Mailspring), bleiben leere Doppel
        weg. Ein Ordner je Rolle bleibt immer, Ordner mit Mails nie betroffen. Nur die Anzeige ändert sich, auf dem Server bleibt alles."""
        nach_rolle: dict[int, list] = {}
        for e in eintraege:
            if 1 <= e[0] <= 6 and len(e[1]) == 1:
                nach_rolle.setdefault(e[0], []).append(e)
        weg = set()
        for gruppe in nach_rolle.values():
            if len(gruppe) < 2:
                continue
            mit = [e for e in gruppe if e[2]["gesamt"]]
            leer = [e for e in gruppe if not e[2]["gesamt"]]
            weg.update(id(e) for e in (leer if mit else leer[1:]))
        return [e for e in eintraege if id(e) not in weg]

    def zusammenfassen(self, eintraege):
        """Zwei gefüllte Ordner derselben Rolle (z. B. „Drafts“ und „Entwürfe“ bei Gmail) werden ein Eintrag mit den Mails aus beiden.
        Nur Entwürfe, Gesendet, Spam und Papierkorb; auf dem Server bleibt alles, wie es ist."""
        gruppen: dict[int, list] = {}
        for e in eintraege:
            if e[0] in (1, 2, 5, 6) and len(e[1]) == 1:
                gruppen.setdefault(e[0], []).append(e)
        ersatz, weg = {}, set()
        for gruppe in gruppen.values():
            if len(gruppe) < 2:
                continue
            gruppe = sorted(gruppe, key=lambda e: e[2]["id"])
            haupt = gruppe[0]
            o = dict(haupt[2])
            for feld in ("gesamt", "ungelesen"):
                o[feld] = sum(e[2][feld] for e in gruppe)
            self.zusammen[o["id"]] = [e[2]["id"] for e in gruppe]
            ersatz[id(haupt)] = (haupt[0], haupt[1], o)
            weg.update(id(e) for e in gruppe[1:])
        return [ersatz.get(id(e), e) for e in eintraege if id(e) not in weg]

    @classmethod
    def ordner_art(cls, name: str):
        """(Symbol, Rang, Anzeigename) eines Ordners aus seinem Namen; die üblichen englischen Namen werden deutsch gezeigt."""
        klein = name.lower()
        if klein == "inbox":
            return "📥", 0, "Posteingang"
        anzeige = cls.DEUTSCH.get(klein, name)
        for merkmal, symbol, rang in cls.SONDER:
            if merkmal in klein:
                return symbol, rang, anzeige
        return "📁", 9, anzeige

    def _ordner_fuellen(self, waehle=None):
        """Baut den Ordnerbaum neu auf; `waehle` ist (Konto, Ordner) und bleibt markiert (sonst der Posteingang)."""
        b = self.baum
        waehle = waehle or self.sel
        b.blockSignals(True)
        b.clear()
        fett = QFont(b.font())
        fett.setBold(True)
        gefunden = {}
        self.zusammen = {}

        def zeile(eltern, symbol, text, daten, zahl=0, kopf=False):
            it = QTreeWidgetItem(eltern if eltern is not None else b)
            it.setText(0, f"{symbol}  {text}" if symbol else text)
            it.setData(0, Qt.ItemDataRole.UserRole, daten)
            if zahl:
                it.setText(1, str(zahl))
                it.setForeground(1, QColor(BLAU))
                it.setFont(1, fett)
            if zahl or kopf:
                it.setFont(0, fett)
            if kopf:
                it.setFlags(it.flags() & ~Qt.ItemFlag.ItemIsSelectable)
                it.setForeground(0, QColor(BLAU))
            else:
                gefunden[tuple(daten)] = it
            return it

        konten = self.s.konten()
        if len(konten) > 1:
            kopf = zeile(None, "✦", "Alle Konten", ("kopf", 0), kopf=True)
            sym = {"inbox": "📥", "ungelesen": "●", "markiert": "★", "gesendet": "📤"}
            for art, (gesamt, ungel) in self.s.sammel_zaehler().items():
                zeile(kopf, sym[art], self.s.ALLE[art][1], (0, art), ungel if art != "gesendet" else 0)
            zeile(kopf, "🔇", "Still gestellt", (0, "still"))
        for k in konten:
            ordner = self.s.ordner_liste(k["id"])
            posteingang = sum(o["ungelesen"] for o in ordner if o["name"].upper() == "INBOX")
            kopf = zeile(None, "", k["adresse"], ("kopf", k["id"]), posteingang, kopf=True)
            eintraege = []
            for o in ordner:
                name = re.sub(r"^INBOX\.", "INBOX/", abruf.utf7_dekodieren(o["name"]))  # Dovecot trennt mit Punkt
                teile = [t for t in name.split("/") if t]
                if teile and teile[0] in ("[Gmail]", "[Google Mail]"):
                    teile = teile[1:]  # wie Thunderbird: die Gmail-Sammelmappe wird nicht gezeigt
                if teile:
                    eintraege.append((self.ordner_art(teile[-1])[1], teile, o))
            if self.einst.value("ordner_leer_aus", "1") in ("1", 1, True, "true"):
                eintraege = self.zusammenfassen(self.ohne_leere_doppel(eintraege))
            gruppen = {}
            for rang, teile, o in sorted(eintraege, key=lambda e: (e[0], [t.lower() for t in e[1]])):
                eltern = kopf
                for n in range(len(teile) - 1):
                    pfad = tuple(teile[:n + 1])
                    if pfad not in gruppen:
                        gruppen[pfad] = zeile(eltern, "📁", teile[n], ("kopf", k["id"], "/".join(pfad)), kopf=True)
                    eltern = gruppen[pfad]
                symbol, _, anzeige = self.ordner_art(teile[-1])
                gruppen[tuple(teile)] = zeile(eltern, symbol, anzeige, (k["id"], o["id"]), o["ungelesen"])  # Unterordner hängen unter dem Ordner
            zeile(kopf, "🔇", "Still gestellt", (k["id"], "still"))
        b.expandAll()
        for i in range(b.topLevelItemCount()):
            if b.topLevelItem(i).data(0, Qt.ItemDataRole.UserRole) in self._zu:
                b.topLevelItem(i).setExpanded(False)
        ziel = gefunden.get(tuple(waehle)) if waehle else None
        if ziel is None and self.vorzug:
            ziel = next((it for d, it in gefunden.items() if d[0] == self.vorzug and it.text(0).startswith("📥")), None)
        if ziel is None:
            ziel = next((it for d, it in gefunden.items() if it.text(0).startswith("📥")), None) or next(iter(gefunden.values()), None)
        self.vorzug = None
        if ziel is not None:
            b.setCurrentItem(ziel)
            self.sel = tuple(ziel.data(0, Qt.ItemDataRole.UserRole))
            self.alle = self.sel[0] == 0
            self.konto = None if self.alle else next((k for k in konten if k["id"] == self.sel[0]), None)
        b.blockSignals(False)

    def ordner_laden(self):
        self._ordner_fuellen()
        it = self.baum.currentItem()
        if it is not None:
            self.baum_gewaehlt(it, None)

    def baum_aktionen(self, daten) -> list[tuple[str, object]]:
        """Die Einträge des Rechtsklick-Menüs im Ordnerbaum für einen Knoten (Konto, Ordner, Sammelansicht); leer = kein Menü."""
        if not daten:
            return []
        konto = daten[0] if daten[0] != "kopf" else daten[1]
        aus = [("⟳  Jetzt abrufen", self.abrufen)]
        if daten[0] == "kopf" and len(daten) == 2 and daten[1]:      # Konto
            aus += [("✔  Alle Mails des Kontos als gelesen markieren", lambda: self.alles_gelesen(konto, None)),
                    ("⚙  Kontoeinstellungen …", lambda: self.einstellungen_zeigen("Konten"))]
        elif daten[0] != "kopf" and daten[0] and isinstance(daten[1], int):          # echter Ordner
            aus += [("✔  Alle Mails des Ordners als gelesen markieren", lambda: self.alles_gelesen(konto, daten[1]))]
        return aus

    def baum_menue(self, pos):
        it = self.baum.itemAt(pos)
        if it is None:
            return
        aktionen = self.baum_aktionen(it.data(0, Qt.ItemDataRole.UserRole))
        if not aktionen:
            return
        m = QMenu(self)
        for text, fn in aktionen:
            m.addAction(text, fn)
        m.exec(self.baum.viewport().mapToGlobal(pos))

    def alles_gelesen(self, konto: int, ordner: int | None):
        n = sum(self.s.ordner_gelesen(konto, o) for o in self.zusammen.get(ordner, [ordner]))
        self.status(f"{n} Mail{'' if n == 1 else 's'} als gelesen markiert." if n else "Keine ungelesenen Mails.")
        self.auffrischen()

    def baum_geklickt(self, it, _spalte):
        d = it.data(0, Qt.ItemDataRole.UserRole)
        if d and d[0] == "kopf":
            it.setExpanded(not it.isExpanded())

    def baum_gewaehlt(self, it, _alt):
        d = it.data(0, Qt.ItemDataRole.UserRole) if it else None
        if not d or d[0] == "kopf":
            return
        self.sel = tuple(d)
        self.alle = d[0] == 0
        self.konto = None if self.alle else next((k for k in self.s.konten() if k["id"] == d[0]), None)
        self.ordner = d[1]
        self.suche.clear()
        t = time.perf_counter()
        self.modell.setzen(self._nachrichten(self.ordner))
        self.status(f"{len(self.modell.zeilen)} Mails angezeigt · lokal gespeichert · geladen in {(time.perf_counter() - t) * 1000:.0f} ms")
        self.start_ansicht()

    def auffrischen_planen(self):
        if not self.auffrisch_zeit.isActive():
            self.auffrisch_zeit.start()

    def auffrischen(self):
        """Wird während des Abrufs alle 1,5 Sekunden aufgerufen: Zähler und Liste wachsen mit, Auswahl und Suche bleiben."""
        if not self.konto and not self.alle:
            return
        z = self.aktuelle()
        gewaehlt_id = z["id"] if z else None
        self._ordner_fuellen()
        if self.baum.topLevelItemCount() and self.ordner is None:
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

    def liste_menue(self, pos):
        """Rechtsklick auf eine Mail: wählt sie aus und zeigt die Aktionen des Bandes (ausgegraut, was gerade nicht geht)."""
        i = self.liste.indexAt(pos)
        if not i.isValid():
            return
        if self.liste.currentIndex() != i:
            self.liste.setCurrentIndex(i)
        m = QMenu(self.liste)
        eintraege = ((self.b_antwort, "↩"), (self.b_alle, "↩↩"), (self.b_weiter, "➦"), None,
                     (self.b_stern, "★"), (self.b_ungelesen, "●"), (self.b_termin, "📅"), None,
                     (self.b_archiv, "🗄"), (self.b_spam, "🚫"), (self.b_loesch, "🗑"))
        for e in eintraege:
            if e is None:
                m.addSeparator()
                continue
            knopf, symbol = e
            akt = m.addAction(f"{symbol}   {knopf.text().strip()}")
            akt.setEnabled(knopf.isEnabled())
            akt.triggered.connect(lambda _=False, k=knopf: k.click())
        m.exec(self.liste.viewport().mapToGlobal(pos))

    def filtern(self, art):
        """Alle, nur Ungelesene oder nur Markierte zeigen (Kopf der Liste)."""
        self.modell.filter = art
        for k, c in self.chips.items():
            c.setChecked(k == art)
        self.modell.neu_ordnen()
        self.status({"alle": "Alle Mails", "ungelesen": "Nur ungelesene Mails", "markiert": "Nur markierte Mails"}[art] + f" · {len(self.modell.zeilen)} angezeigt")

    def lesebereich(self, wo, speichern=True):
        """Lesebereich rechts neben oder unter der Liste (Ansicht im Band)."""
        rechts = wo == "rechts"
        self.teiler.setOrientation(Qt.Orientation.Horizontal if rechts else Qt.Orientation.Vertical)
        self.teiler.setSizes([470, 660] if rechts else [300, 460])
        self.b_rechts.setChecked(rechts)
        self.b_unten.setChecked(not rechts)
        if speichern:
            self.einst.setValue("lesebereich", wo)

    def ordnerleiste(self, zeigen):
        self.seite.setVisible(zeigen)
        self.b_ordner.setChecked(zeigen)

    def sortieren(self, schluessel):
        """Ordnet die Liste neu; die Wahl bleibt für den nächsten Start gespeichert."""
        self.modell.sortierung = schluessel
        QSettings("visual-death", "mail").setValue("sortierung", schluessel)
        for k, akt in self.sortaktionen.items():
            akt.setChecked(k == schluessel)
        for k, kn in self.sortknoepfe.items():
            kn.setChecked(k == schluessel)
        gewaehlt = (self.aktuelle() or {}).get("id") if self.aktuelle() else None
        self.modell.neu_ordnen()
        if gewaehlt is not None:
            for r, z in enumerate(self.modell.zeilen):
                if z["id"] == gewaehlt:
                    self.liste.setCurrentIndex(self.modell.index(r))
                    self.liste.scrollTo(self.modell.index(r))
                    break
        self.status(f"Sortiert: {SORTIERUNGEN[schluessel][0]}")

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
        for b in (self.b_antwort, self.b_alle, self.b_weiter, self.b_stern, self.b_ungelesen):
            b.setEnabled(True)
        for b in (self.b_archiv, self.b_spam, self.b_loesch):
            b.setEnabled(not self.demo)  # brauchen den Server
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
        warn += self._betrugswarnung(n)
        anh = ""
        echte = [(i, a) for i, a in enumerate((n["anhaenge"] or "").split("\n")) if a and not a.startswith(mailleser.INLINE)]   # Logos und Banner im Text sind keine Anhänge
        if echte:
            links = " ".join(f'<a href="anhang:{i}" style="color:{BLAU};text-decoration:none">📎 {html.escape(a)}</a>' for i, a in echte)
            anh = f'<div style="margin-top:8px">{links}</div><div style="color:#7d8190;margin-top:3px">Anklicken zum Speichern</div>'
        d = datetime.fromtimestamp(n["datum"]).strftime("%A, %d. %B %Y, %H:%M") if n["datum"] else ""
        ini, farbe = avatar_daten(n["von"], n["von_adresse"])
        bild_name = f"vdavatar:{ini}{farbe[1:]}"
        self.leser.document().addResource(QTextDocument.ResourceType.ImageResource, QUrl(bild_name), avatar_bild(ini, farbe, 44))
        unter = (f'<table cellspacing="0" cellpadding="0" style="margin-top:12px"><tr><td width="58" valign="middle"><img src="{bild_name}" width="44" height="44"></td>'
                 f'<td valign="middle"><b style="color:{ORANGE};font-size:15px">{html.escape(n["von"] or n["von_adresse"] or "")}</b> '
                 f'<span style="color:#9a9eab">&lt;{html.escape(n["von_adresse"] or "")}&gt;</span><br>'
                 f'<span style="color:#9a9eab">an {html.escape(n["an"] or "")} · {d}</span></td></tr></table>{anh}')
        text = mailleser.text_zu_html(n["text"] or "(kein Text)", BLAU)
        self.html_id = None
        self.kopf_html = self.kopf(html.escape(n["betreff"] or ""), unter) + warn
        self.leser.setHtml(self.kopf_html + f'<div style="margin:14px 22px 30px 22px;line-height:1.55">{text}</div></body>')
        self.ordner_titel_aktualisieren()
        if not self.demo and (vertraut or (self.bilder_auto and n["hat_html"] != 0)):   # HTML-Mails zeigen ihre Bilder gleich; Tracking-Pixel bleiben blockiert
            QTimer.singleShot(250, lambda nid=n["id"]: self._auto_bilder(nid))   # erst wenn man bei der Mail bleibt (nicht beim Durchblättern)

    def _betrugswarnung(self, n) -> str:
        try:
            if self._bayes is None:
                self._bayes = betrug.lernen(self.s.db)
            punkte, _, gruende = betrug.urteil(n, betrug.eigene_adressen(self.s.db), self._bayes)
        except Exception:  # noqa: BLE001 – ohne Warnung lesen ist besser als gar nicht
            return ""
        if punkte < betrug.WARNEN or self.s.ist_vertraut(n["von_adresse"]):
            return ""
        liste = "".join(f"<br>• {html.escape(g)}" for g in gruende[:5])
        return ('<div style="margin:12px 22px 0 22px;padding:10px 14px;background:#3f1518;border-radius:8px;color:#ff8b8f">'
                f'<b>⚠ Sieht nach Betrug aus.</b> Nichts anklicken, keinen Anhang öffnen.{liste}</div>')

    def _auto_bilder(self, nid):
        z = self.aktuelle()
        if z and z["id"] == nid:
            self.bilder_laden(still=True)

    def bilder_automatisch(self, an):
        self.bilder_auto = an
        self.b_auto.setChecked(an)
        self.einst.setValue("bilder_auto", "1" if an else "0")
        self.status("HTML-Mails zeigen ihre Bilder automatisch" if an else "Bilder werden nur noch auf Knopfdruck oder bei vertrauten Absendern geladen")

    def bilder_laden(self, still=False):
        z = self.aktuelle()
        if not z or self.demo:
            return
        if z["id"] in self.bilder_cache:   # schon geholt: sofort wieder zeigen
            html_, daten, tracker = self.bilder_cache[z["id"]]
            return self.bilder_fertig(z["id"], html_, daten, tracker, "", still=still)
        self.status("Bilder werden geholt …")
        self.bilder_thread = BilderThread(self.pfad, z["id"])
        self.bilder_thread.fertig.connect(lambda *a, st=still: self.bilder_fertig(*a, still=st))
        self.bilder_thread.start()

    def bilder_fertig(self, nid, html_, daten, tracker, fehler, still=False):
        z = self.aktuelle()
        if not z or z["id"] != nid:
            return  # inzwischen eine andere Mail geöffnet
        if fehler == NUR_TEXT:
            self.s.html_merken(nid, False)   # nächstes Mal gar nicht erst nachfragen
            return None if still else self.status(fehler)
        if fehler:
            return self.status(fehler if not still else f"Bilder nicht geholt: {fehler}")
        self.s.html_merken(nid, True)
        self.bilder_cache[nid] = (html_, daten, tracker)
        while len(self.bilder_cache) > 12:
            self.bilder_cache.pop(next(iter(self.bilder_cache)))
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
        if ziel.startswith("mailto:"):
            return self.neue_mail(ziel[7:].split("?")[0])
        if QMessageBox.question(self, "Link öffnen?", f"Dieser Link führt zu:\n\n{ziel}\n\nWirklich im Browser öffnen?") == QMessageBox.StandardButton.Yes:
            QDesktopServices.openUrl(url)

    def ordner_titel_aktualisieren(self):
        self._ordner_fuellen()

    # ---------- Aktionen ----------
    def antworten(self, alle=False):
        z = self.aktuelle()
        if z:
            n = self.s.nachricht(z["id"])
            absender = next((k for k in self.s.konten() if k["id"] == n["konto"]), None)  # Antwort geht vom Konto, das die Mail bekam
            e = mailleser.antwort_entwurf(n, absender["adresse"] if absender else "", alle=bool(alle))
            self.neue_mail(e["an"], e["betreff"], e["text"], konto=absender, cc=e["cc"], antwort_auf=e["msgid"])

    def weiterleiten(self):
        z = self.aktuelle()
        if z:
            n = self.s.nachricht(z["id"])
            e = mailleser.weiterleiten_entwurf(n)
            absender = next((k for k in self.s.konten() if k["id"] == n["konto"]), None)
            self.neue_mail("", e["betreff"], e["text"], konto=absender)

    def verschieben(self, art):
        """Archivieren, Spam, Löschen: erst auf dem Server, dann verschwindet die Mail aus der Liste."""
        z = self.aktuelle()
        if not z or self.demo:
            return
        if art == "loeschen":
            n = self.s.db.execute("select o.name, n.konto from nachrichten n join ordner o on o.id = n.ordner where n.id=?", (z["id"],)).fetchone()
            papier = self.s.ziel_ordner(n["konto"], "papierkorb")
            if papier and papier[0] == n["name"] and QMessageBox.question(
                    self, "Endgültig löschen?", "Diese Mail liegt schon im Papierkorb.\n\nEndgültig löschen? Das lässt sich nicht rückgängig machen.") != QMessageBox.StandardButton.Yes:
                return
        self.status("Wird auf dem Server erledigt …")
        self.verschiebe_thread = VerschiebeThread(self.pfad, z["id"], art)
        self.verschiebe_thread.fertig.connect(self.verschoben)
        self.verschiebe_thread.start()

    def verschoben(self, nid, meldung, fehler):
        if fehler:
            return self.status("⛔ " + fehler)
        for r, zeile in enumerate(self.modell.zeilen):
            if zeile["id"] == nid:
                self.modell.beginRemoveRows(QModelIndex(), r, r)
                del self.modell.zeilen[r]
                self.modell.roh = [x for x in self.modell.roh if x["id"] != nid]
                self.modell.endRemoveRows()
                if self.modell.zeilen:
                    self.liste.setCurrentIndex(self.modell.index(min(r, len(self.modell.zeilen) - 1)))
                break
        self.ordner_titel_aktualisieren()
        self.status(meldung)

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

    def standard_absender(self):
        """Mit welchem Konto eine neue Mail startet, wenn keins gewählt ist (Alle-Konten-Ansicht): die Wahl aus den Einstellungen,
        sonst das erste Konto mit Signatur, sonst das erste, das senden kann."""
        sende = [k for k in self.s.konten() if k["smtp_server"]]
        wahl = str(self.einst.value("standard_absender", "")).lower()
        return (next((k for k in sende if wahl and k["adresse"].lower() == wahl), None)
                or next((k for k in sende if k["signatur_html"] or k["signatur"]), None)
                or (sende[0] if sende else None))

    def neue_mail(self, an="", betreff="", text="", konto=None, cc="", antwort_auf="", references=""):
        konto = konto or self.konto or self.standard_absender()
        NeueMail(self, an, betreff, text, demo=self.demo, konto=konto, absender=self.s.konten(), cc=cc, adressen=self.s.adressen(),
                 antwort_auf=antwort_auf, references=references).exec()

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
        self.abruf_thread = AbrufThread(self.pfad, ids, self.einst.value("betrug_schieben", "1") == "1")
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
        weg = self.abruf_thread.verschoben if self.abruf_thread else 0
        if weg:
            self.status(f"🛡 {weg} Betrugsmail{'s' if weg > 1 else ''} in den Spam verschoben" + (f" · Probleme: {fehler}" if fehler else ""))
        if neu and self.einst.value("todespost", "1") == "1" and todespost.anlass(self.s.db, self.vor_abruf):
            todespost.spielen(str(self.einst.value("eigener_ton", "")))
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

    # ---------- Leiste, Adressbuch, Einstellungen ----------
    def stil_jetzt(self) -> str:
        a = self.aussehen
        return stil(orange=einstellungen_ansicht.AKZENTE[a["akzent"]][1], schrift=a["schrift"], groesse=a["groesse"])

    def leiste_markieren(self, _=None):
        w = self.seiten.currentWidget()
        self.leiste.markieren("kalender" if w is self.planung and self.planung else "adressbuch" if w is self.adressbuch and self.adressbuch else "mail")

    def mail_zeigen(self):
        self.seiten.setCurrentIndex(0)

    def adressbuch_zeigen(self):
        if self.adressbuch is None:
            self.adressbuch = adressbuch_ansicht.AdressbuchAnsicht(self.s, lambda an: self.neue_mail(an), self.status)
            self.seiten.addWidget(self.adressbuch)
        else:
            self.adressbuch.aktualisieren()
        self.seiten.setCurrentWidget(self.adressbuch)

    def aussehen_anwenden(self, d: dict):
        """Wird bei jeder Änderung im Einstellungsfenster aufgerufen: alles gilt sofort."""
        alt, self.aussehen = self.aussehen, d
        if (d["akzent"], d["schrift"], d["groesse"]) != (alt["akzent"], alt["schrift"], alt["groesse"]):
            self.setStyleSheet(self.stil_jetzt())
        if d["hell"] != self.hell:
            self.hell = d["hell"]
            self.modus_text()
            z = self.aktuelle()
            if self.html_id is not None and z and z["id"] == self.html_id:
                self.html_zeigen()
        if d.get("ordner_leer_aus") != alt.get("ordner_leer_aus"):
            self._ordner_fuellen()
        if d["abruf_minuten"] * 60_000 != self.auto.interval():
            self.auto.setInterval(d["abruf_minuten"] * 60_000)

    def einstellungen_zeigen(self, start=None):
        konten = KontenSeite(None, self.s, self.konto_hinzufuegen, self.einst)
        konten.geaendert.connect(self.konten_geaendert)
        sig = SignaturDialog(None, self.s, eingebettet=True)
        spam = spam_ansicht.SpamSeite(self.s, self.pfad, self.demo)
        d = einstellungen_ansicht.EinstellungenDialog(self, self.einst, self.aussehen_anwenden, [("Konten", konten), ("Signaturen", sig), ("Spam", spam)], start)
        d.exec()
        spam.warten()
        sig.speichern(still=True)
        self.ordner_laden()

    def schalter_zeigen(self):
        self.einstellungen_zeigen("Konten")

    def konten_geaendert(self):
        """Ein Konto kam dazu oder fiel weg: Ansicht und Abruf anpassen."""
        konten = self.s.konten()
        self.demo = not konten
        self.konten_laden(None if len(konten) != 1 else konten[0]["id"])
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
