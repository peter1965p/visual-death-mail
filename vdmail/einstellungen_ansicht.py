"""Einstellungsfenster wie bei Thunderbird: links die Rubriken, rechts die Seite. Konten und Signaturen kommen als fertige Seiten hinein."""
from pathlib import Path

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QFontDatabase
from PyQt6.QtWidgets import (QCheckBox, QComboBox, QDialog, QFileDialog, QFrame, QHBoxLayout, QLabel, QPushButton, QSpinBox, QStackedWidget, QVBoxLayout,
                             QWidget)

from . import todespost
from .band import BLAU as _BLAU, ORANGE as _ORANGE, Band

# Akzent = die Farbe der Hauptknöpfe und der Auswahl. Blau bleibt die zweite Markenfarbe, Türkis gibt es bewusst nicht.
AKZENTE = {"orange": ("Orange", "#f5a623"), "blau": ("Blau", "#5aa0e6"), "gruen": ("Neongrün", "#39ff14")}
STANDARD_SCHRIFT, STANDARD_GROESSE = "Noto Sans", 13
ABRUF_MINUTEN = (1, 2, 5, 10, 15, 30)


def lesen(einst) -> dict:
    """Die gespeicherte Darstellung; unbrauchbare Werte fallen auf den Standard zurück."""
    akzent = str(einst.value("akzent", "orange"))
    try:
        groesse = int(einst.value("schrift_groesse", STANDARD_GROESSE))
    except (TypeError, ValueError):
        groesse = STANDARD_GROESSE
    try:
        minuten = int(einst.value("abruf_minuten", 2))
    except (TypeError, ValueError):
        minuten = 2
    return {"hell": str(einst.value("hell", "0")) in ("1", "true", "True"),
            "akzent": akzent if akzent in AKZENTE else "orange",
            "schrift": str(einst.value("schrift", STANDARD_SCHRIFT)) or STANDARD_SCHRIFT,
            "groesse": min(20, max(10, groesse)),
            "abruf_minuten": minuten if minuten in ABRUF_MINUTEN else 2,
            "ordner_leer_aus": str(einst.value("ordner_leer_aus", "1")) in ("1", "true", "True")}


def _karte() -> tuple[QFrame, QVBoxLayout]:
    k = QFrame()
    k.setObjectName("karte")
    lay = QVBoxLayout(k)
    lay.setContentsMargins(18, 14, 18, 14)
    return k, lay


class EinstellungenDialog(QDialog):
    """`seiten`: [(Name, Widget)] vorne (Konten, Signaturen); dahinter kommen Design, Schrift und Allgemein. `anwenden(dict)` setzt Änderungen sofort um."""

    def __init__(self, parent, einst, anwenden, seiten=(), start: str | None = None):
        super().__init__(parent)
        self.einst, self.anwenden = einst, anwenden
        self.setWindowTitle("Einstellungen")
        self.resize(900, 600)
        wurzel = QVBoxLayout(self)
        wurzel.setContentsMargins(0, 0, 0, 0)
        wurzel.setSpacing(0)
        self.band = Band(f'<span style="font-size:15px;font-weight:700;color:{_BLAU}">Visual Death</span> '
                         f'<span style="font-size:15px;font-weight:700;color:{_ORANGE}">Einstellungen</span>', nur_reiter=True)
        self.stapel = QStackedWidget()
        wurzel.addWidget(self.band)
        wurzel.addWidget(self.stapel, 1)
        self.namen: list[str] = []
        for name, w in list(seiten) + [("Design", self._design()), ("Schrift", self._schrift()), ("Allgemein", self._allgemein())]:
            self._seite(name, w)
        self.band.reiter_gewaehlt.connect(self.stapel.setCurrentIndex)
        self.band.waehlen(self.namen.index(start) if start in self.namen else 0)

    def _seite(self, name: str, w: QWidget):
        rahmen = QWidget()
        lay = QVBoxLayout(rahmen)
        lay.setContentsMargins(24, 20, 24, 16)
        titel = QLabel(f"<span style='font-size:18px;font-weight:700'>{name}</span>")
        lay.addWidget(titel)
        lay.addWidget(w, 1)
        self.stapel.addWidget(rahmen)
        self.band.reiter(name)
        self.namen.append(name)

    def _aktuell(self) -> dict:
        return lesen(self.einst)

    def _setzen(self, **kw):
        for k, v in kw.items():
            self.einst.setValue({"groesse": "schrift_groesse"}.get(k, k), v)
        self.anwenden(self._aktuell())

    # ----- Seiten -----
    def _design(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 6, 0, 0)
        k, kl = _karte()
        kl.addWidget(QLabel("Akzentfarbe (Hauptknöpfe und Auswahl)"))
        zeile = QHBoxLayout()
        self.akzent_knoepfe = {}
        for key, (name, farbe) in AKZENTE.items():
            b = QPushButton(f"●  {name}")
            b.setCheckable(True)
            b.setStyleSheet(f"QPushButton {{ color: {farbe}; }} QPushButton:checked {{ border-color: {farbe}; background: #2c303b; }}")
            b.clicked.connect(lambda _=False, kk=key: self._akzent(kk))
            zeile.addWidget(b)
            self.akzent_knoepfe[key] = b
        zeile.addStretch()
        kl.addLayout(zeile)
        lay.addWidget(k)
        k2, k2l = _karte()
        k2l.addWidget(QLabel("Mails mit Bildern"))
        self.hell = QComboBox()
        self.hell.addItems(["Dunkel (Farben der Mail umgekehrt)", "Hell (so wie der Absender es gebaut hat)"])
        self.hell.setCurrentIndex(1 if str(self.einst.value("hell", "0")) in ("1", "true", "True") else 0)
        self.hell.currentIndexChanged.connect(lambda i: self._setzen(hell="1" if i == 1 else "0"))
        k2l.addWidget(self.hell)
        lay.addWidget(k2)
        hinweis = QLabel("Das Programm selbst bleibt dunkel, ein helles Fenster-Design gibt es noch nicht.")
        hinweis.setObjectName("klein")
        lay.addWidget(hinweis)
        lay.addStretch()
        self._akzent_haken()
        return w

    def _akzent(self, key: str):
        self._setzen(akzent=key)
        self._akzent_haken()

    def _akzent_haken(self):
        a = self._aktuell()["akzent"]
        for key, b in self.akzent_knoepfe.items():
            b.setChecked(key == a)

    def _schrift(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 6, 0, 0)
        k, kl = _karte()
        a = self._aktuell()
        kl.addWidget(QLabel("Schriftart"))
        self.schriftart = QComboBox()
        familien = sorted(set(QFontDatabase.families()), key=str.lower)
        self.schriftart.addItems(familien)
        if a["schrift"] in familien:
            self.schriftart.setCurrentText(a["schrift"])
        else:
            self.schriftart.insertItem(0, a["schrift"])
            self.schriftart.setCurrentIndex(0)
        self.schriftart.currentTextChanged.connect(lambda t: self._setzen(schrift=t))
        kl.addWidget(self.schriftart)
        kl.addWidget(QLabel("Größe"))
        z = QHBoxLayout()
        self.groesse = QSpinBox()
        self.groesse.setRange(10, 20)
        self.groesse.setValue(a["groesse"])
        self.groesse.setSuffix(" px")
        self.groesse.valueChanged.connect(lambda v: self._setzen(groesse=v))
        z.addWidget(self.groesse)
        z.addStretch()
        kl.addLayout(z)
        zur = QPushButton("Zurücksetzen")
        zur.clicked.connect(self._schrift_zuruecksetzen)
        kl.addWidget(zur, 0, Qt.AlignmentFlag.AlignLeft)
        lay.addWidget(k)
        self.vorschau = QLabel("Das ist eine Vorschau: Sehr geehrte Damen und Herren, die Rechnung 2026-0815 liegt an.")
        self.vorschau.setWordWrap(True)
        self.vorschau.setObjectName("klein")
        lay.addWidget(self.vorschau)
        lay.addStretch()
        return w

    def _ton_zeigen(self):
        eigener = str(self.einst.value("eigener_ton", ""))
        datei = todespost.ton_datei(eigener)
        self.ton_name.setText("Ton: " + ("Gruftstimme" if datei == todespost.TON else datei.name))

    def _ton_setzen(self, pfad: str):
        self.einst.setValue("eigener_ton", pfad)
        self._ton_zeigen()

    def _ton_waehlen(self):
        pfad, _ = QFileDialog.getOpenFileName(self, "Ton für neue Post", str(Path.home()), "Ton (*.wav *.ogg *.oga *.flac *.mp3)")
        if pfad:
            self._ton_setzen(pfad)

    def _schrift_zuruecksetzen(self):
        self.schriftart.setCurrentText(STANDARD_SCHRIFT)
        self.groesse.setValue(STANDARD_GROESSE)

    def _allgemein(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 6, 0, 0)
        k, kl = _karte()
        kl.addWidget(QLabel("Neue Post abrufen alle"))
        self.abruf = QComboBox()
        for m in ABRUF_MINUTEN:
            self.abruf.addItem(f"{m} Minute" + ("" if m == 1 else "n"), m)
        self.abruf.setCurrentIndex(ABRUF_MINUTEN.index(self._aktuell()["abruf_minuten"]))
        self.abruf.currentIndexChanged.connect(lambda i: self._setzen(abruf_minuten=ABRUF_MINUTEN[i]))
        kl.addWidget(self.abruf)
        self.todespost = QCheckBox("Todespost: Gruftstimme bei neuer Post")
        self.todespost.setChecked(str(self.einst.value("todespost", "1")) == "1")
        self.todespost.toggled.connect(lambda v: self._setzen(todespost="1" if v else "0"))
        kl.addWidget(self.todespost)
        zeile = QHBoxLayout()
        self.ton_name = QLabel()
        self.ton_name.setObjectName("klein")
        waehlen, standard = QPushButton("Eigener Ton …"), QPushButton("Standard")
        waehlen.clicked.connect(self._ton_waehlen)
        standard.clicked.connect(lambda: self._ton_setzen(""))
        anhoeren = QPushButton("Anhören")
        anhoeren.clicked.connect(lambda: todespost.spielen(str(self.einst.value("eigener_ton", ""))))
        for knopf in (waehlen, anhoeren, standard):
            zeile.addWidget(knopf)
        zeile.addWidget(self.ton_name, 1)
        kl.addLayout(zeile)
        self._ton_zeigen()
        self.updates = QCheckBox("Beim Start nach einer neuen Version suchen")
        self.updates.setChecked(str(self.einst.value("update_pruefen", "1")) == "1")
        self.updates.toggled.connect(lambda v: self._setzen(update_pruefen="1" if v else "0"))
        kl.addWidget(self.updates)
        self.leer_aus = QCheckBox("Leere Doppelordner ausblenden (z. B. zweiter „Entwürfe“ ohne Mails)")
        self.leer_aus.setChecked(str(self.einst.value("ordner_leer_aus", "1")) == "1")
        self.leer_aus.toggled.connect(lambda v: self._setzen(ordner_leer_aus="1" if v else "0"))
        kl.addWidget(self.leer_aus)
        self.betrug = QCheckBox("Eindeutige Betrugsmails beim Abruf in den Spam verschieben")
        self.betrug.setChecked(str(self.einst.value("betrug_schieben", "1")) == "1")
        self.betrug.toggled.connect(lambda v: self._setzen(betrug_schieben="1" if v else "0"))
        kl.addWidget(self.betrug)
        lay.addWidget(k)
        lay.addStretch()
        return w
