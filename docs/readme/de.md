# RatioLab

RatioLab ist eine kostenlose, quelloffene Anwendung für die parametrische Konstruktion von Zahnrädern und Getrieben.
Ändere die Zähnezahl, verfolge die Bewegung der Zahnräder in 3D und exportiere die Bauteile für CAD oder den 3D-Druck.

**[Im Browser öffnen](https://ratiolab.dev/app/)** · [Desktop-App installieren](#download-and-install) · [Beispiel 20/60 ausprobieren](#your-first-gear-pair) · [Benutzerhandbuch (Englisch)](../user-guide.md)

<picture>
  <source media="(prefers-reduced-motion: reduce)" srcset="../../assets/screenshots/ratiolab-banner.png">
  <img src="../../assets/screenshots/ratiolab-banner.gif" alt="Planetengetriebe mit 4:1-Untersetzung in RatioLab: 20 U/min am Antrieb, 5 U/min am Abtrieb. Die Animation zeigt die Bedienelemente für die Bewegung unterhalb der Ergebnisse.">
</picture>

[Planetengetriebe in Bewegung ansehen (GIF)](../../assets/screenshots/ratiolab-banner.gif?raw=true)

[English](../../README.md) · [Italiano](../../README.it.md) · [Español](es.md) · [Français](fr.md) · Deutsch · [Português (Portugal)](pt.md) · [Русский](ru.md) · [简体中文](zh-CN.md) · [தமிழ்](ta.md)

Mit **Language → Deutsch** stellst du die Oberfläche auf Deutsch um. Im Menü **Sprache** stehen neun Sprachen zur Wahl.
Desktop-App und Browser speichern die Einstellung jeweils unabhängig von deinen Projekten.

Diese Seite beschreibt den aktuellen Quellcode einschließlich der neuen Desktop-Werkzeuge. Die Onlineversion kann davon abweichen. Hier findest du die [Änderungen](../../CHANGELOG.md).
Die stabile Desktop-Version **0.2.6** speichert Projekte als JSON. Wenn du die Desktop-App aus dem aktuellen Quellcode erstellst, ist `.rtlb` das Standardformat für neue Projekte.

<a id="your-first-gear-pair"></a>

## Dein erstes Zahnradpaar

Ein Ritzel mit 20 Zähnen treibt ein Rad mit 60 Zähnen an. Wie schnell dreht sich das Rad?

1. Lade das [Beispielprojekt 20/60](../../examples/tools-01-base.config.json) auf GitHub mit **Download raw file** herunter.
   Wähle in RatioLab **Datei → Projekt öffnen…** und öffne die gespeicherte `.json`-Datei.
   Wenn du das Modell selbst anlegen möchtest, wähle im Katalog **Parallelwellengetriebe** und **Geradverzahnt**, dann **Modell verwenden**.
2. Stelle unter **Maße** die Werte für das außenverzahnte Stirnradpaar ein: 20 Zähne am Ritzel, 60 Zähne am Rad und Modul **2 mm**.
   Lass unter **Erweiterte Zahngeometrie** die Erhöhung des Achsabstands bei **0 mm**.
   Für **1 500 U/min** am Ritzel gib `1500` in das Feld für die Antriebsdrehzahl ein und drücke die Eingabetaste.
3. Klicke auf **Starten** und dann auf **Pause**. Bewege den Phasenregler und beobachte, wie die Zähne ineinandergreifen.
   [Bildschirmfoto des gesamten Arbeitsbereichs ansehen](../../assets/screenshots/workspace.png).

Bei drei Umdrehungen des Ritzels dreht sich das Rad einmal. Das entspricht einer **Untersetzung von 3:1**.
Das Verhältnis der Antriebsdrehzahl zur Abtriebsdrehzahl beträgt **−3:1**. Das Minuszeichen zeigt an, dass sich die Räder in entgegengesetzte Richtungen drehen.
Die Abtriebsdrehzahl beträgt **−500 U/min**. Der Achsabstand ergibt sich aus `2 × (20 + 60) / 2` und beträgt **80 mm**.

Stelle die Antriebsdrehzahl auf **750 U/min**. Das Rad dreht sich jetzt mit **−250 U/min**. Übersetzung und Achsabstand bleiben gleich.
Vergleiche die Ergebnisse mit **Rückgängig** und **Wiederholen**. Speichere dann mit **Datei → Speichern unter…** eine Kopie.
Verwende die Dateiendung `.json`, um [bearbeitbare Projekte mit der Browser-App auszutauschen](../web-app.md#use-the-workspace).

## Das passende Getriebe wählen

Sieh dir die [Übersicht der 15 Modellfamilien](../user-guide.md#active-catalog) an oder klicke in RatioLab auf das Vorschaubild des Modells, um den bebilderten Katalog zu öffnen.

| Aufgabe | Geeignete Modelle |
|---|---|
| Einzelnes Zahnrad entwerfen | Stirnrad mit Gerad-, Schräg- oder [Doppelschrägverzahnung](../technical/variants.md#double-helical-joined-and-separated). Bei der Doppelschrägverzahnung treffen die beiden Hälften direkt aufeinander oder sind durch eine Mittelnut getrennt. |
| Parallele Wellen verbinden | [Parallelwellengetriebe](../technical/parallel.md) oder [Ritzel und innenverzahntes Hohlrad](../technical/fixed-internal-root.md). |
| Antrieb und Abtrieb auf derselben Achse anordnen | [Planetengetriebe](../technical/variants.md#planetary-paired-internal-contact), [Wolfrom-Getriebe (3K)](../technical/wolfrom.md), [Zykloidgetriebe](../tutorials/cycloidal-drive-generator.md) oder [Wellgetriebe](../technical/strain-wave.md). |
| Wellen mit sich schneidenden oder windschiefen Achsen verbinden | [Kegelradpaar](../technical/bevel-pair.md), [Hypoidradpaar](../technical/hypoid.md), [Kronenradpaar](../technical/face-gears.md) oder [Schnecke und Schneckenrad](../technical/worm.md). |
| Drehbewegung aufteilen oder einen Schlitten antreiben | [Kegelraddifferenzial](../technical/differential.md) oder [Ritzel und Zahnstange](../technical/rack.md) mit begrenztem Verfahrweg. |

**Steht die gewünschte Übersetzung schon fest?** Bei unterstützten einstufigen Modellen kannst du direkt unter der Modellauswahl [Kombinationen finden…](../user-guide.md#find-geometric-combinations) aufrufen.
Die **Schnellsuche** vergleicht Entwürfe innerhalb der vorgegebenen Bauraumgrenzen. Im Modus **Erweiterte Suche** legst du Wertebereiche und Schrittweiten fest.
Prüfe, ob die Suche vollständig abgeschlossen ist, bevor du einen Vorschlag übernimmst.

**Brauchst du eine weitere Stufe?** Wähle im Katalog **Stufe hinzufügen**. Mit [Stufen verwalten](../user-guide.md#combine-stages)
ordnest du bis zu vier kompatible Getriebestufen an. Wechsle zwischen den Ergebnissen der einzelnen Stufen und den Gesamtwerten der Baugruppe.

## Entwurf in der Desktop-App prüfen

Unter **Anzeigeoptionen** findest du Schnitt- und Explosionsansichten. Öffne **Werkzeuge**, um die für dein Modell verfügbaren Prüfungen aufzurufen.

| Werkzeug | Was du prüfen kannst |
|---|---|
| [Komponenten / Messen…](../user-guide.md#components-and-surface-measurements) | Isoliere ein Bauteil, miss den Abstand zwischen zwei Oberflächen oder prüfe die 80 mm zwischen den Bohrungsmitten. Erstelle ein [Prüfblatt](../component-sheets.md) für das Bauteil. |
| [Kollisionen prüfen…](../user-guide.md#check-interference) | Betrachte das Bauteilpaar in der geprüften Stellung mit dem kleinsten Abstand. |
| [Zahnradmesstechnik…](../user-guide.md#theoretical-gear-metrology) | Berechne die Zahnweite nach Wildhaber über mehrere Zähne oder das Maß über Rollen. Prüfe die theoretischen Abstände der Berührpunkte zu den Grenzen der nutzbaren Evolvente. Kontrolliere am Bauteil, ob sich das Messgerät axial ansetzen lässt. |
| [Betriebsflankenspiel berechnen…](../user-guide.md#solve-working-backlash) | Ermittle den Achsabstand für das gewünschte Flankenspiel. Vergleiche in den Spalten **Aktuell** und **Vorschlag** die Werte für Achsabstand und **Nutzbare Überdeckung**, bevor du die Änderung übernimmst. |
| [Stückliste](../user-guide.md#bill-of-materials) | Prüfe Stückzahlen und Abmessungen der angegebenen Lager und Befestigungselemente. Sieh nach, welche Verbindungen du noch im CAD-System auslegen musst. |
| [Berechnungsbericht](../user-guide.md#calculation-report-and-model-notes) | Überprüfe Drehzahlen, Drehmomente und Verzahnungsmaße anhand der [Berechnungsgleichungen](../technical/calculations.md). |
| [Modellhinweise](../user-guide.md#calculation-report-and-model-notes) | Lies die Berechnungsannahmen, die Warnungen zur Geometrie und die Montageanforderungen für deinen Entwurf. |

Die Berichtsansicht zeigt die Kapitel in der gewählten Sprache. **Volltext** zeigt den vollständigen Berechnungsbericht im englischen Original.
Auch **Alles kopieren** und **TXT speichern** übernehmen stets den gesamten englischen Bericht.

**Vor der Fertigung:** RatioLab modelliert die Nenngeometrie und den idealen Bewegungsablauf. Oberflächenmessungen beruhen auf abgetasteten Geometriedaten.
Zwischen zwei geprüften Stellungen können Kollisionen unentdeckt bleiben. Beim Wellgetriebe ist die Verformung vorgegeben.
Aus der Zahl der angezeigten Nachkommastellen lassen sich keine Fertigungstoleranzen ableiten.
Beachte die [Grenzen des Modells](../user-guide.md#accuracy-and-limitations). Prüfe Passungen, Passfedernuten und die Sicherung der Bauteile.
Weise Festigkeit und Lebensdauer für die vorgesehenen Betriebsbedingungen gesondert nach.

## Export und CAD-Anbindung

Du kannst die Baugruppe oder ausgewählte Bauteile auch ohne CAD-Programm [exportieren](../user-guide.md#save-load-and-export):
als **STEP**-Volumenkörper, **STL**-Netze oder **SVG/DXF**-Profile. Das Komplettpaket enthält auch das Projekt, die Stücklisten und die Berechnungen.

In der Desktop-App kannst du offline arbeiten oder Modelle an [SolidCraft](../user-guide.md#create-in-solidcraft) oder [Autodesk Fusion](../fusion360.md) senden.
Das mitgelieferte Fusion-Add-in übernimmt STEP-Volumenkörper und Parameter. Lege die noch fehlenden Abhängigkeiten zwischen den Bauteilen im CAD-System fest.
Über den mitgelieferten [lokalen MCP-Server](../mcp.md) kann ein Agent Projekte bearbeiten und Dateien exportieren, ohne die App zu öffnen.

Die [Browser-App](../web-app.md) rechnet lokal mit WebAssembly, Web Workers und WebGL.
Bewahre heruntergeladene JSON-Dateien auf. Wenn du die Websitedaten löschst, können Entwürfe verloren gehen.
Native CAD-Anbindungen und Programmaktualisierungen gibt es nur in der Desktop-App. Der MCP-Server läuft unabhängig vom Browser.

<a id="download-and-install"></a>

## Herunterladen und installieren

Die **Desktop-Version 0.2.6** enthält Python, GTK, alle erforderlichen Bibliotheken, neun Oberflächensprachen und Schriftarten für Chinesisch und Tamil.

| Dein Computer | Download | Installation |
|---|---|---|
| Windows 11, Intel/AMD mit 64 Bit | [Windows-Setup](https://github.com/NoOneExceptEnderk/RatioLab/releases/download/v0.2.6/RatioLab-0.2.6-windows-x86_64-setup.exe) | Öffne das Installationsprogramm und starte RatioLab anschließend über das Startmenü. |
| macOS 15+, Apple Silicon (M1 oder neuer) | [DMG für Apple Silicon](https://github.com/NoOneExceptEnderk/RatioLab/releases/download/v0.2.6/RatioLab-0.2.6-macos-arm64.dmg) | Öffne die DMG-Datei und ziehe RatioLab in den Ordner „Programme“. |
| macOS 15+, Intel | [DMG für Intel](https://github.com/NoOneExceptEnderk/RatioLab/releases/download/v0.2.6/RatioLab-0.2.6-macos-x86_64.dmg) | Öffne die DMG-Datei und ziehe RatioLab in den Ordner „Programme“. |
| Ubuntu 24.04+ oder kompatibles Linux, x86-64 | [Paket für Debian/Ubuntu](https://github.com/NoOneExceptEnderk/RatioLab/releases/download/v0.2.6/ratiolab_0.2.6_amd64.deb) · [Alternatives Linux-Installationsprogramm](https://github.com/NoOneExceptEnderk/RatioLab/releases/download/v0.2.6/RatioLab-0.2.6-linux-x86_64.run) | Öffne die `.deb`-Datei mit deiner Softwareverwaltung. Folge für die `.run`-Datei der Installationsanleitung. |

Linux erfordert glibc 2.39 oder neuer. Auf allen Systemen brauchst du einen kompatiblen Grafiktreiber.
Das Windows-Installationsprogramm ist unsigniert. Die macOS-App hat eine Ad-hoc-Signatur und ist nicht von Apple notarisiert.
Dein Betriebssystem kann vor einem unbekannten Herausgeber warnen oder den Start blockieren.

[Installation, Systemanforderungen und Deinstallation](../installation.md) · [Alle Dateien und Prüfsummen der Version 0.2.6](https://github.com/NoOneExceptEnderk/RatioLab/releases/tag/v0.2.6) · [Änderungsprotokoll](../../CHANGELOG.md)

## Dokumentation

Die wichtigsten Anleitungen und technischen Referenzen sind auf Englisch.

- **Schritt für Schritt:** [Planetengetriebe](../tutorials/planetary-gear-generator.md) · [Zykloidgetriebe](../tutorials/cycloidal-drive-generator.md) · [Weitere Beispiele](../../examples/) · [Bebilderte Übungen zu den Werkzeugen der Desktop-Version 0.2.2](../tutorials/tools.md)
- **Arbeitsbereich:** [Dokumentationsübersicht](../README.md) · [Einstellungen und Farbschemata](../preferences.md) · [Tastatur und Maus](../keyboard-shortcuts.md)
- **Technische Grundlagen:** [Anschlüsse für Antrieb und Abtrieb](../technical/io-models.md) · [Bearbeitung der Zahnköpfe](../tooth-tips.md) · [Rust-Rechenkern und numerische Genauigkeit](../technical/rust-kernel.md)

## Austausch und Mitarbeit

Besuche die [Website](https://ratiolab.dev) oder teile einen Entwurf auf [Discord](https://discord.gg/G8NVHNg6J).
Wenn du [ein Problem meldest](https://github.com/NoOneExceptEnderk/RatioLab/issues), gib deine RatioLab-Version und dein Betriebssystem an.
Beschreibe die Schritte, mit denen sich das Problem reproduzieren lässt, und füge möglichst ein Beispielprojekt bei.
Bei unklaren Übersetzungen nenne die Sprache und füge ein Bildschirmfoto bei.

[Beispiele, Dokumentation, Übersetzungen oder Code beitragen](../../CONTRIBUTING.md) · [Aus dem Quellcode erstellen](../development.md) · [Quellcode](../../src/) · [Tests](../../tests/) · [Dokumentation](../)

[![RatioLab auf Ko-fi unterstützen](https://ko-fi.com/img/githubbutton_sm.svg)](https://ko-fi.com/X0M22AB2SK)

## Lizenz

Copyright © 2026 **NoOneExceptEnderk**. Lizenziert unter der [GNU GPL, ausschließlich Version 3](../../LICENSE)
(`GPL-3.0-only`). Namensnennungen und Hinweise findest du in [COPYRIGHT](../../COPYRIGHT).
Komponenten von Drittanbietern behalten ihre eigenen Lizenzen.
