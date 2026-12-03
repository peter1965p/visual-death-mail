"""Kalenderfenster: Monat mit Terminen in den Tagesfeldern, rechts der gewählte Tag."""
import re
import time
from datetime import date, datetime, timedelta

from PyQt6.QtCore import QDate, QRect, Qt
from PyQt6.QtGui import QColor, QFont, QFontMetrics, QTextCharFormat
from PyQt6.QtWidgets import (QCalendarWidget, QCheckBox, QComboBox, QDateEdit, QWidget, QDialog, QFormLayout, QHBoxLayout, QLabel, QLineEdit,
                             QListWidget, QListWidgetItem, QPlainTextEdit, QPushButton, QVBoxLayout)

BLAU, ORANGE = "#3b8cff", "#ff9a2e"
STIL = """
QDialog, QLabel, QCheckBox { background: #16181d; color: #e7e8ec; }
QListWidget, QLineEdit, QPlainTextEdit, QDateEdit, QComboBox { background: #1d1f26; color: #e7e8ec; border: 1px solid #383b47; border-radius: 6px; padding: 4px; }
QListWidget::item { padding: 8px; border-bottom: 1px solid #2c303b; }
QCalendarWidget QWidget#qt_calendar_navigationbar { background: #22252d; }
QCalendarWidget QToolButton { color: #e7e8ec; background: transparent; font-weight: 600; padding: 4px 10px; }
QCalendarWidget QMenu, QCalendarWidget QSpinBox { background: #1d1f26; color: #e7e8ec; }
QCalendarWidget QAbstractItemView { background: #1d1f26; alternate-background-color: #22252d; color: #e7e8ec; gridline-color: #383b47; }
QDialog QPushButton { background: #252832; color: #e7e8ec; border: 1px solid #383b47; border-radius: 8px; padding: 6px 16px; }
QDialog QPushButton#voll { background: #f5a623; color: #16181d; border-color: #f5a623; }
QCheckBox::indicator { width: 14px; height: 14px; border: 1px solid #5d6170; border-radius: 3px; background: #1d1f26; }
QCheckBox::indicator:checked { background: #f5a623; border-color: #f5a623; }
"""
ERINNERN = (("keine", 0), ("5 Minuten vorher", 5), ("15 Minuten vorher", 15), ("1 Stunde vorher", 60), ("1 Tag vorher", 1440))


def uhrzeit_lesen(text: str) -> tuple[int, int] | None:
    """„14:30", „1430", „14.30", „9" → (Stunde, Minute); sonst None."""
    m = re.fullmatch(r"\s*(\d{1,2})(?:[:.,h]?\s*(\d{2}))?\s*(?:uhr)?\s*", text.lower())
    if not m or int(m[1]) > 23 or int(m[2] or 0) > 59:
        return None
    return int(m[1]), int(m[2] or 0)


class Zeitpunkt(QWidget):
    """Datum mit Kalender zum Aufklappen, daneben die Uhrzeit: aus der Liste wählen oder eintippen."""
    def __init__(self, ts: int):
        super().__init__()
        h = QHBoxLayout(self)
        h.setContentsMargins(0, 0, 0, 0)
        self.tag = QDateEdit()
        self.tag.setCalendarPopup(True)
        self.tag.setDisplayFormat("dd.MM.yyyy")
        self.uhr = QComboBox()
        self.uhr.setEditable(True)
        self.uhr.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        self.uhr.addItems([f"{m // 60:02d}:{m % 60:02d}" for m in range(0, 1440, 15)])
        self.uhr.setMaxVisibleItems(12)
        self.uhr.setStyleSheet("QComboBox { combobox-popup: 0; }")  # echte Liste mit Rollbalken
        self.uhr.setMinimumWidth(100)
        h.addWidget(self.tag, 1)
        h.addWidget(self.uhr)
        self._gut = (9, 0)
        self.setzen(datetime.fromtimestamp(ts))

    def setzen(self, d: datetime):
        self.tag.setDate(QDate(d.year, d.month, d.day))
        self._gut = (d.hour, d.minute)
        self.uhr.setCurrentText(f"{d.hour:02d}:{d.minute:02d}")

    def wert(self) -> datetime:
        self._gut = uhrzeit_lesen(self.uhr.currentText()) or self._gut  # Unsinn im Feld: letzte gültige Zeit
        t = self.tag.date().toPyDate()
        return datetime(t.year, t.month, t.day, *self._gut)

    def geaendert(self, ruf):
        def pruefen(*_):
            if uhrzeit_lesen(self.uhr.currentText()):
                ruf()
        self.tag.dateChanged.connect(lambda _: ruf())
        self.uhr.activated.connect(pruefen)
        self.uhr.lineEdit().editingFinished.connect(pruefen)


class TerminDialog(QDialog):
    def __init__(self, parent, termine, vorgabe: dict, tid: int | None = None):
        super().__init__(parent)
        self.termine, self.tid, self.vorgabe = termine, tid, vorgabe
        self.setStyleSheet(STIL + "QPushButton#voll { background:#f5a623; color:#16181d; border-radius:8px; padding:6px 16px; }")
        self.setWindowTitle("Termin bearbeiten" if tid else "Neuer Termin")
        self.resize(480, 430)
        lay = QVBoxLayout(self)
        f = QFormLayout()
        self.titel = QLineEdit(vorgabe.get("titel", ""))
        self.beginn, self.ende = Zeitpunkt(vorgabe["beginn"]), Zeitpunkt(vorgabe["ende"])
        self.ganztag = QCheckBox("ganztägig")
        self.ganztag.setChecked(bool(vorgabe.get("ganztag")))
        self.ort = QLineEdit(vorgabe.get("ort") or "")
        self.wer = QLineEdit(vorgabe.get("wer") or "")
        self.wer.setPlaceholderText("z. B. Peter, Sylvi")
        self.erinnern = QComboBox()
        for name, minuten in ERINNERN:
            self.erinnern.addItem(name, minuten)
        self.erinnern.setCurrentIndex(max(0, self.erinnern.findData(vorgabe.get("erinnern", 15))))
        self.notiz = QPlainTextEdit(vorgabe.get("notiz") or "")
        self.kal = QComboBox()
        liste = [] if tid else termine.kalender_liste()
        for k in liste:
            self.kal.addItem(k["name"], k["id"])
        self.kal.addItem("nur hier (nicht zu Google)", None)
        if liste:
            f.addRow("Kalender", self.kal)
        else:
            self.kal.hide()
            self.kal.setCurrentIndex(self.kal.count() - 1)
        for name, w in (("Was", self.titel), ("Beginn", self.beginn), ("Ende", self.ende), ("", self.ganztag), ("Wo", self.ort),
                        ("Wer", self.wer), ("Erinnern", self.erinnern), ("Notiz", self.notiz)):
            f.addRow(name, w)
        lay.addLayout(f)
        self.ganztag.toggled.connect(lambda an: (self.beginn.uhr.setDisabled(an), self.ende.uhr.setDisabled(an)))
        for w in (self.beginn, self.ende):
            w.uhr.setDisabled(self.ganztag.isChecked())
        self._alt = self.beginn.wert()
        self.beginn.geaendert(self._ende_mitziehen)
        leiste = QHBoxLayout()
        if tid:
            weg = QPushButton("Löschen")
            weg.clicked.connect(self._loeschen)
            leiste.addWidget(weg)
        leiste.addStretch()
        ab = QPushButton("Abbrechen")
        ab.clicked.connect(self.reject)
        ok = QPushButton("Speichern")
        ok.setObjectName("voll")
        ok.setDefault(True)
        ok.clicked.connect(self._speichern)
        leiste.addWidget(ab)
        leiste.addWidget(ok)
        lay.addLayout(leiste)
        self.titel.setFocus()

    def _ende_mitziehen(self):
        """Wird der Beginn verschoben, wandert das Ende mit: die Dauer bleibt."""
        neu = self.beginn.wert()
        self.ende.setzen(self.ende.wert() + (neu - self._alt))
        self._alt = neu

    def _loeschen(self):
        self.termine.loeschen(self.tid)
        self.accept()

    def _speichern(self):
        b, e = self.beginn.wert(), self.ende.wert()
        ganz = self.ganztag.isChecked()
        if ganz:
            b, e = b.replace(hour=0, minute=0), max(b.date(), e.date())
            e = datetime(e.year, e.month, e.day, 23, 59)
        self.termine.speichern({"titel": self.titel.text().strip() or "(ohne Titel)", "beginn": int(b.timestamp()),
                                "ende": int(max(b, e).timestamp()), "ganztag": int(ganz), "ort": self.ort.text().strip(),
                                "wer": self.wer.text().strip(), "notiz": self.notiz.toPlainText(), "erinnern": self.erinnern.currentData(),
                                "uid": self.vorgabe.get("uid"), "mail": self.vorgabe.get("mail"),
                                "gkal": None if self.tid else self.kal.currentData()}, self.tid)
        self.accept()


class Monat(QCalendarWidget):
    """Monatsraster, in dem die Termine direkt im Tag stehen."""
    def __init__(self, termine):
        super().__init__()
        self.termine = termine
        self.setFirstDayOfWeek(Qt.DayOfWeek.Monday)
        self.setVerticalHeaderFormat(QCalendarWidget.VerticalHeaderFormat.ISOWeekNumbers)
        self.setGridVisible(True)
        kopf = QTextCharFormat()
        kopf.setBackground(QColor("#22252d"))
        kopf.setForeground(QColor("#9a9eab"))
        self.setHeaderTextFormat(kopf)
        for tag, farbe in ((Qt.DayOfWeek.Saturday, ORANGE), (Qt.DayOfWeek.Sunday, ORANGE), (Qt.DayOfWeek.Monday, "#9a9eab"),
                           (Qt.DayOfWeek.Tuesday, "#9a9eab"), (Qt.DayOfWeek.Wednesday, "#9a9eab"), (Qt.DayOfWeek.Thursday, "#9a9eab"),
                           (Qt.DayOfWeek.Friday, "#9a9eab")):
            f = QTextCharFormat()
            f.setForeground(QColor(farbe))
            f.setBackground(QColor("#22252d"))
            self.setWeekdayTextFormat(tag, f)

    def paintCell(self, p, r: QRect, d: QDate):
        p.save()
        gewaehlt, heute = d == self.selectedDate(), d == QDate.currentDate()
        p.fillRect(r, QColor("#2c303b" if gewaehlt else "#1d1f26"))
        if gewaehlt:
            p.setPen(QColor(ORANGE))
            p.drawRect(r.adjusted(0, 0, -1, -1))
        f = QFont(p.font())
        f.setBold(heute)
        p.setFont(f)
        p.setPen(QColor(BLAU if heute else "#e7e8ec" if d.month() == self.monthShown() else "#5d6170"))
        p.drawText(r.adjusted(6, 3, -4, 0), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop, str(d.day()))
        f.setBold(False)
        f.setPointSizeF(8.5)
        p.setFont(f)
        zeilen = self.termine.am(d.toPyDate())
        platz = max(0, (r.height() - 24) // 15)
        for i, t in enumerate(zeilen[:platz]):
            text = t["titel"] if t["ganztag"] else f"{datetime.fromtimestamp(t['beginn']):%H:%M} {t['titel']}"
            if i == platz - 1 and len(zeilen) > platz:
                text = f"+ {len(zeilen) - i} weitere"
            p.setPen(QColor(ORANGE))
            p.drawText(r.adjusted(6, 22 + i * 15, -4, 0), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop,
                       QFontMetrics(f).elidedText(text, Qt.TextElideMode.ElideRight, r.width() - 10))
        p.restore()


class Kalender(QDialog):
    def __init__(self, parent, termine):
        super().__init__(parent)
        self.termine = termine
        self.nach_aenderung = lambda: None
        self.setStyleSheet(parent.styleSheet() + STIL if parent else STIL)
        self.setWindowTitle("Kalender – Visual Death Mail")
        self.resize(1100, 700)
        lay = QHBoxLayout(self)
        self.monat = Monat(termine)
        lay.addWidget(self.monat, 3)
        rechts = QVBoxLayout()
        self.kopf = QLabel()
        self.kopf.setStyleSheet(f"font-size:17px;font-weight:700;color:{BLAU}")
        self.liste = QListWidget()
        self.liste.setWordWrap(True)
        self.liste.itemDoubleClicked.connect(self.bearbeiten)
        self.demnaechst = QLabel()
        self.demnaechst.setWordWrap(True)
        self.demnaechst.setTextFormat(Qt.TextFormat.PlainText)
        neu = QPushButton("＋  Neuer Termin")
        neu.setObjectName("voll")
        neu.clicked.connect(lambda _=False: self.neu())
        for w in (self.kopf, self.liste, neu, QLabel("Demnächst"), self.demnaechst):
            rechts.addWidget(w)
        lay.addLayout(rechts, 2)
        self.monat.selectionChanged.connect(self.laden)
        self.monat.activated.connect(lambda _: self.neu())
        self.laden()

    def laden(self):
        tag: date = self.monat.selectedDate().toPyDate()
        self.kopf.setText(self.monat.locale().toString(self.monat.selectedDate(), "dddd, d. MMMM yyyy"))
        self.liste.clear()
        for t in self.termine.am(tag):
            zeit = "ganztägig" if t["ganztag"] else f"{datetime.fromtimestamp(t['beginn']):%H:%M} – {datetime.fromtimestamp(t['ende']):%H:%M}"
            zusatz = " · ".join(x for x in (t["ort"], t["wer"]) if x)
            it = QListWidgetItem(f"{zeit}\n{t['titel']}" + (f"\n{zusatz}" if zusatz else ""))
            it.setData(Qt.ItemDataRole.UserRole, dict(t))
            self.liste.addItem(it)
        self.demnaechst.setText("\n".join(f"{datetime.fromtimestamp(t['beginn']):%d.%m. %H:%M}  {t['titel']}" for t in self.termine.naechste())
                                or "Nichts geplant.")
        self.monat.updateCells()

    def neu(self):
        tag = self.monat.selectedDate().toPyDate()
        stunde = (datetime.now() + timedelta(hours=1)).hour if tag == date.today() else 9
        b = int(datetime(tag.year, tag.month, tag.day, stunde).timestamp())
        if TerminDialog(self, self.termine, {"beginn": b, "ende": b + 3600}).exec():
            self.laden()
            self.nach_aenderung()

    def bearbeiten(self, it):
        t = it.data(Qt.ItemDataRole.UserRole)
        if TerminDialog(self, self.termine, t, t["id"]).exec():
            self.laden()
            self.nach_aenderung()
