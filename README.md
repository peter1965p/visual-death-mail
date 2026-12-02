# Visual Death Mail

Der Mail-Client der Visual-Death-Familie. **Nativ in Qt, kein Web, keine Browser-Engine.** Alle Mails liegen lokal in einer SQLite-Datenbank,
die Volltextsuche (FTS5) braucht kein Netz und antwortet in Millisekunden.

![Posteingang mit Leser](docs/mail.png)

## Was es heute kann (Version 0.1)

- **Drei Spalten:** Ordner mit ungelesenen Mails, Liste mit Vorschau, Leser. Death-Look in Blau und Orange.
- **Suche beim Tippen** über alle Ordner (Strg+K): Wörter, Absender, Rechnungsnummern, mit Vorsilben, Treffer mit Fundstelle. Offline.
- **Lesen ohne Browser:** HTML-Mails werden zu sauberem Text mit Links. Skripte, Stile und Bilder werden nie geladen. Tracking-Pixel
  werden erkannt und gemeldet (🛡), geladen wird nichts. Links öffnen erst nach einer Rückfrage mit der echten Adresse.
- **KI-Tagesübersicht:** fasst den Tag zusammen (wichtig heute, kann warten). Läuft über dein **Claude-Code-Abo** oder lokal über **Ollama**,
  nie über einen API-Schlüssel. Ohne KI gibt es eine einfache Übersicht aus den Zahlen.
- **Konten per IMAP und SMTP** (Gmail, GMX, web.de, iCloud, Outlook oder eigener Server), das Kennwort liegt im **Schlüsselbund** des Systems
  (`secret-tool`), nie in einer Datei. Abruf im Hintergrund alle 2 Minuten und mit Strg+R.
- **Antworten und Senden** über SMTP, mit Schutz vor Einschleusung in Kopfzeilen.

## Starten

```bash
python3 -m vdmail --demo     # Beispielpostfach mit erfundenen Mails
python3 -m vdmail            # echtes Konto (beim ersten Mal „Konto hinzufügen“)
```

Benötigt: `python-pyqt6`, `libsecret` (für `secret-tool`), optional `claude` (Claude Code) oder `ollama`.

## Tests

```bash
python3 -m unittest discover -s tests
```

## Noch nicht gebaut

- Anmeldung mit Google und Microsoft über OAuth (bisher App-Kennwort)
- Ein Posteingang für Teams, Telegram und Slack
- Kalender, Termine aus Mails, Personenansicht
- Anhänge speichern und Entwürfe, Unterordner, Konversationen
- Ende-zu-Ende-Verschlüsselung (PGP, S/MIME)
- Antwortentwürfe und Spam-Vorschläge durch die KI

Die erfundenen Absender und Inhalte im Beispielpostfach sind nicht echt.
