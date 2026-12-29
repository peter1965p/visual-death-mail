"""Einstellungen, Reiter „Spam“: den Posteingang durchsehen, Verdächtiges anhaken, alles auf einmal in den Spam.

Verschoben wird nur, was angehakt ist; im Spam-Ordner lässt sich jede Mail zurückholen."""
from PyQt6.QtCore import Qt, QThread, pyqtSignal
from PyQt6.QtWidgets import QCheckBox, QComboBox, QHBoxLayout, QHeaderView, QLabel, QPushButton, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget

from . import abruf, betrug

JE_POSTEINGANG = 500     # so viele der neuesten Mails je Konto werden angesehen


def kandidaten(s, konto: int | None = None, alle: bool = False) -> list[dict]:
    """Mails aus dem Posteingang, die verdächtigsten zuerst. `haken`: eindeutig, schon vorausgewählt."""
    eigene, bayes, aus = betrug.eigene_adressen(s.db), betrug.lernen(s.db), []
    # alle je angeschriebenen Adressen einmal einsammeln, statt für jede Mail die Datenbank zu durchsuchen
    geschrieben = " ".join(r[0] or "" for r in s.db.execute(
        "select n.an from nachrichten n join ordner o on o.id=n.ordner where lower(o.name) like '%sent%' or lower(o.name) like '%gesendet%'")).lower()
    for k in s.konten():
        if konto and k["id"] != konto:
            continue
        for m in s.db.execute("select n.* from nachrichten n join ordner o on o.id = n.ordner where n.konto=? and upper(o.name)='INBOX' "
                              "order by n.datum desc limit ?", (k["id"], JE_POSTEINGANG)).fetchall():
            gesamt, fest, gruende = betrug.urteil(m, eigene, bayes)
            adresse = (m["von_adresse"] or "").strip().lower()
            vertraut = s.ist_vertraut(adresse) or bool(adresse) and adresse in geschrieben
            aehnlich = bayes.wahrscheinlich(m) > 0.95
            if aehnlich and not gruende:
                gruende = ["Ähnelt stark den Mails in deinem Spam-Ordner"]
            if not alle and (vertraut or (gesamt < betrug.WARNEN and not aehnlich)):
                continue
            aus.append({"id": m["id"], "von": m["von"] or m["von_adresse"] or "", "adresse": m["von_adresse"] or "",
                        "betreff": m["betreff"] or "(ohne Betreff)", "konto": k["adresse"], "datum": m["datum"] or 0,
                        "grund": "Bekannter Absender" if vertraut else "; ".join(gruende),
                        "punkte": 0 if vertraut else gesamt + (1 if aehnlich else 0),
                        "haken": not vertraut and fest >= betrug.VERSCHIEBEN})
    return sorted(aus, key=lambda z: (-z["punkte"], -z["datum"]))


def wegraeumen(s, ids: list[int], verbinden) -> tuple[int, list[str]]:
    """Verschiebt die Mails in den Spam-Ordner ihres Kontos, je Konto mit einer Verbindung. (Anzahl, Probleme)."""
    je_konto: dict[int, list] = {}
    for nid in ids:
        n = s.db.execute("select n.id, n.uid, n.konto, o.name from nachrichten n join ordner o on o.id=n.ordner where n.id=?", (nid,)).fetchone()
        if n:
            je_konto.setdefault(n["konto"], []).append(n)
    weg, probleme = 0, []
    for konto, mails in je_konto.items():
        k = s.db.execute("select * from konten where id=?", (konto,)).fetchone()
        ziel = s.ziel_ordner(konto, "spam")
        if not ziel:
            probleme.append(f"{k['adresse']}: kein Spam-Ordner")
            continue
        try:
            imap = verbinden(k)
        except Exception as e:  # noqa: BLE001
            probleme.append(f"{k['adresse']}: {e}"[:160])
            continue
        for n in mails:
            try:
                abruf.verschieben(imap, n["name"], n["uid"], ziel[0])
            except Exception as e:  # noqa: BLE001 – eine widerspenstige Mail hält die anderen nicht auf
                probleme.append(f"{k['adresse']}: {e}"[:160])
                continue
            s.nachricht_entfernen(n["id"])
            weg += 1
        try:
            imap.logout()
        except Exception:  # noqa: BLE001
            pass
    return weg, probleme


class Wegraeumer(QThread):
    fertig = pyqtSignal(int, str)

    def __init__(self, pfad, ids):
        super().__init__()
        self.pfad, self.ids = pfad, ids

    def run(self):
        from .oberflaeche import imap_fuer
        from .speicher import Speicher
        try:
            s = Speicher(self.pfad)
            try:
                weg, probleme = wegraeumen(s, self.ids, imap_fuer)
            finally:
                s.schliessen()
            self.fertig.emit(weg, " · ".join(probleme[:3]))
        except Exception as e:  # noqa: BLE001
            self.fertig.emit(0, str(e)[:200])


class SpamSeite(QWidget):
    def __init__(self, s, pfad, demo: bool = False):
        super().__init__()
        self.s, self.pfad, self.demo, self.thread, self.gelesen = s, pfad, demo, None, False
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 6, 0, 0)
        oben = QHBoxLayout()
        self.konto = QComboBox()
        self.konto.addItem("Alle Posteingänge", None)
        for k in s.konten():
            self.konto.addItem(k["adresse"], k["id"])
        self.alle = QCheckBox("Alle Mails zeigen, nicht nur verdächtige")
        oben.addWidget(self.konto)
        oben.addWidget(self.alle)
        oben.addStretch()
        lay.addLayout(oben)
        self.liste = QTreeWidget()
        self.liste.setRootIsDecorated(False)
        self.liste.setHeaderLabels(["Von", "Betreff", "Warum"])
        kopf = self.liste.header()
        kopf.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        kopf.resizeSection(0, 220)
        kopf.resizeSection(1, 320)
        lay.addWidget(self.liste, 1)
        unten = QHBoxLayout()
        self.stand = QLabel("")
        self.stand.setObjectName("klein")
        self.stand.setWordWrap(True)
        self.knopf = QPushButton("In den Spam verschieben")
        self.knopf.clicked.connect(self.ausfuehren)
        unten.addWidget(self.stand, 1)
        unten.addWidget(self.knopf)
        lay.addLayout(unten)
        self.konto.currentIndexChanged.connect(lambda _: self.durchsehen())
        self.alle.toggled.connect(lambda _: self.durchsehen())
        self.liste.itemChanged.connect(lambda *_: self.zaehlen())

    def showEvent(self, e):  # erst beim Öffnen des Reiters lesen, das Lernen dauert einen Moment
        super().showEvent(e)
        if not self.gelesen:
            self.gelesen = True
            self.durchsehen()

    def durchsehen(self):
        self.liste.blockSignals(True)
        self.liste.clear()
        zeilen = kandidaten(self.s, self.konto.currentData(), self.alle.isChecked())
        for z in zeilen:
            it = QTreeWidgetItem([z["von"], z["betreff"], z["grund"]])
            it.setData(0, Qt.ItemDataRole.UserRole, z["id"])
            it.setToolTip(0, f"{z['adresse']}\nan {z['konto']}")
            it.setToolTip(1, z["betreff"])
            it.setToolTip(2, z["grund"])
            it.setCheckState(0, Qt.CheckState.Checked if z["haken"] else Qt.CheckState.Unchecked)
            self.liste.addTopLevelItem(it)
        self.liste.blockSignals(False)
        self.zaehlen()
        if not zeilen:
            self.stand.setText("Nichts Verdächtiges im Posteingang.")

    def angehakt(self) -> list[int]:
        alle = (self.liste.topLevelItem(i) for i in range(self.liste.topLevelItemCount()))
        return [it.data(0, Qt.ItemDataRole.UserRole) for it in alle if it.checkState(0) == Qt.CheckState.Checked]

    def zaehlen(self):
        n = len(self.angehakt())
        self.stand.setText(f"{n} von {self.liste.topLevelItemCount()} angehakt")
        self.knopf.setEnabled(bool(n) and not self.demo and not (self.thread and self.thread.isRunning()))

    def ausfuehren(self):
        ids = self.angehakt()
        if not ids:
            return
        self.knopf.setEnabled(False)
        self.stand.setText(f"{len(ids)} Mails werden auf dem Server verschoben …")
        self.thread = Wegraeumer(self.pfad, ids)
        self.thread.fertig.connect(self.fertig)
        self.thread.start()

    def fertig(self, weg, probleme):
        self.thread.wait()
        self.durchsehen()
        self.stand.setText(f"{weg} in den Spam verschoben" + (f" · Probleme: {probleme}" if probleme else ""))

    def warten(self):
        """Vor dem Schließen des Fensters: ein laufendes Verschieben zu Ende bringen."""
        if self.thread:
            self.thread.wait()
