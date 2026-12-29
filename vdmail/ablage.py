"""Pinguin in der Systemleiste: Fenster schließen versteckt nur, Abruf und Erinnerungen laufen weiter. Außerdem: nur eine Instanz."""
import json

from PyQt6.QtCore import QEvent, QObject, QTimer, Qt
from PyQt6.QtGui import QAction, QColor, QIcon, QPainter, QPixmap
from PyQt6.QtNetwork import QLocalServer, QLocalSocket
from PyQt6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

from . import todespost, update_ui

KANAL = "visual-death-mail"


def schon_offen(ziele=()) -> bool:
    """Läuft das Programm bereits, wird dessen Fenster nach vorn geholt."""
    s = QLocalSocket()
    s.connectToServer(KANAL)
    if not s.waitForConnected(300):
        return False
    s.write(json.dumps(list(ziele)).encode() + b"\n")
    s.waitForBytesWritten(300)
    s.disconnectFromServer()
    return True


class Ablage(QObject):
    def __init__(self, fenster, icon_pfad: str):
        super().__init__(fenster)
        self.f = fenster
        self.grund = QIcon(icon_pfad)
        self.beenden_laeuft = False
        self.server = QLocalServer(self)
        QLocalServer.removeServer(KANAL)
        self.server.setSocketOptions(QLocalServer.SocketOption.UserAccessOption)
        self.server.listen(KANAL)
        self.server.newConnection.connect(self._anklopfen)
        self.tray = None
        if not QSystemTrayIcon.isSystemTrayAvailable():
            return  # ohne Systemleiste bleibt Schließen = Beenden
        self.tray = QSystemTrayIcon(self.grund, self)
        menue = QMenu()
        for text, ziel in (("Öffnen", self.zeigen), ("Neue Mail", lambda: (self.zeigen(), self.f.neue_mail())),
                           ("Kalender && Planer", lambda: (self.zeigen(), self.f.kalender_zeigen())),
                           ("Jetzt abrufen", self.f.abrufen), (None, None), ("Beenden", self.beenden)):
            if text is None:
                menue.addSeparator()
            else:
                menue.addAction(text).triggered.connect(lambda _=False, z=ziel: z())
        ton = menue.addAction("Todespost-Ton")
        ton.setCheckable(True)
        ton.setChecked(self.f.einst.value("todespost", "1") == "1")
        ton.toggled.connect(lambda an: (self.f.einst.setValue("todespost", "1" if an else "0"), an and todespost.spielen(str(self.f.einst.value("eigener_ton", "")))))
        menue.insertAction(menue.actions()[-3], ton)
        vor = menue.actions()[-2]  # vor der Trennlinie über „Beenden“
        suche = QAction("Nach Updates suchen", menue)
        suche.triggered.connect(lambda _=False: (self.zeigen(), update_ui.suchen(self.f, laut=True)))
        menue.insertAction(vor, suche)
        auto = QAction("Beim Start nach Updates suchen", menue, checkable=True)
        auto.setChecked(self.f.einst.value("update_pruefen", "1") == "1")
        auto.toggled.connect(lambda an: self.f.einst.setValue("update_pruefen", "1" if an else "0"))
        menue.insertAction(vor, auto)
        self.menue = menue
        self.tray.setContextMenu(menue)
        self.tray.activated.connect(self._klick)
        self.tray.show()
        QApplication.instance().setQuitOnLastWindowClosed(False)
        fenster.installEventFilter(self)
        self.takt = QTimer(self, interval=15_000)
        self.takt.timeout.connect(self.zaehler)
        self.takt.start()
        self.zahl = None
        self.zaehler()

    def _anklopfen(self):
        c = self.server.nextPendingConnection()
        c.waitForReadyRead(500)
        try:
            ziele = json.loads(bytes(c.readLine()).decode() or "[]")
        except ValueError:
            ziele = []
        c.disconnected.connect(c.deleteLater)
        self.zeigen()
        if ziele:
            QTimer.singleShot(0, lambda: self.f.oeffnen(ziele))

    def zeigen(self):
        self.f.setWindowState(self.f.windowState() & ~Qt.WindowState.WindowMinimized)
        self.f.show()
        self.f.raise_()
        self.f.activateWindow()

    def beenden(self):
        self.beenden_laeuft = True
        self.tray.hide()
        QApplication.instance().quit()

    def _klick(self, grund):
        if grund == QSystemTrayIcon.ActivationReason.Trigger:
            self.f.hide() if self.f.isVisible() and not self.f.isMinimized() else self.zeigen()

    def eventFilter(self, obj, ereignis):
        if obj is self.f and ereignis.type() == QEvent.Type.Close and not self.beenden_laeuft and not QApplication.instance().isSavingSession():
            ereignis.ignore()
            self.f.hide()
            return True
        return False

    def zaehler(self):
        """Oranger Punkt am Pinguin, solange etwas ungelesen ist."""
        n = self.f.s.db.execute("select count(*) from nachrichten n join ordner o on o.id=n.ordner where n.gelesen=0 and upper(o.name)='INBOX'").fetchone()[0]
        if n == self.zahl:
            return
        self.zahl = n
        bild = self.grund.pixmap(64, 64)
        if n and not bild.isNull():
            bild = QPixmap(bild)
            p = QPainter(bild)
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            p.setPen(QColor("#16181d"))
            p.setBrush(QColor("#f5a623"))
            w = bild.width()
            p.drawEllipse(int(w * .6), int(w * .6), int(w * .38), int(w * .38))
            p.end()
        self.tray.setIcon(QIcon(bild))
        self.tray.setToolTip(f"Visual Death Mail · {n} ungelesen" if n else "Visual Death Mail")
