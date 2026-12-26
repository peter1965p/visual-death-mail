# Visual Death Mail

Der Mail-Client der Visual-Death-Familie. **Nativ in Qt, kein Web, keine Browser-Engine.** Alle Mails liegen lokal in einer SQLite-Datenbank,
die Volltextsuche (FTS5) braucht kein Netz und antwortet in Millisekunden.

![Posteingang mit Leser](docs/mail.png)

## Neu in 0.18

- **Betrugsfilter:** erkennt Lock- und Phishing-Mails an der Machart (Name passt nicht zur Adresse, nicht an dich, kaputte Serienvorlage, falsches Linkziel, Druck, gefährlicher Anhang), lernt aus deinem Spam-Ordner und warnt mit Begründung. Eindeutige Mails von Unbekannten wandern beim Abruf in den Spam (beim ersten Mal der ganze Posteingang) (abschaltbar unter Einstellungen → Allgemein). Alles lokal.

## Was es heute kann (Version 0.15)

- **Aufgeräumte Ordner:** leere Doppel von Entwürfe, Gesendet, Spam und Papierkorb (Gmail-Altlasten) werden nicht angezeigt; Ordner mit Mails bleiben, auf dem Server ändert sich nichts. Schalter unter Einstellungen → Allgemein.
- **HTML-Signaturen für jedes Konto:** mit Logo, Farben, Tabellen und Links. In den Einstellungen unter Signaturen gibt es neben „Einfacher Text“
  den Reiter „HTML“ mit Vorschau; „Aus Thunderbird übernehmen“ (je Konto) und „Alle aus Thunderbird holen“ übernehmen die vorhandenen,
  „Bild einfügen“ bettet ein Logo ein. Beim Verfassen steht die Signatur des gewählten Kontos als Vorschau unter dem Text; gesendet wird eine
  Mail mit Text- und HTML-Fassung, das Logo hängt als eingebettetes Bild dran. Bei Antworten steht die Signatur unter deinem Text und über dem Zitat.
  Der HTML-Quelltext wird beim Speichern bereinigt (keine Skripte, Formulare, fremden Adressen).

## Davor (Version 0.14)

- **Schmale Leiste am linken Rand** wie bei Thunderbird: Mail, Abrufen, KI-Tagesübersicht, Kalender, Adressbuch und unten Einstellungen. Nur Symbole;
  fährt man mit der Maus drüber, klappt sie mit Namen über den Inhalt auf (schiebt nichts weg) und danach wieder zu.
- **Adressbuch:** eigene Kontakte mit Name, Adresse, Telefon, Firma und Notiz, Suche, „Mail schreiben“, Übernahme der Menschen aus deinen Mails
  (ohne Newsletter und Systemadressen) und Import von vCard-Dateien (.vcf). Die Kontakte erscheinen als Vorschläge beim Schreiben.
- **Einstellungen** (⚙): Konten (hinzufügen, prüfen, entfernen, Schalter), Signaturen, Design (Akzentfarbe, Mails mit Bildern hell oder dunkel),
  Schrift (Art und Größe), Allgemein (Abruftakt, Todespost, Update-Suche). Änderungen gelten sofort und bleiben gespeichert.

## Davor (Version 0.13)

- **Neues Konto wie bei Thunderbird:** nur die Adresse tippen, die Server erscheinen von selbst (eingebaute Liste, Mozilla-Anbieterdatenbank,
  Konfiguration des Anbieters, MX-Eintrag, sonst gängige Rechnernamen; Klartext-Server werden nie genommen). Vor dem Speichern wird die
  Anmeldung an Eingangs- und Ausgangsserver geprüft. Ins Netz geht dabei nur die Domain, nie die Adresse. In den Konten-Schaltern gibt es
  „Prüfen“ und „Entfernen“ je Konto.
- **Verfassen:** Cc und Bcc, Anhänge (Knopf oder hineinziehen, bis 25 MB), Adress-Vorschläge aus bisherigen Absendern, „Allen antworten“,
  Absenderwahl mit passender Signatur, Warnung bei vergessenem Anhang oder fehlendem Betreff. Antworten tragen In-Reply-To und References,
  damit sie beim Empfänger im richtigen Gespräch landen. Bei Konten, die Gesendetes nicht selbst ablegen, kommt eine Kopie in den Gesendet-Ordner.
- **Signatur pro Konto** (Knopf „✍ Signaturen“), steht über dem Zitat.
- **HTML-Mails lesbarer:** Links erscheinen als klickbarer Text ohne die lange Adresse dahinter, Logos und Banner stehen nicht mehr als Anhänge in der Liste.
- **Stabil:** Hintergrund-Threads räumen ihre Datenbankverbindungen immer auf; die Oberfläche lässt nie eine Transaktion offen („database is locked“ ist weg).

## Davor (Version 0.10)

- **Kalender & Planer im Netzplan-Stil,** im selben Fenster: Wochenplan mit Tageszonen (Termin auf einen anderen Tag ziehen), Projektplan mit
  Offen / In Arbeit / Fertig (Karte ziehen, blauen Ring auf eine andere Karte ziehen = „erst, dann"), laufende Punkte, Zoom.
- **Standardprogramm:** übernimmt `mailto:`-Links und Kalenderdateien (.ics); die Desktop-Datei liegt in `vdmail/assets/`.
- **Todespost:** Bei neuer Post im Posteingang sagt eine Gruftstimme „Sie haben visuelle Todespost“. Rechnungen und Absagen bleiben nach einfachen Wortregeln stumm (grob; Wörter wie „Gespräch“, „Einladung“ oder „Vertrag“ machen immer laut), die Ansicht „🔇 Still gestellt“ zeigt, welche Mails stumm blieben und wegen welchen Worts; abschaltbar im Menü der Systemleiste.
- **Systemleiste:** Pinguin mit orangem Punkt bei ungelesener Post. Schließen versteckt nur das Fenster (Abruf und Erinnerungen laufen weiter),
  Beenden über Rechtsklick oder Strg+Q. Ein zweiter Start holt das vorhandene Fenster nach vorn.
  Mit `--tray` (z. B. im Autostart) startet es still in der Leiste.
- **Termineinladungen:** Mails mit Termin zeigen eine Karte mit Zusagen / Vielleicht / Absagen. Zusage trägt den Termin ein (auch nach Google)
  und schickt die Antwort an den Einladenden; Termine ohne Rückfrage lassen sich direkt „In den Kalender“ legen.
- **Google-Kalender-Abgleich** in beide Richtungen (alle 5 Minuten, nach Änderungen und per Knopf). Verbinden unter den Konto-Schaltern mit
  „📅 Kalender verbinden“. Zu Google gehen nur hier geänderte Felder, Einladungen werden nie verschickt. Zeitraum: 90 Tage zurück bis 400 Tage voraus.
- **Kalender** (Strg+T): Monatsansicht mit Terminen im Tag, „📅 Termin" legt aus der geöffneten Mail einen Termin an (Datum und Uhrzeit
  werden erkannt, Einladungen `.ics` übernommen), Erinnerungen als Systemmeldung, solange das Programm läuft. Termine bleiben lokal.
- **Ältere Mails** werden nach jedem Abruf in kleinen Stücken rückwärts nachgeladen (ohne Spam, Papierkorb, „Alle Nachrichten").
- **Konten-Schalter:** pro Konto „in Alle Konten zeigen" und „KI darf lesen".
- **Gemeinsamer Posteingang:** Mit mehreren Konten ist „Alle Konten“ die Startansicht: Posteingang, Ungelesen, Markiert und Gesendet über
  alle Konten, jede Mail mit Konto-Etikett. Die Suche läuft dann über alle Konten. Antworten gehen vom Konto, das die Mail bekam.
- **Bilder auf Wunsch:** Knopf „🖼 Mit Bildern" lädt die Bilder dieser einen Mail (aus der Mail selbst oder einmalig aus dem Netz, nie aus
  dem Heimnetz), das HTML wird vorher bereinigt (keine Skripte, Formulare, fremden Stile). Winzige Tracking-Pixel bleiben blockiert.
  „Absender vertrauen" zeigt Bilder dieses Absenders künftig automatisch.
- **Hell oder dunkel:** Knopf „☀ Hell / 🌙 Dunkel" schaltet Mails mit Bildern um; dunkel kehrt die Farben der Mail um (Farbton bleibt), die Wahl bleibt gespeichert.
- **Anhänge speichern:** Anklicken, das Programm holt die Mail bei Bedarf vom Server und fragt, wohin die Datei soll.
- **STARTTLS:** IMAP auf Port 143 und SMTP auf 587 werden erst verschlüsselt, dann wird angemeldet. Unverschlüsselt meldet sich nie etwas an.
- **Startbild** mit Pinguin und Fortschrittsbalken, eigenes Symbol (Tux mit Papierflieger).

- **Drei Spalten:** Ordner mit ungelesenen Mails, Liste mit Vorschau, Leser. Death-Look in Blau und Orange.
- **Suche beim Tippen** über alle Ordner (Strg+K): Wörter, Absender, Rechnungsnummern, mit Vorsilben, Treffer mit Fundstelle. Offline.
- **Lesen ohne Browser:** HTML-Mails werden zu sauberem Text mit Links. Skripte, Stile und Bilder werden nie geladen. Tracking-Pixel
  werden erkannt und gemeldet (🛡), geladen wird nichts. Links öffnen erst nach einer Rückfrage mit der echten Adresse.
- **KI-Tagesübersicht:** fasst den Tag zusammen (wichtig heute, kann warten). Läuft über dein **Claude-Code-Abo** oder lokal über **Ollama**,
  nie über einen API-Schlüssel. Ohne KI gibt es eine einfache Übersicht aus den Zahlen.
- **Konten per IMAP und SMTP** (GMX, web.de, iCloud, Outlook oder eigener Server), das Kennwort liegt im **Schlüsselbund** des Systems
  (`secret-tool`), nie in einer Datei. Abruf im Hintergrund alle 2 Minuten und mit Strg+R.
- **Mit Google anmelden** (OAuth 2.0 mit PKCE, ohne App-Kennwort): Der Browser öffnet die Google-Seite, die Antwort kommt an eine Adresse
  auf `127.0.0.1` zurück. Das Programm sieht nie dein Google-Kennwort, nur ein Erneuerungs-Token (Schlüsselbund) und kurzlebige
  Zugriffs-Token für IMAP und SMTP (XOAUTH2). Dafür braucht es **einmal einen eigenen OAuth-Client** (Typ „Desktop-App") aus deinem
  Google-Cloud-Projekt; Client-ID und Geheimnis trägt man im Dialog ein, sie landen im Schlüsselbund. Bei einer privaten App im Status
  „Testen" läuft das Token nach 7 Tagen ab; eine interne Workspace-App oder eine veröffentlichte App hat dieses Limit nicht.
- **Konten aus Thunderbird übernehmen:** liest Server, Ports und Verschlüsselung aus `prefs.js` und, bei Konten mit Kennwort, die dort
  gespeicherten Kennwörter über NSS (auf einer Kopie, nur ohne Hauptkennwort; Thunderbird bleibt unverändert). Der Google-Zugang von
  Thunderbird wird bewusst **nicht** benutzt, denn er gehört Thunderbirds eigenem OAuth-Client.
- **Antworten und Senden** über SMTP, mit Schutz vor Einschleusung in Kopfzeilen.

## Starten

```bash
python3 -m vdmail --demo     # Beispielpostfach mit erfundenen Mails
python3 -m vdmail            # echtes Konto (beim ersten Mal „Konto hinzufügen“)
```

Benötigt: `python-pyqt6`, `libsecret` (für `secret-tool`), optional `claude` (Claude Code) oder `ollama`.

## Updates

Beim Start fragt das Programm bei GitHub nach dem neuesten Release (abschaltbar im Menü der Systemleiste, dort auch „Nach Updates suchen“). Eingespielt wird erst nach deiner Zustimmung, danach startet es neu.

- **Git-Ordner:** holt das Release-Tag und übernimmt es nur vorwärts; bei eigenen Änderungen passiert nichts.
- **Entpacktes Paket** (`VisualDeathMail-Linux.tar.gz` aus dem Release): Prüfsumme vergleichen, Programmordner ersetzen. Die Prüfsumme schützt vor kaputten Downloads, nicht vor einem übernommenen GitHub-Konto.

## Tests

```bash
python3 -m unittest discover -s tests
```

## Noch nicht gebaut

- Anmeldung mit Microsoft über OAuth
- Ein Posteingang für Teams, Telegram und Slack
- Kalender-Abgleich mit Google/CalDAV, Serientermine, Personenansicht
- Entwürfe, Unterordner, Konversationen, Anhänge beim Schreiben
- Ende-zu-Ende-Verschlüsselung (PGP, S/MIME)
- Antwortentwürfe und Spam-Vorschläge durch die KI

Die erfundenen Absender und Inhalte im Beispielpostfach sind nicht echt.

## Lizenz

MIT, siehe `LICENSE`. Eingebundene Bibliotheken (u. a. PyQt6, GPL) stehen unter ihren eigenen Lizenzen.
