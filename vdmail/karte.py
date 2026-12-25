"""Kalender und Projektplaner im Netzplan-Stil: Zonen, ziehbare Karten, Linien mit laufenden Punkten, Zoom und Legende."""
from datetime import date, datetime, timedelta

from PyQt6.QtCore import QDate, QPointF, QRectF, Qt, QTimer
from PyQt6.QtGui import QBrush, QColor, QFont, QFontMetrics, QPainter, QPainterPath, QPainterPathStroker, QPen
from PyQt6.QtWidgets import (QButtonGroup, QComboBox, QDialog, QGraphicsItem, QGraphicsPathItem, QGraphicsScene, QGraphicsView, QHBoxLayout,
                             QInputDialog, QLabel, QLineEdit, QMessageBox, QPlainTextEdit, QPushButton, QStackedWidget, QVBoxLayout,
                             QWidget, QFormLayout, QDateEdit, QCheckBox)

from . import kalender, kalender_ansicht
from .band import Band, BandKnopf
from .kalender import STATUS

BLAU, ORANGE, GRUEN, ROT = "#5aa0e6", "#f5a623", "#3dcc8e", "#f2726a"
GRUND, FLAECHE, RAND, TEXT, GRAU = "#1b1d22", "#252832", "#383b47", "#e7e8ec", "#9a9eab"
KB, KH = 184, 84  # Kartengröße
TAGE = ("Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag")


def schrift(p: QPainter, groesse: float, fett=False):
    f = QFont(p.font())
    f.setPointSizeF(groesse)
    f.setBold(fett)
    p.setFont(f)
    return QFontMetrics(f)


class Zone(QGraphicsItem):
    def __init__(self, schluessel, titel, unter, r: QRectF, hervor=False):
        super().__init__()
        self.schluessel, self.titel, self.unter, self.r, self.hervor = schluessel, titel, unter, r, hervor
        self.setZValue(-2)

    def boundingRect(self):
        return self.r

    def paint(self, p, *_):
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(QPen(QColor(BLAU if self.hervor else RAND), 1.2))
        p.setBrush(QColor("#1e2027"))
        p.drawRoundedRect(self.r, 14, 14)
        schrift(p, 12, True)
        p.setPen(QColor(BLAU))
        p.drawText(self.r.adjusted(16, 12, -8, 0), Qt.AlignmentFlag.AlignLeft, self.titel)
        schrift(p, 9)
        p.setPen(QColor(GRAU))
        p.drawText(self.r.adjusted(16, 36, -8, 0), Qt.AlignmentFlag.AlignLeft, self.unter)


class Karte(QGraphicsItem):
    """Ziehbare Karte. Der blaue Ring unten rechts startet eine Verbindung (nur im Projektplan)."""
    def __init__(self, ansicht, daten, titel, art, zeile, fuss, punkt, verbindbar=False):
        super().__init__()
        self.ansicht, self.daten, self.titel, self.art, self.zeile, self.fuss, self.punkt = ansicht, daten, titel, art, zeile, fuss, punkt
        self.verbindbar = verbindbar
        self.linien = []
        self.setFlags(QGraphicsItem.GraphicsItemFlag.ItemIsMovable | QGraphicsItem.GraphicsItemFlag.ItemSendsGeometryChanges)
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        self.setToolTip("Ziehen = verschieben · Doppelklick = bearbeiten")
        self._start = QPointF()

    def boundingRect(self):
        return QRectF(0, 0, KB, KH)

    def ring(self) -> QRectF:
        return QRectF(KB - 26, KH - 26, 15, 15)

    def paint(self, p, *_):
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(QPen(QColor(RAND), 1))
        p.setBrush(QColor(FLAECHE))
        p.drawRoundedRect(self.boundingRect(), 10, 10)
        for y, text, farbe, gr, fett in ((8, self.titel, ORANGE, 10, True), (29, self.art, GRAU, 8.5, False),
                                         (45, self.zeile, TEXT, 9, False), (62, self.fuss, self.punkt, 8.5, False)):
            m = schrift(p, gr, fett)
            p.setPen(QColor(farbe))
            breite = KB - (44 if y >= 62 and self.verbindbar else 28)
            p.drawText(QRectF(12, y, breite, 18), Qt.AlignmentFlag.AlignLeft, m.elidedText(text, Qt.TextElideMode.ElideRight, breite))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(self.punkt))
        p.drawEllipse(QPointF(KB - 12, 12), 4.5, 4.5)
        if self.verbindbar:
            p.setPen(QPen(QColor(BLAU), 2))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawEllipse(self.ring())

    def itemChange(self, aenderung, wert):
        if aenderung == QGraphicsItem.GraphicsItemChange.ItemPositionHasChanged:
            for l in self.linien:
                l.neu()
        return super().itemChange(aenderung, wert)

    def mousePressEvent(self, e):
        if self.verbindbar and self.ring().adjusted(-5, -5, 5, 5).contains(e.pos()):
            self.ansicht.verbindung_beginnen(self)
            return e.accept()
        self._start = self.pos()
        self.setZValue(5)
        super().mousePressEvent(e)

    def mouseMoveEvent(self, e):
        if self.ansicht.zieht_von is self:
            return self.ansicht.verbindung_ziehen(e.scenePos())
        super().mouseMoveEvent(e)

    def mouseReleaseEvent(self, e):
        if self.ansicht.zieht_von is self:
            return self.ansicht.verbindung_beenden(e.scenePos())
        super().mouseReleaseEvent(e)
        self.setZValue(0)
        if (self.pos() - self._start).manhattanLength() > 8:
            mitte = self.pos() + QPointF(KB / 2, KH / 2)
            QTimer.singleShot(0, lambda: self.ansicht.abgelegt(self, mitte))
        else:
            self.setPos(self._start)

    def mouseDoubleClickEvent(self, _):
        QTimer.singleShot(0, lambda: self.ansicht.bearbeiten(self))


class Linie(QGraphicsPathItem):
    """Geschwungene Verbindung mit laufenden Punkten; a und b sind Karten oder feste Punkte."""
    def __init__(self, a, b, farbe, punkte, paar=None, ansicht=None):
        super().__init__()
        self.a, self.b, self.farbe, self.punkte, self.paar, self.ansicht = a, b, farbe, punkte, paar, ansicht
        self.phase = 0.0
        self.setZValue(-1)
        for ende in (a, b):
            if isinstance(ende, Karte):
                ende.linien.append(self)
        if paar:
            self.setCursor(Qt.CursorShape.PointingHandCursor)
            self.setToolTip("Klicken = Verbindung trennen")
        self.neu()

    def _punkt(self, ende, start):
        if not isinstance(ende, Karte):
            return ende
        return ende.pos() + QPointF(KB / 2, KH if start else 0)

    def neu(self):
        a, b = self._punkt(self.a, True), self._punkt(self.b, False)
        pfad = QPainterPath(a)
        if self.paar:  # zwischen Karten: waagrecht schwingen
            a = self.a.pos() + QPointF(KB if self.b.x() >= self.a.x() else 0, KH / 2)
            b = self.b.pos() + QPointF(0 if self.b.x() > self.a.x() else KB, KH / 2)
            if abs(self.a.x() - self.b.x()) < KB:
                a, b = self.a.pos() + QPointF(KB, KH / 2), self.b.pos() + QPointF(KB, KH / 2)
                pfad = QPainterPath(a)
                pfad.cubicTo(a + QPointF(46, 0), b + QPointF(46, 0), b)
            else:
                d = (b.x() - a.x()) / 2
                pfad = QPainterPath(a)
                pfad.cubicTo(a + QPointF(d, 0), b - QPointF(d, 0), b)
        else:
            d = max(30.0, (b.y() - a.y()) / 2)
            pfad.cubicTo(a + QPointF(0, d), b - QPointF(0, d), b)
        self.prepareGeometryChange()
        self.setPath(pfad)
        self.setPen(QPen(QColor(self.farbe), 1.4))

    def shape(self):
        s = QPainterPathStroker()
        s.setWidth(12)
        return s.createStroke(self.path())

    def boundingRect(self):
        return super().boundingRect().adjusted(-8, -8, 8, 8)

    def paint(self, p, *_):
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(self.pen())
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(self.path())
        if self.punkte and self.path().length() > 0:
            p.setPen(Qt.PenStyle.NoPen)
            for i, farbe in enumerate((GRUEN, ORANGE, GRUEN)):
                p.setBrush(QColor(farbe))
                p.drawEllipse(self.path().pointAtPercent((self.phase + i / 3) % 1.0), 3.4, 3.4)

    def mousePressEvent(self, e):
        if self.paar and self.ansicht:
            paar = self.paar
            QTimer.singleShot(0, lambda: self.ansicht.trennen(*paar))
            return e.accept()
        super().mousePressEvent(e)


class Knoten(QGraphicsItem):
    """Der Kopfknoten oben (wie der Router im Netzplan)."""
    def __init__(self, titel, unter, mitte_x):
        super().__init__()
        self.titel, self.unter = titel, unter
        self.setPos(mitte_x - 110, 0)

    def boundingRect(self):
        return QRectF(0, 0, 220, 60)

    def anschluss(self):
        return self.pos() + QPointF(110, 60)

    def paint(self, p, *_):
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(QPen(QColor(BLAU), 1.2))
        p.setBrush(QColor(FLAECHE))
        p.drawRoundedRect(self.boundingRect(), 10, 10)
        m = schrift(p, 10.5, True)
        p.setPen(QColor(TEXT))
        p.drawText(QRectF(16, 9, 196, 20), Qt.AlignmentFlag.AlignLeft, m.elidedText(self.titel, Qt.TextElideMode.ElideRight, 196))
        schrift(p, 9)
        p.drawText(QRectF(16, 33, 196, 18), Qt.AlignmentFlag.AlignLeft, self.unter)


class Flaeche(QGraphicsView):
    """Zeichenfläche mit Zoom (Mausrad) und Verschieben (Hintergrund ziehen)."""
    def __init__(self):
        super().__init__()
        self.setScene(QGraphicsScene(self))
        self.setBackgroundBrush(QBrush(QColor(GRUND)))
        self.setRenderHint(QPainter.RenderHint.Antialiasing)
        self.setDragMode(QGraphicsView.DragMode.ScrollHandDrag)
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.setViewportUpdateMode(QGraphicsView.ViewportUpdateMode.FullViewportUpdate)
        self.setStyleSheet(f"border: 1px solid {RAND}; border-radius: 12px;")
        self.zieht_von = None
        self._zug = None
        self.takt = QTimer(self, interval=40)
        self.takt.timeout.connect(self._weiter)

    def showEvent(self, e):
        super().showEvent(e)
        self.takt.start()
        QTimer.singleShot(0, self.anpassen)

    def hideEvent(self, e):
        self.takt.stop()
        super().hideEvent(e)

    def _weiter(self):
        for i in self.scene().items():
            if isinstance(i, Linie) and i.punkte:
                i.phase = (i.phase + 0.006) % 1.0
                i.update()

    def wheelEvent(self, e):
        self.zoomen(1.15 if e.angleDelta().y() > 0 else 1 / 1.15)

    def zoomen(self, f):
        if 0.3 < self.transform().m11() * f < 2.5:
            self.scale(f, f)

    def anpassen(self):
        r = self.scene().itemsBoundingRect().adjusted(-24, -20, 24, 20)
        if r.isEmpty():
            return
        self.resetTransform()
        f = min(1.15, self.viewport().width() / r.width(), self.viewport().height() / r.height())
        self.scale(max(0.55, f), max(0.55, f))
        self.setSceneRect(r)
        self.centerOn(r.center().x(), r.top())

    def leeren(self):
        self.zieht_von, self._zug = None, None
        self.scene().clear()

    # Verbindungen (nur der Projektplan nutzt sie)
    def verbindung_beginnen(self, karte):
        self.zieht_von = karte
        self._zug = self.scene().addPath(QPainterPath(), QPen(QColor(ORANGE), 1.6, Qt.PenStyle.DashLine))

    def verbindung_ziehen(self, ziel):
        p = QPainterPath(self.zieht_von.pos() + QPointF(KB - 18, KH - 18))
        p.lineTo(ziel)
        self._zug.setPath(p)

    def verbindung_beenden(self, ziel):
        von = self.zieht_von
        self.zieht_von = None
        self.scene().removeItem(self._zug)
        for i in self.scene().items(ziel):
            if isinstance(i, Karte) and i is not von:
                a, b = von, i
                QTimer.singleShot(0, lambda: self.verbunden(a, b))
                return

    def abgelegt(self, karte, mitte):
        raise NotImplementedError

    def zone_bei(self, mitte: QPointF):
        return next((z for z in self.scene().items() if isinstance(z, Zone) and z.r.left() <= mitte.x() <= z.r.right()), None)


class Woche(Flaeche):
    """Die Woche als sieben Zonen; Termin auf einen anderen Tag ziehen verschiebt ihn."""
    def __init__(self, termine, geaendert):
        super().__init__()
        self.termine, self.geaendert = termine, geaendert
        self.montag = date.today() - timedelta(days=date.today().weekday())

    def laden(self):
        self.leeren()
        s = self.scene()
        breite, abstand = KB + 24, 16
        tage = [self.montag + timedelta(days=i) for i in range(7)]
        je_tag = [self.termine.am(t) for t in tage]
        hoehe = max(420, 80 + max(len(z) for z in je_tag) * (KH + 14))
        mitte = (7 * breite + 6 * abstand) / 2
        kopf = Knoten(f"KW {self.montag.isocalendar().week} · {self.montag:%d.%m.} – {tage[-1]:%d.%m.%Y}",
                      f"{sum(len(z) for z in je_tag)} Termine", mitte)
        s.addItem(kopf)
        for i, (tag, liste) in enumerate(zip(tage, je_tag)):
            x = i * (breite + abstand)
            heute = tag == date.today()
            s.addItem(Zone(tag, TAGE[i], f"{tag:%d.%m.}" + ("  ·  heute" if heute else ""), QRectF(x, 130, breite, hoehe), heute))
            anschluss = QPointF(x + breite / 2, 130)
            s.addItem(Linie(kopf.anschluss(), anschluss, "#4a6f99", bool(liste)))
            for n, t in enumerate(liste):
                von = datetime.fromtimestamp(t["beginn"])
                zeit = "ganztägig" if t["ganztag"] else f"{von:%H:%M} – {datetime.fromtimestamp(t['ende']):%H:%M}"
                k = Karte(self, dict(t), t["titel"], t["wer"] or "Termin", zeit, t["ort"] or "", GRUEN if t["ende"] >= datetime.now().timestamp() else GRAU)
                k.setPos(x + 12, 196 + n * (KH + 14))
                s.addItem(k)

    def blaettern(self, wochen):
        self.montag = self.montag + timedelta(weeks=wochen) if wochen else date.today() - timedelta(days=date.today().weekday())
        self.laden()

    def abgelegt(self, karte, mitte):
        z = self.zone_bei(mitte)
        if z:
            t = karte.daten
            t["beginn"], t["ende"] = kalender.verschieben(t, z.schluessel)
            self.termine.speichern(t, t["id"])
        self.geaendert()

    def bearbeiten(self, karte):
        if kalender_ansicht.TerminDialog(self, self.termine, karte.daten, karte.daten["id"]).exec():
            self.geaendert()

    def neu(self):
        tag = max(self.montag, min(date.today(), self.montag + timedelta(days=6)))
        b = int(datetime(tag.year, tag.month, tag.day, 9).timestamp())
        if kalender_ansicht.TerminDialog(self, self.termine, {"beginn": b, "ende": b + 3600}).exec():
            self.geaendert()


class AufgabeDialog(QDialog):
    def __init__(self, parent, planer, projekt, vorgabe: dict, aid=None):
        super().__init__(parent)
        self.planer, self.projekt, self.aid, self.vorgabe = planer, projekt, aid, vorgabe
        self.setWindowTitle("Aufgabe bearbeiten" if aid else "Neue Aufgabe")
        self.setStyleSheet(kalender_ansicht.STIL + "QPushButton#voll { background:#f5a623; color:#16181d; border-radius:8px; padding:6px 16px; }")
        self.resize(460, 360)
        lay = QVBoxLayout(self)
        f = QFormLayout()
        self.titel = QLineEdit(vorgabe.get("titel", ""))
        self.status = QComboBox()
        for k, name in STATUS:
            self.status.addItem(name, k)
        self.status.setCurrentIndex(max(0, self.status.findData(vorgabe.get("status", "offen"))))
        self.wer = QLineEdit(vorgabe.get("wer") or "")
        self.hat_datum = QCheckBox("Fällig am")
        self.datum = QDateEdit(QDate.currentDate().addDays(7))
        self.datum.setCalendarPopup(True)
        self.datum.setDisplayFormat("dd.MM.yyyy")
        if vorgabe.get("faellig"):
            self.hat_datum.setChecked(True)
            d = date.fromtimestamp(vorgabe["faellig"])
            self.datum.setDate(QDate(d.year, d.month, d.day))
        self.datum.setEnabled(self.hat_datum.isChecked())
        self.hat_datum.toggled.connect(self.datum.setEnabled)
        self.notiz = QPlainTextEdit(vorgabe.get("notiz") or "")
        for name, w in (("Was", self.titel), ("Stand", self.status), ("Wer", self.wer), (self.hat_datum, self.datum), ("Notiz", self.notiz)):
            f.addRow(name, w)
        lay.addLayout(f)
        leiste = QHBoxLayout()
        if aid:
            weg = QPushButton("Löschen")
            weg.clicked.connect(lambda _=False: (planer.aufgabe_loeschen(aid), self.accept()))
            leiste.addWidget(weg)
        leiste.addStretch()
        ab = QPushButton("Abbrechen")
        ab.clicked.connect(self.reject)
        ok = QPushButton("Speichern")
        ok.setObjectName("voll")
        ok.setDefault(True)
        ok.clicked.connect(self.speichern)
        leiste.addWidget(ab)
        leiste.addWidget(ok)
        lay.addLayout(leiste)
        self.titel.setFocus()

    def speichern(self):
        d = self.datum.date().toPyDate()
        faellig = int(datetime(d.year, d.month, d.day, 18).timestamp()) if self.hat_datum.isChecked() else None
        self.planer.aufgabe_speichern(self.projekt, {"titel": self.titel.text().strip(), "status": self.status.currentData(),
                                                     "wer": self.wer.text().strip(), "faellig": faellig,
                                                     "notiz": self.notiz.toPlainText(), "mail": self.vorgabe.get("mail")}, self.aid)
        self.accept()


class Projektplan(Flaeche):
    """Projekt oben, darunter Offen / In Arbeit / Fertig. Karte ziehen ändert den Stand, blauer Ring verbindet „erst, dann"."""
    def __init__(self, planer, geaendert):
        super().__init__()
        self.planer, self.geaendert, self.projekt = planer, geaendert, None

    def laden(self):
        self.leeren()
        s = self.scene()
        p = next((x for x in self.planer.projekte() if x["id"] == self.projekt), None)
        if not p:
            t = s.addText("Noch kein Projekt. Mit „＋ Projekt“ geht es los.")
            t.setDefaultTextColor(QColor(GRAU))
            return
        aufgaben = self.planer.aufgaben(p["id"])
        breite, abstand = 2 * KB + 64, 48
        je = {k: [a for a in aufgaben if a["status"] == k] for k, _ in STATUS}
        hoehe = max(420, 90 + max((len(v) + 1) // 2 for v in je.values()) * (KH + 24))
        fertig = len(je["fertig"])
        kopf = Knoten(p["name"], f"{fertig} von {len(aufgaben)} erledigt", (3 * breite + 2 * abstand) / 2)
        s.addItem(kopf)
        karten = {}
        for i, (k, name) in enumerate(STATUS):
            x = i * (breite + abstand)
            s.addItem(Zone(k, name, f"{len(je[k])} Aufgaben", QRectF(x, 130, breite, hoehe)))
            s.addItem(Linie(kopf.anschluss(), QPointF(x + breite / 2, 130), "#4a6f99", k == "laeuft" and bool(je[k])))
            for n, a in enumerate(je[k]):
                warten = k != "fertig" and self.planer.blockiert(a["id"])
                spaet = a["faellig"] and a["faellig"] < datetime.now().timestamp() and k != "fertig"
                zeile = f"fällig {datetime.fromtimestamp(a['faellig']):%d.%m.}" if a["faellig"] else "ohne Termin"
                fuss = "wartet auf Vorgänger" if warten else "überfällig" if spaet else "erledigt" if k == "fertig" else "kann los"
                punkt = ROT if spaet else ORANGE if warten else GRUEN
                karte = Karte(self, dict(a), a["titel"], a["wer"] or "Aufgabe", zeile, fuss, punkt, verbindbar=True)
                karte.setPos(x + 20 + (n % 2) * (KB + 24), 200 + (n // 2) * (KH + 24))
                s.addItem(karte)
                karten[a["id"]] = karte
        for von, nach in self.planer.folgen(p["id"]):
            erledigt = karten[von].daten["status"] == "fertig"
            s.addItem(Linie(karten[von], karten[nach], BLAU if erledigt else ORANGE, True, (von, nach), self))

    def abgelegt(self, karte, mitte):
        z = self.zone_bei(mitte)
        if z:
            self.planer.status_setzen(karte.daten["id"], z.schluessel)
        self.geaendert()

    def verbunden(self, a, b):
        if not self.planer.verbinden(a.daten["id"], b.daten["id"]):
            QMessageBox.information(self, "Verbinden", "Das ergäbe einen Kreis: Die Aufgaben würden gegenseitig aufeinander warten.")
        self.geaendert()

    def trennen(self, von, nach):
        self.planer.trennen(von, nach)
        self.geaendert()

    def bearbeiten(self, karte):
        if AufgabeDialog(self, self.planer, self.projekt, karte.daten, karte.daten["id"]).exec():
            self.geaendert()


class Planung(QWidget):
    """Die Seite im Hauptfenster: Woche, Monat und Projekte, oben „← Mails"."""
    def __init__(self, speicher, zurueck, abgleich=lambda: None):
        super().__init__()
        self.abgleich = abgleich
        self.setObjectName("planung")
        self.s = speicher
        self.setStyleSheet(f"""QWidget#planung {{ background: {GRUND}; }} QLabel {{ color: {TEXT}; }}
            QWidget#planungskoerper QPushButton {{ background: {FLAECHE}; color: {TEXT}; border: 1px solid {RAND}; border-radius: 8px; padding: 7px 14px; }}
            QWidget#planungskoerper QPushButton:checked {{ border-color: {BLAU}; color: {BLAU}; }}
            QWidget#planungskoerper QPushButton#voll {{ background: {ORANGE}; color: #16181d; font-weight: 600; }}
            QWidget#planungskoerper QComboBox {{ background: {FLAECHE}; color: {TEXT}; border: 1px solid {RAND}; border-radius: 8px; padding: 6px 10px; min-width: 200px; }}""")
        aussen = QVBoxLayout(self)
        aussen.setContentsMargins(0, 0, 0, 0)
        aussen.setSpacing(0)
        self.band = Band(f'<span style="font-size:15px;font-weight:700;color:{BLAU}">Visual Death</span> '
                         f'<span style="font-size:15px;font-weight:700;color:{ORANGE}">Kalender</span>')
        aussen.addWidget(self.band)
        koerper = QWidget()
        koerper.setObjectName("planungskoerper")
        aussen.addWidget(koerper, 1)
        lay = QVBoxLayout(koerper)
        lay.setContentsMargins(20, 12, 20, 12)
        zeile = QHBoxLayout()
        self.titel = QLabel()
        self.titel.setStyleSheet("font-size: 20px; font-weight: 700;")
        zeile.addWidget(self.titel)
        zeile.addStretch()
        self.wahl = QComboBox()
        self.wahl.currentIndexChanged.connect(self.projekt_gewaehlt)
        zeile.addWidget(self.wahl)
        lay.addLayout(zeile)
        self.hinweis = QLabel()
        self.hinweis.setStyleSheet(f"color: {GRAU};")
        lay.addWidget(self.hinweis)

        self.woche = Woche(speicher.termine, self.geaendert)
        self.monat = kalender_ansicht.Kalender(None, speicher.termine)
        self.monat.setWindowFlags(Qt.WindowType.Widget)
        self.plan = Projektplan(speicher.planer, self.laden)
        self.monat.nach_aenderung = lambda: QTimer.singleShot(0, self.abgleich)
        self.stapel = QStackedWidget()
        for w in (self.woche, self.monat, self.plan):
            self.stapel.addWidget(w)
        lay.addWidget(self.stapel, 1)
        legende = QLabel(f'<span style="color:{GRUEN}">● läuft / kann los</span> &nbsp; <span style="color:{ORANGE}">● wartet</span> &nbsp; '
                         f'<span style="color:{ROT}">● überfällig</span> &nbsp; <span style="color:{BLAU}">— Verbindung</span>')
        lay.addWidget(legende)

        # Menüband: Start (Neu, Projekt, Google) und Ansicht (Woche/Monat/Projekte, Zeitraum, Zoom)
        def knopf(symbol, text, fn, klein=False, farbe="#e7e8ec", tipp="", umschaltbar=False):
            k = BandKnopf(symbol, text, klein=klein, farbe=farbe, tipp=tipp, umschaltbar=umschaltbar)
            k.clicked.connect(lambda _=False, f=fn: f())
            return k
        self.b_mails = knopf("←", "Mails", zurueck, tipp="Zurück zu den Mails")
        self.b_termin = knopf("＋", "Neuer\nTermin", self.woche.neu, farbe=ORANGE, tipp="Termin in der Wochenansicht anlegen")
        self.b_aufgabe = knopf("☑", "Neue\nAufgabe", self.neue_aufgabe, tipp="Aufgabe im gewählten Projekt anlegen")
        self.b_projekt = knopf("▦", "Neues\nProjekt", self.neues_projekt)
        self.b_projekt_weg = knopf("🗑", "Projekt\nlöschen", self.projekt_weg, tipp="Das gewählte Projekt mit allen Aufgaben löschen")
        self.sync = knopf("⟳", "Google\nabgleichen", self.abgleich, farbe=BLAU, tipp="Termine mit Google Kalender abgleichen")
        start = self.band.reiter("Start")
        self.band.gruppe(start, "Zurück", self.b_mails)
        self.band.gruppe(start, "Neu", self.b_termin, self.b_aufgabe, self.b_projekt)
        self.band.gruppe(start, "Projekt", self.b_projekt_weg)
        self.band.gruppe(start, "Google", self.sync)
        start.addStretch(1)
        ansicht = self.band.reiter("Ansicht")
        self.gruppe = QButtonGroup(self)
        self.gruppe.setExclusive(True)
        ansichten = []
        for i, (symbol, name) in enumerate((("▥", "Woche"), ("▦", "Monat"), ("◫", "Projekte"))):
            k = BandKnopf(symbol, name, umschaltbar=True)
            self.gruppe.addButton(k, i)
            ansichten.append(k)
        self.gruppe.idClicked.connect(self.zeigen)
        self.band.gruppe(ansicht, "Ansicht", *ansichten)
        self.b_zurueck = knopf("‹", "Zurück", lambda: self.woche.blaettern(-1), klein=True)
        self.b_heute = knopf("●", "Heute", lambda: self.woche.blaettern(0), klein=True)
        self.b_weiter = knopf("›", "Weiter", lambda: self.woche.blaettern(1), klein=True)
        self.band.gruppe(ansicht, "Zeitraum", [self.b_zurueck, self.b_heute, self.b_weiter])
        self.b_zoom_aus = knopf("−", "Verkleinern", lambda: self.stapel.currentWidget().zoomen(1 / 1.2), klein=True)
        self.b_zoom_ein = knopf("+", "Vergrößern", lambda: self.stapel.currentWidget().zoomen(1.2), klein=True)
        self.b_anpassen = knopf("⤢", "Anpassen", lambda: self.stapel.currentWidget().anpassen(), klein=True)
        self.band.gruppe(ansicht, "Zoom", [self.b_zoom_aus, self.b_zoom_ein, self.b_anpassen])
        ansicht.addStretch(1)
        self.gruppe.button(0).setChecked(True)
        self.zeigen(0)

    def zeigen(self, nr):
        self.gruppe.button(nr).setChecked(True)
        self.stapel.setCurrentIndex(nr)
        self.wahl.setVisible(nr == 2)
        for k in (self.b_zurueck, self.b_heute, self.b_weiter):
            k.setEnabled(nr == 0)
        for k in (self.b_zoom_aus, self.b_zoom_ein, self.b_anpassen):
            k.setEnabled(nr != 1)
        self.b_termin.setEnabled(nr == 0)
        self.b_aufgabe.setEnabled(nr == 2)
        self.b_projekt_weg.setEnabled(nr == 2)
        self.titel.setText(("Wochenplan", "Kalender", "Projektplan")[nr])
        self.hinweis.setText(("Karte auf einen anderen Tag ziehen = verschieben · Doppelklick = bearbeiten · Mausrad = Zoom",
                              "Doppelklick auf einen Tag = neuer Termin",
                              "Karte ziehen = Stand ändern · blauen Ring auf eine andere Karte ziehen = „erst, dann“ · Linie anklicken = trennen")[nr])
        self.laden()
        if nr != 1:
            QTimer.singleShot(0, self.stapel.currentWidget().anpassen)

    def geaendert(self):
        self.laden()
        self.abgleich()  # Änderung gleich zu Google schieben

    def laden(self):
        projekte = self.s.planer.projekte()
        if self.plan.projekt not in [p["id"] for p in projekte]:
            self.plan.projekt = projekte[0]["id"] if projekte else None
        self.wahl.blockSignals(True)
        self.wahl.clear()
        for p in projekte:
            self.wahl.addItem(p["name"], p["id"])
        self.wahl.setCurrentIndex(self.wahl.findData(self.plan.projekt))
        self.wahl.blockSignals(False)
        (self.woche.laden, self.monat.laden, self.plan.laden)[self.stapel.currentIndex()]()

    def projekt_gewaehlt(self, _):
        self.plan.projekt = self.wahl.currentData()
        self.plan.laden()
        self.plan.anpassen()

    def neues_projekt(self):
        name, ok = QInputDialog.getText(self, "Neues Projekt", "Name des Projekts:")
        if ok and name.strip():
            self.plan.projekt = self.s.planer.projekt_anlegen(name.strip())
            self.laden()
            self.plan.anpassen()

    def projekt_weg(self):
        if self.plan.projekt and QMessageBox.question(self, "Projekt löschen", f"„{self.wahl.currentText()}“ mit allen Aufgaben endgültig löschen?") \
                == QMessageBox.StandardButton.Yes:
            self.s.planer.projekt_loeschen(self.plan.projekt)
            self.laden()

    def neue_aufgabe(self):
        if not self.plan.projekt:
            return self.neues_projekt()
        if AufgabeDialog(self, self.s.planer, self.plan.projekt, {}).exec():
            self.laden()
            self.plan.anpassen()
