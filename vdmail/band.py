"""Menüband oben im Mailfenster (wie bei Outlook): Reiter „Start“ und „Ansicht“, darunter Gruppen mit großen und kleinen Knöpfen.

Die Knöpfe zeigen ein Symbol (Schriftzeichen oder Emoji) und einen Namen. `setText("🛡  Vertrauen")` setzt beides auf einmal,
damit der Code der Oberfläche seine Beschriftungen wie bisher ändern kann."""
from PyQt6.QtCore import QSize, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QFont, QIcon, QImage, QPainter, QPixmap
from PyQt6.QtWidgets import QButtonGroup, QFrame, QHBoxLayout, QLabel, QPushButton, QStackedWidget, QToolButton, QVBoxLayout, QWidget

BLAU, ORANGE = "#5aa0e6", "#f5a623"
GROSS, KLEIN = 26, 15


def symbol_bild(symbol: str, px: int, farbe: str = "#e7e8ec") -> QPixmap:
    """Zeichnet ein Schriftzeichen oder Emoji als scharfes Symbol (doppelte Auflösung)."""
    pm = QPixmap(px * 2, px * 2)
    pm.setDevicePixelRatio(2)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
    f = QFont()
    f.setPixelSize(int(px * 0.82))
    p.setFont(f)
    p.setPen(QColor(farbe))
    p.drawText(0, 0, px, px, Qt.AlignmentFlag.AlignCenter, symbol)
    p.end()
    return pm


def avatar_daten(name: str | None, adresse: str | None) -> tuple[str, str]:
    """Buchstaben und Farbe (Blau oder Orange) für den runden Absender-Kreis; gleiche Absender haben immer dieselbe Farbe."""
    quelle = (name or "").strip() or (adresse or "").split("@")[0]
    worte = [w for w in "".join(c if c.isalnum() else " " for c in quelle).split() if w]
    ini = ((worte[0][0] + worte[1][0]) if len(worte) > 1 else (worte[0][:2] if worte else "?")).upper()
    farbe = BLAU if sum(map(ord, (adresse or quelle).lower())) % 2 == 0 else ORANGE
    return ini, farbe


def avatar_bild(ini: str, farbe: str, px: int) -> QImage:
    """Kreis in der Farbe mit den Buchstaben in dunkler Schrift (Bild für Liste und Leser)."""
    bild = QImage(px * 2, px * 2, QImage.Format.Format_ARGB32_Premultiplied)
    bild.setDevicePixelRatio(2)
    bild.fill(Qt.GlobalColor.transparent)
    p = QPainter(bild)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(farbe))
    p.drawEllipse(0, 0, px, px)
    f = QFont()
    f.setPixelSize(int(px * 0.38))
    f.setBold(True)
    p.setFont(f)
    p.setPen(QColor("#15171c"))
    p.drawText(0, 0, px, px, Qt.AlignmentFlag.AlignCenter, ini)
    p.end()
    return bild


class BandKnopf(QToolButton):
    """Großer Knopf (Symbol über dem Namen) oder kleiner Knopf (Symbol links neben dem Namen)."""

    def __init__(self, symbol: str, text: str, klein: bool = False, tipp: str = "", farbe: str = "#e7e8ec", umschaltbar: bool = False):
        super().__init__()
        self.klein, self.farbe = klein, farbe
        self.setObjectName("bandknopf")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAutoRaise(True)
        self.setCheckable(umschaltbar)
        self.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon if klein else Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
        self.setIconSize(QSize(KLEIN, KLEIN) if klein else QSize(GROSS, GROSS))
        if klein:
            self.setMinimumWidth(150)
            self.setFixedHeight(22)
        else:
            self.setMinimumWidth(66)
            self.setFixedHeight(68)
        self._setzen(symbol, text)
        if tipp:
            self.setToolTip(tipp)

    def _setzen(self, symbol: str, text: str):
        self.setIcon(QIcon(symbol_bild(symbol, KLEIN if self.klein else GROSS, self.farbe)))
        super().setText(text if not self.klein else " " + text)

    def setText(self, text: str):
        """„Symbol  Name“ (zwei Leerzeichen) setzt beides; ohne Symbol bleibt das alte stehen."""
        symbol, trenner, name = text.partition("  ")
        if trenner:
            self._setzen(symbol, name)
        else:
            super().setText(text)


class Band(QFrame):
    """Kopfzeile mit Titel und Reitern; darunter die Gruppen des gewählten Reiters.
    Mit `nur_reiter=True` gibt es nur die Kopfzeile (z. B. für die Einstellungen, wo die Reiter die Seiten umschalten)."""
    reiter_gewaehlt = pyqtSignal(int)

    def __init__(self, titel_html: str, nur_reiter: bool = False):
        super().__init__()
        self.setObjectName("band")
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(0)
        kopf = QFrame()
        kopf.setObjectName("bandkopf")
        self.kopf = QHBoxLayout(kopf)
        self.kopf.setContentsMargins(16, 0, 12, 0)
        self.kopf.setSpacing(2)
        titel = QLabel(titel_html)
        titel.setContentsMargins(0, 0, 22, 0)
        self.kopf.addWidget(titel)
        self.kopf.addStretch(1)
        v.addWidget(kopf)
        self.seiten = QStackedWidget()
        v.addWidget(self.seiten)
        self.seiten.setVisible(not nur_reiter)
        self.gruppe_reiter = QButtonGroup(self)
        self.gruppe_reiter.setExclusive(True)
        self.reiter_knoepfe: dict[str, QPushButton] = {}

    def reiter(self, name: str) -> QHBoxLayout:
        """Neuer Reiter; gibt das Layout zurück, in das `gruppe()` die Gruppen setzt."""
        seite = QWidget()
        seite.setObjectName("bandseite")
        lay = QHBoxLayout(seite)
        lay.setContentsMargins(10, 6, 10, 4)
        lay.setSpacing(0)
        index = self.seiten.addWidget(seite)
        k = QPushButton(name)
        k.setObjectName("reiter")
        k.setCheckable(True)
        k.setCursor(Qt.CursorShape.PointingHandCursor)
        k.clicked.connect(lambda _=False, i=index: self.waehlen(i))
        self.gruppe_reiter.addButton(k)
        self.kopf.insertWidget(self.kopf.count() - 1, k)
        self.reiter_knoepfe[name] = k
        if index == 0:
            k.setChecked(True)
        return lay

    def waehlen(self, index: int):
        self.seiten.setCurrentIndex(index)
        for i, k in enumerate(self.reiter_knoepfe.values()):
            k.setChecked(i == index)
        self.reiter_gewaehlt.emit(index)

    def gruppe(self, lay: QHBoxLayout, name: str, *teile):
        """Eine Gruppe mit Namen darunter. Jedes Teil ist ein Knopf (steht allein) oder eine Liste von Knöpfen (stehen übereinander)."""
        g = QWidget()
        gv = QVBoxLayout(g)
        gv.setContentsMargins(6, 0, 6, 0)
        gv.setSpacing(2)
        zeile = QHBoxLayout()
        zeile.setSpacing(2)
        for t in teile:
            if isinstance(t, (list, tuple)):
                spalte = QVBoxLayout()
                spalte.setSpacing(1)
                spalte.addStretch(1)
                for k in t:
                    spalte.addWidget(k)
                spalte.addStretch(1)
                zeile.addLayout(spalte)
            else:
                zeile.addWidget(t)
        gv.addLayout(zeile)
        beschriftung = QLabel(name)
        beschriftung.setObjectName("gruppenname")
        beschriftung.setAlignment(Qt.AlignmentFlag.AlignCenter)
        gv.addWidget(beschriftung)
        lay.addWidget(g)
        trenner = QFrame()
        trenner.setObjectName("bandtrenner")
        trenner.setFixedWidth(1)
        lay.addWidget(trenner)
