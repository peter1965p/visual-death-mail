"""Adressbuch-Ansicht: links die Kontakte mit Suche, rechts eine Karte zum Bearbeiten."""
from pathlib import Path

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (QFileDialog, QFormLayout, QFrame, QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem, QMessageBox,
                             QPlainTextEdit, QPushButton, QVBoxLayout, QWidget)


class AdressbuchAnsicht(QWidget):
    def __init__(self, speicher, schreiben, status=lambda t: None):
        super().__init__()
        self.setObjectName("grund")
        self.s, self.schreiben, self.status = speicher, schreiben, status
        self.aktuell: int | None = None
        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 16, 20, 16)
        kopf = QHBoxLayout()
        titel = QLabel("<span style='font-size:19px;font-weight:700'>Adressbuch</span>")
        kopf.addWidget(titel)
        self.zahl = QLabel("")
        self.zahl.setObjectName("klein")
        kopf.addWidget(self.zahl)
        kopf.addStretch()
        for text, fn in (("＋  Neuer Kontakt", self.neu), ("Aus Mails übernehmen", self.aus_mails), ("vCard importieren …", self.vcard)):
            b = QPushButton(text)
            if "Neu" in text:
                b.setObjectName("voll")
            b.clicked.connect(lambda _=False, f=fn: f())
            kopf.addWidget(b)
        lay.addLayout(kopf)
        mitte = QHBoxLayout()
        links = QVBoxLayout()
        self.suche = QLineEdit()
        self.suche.setPlaceholderText("Suchen: Name, Adresse, Firma, Telefon …")
        self.suche.setClearButtonEnabled(True)
        self.suche.textChanged.connect(self.fuellen)
        links.addWidget(self.suche)
        self.liste = QListWidget()
        self.liste.currentRowChanged.connect(self.gewaehlt)
        links.addWidget(self.liste, 1)
        mitte.addLayout(links, 2)
        karte = QFrame()
        karte.setObjectName("karte")
        kl = QVBoxLayout(karte)
        kl.setContentsMargins(18, 16, 18, 16)
        self.felder = {f: QLineEdit() for f in ("name", "adresse", "telefon", "firma")}
        self.notiz = QPlainTextEdit()
        self.notiz.setPlaceholderText("Notizen …")
        form = QFormLayout()
        for f, titel_ in (("name", "Name"), ("adresse", "E-Mail"), ("telefon", "Telefon"), ("firma", "Firma")):
            form.addRow(titel_, self.felder[f])
        form.addRow("Notiz", self.notiz)
        kl.addLayout(form)
        self.meldung = QLabel("")
        self.meldung.setObjectName("klein")
        self.meldung.setWordWrap(True)
        kl.addWidget(self.meldung)
        kl.addStretch()
        leiste = QHBoxLayout()
        self.b_loeschen = QPushButton("Löschen")
        self.b_loeschen.clicked.connect(self.loeschen)
        self.b_mail = QPushButton("✉  Mail schreiben")
        self.b_mail.setObjectName("blau")
        self.b_mail.clicked.connect(self.mail)
        self.b_speichern = QPushButton("Speichern")
        self.b_speichern.setObjectName("voll")
        self.b_speichern.clicked.connect(self.speichern)
        leiste.addWidget(self.b_loeschen)
        leiste.addStretch()
        leiste.addWidget(self.b_mail)
        leiste.addWidget(self.b_speichern)
        kl.addLayout(leiste)
        mitte.addWidget(karte, 3)
        lay.addLayout(mitte, 1)
        self.fuellen()
        self.neu()

    # ----- Liste -----
    def fuellen(self, _=None, wahl: int | None = None):
        self.liste.blockSignals(True)
        self.liste.clear()
        kontakte = self.s.adressbuch.liste(self.suche.text())
        for k in kontakte:
            it = QListWidgetItem(f"{k['name'] or k['adresse']}\n{k['adresse'] if k['name'] else (k['firma'] or '')}".rstrip())
            it.setData(Qt.ItemDataRole.UserRole, k["id"])
            self.liste.addItem(it)
            if wahl is not None and k["id"] == wahl:
                self.liste.setCurrentItem(it)
        gesamt = len(self.s.adressbuch.liste())
        self.zahl.setText(f"{gesamt} Kontakt" + ("" if gesamt == 1 else "e") + (f" · {len(kontakte)} gefunden" if self.suche.text().strip() else ""))
        self.liste.blockSignals(False)

    def gewaehlt(self, zeile: int):
        it = self.liste.item(zeile)
        if not it:
            return
        kid = it.data(Qt.ItemDataRole.UserRole)
        k = next((x for x in self.s.adressbuch.liste() if x["id"] == kid), None)
        if not k:
            return
        self.aktuell = kid
        for f, w in self.felder.items():
            w.setText(k[f])
        self.notiz.setPlainText(k["notiz"])
        self.meldung.setText("")
        self._knoepfe()

    def _knoepfe(self):
        self.b_loeschen.setEnabled(self.aktuell is not None)
        self.b_mail.setEnabled(bool(self.felder["adresse"].text().strip()))

    # ----- Aktionen -----
    def neu(self):
        self.aktuell = None
        self.liste.clearSelection()
        self.liste.setCurrentRow(-1)
        for w in self.felder.values():
            w.clear()
        self.notiz.clear()
        self.meldung.setText("")
        self._knoepfe()
        self.felder["name"].setFocus()

    def _daten(self) -> dict:
        return {**{f: w.text() for f, w in self.felder.items()}, "notiz": self.notiz.toPlainText()}

    def speichern(self):
        try:
            kid = self.s.adressbuch.speichern(self._daten(), self.aktuell)
        except ValueError as e:
            self.meldung.setText(f"⚠ {e}")
            return
        self.aktuell = kid
        self.fuellen(wahl=kid)
        self.meldung.setText("Gespeichert.")
        self._knoepfe()

    def loeschen(self):
        if self.aktuell is None:
            return
        if QMessageBox.question(self, "Kontakt löschen?", f"{self.felder['name'].text() or self.felder['adresse'].text()} aus dem Adressbuch löschen?",
                                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes:
            return
        self.s.adressbuch.loeschen(self.aktuell)
        self.fuellen()
        self.neu()

    def mail(self):
        a = self.felder["adresse"].text().strip()
        if a:
            n = self.felder["name"].text().strip()
            self.schreiben(f"{n} <{a}>" if n and "," not in n else a)

    def aus_mails(self):
        n = self.s.adressbuch.aus_mails_uebernehmen()
        self.fuellen()
        self.meldung.setText(f"{n} neue Kontakte aus deinen Mails übernommen (nur Menschen, die dir mehrfach geschrieben haben)." if n
                             else "Keine neuen Kontakte gefunden.")

    def vcard(self):
        pfad, _ = QFileDialog.getOpenFileName(self, "vCard-Datei", str(Path.home()), "Adressbuch (*.vcf);;Alle Dateien (*)")
        if not pfad:
            return
        try:
            n = self.s.adressbuch.aus_vcard(Path(pfad).read_text(encoding="utf-8", errors="replace"))
        except OSError as e:
            return self.meldung.setText(f"⚠ Datei nicht lesbar: {e}")
        self.fuellen()
        self.meldung.setText(f"{n} Kontakte importiert.")

    def aktualisieren(self):
        self.fuellen(wahl=self.aktuell)
