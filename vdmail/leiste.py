"""Schmale Leiste am linken Rand wie bei Thunderbird: nur Symbole, beim Drüberfahren klappt sie mit Namen darüber auf (schiebt nichts weg)."""
from PyQt6.QtCore import QEasingCurve, QPropertyAnimation, QRect, QTimer, Qt
from PyQt6.QtWidgets import QFrame, QPushButton, QVBoxLayout, QWidget

ZU, AUF = 52, 196


class Leiste(QFrame):
    """Liegt über dem Fenster (nicht im Layout); der Platz darunter bleibt mit `platzhalter()` frei."""

    def __init__(self, parent: QWidget):
        super().__init__(parent)
        self.setObjectName("leiste")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.knoepfe: dict[str, tuple[QPushButton, str, str]] = {}
        self.lay = QVBoxLayout(self)
        self.lay.setContentsMargins(6, 10, 6, 10)
        self.lay.setSpacing(4)
        self.offen = False
        self._unten = False
        self.anim = QPropertyAnimation(self, b"geometry", self)
        self.anim.setDuration(130)
        self.anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.zu_timer = QTimer(self, singleShot=True, interval=260)
        self.zu_timer.timeout.connect(self._zuklappen)
        parent.installEventFilter(self)
        self.setGeometry(0, 0, ZU, parent.height())
        self.raise_()

    @staticmethod
    def platzhalter() -> QWidget:
        """Leere Fläche in der Breite der geschlossenen Leiste, damit der Inhalt daneben beginnt."""
        w = QWidget()
        w.setFixedWidth(ZU)
        w.setObjectName("leiste")
        return w

    def eintrag(self, schluessel: str, symbol: str, name: str, aktion, tipp: str = "", unten: bool = False) -> QPushButton:
        b = QPushButton(symbol)
        b.setObjectName("leistenknopf")
        b.setToolTip(tipp or name)
        b.setCursor(Qt.CursorShape.PointingHandCursor)
        b.setFixedHeight(40)
        b.setCheckable(False)
        b.clicked.connect(lambda _=False: aktion())
        if unten and not self._unten:
            self.lay.addStretch(1)          # alles danach sitzt am unteren Rand
            self._unten = True
        self.lay.addWidget(b)
        self.knoepfe[schluessel] = (b, symbol, name)
        self._text()
        return b

    def markieren(self, schluessel: str | None):
        """Hebt den Eintrag der gerade offenen Ansicht hervor."""
        for k, (b, _s, _n) in self.knoepfe.items():
            b.setProperty("aktiv", k == schluessel)
            b.style().unpolish(b)
            b.style().polish(b)

    # ----- Auf- und Zuklappen -----
    def _text(self):
        for b, symbol, name in self.knoepfe.values():
            b.setText(f"{symbol}   {name}" if self.offen else symbol)
            b.setStyleSheet("text-align: left; padding-left: 12px;" if self.offen else "text-align: center; padding: 0;")

    def _fahren(self, breite: int):
        h = self.parentWidget().height() if self.parentWidget() else self.height()
        self.anim.stop()
        self.anim.setStartValue(self.geometry())
        self.anim.setEndValue(QRect(0, 0, breite, h))
        self.anim.start()

    def enterEvent(self, e):
        self.zu_timer.stop()
        if not self.offen:
            self.offen = True
            self._text()
            self.raise_()
            self._fahren(AUF)
        super().enterEvent(e)

    def leaveEvent(self, e):
        self.zu_timer.start()
        super().leaveEvent(e)

    def _zuklappen(self):
        if self.underMouse():
            return
        self.offen = False
        self._text()
        self._fahren(ZU)

    def eventFilter(self, obj, ev):
        if obj is self.parentWidget() and ev.type() == ev.Type.Resize:
            self.setGeometry(0, 0, AUF if self.offen else ZU, obj.height())
        return super().eventFilter(obj, ev)
