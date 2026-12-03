"""Kalenderfenster: Monat mit Terminen in den Tagesfeldern, rechts der gewählte Tag."""
import time
from datetime import date, datetime, timedelta

from PyQt6.QtCore import QDate, QDateTime, QRect, Qt, QTime
from PyQt6.QtGui import QColor, QFont, QFontMetrics, QTextCharFormat
from PyQt6.QtWidgets import (QCalendarWidget, QCheckBox, QComboBox, QDateTimeEdit, QDialog, QFormLayout, QHBoxLayout, QLabel, QLineEdit,
                             QListWidget, QListWidgetItem, QPlainTextEdit, QPushButton, QVBoxLayout)

BLAU, ORANGE = "#3b8cff", "#ff9a2e"
STIL = """
QDialog, QLabel, QCheckBox { background: #16181d; color: #e7e8ec; }
QListWidget, QLineEdit, QPlainTextEdit, QDateTimeEdit, QComboBox { background: #1d1f26; color: #e7e8ec; border: 1px solid #383b47; border-radius: 6px; padding: 4px; }
QListWidget::item { padding: 8px; border-bottom: 1px solid #2c303b; }
QCalendarWidget QWidget#qt_calendar_navigationbar { background: #22252d; }
QCalendarWidget QToolButton { color: #e7e8ec; background: transparent; font-weight: 600; padding: 4px 10px; }
QCalendarWidget QMenu, QCalendarWidget QSpinBox { background: #1d1f26; color: #e7e8ec; }
QCalendarWidget QAbstractItemView { background: #1d1f26; alternate-background-color: #22252d; color: #e7e8ec; gridline-color: #383b47; }
"""
ERINNERN = (("keine", 0), ("5 Minuten vorher", 5), ("15 Minuten vorher", 15), ("1 Stunde vorher", 60), ("1 Tag vorher", 1440))


def _q(ts: int) -> QDateTime:
    return QDateTime.fromSecsSinceEpoch(int(ts))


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
        self.beginn, self.ende = QDateTimeEdit(_q(vorgabe["beginn"])), QDateTimeEdit(_q(vorgabe["ende"]))
        for w in (self.beginn, self.ende):
            w.setCalendarPopup(True)
            w.setDisplayFormat("dd.MM.yyyy  HH:mm")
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
        for name, w in (("Was", self.titel), ("Beginn", self.beginn), ("Ende", self.ende), ("", self.ganztag), ("Wo", self.ort),
                        ("Wer", self.wer), ("Erinnern", self.erinnern), ("Notiz", self.notiz)):
            f.addRow(name, w)
        lay.addLayout(f)
        self.beginn.dateTimeChanged.connect(self._ende_mitziehen)
        self._alt = self.beginn.dateTime()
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

    def _ende_mitziehen(self, neu):
        self.ende.setDateTime(self.ende.dateTime().addSecs(self._alt.secsTo(neu)))
        self._alt = neu

    def _loeschen(self):
        self.termine.loeschen(self.tid)
        self.accept()

    def _speichern(self):
        b, e = self.beginn.dateTime(), self.ende.dateTime()
        ganz = self.ganztag.isChecked()
        if ganz:
            b, e = QDateTime(b.date(), QTime(0, 0)), QDateTime(max(b.date(), e.date()), QTime(23, 59))
        self.termine.speichern({"titel": self.titel.text().strip() or "(ohne Titel)", "beginn": b.toSecsSinceEpoch(),
                                "ende": max(b.toSecsSinceEpoch(), e.toSecsSinceEpoch()), "ganztag": int(ganz), "ort": self.ort.text().strip(),
                                "wer": self.wer.text().strip(), "notiz": self.notiz.toPlainText(), "erinnern": self.erinnern.currentData(),
                                "uid": self.vorgabe.get("uid"), "mail": self.vorgabe.get("mail")}, self.tid)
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

    def bearbeiten(self, it):
        t = it.data(Qt.ItemDataRole.UserRole)
        if TerminDialog(self, self.termine, t, t["id"]).exec():
            self.laden()
