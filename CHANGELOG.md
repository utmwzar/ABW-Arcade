# Changelog

Was sich zwischen den Versionen von ABW Arcade geändert hat, die neueste oben.
Installation und Update stehen in der
[README](README.md).

## [1.2.2] – 30.12.2026

Krillion fragt häufiger Allgemeinwissen ab. Die übrigen Spiele, die Datenbank
und die Installer bleiben unverändert.

### Geändert

- **Krillion:** Ein Teil der Fragen zu Fan- und Fachthemen ist durch Fragen zum
  Allgemeinwissen ersetzt, in jedem Fragensatz mindestens eine.

### Behoben

- **Krillion:** Bei einer Frage fehlten richtige Antworten in der Liste.

### Betrieb und Umstieg

- Das Update geht wie bisher: neues Paket entpacken und `sudo ./install.sh`
  oder `install.cmd` starten.
- Die Fragensätze behalten ihre Namen. Wer einen Satz schon gespielt hat, bekommt
  für die neuen Fragen darin keine Wertung im Leaderboard.

## [1.2.1] – 28.12.2026

Die Installer nennen nur noch Adressen und Freigaben, die stimmen. Spiele,
Datenbank und Verhalten der Seite bleiben unverändert.

### Geändert

- Am Ende nennen alle Installer zuerst die Adresse auf dem eigenen Rechner und
  darunter die im lokalen Netz. Die zweite entfällt, wenn die Seite nur auf dem
  eigenen Rechner lauscht, keine Netzadresse bekannt ist oder die Firewall sie
  sperrt.
- `install.sh` findet unter macOS auch Versionen von Python, die neuer sind als
  3.14.

### Behoben

- **macOS:** Blockiert die Firewall alle eingehenden Verbindungen, sagt
  `install.sh` das jetzt und trägt nichts mehr ein. Bisher meldete es eine
  Freigabe, die nicht wirkte, und eine Adresse, die nicht erreichbar war.
- **macOS:** Eine Freigabe in der Firewall meldet `install.sh` erst, wenn sie
  dort wirklich steht.
- **macOS:** Führt die Standardroute in ein VPN, nennt `install.sh` die Adresse
  der Netzwerkkarte statt des Platzhalters `<server-ip>`.
- **Linux:** Ist `ufw` an und der Port nicht freigegeben, sagt `install.sh` das am
  Ende und nennt den Befehl zum Freigeben.
- **Linux:** Gibt es kein systemd, meldet `install.sh` nicht mehr „Fertig!“,
  sondern dass die Seite erst nach dem Start von Hand erreichbar ist.
- **Windows:** `install.cmd` nennt keinen Platzhalter mehr, keine Netzadresse,
  wenn `HOST` in `arcade.conf` eine lokale Adresse ist, und ohne `-AllowPublic`
  keine Adresse aus einem Netzwerk, das als *Öffentlich* eingestuft ist.
- **Windows:** `install.cmd` läuft auch, wenn es aus PowerShell 7 gestartet wird.
  Bisher brach es dort ab, nachdem der Dienst schon angehalten war.
- `run.py check` unterscheidet eine fehlende Datenbank von einem Datenordner, den
  das Konto nicht lesen darf, und nennt einen Port nicht mehr frei, wenn auf
  127.0.0.1 schon ein anderes Programm lauscht.
- Die Startzeile im Log nennt eine Adresse, die auf dem Rechner funktioniert.

### Betrieb und Umstieg

- Das Update geht wie bisher: neues Paket entpacken und `sudo ./install.sh`
  oder `install.cmd` starten. Wer mit 1.2 keine Schwierigkeiten hat, braucht es
  nicht.
- **macOS:** Einträge in der Firewall, die 1.2 angelegt hat, bleiben stehen. Wie
  man sie entfernt, steht in der README unter „Deinstallieren“.

## [1.2] – 28.12.2026

Krillion kommt als weiteres Spiel dazu, und `install.sh` kann die Seite auf den
eigenen Rechner beschränken.

### Neu

- **Krillion**, ein Quiz ohne Zeitdruck: sieben Fragen, und je seltener die
  richtige Antwort, desto mehr Punkte. Allein kommt der Score ins Leaderboard,
  dabei zählt jeder Fragensatz je Account nur beim ersten Mal. Zu zweit wird am
  selben Bildschirm nacheinander geantwortet, ohne Leaderboard. Fragen und
  Antworten liegen in `questions/krillion.txt`. Meer, Figuren und Töne stammen aus
  OpenKrillion (MIT).
- **`install.sh --host ADRESSE`** legt fest, wo die Seite lauscht. Mit
  `--host 127.0.0.1` ist sie nur auf dem eigenen Rechner erreichbar, und die
  Firewall von macOS bleibt unverändert. Ein Update behält die Adresse. Gibt es
  sie auf dem Rechner nicht, bricht das Skript ab, bevor es den Dienst anhält.
- **Einstellungen** für Ton und Farben in Krillion.

### Geändert

- Übersicht, Anmeldeseite und Banner sagen jetzt „Jeder Score wird vom Server
  berechnet.“ Das gilt für alle Spiele, auch für Krillion, wo der Server jede
  Antwort selbst wertet, statt eine Partie nachzurechnen.
- Unter macOS heißt der Dienst jetzt `local.abw-arcade`. Was das für ein Update
  bedeutet, steht unter „Betrieb und Umstieg“.
- Die CI prüft das Update eines Linux-Servers mit dem aktuellen Paket statt mit
  einem älteren Release.

### Behoben

- `install.sh` prüft unter macOS zuverlässiger, ob eine Konto-ID schon vergeben
  ist.
- Steht in `arcade.conf` eine Adresse, die es auf dem Rechner nicht gibt, nennt
  der Dienst jetzt die Adresse als Ursache und nicht mehr den Port.

### Betrieb und Umstieg

- Das Update geht wie bisher: neues Paket entpacken und `sudo ./install.sh`
  oder `install.cmd` starten. Accounts, Scores, Port und eigene WADs bleiben
  erhalten. Die Tabellen für Krillion legt der erste Start an.
- **macOS:** Eine Installation von 1.1.1 muss vorher entfernt werden, weil der
  Dienst dort anders heißt. Die Befehle stehen in `/opt/arcade/README.md`
  unter „Deinstallieren“. Die ersten beiden, für den Dienst und seine
  `.plist`-Datei, genügen: Bleibt `/opt/arcade` stehen, bleiben auch Accounts und
  Scores erhalten.

## [1.1.1] – 08.11.2026

Version 1.1.1 ersetzt die Version 1.1 und enthält alle ihre Neuerungen. Was
mit 1.1 dazugekommen ist, steht im Abschnitt zu 1.1. Neu gegenüber 1.1 sind
eine Testversion ohne Server und überarbeitete Texte. Spiele und Datenbank
bleiben unverändert.

### Neu

- **Testversion als einzelne HTML-Datei.** `werkzeuge/testversion/bauen.py`
  baut die Arcade-Spiele in eine HTML-Datei, die ohne Server per Doppelklick
  im Browser läuft. Jede Partie wird dort mit derselben Engine nachgerechnet
  wie auf dem Server, die Scores bleiben aber im Browser. Schach und DOOM
  fehlen, weil sie den Server brauchen. Die CI baut die Testversion bei jedem
  Lauf mit. Jeder Aufruf von `npx` hat ein Zeitlimit, und der Schritt in der
  CI bricht nach 10 Minuten ab.
- **Gestaltung und Texte** sind in `docs/gestaltung.md` beschrieben: Farben,
  Schrift, Bausteine, Bewegung, gespeicherte Einstellungen und die Begriffe
  der Oberfläche.

### Geändert

- Übersicht und Anmeldeseite nennen keine Zahl der Spiele mehr. Unter dem
  Titel der Übersicht steht „Jeder Score wird vom Server nachgerechnet.“
  Banner und Social-Preview tragen dieselbe Zeile, die Bilder in der README
  zeigen den neuen Stand.
- Übersicht und Schach-Lobby beschreiben Schach als Partie gegen Mitspieler
  oder gegen den Bot.
- Am Ende der Installation nennen die Skripte den Befehl
  `run.py make-admin BENUTZERNAME` in derselben Form wie die README.
- Die README ist sachlicher formuliert und verwendet die Begriffe aus
  `docs/gestaltung.md`.
- Bei einer Installation aus einem git-Klon kopiert `installer/sync.py` die
  Editor-Ordner `.vscode` und `.idea` nicht mehr in den Programmordner.
- CI und Release-Workflow halten dieselben Entwicklungsordner aus den
  Paketen heraus, darunter jetzt auch `werkzeuge/`.
- Die Beispiele für eine Version in README, Bauskript und Issue-Vorlage
  nennen v1.1.1.

### Betrieb und Umstieg von 1.1

- Das Update geht wie bisher: neues Paket entpacken und `sudo ./install.sh`
  oder `install.cmd` starten. Accounts und Scores bleiben erhalten, ebenso
  der Port und eigene WADs.
- Ein Update direkt von 1.0 auf 1.1.1 geht ebenfalls. Was dabei zu beachten
  ist, steht im Abschnitt zu 1.1 unter „Betrieb und Umstieg von v1.0“.
- Nach dem Update steht in `PAKET-INFO` im Programmordner die Zeile
  `Quelle: v1.1.1`.

## [1.1] – 21.10.2026 (zurückgezogen, ersetzt durch 1.1.1)

Neue Oberfläche, neues Schach, Touch-Steuerung, und ABW Arcade läuft jetzt als
Dienst unter Linux, macOS und Windows. Accounts, Scores und der Port bleiben
beim Update erhalten.

### Neu

- **Oberfläche im Stil einer Spielebibliothek.** Der Hub zeigt „Weiterspielen“,
  Kapseln mit Highscore und Platz, Zahlentasten 1–7, offene Schachpartien und
  „Zuletzt gespielt“ mit den eigenen Scores. Dazu kommen eine gemeinsame
  Kopfleiste, deutsche Fehlerseiten und Einstellungen für Bewegung,
  Touch-Steuerung, Schach und den Ton von DOOM.
- **Ergebniskarte am Spielende** mit dem vom Server nachgerechneten Score,
  „Gespeichert · Platz 3 von 9“ und bei einem neuen Highscore
  „Neuer Highscore · Platz 4 → 3“. Schlägt das Speichern fehl, heißt der Knopf
  „Erneut senden“.
- **Pause** mit P, Esc, per Knopf oder von selbst beim Fensterwechsel; ein
  Neustart fragt vorher nach. Wer mitten im Spiel beendet oder neu startet,
  bekommt genau den Score, der in diesem Moment stand.
- **Touch-Steuerung** auf Handy und Tablet: Tetris mit Tippen, Ziehen und
  Wischen, Snake mit Wischen, in Breakout folgt das Paddle dem Finger, 2048 mit
  Wischen, Geometry Dash mit Tippen und Halten. Jede Geste erzeugt dieselben
  Aktionen wie die Tasten; die Leaderboards bleiben fälschungssicher.
- **Effekte im Spielfeld**: Partikel, Blitze und Wackeln. Sie richten sich nach
  der Einstellung für Bewegung und lassen sich ganz abschalten.
- **Schach neu**: festes Brett mit gleitenden Figuren, Ziehen mit Maus oder
  Finger, Bedienung per Tastatur, Nachspielen jeder Partie, eine Ergebniskarte
  mit Elo-Änderung und ein Hinweis in der Lobby, wenn jemand einer selbst
  erstellten Partie beitritt.
- **Installation als Dienst unter macOS** (LaunchDaemon, Port 5050) und
  **Windows** (Windows-Dienst, Firewall-Regel, Start per `install.cmd`).
- **Zwei Pakete mit demselben Inhalt**: `abw-arcade.tar.gz` für Linux und macOS,
  `abw-arcade.zip` für Windows.

### Geändert

- Schriften und Schachfiguren liegen im Projekt; nichts lädt mehr von einem CDN.
- Spielfelder sind auf hochauflösenden Bildschirmen scharf und passen sich der
  Fensterhöhe an. Auf dem Handy ragt nichts mehr über den Rand.
- Die Texte sind einheitlich: Gaming-Begriffe wie Score, Leaderboard und Game
  Over englisch, alles andere deutsch, Schach deutsch.
- `run.py` ist auf allen Systemen der Startpunkt für den Dienst, für
  `run.py check` und für `run.py make-admin`.

### Behoben

- Schach: Zwei gleichzeitige Züge konnten sich überschreiben, der Bot hielt
  beim Rechnen bis zu vier Sekunden die Datenbank gesperrt, und eine Partie
  konnte zweimal gewertet werden.
- Wird dasselbe Spiel zweimal gleichzeitig gesendet, zählt der Score nur
  einmal.
- Schnelle Doppelkurven in Snake und kurzes Tippen in Geometry Dash gehen nicht
  mehr verloren.
- Die Meldung „Kein Zugriff“ erscheint wieder, und die Admin-Seite nennt den
  richtigen Befehl für neue Admins.
- Die Liste der FreeDoom-Mitwirkenden liegt jetzt bei. Der mitgelieferte
  Lizenztext verwies auf sie, sie fehlte aber.

### Betrieb und Umstieg von v1.0

- Das Update unter Linux geht wie bisher: neues Paket entpacken und
  `sudo ./install.sh` starten. Accounts, Scores, eigene WADs und der Port
  bleiben erhalten.
- Ein anderer Port wird als Schalter angegeben: `sudo ./install.sh --port 8080`.
  Die Form `PORT=8080 sudo ./install.sh` aus den Notizen zu v1.0 kam nie im
  Skript an, weil `sudo` Umgebungsvariablen verwirft.
- Port, Threads und Datenordner stehen jetzt in `arcade.conf` und überstehen
  jedes Update.
- Neue Admins werden mit `run.py make-admin BENUTZERNAME` ernannt; die Befehle
  je System stehen in der
  [README](README.md#ersten-admin-ernennen).
  Der bisherige Befehl `flask --app app make-admin` funktioniert weiter.

## [1.0] – 25.08.2026

Erste Veröffentlichung: Tetris, Snake, Breakout, 2048, Geometry Dash, Schach mit
Elo und Bot sowie DOOM. Die Leaderboards sind durch Server-Replay
fälschungssicher. Installation als systemd-Dienst unter Debian und Ubuntu.
