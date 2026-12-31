# RatioLab

RatioLab è un’app gratuita e open source per la progettazione parametrica di ingranaggi e riduttori.
Cambia il numero di denti, osserva il moto in 3D ed esporta i pezzi per il CAD o la stampa 3D.

**[Apri nel browser](https://ratiolab.dev/app/)** · [Installa l’app desktop](#scarica-e-installa) · [Prova la coppia 20/60](#la-tua-prima-coppia-di-ingranaggi) · [Manuale in inglese](docs/user-guide.md)

<picture>
  <source media="(prefers-reduced-motion: reduce)" srcset="assets/screenshots/ratiolab-banner.png">
  <img src="assets/screenshots/ratiolab-banner.gif" alt="Riduttore epicicloidale 4:1 in RatioLab: 20 giri/min in ingresso, 5 giri/min in uscita. Nell’animazione i comandi del moto sono sotto i risultati.">
</picture>

[Guarda il planetario in movimento (GIF)](assets/screenshots/ratiolab-banner.gif?raw=true)

[English](README.md) · Italiano · [Español](docs/readme/es.md) · [Français](docs/readme/fr.md) · [Deutsch](docs/readme/de.md) · [Português (Portugal)](docs/readme/pt.md) · [Русский](docs/readme/ru.md) · [简体中文](docs/readme/zh-CN.md) · [தமிழ்](docs/readme/ta.md)

Scegli **Language → Italiano** per passare all’italiano. Il menu **Lingua** offre nove lingue.
L’app desktop e il browser ricordano la scelta separatamente dai progetti.

Questa pagina descrive i sorgenti attuali, compresi i nuovi strumenti desktop. La versione online può differire. Consulta le [novità](CHANGELOG.md).
La versione desktop **0.2.7** salva i nuovi progetti in formato `.rtlb` per impostazione predefinita. I progetti JSON esistenti mantengono il proprio formato al salvataggio.

## La tua prima coppia di ingranaggi

A che velocità gira una ruota da 60 denti azionata da un pignone da 20?

1. Scarica il [progetto 20/60](examples/tools-01-base.config.json). Su GitHub scegli **Download raw file**.
   In RatioLab scegli **File → Apri progetto…** e seleziona il file `.json` salvato.
   Se parti da zero, scegli **Riduttore ad assi paralleli** e **Denti dritti** nel catalogo, poi **Usa modello**.
2. In **Dimensioni** controlla la coppia a dentatura esterna: pignone da 20 denti, ruota da 60, modulo **2 mm**.
   In **Geometria avanzata dei denti** lascia l’aumento dell’interasse a **0 mm**.
   Per impostare **1.500 giri/min** sul pignone, digita `1500` nel campo della velocità e premi Invio.
3. Premi **Avvia**, poi **Pausa**. Trascina il cursore della fase per seguire i denti mentre ingranano.
   [Vedi la schermata completa](assets/screenshots/workspace.png).

Ogni tre giri del pignone la ruota ne compie uno: la **riduzione è 3:1**. Il rapporto tra velocità
di ingresso e di uscita è **−3:1**. Il segno meno indica che le ruote girano in versi opposti.
Verifica l’uscita di **−500 giri/min** e l’interasse di **80 mm**: `2 × (20 + 60) / 2`.

Prova con **750 giri/min** in ingresso. L’uscita passa a **−250 giri/min**; rapporto e interasse restano invariati.
Confronta i risultati con **Annulla** e **Ripeti**, poi salva una copia con **File → Salva con nome...**.
Per [scambiare progetti modificabili con il browser](docs/web-app.md#use-the-workspace), usa l’estensione `.json` nel nome del file.

## Scegli la trasmissione

Consulta la [tabella delle 15 famiglie di meccanismi](docs/user-guide.md#active-catalog) o fai clic sulla miniatura del modello in RatioLab per aprire il catalogo illustrato.

| Obiettivo | Modelli da cui partire |
|---|---|
| Disegnare una singola ruota | A denti dritti, elicoidale o [a doppia elica](docs/technical/variants.md#double-helical-joined-and-separated), con le due eliche unite o separate. |
| Collegare due alberi paralleli | [Riduttore ad assi paralleli](docs/technical/parallel.md) o [a dentatura interna](docs/technical/fixed-internal-root.md). |
| Mantenere ingresso e uscita sullo stesso asse | Riduttore [epicicloidale](docs/technical/variants.md#planetary-paired-internal-contact), [Wolfrom / 3K](docs/technical/wolfrom.md), [cicloidale](docs/tutorials/cycloidal-drive-generator.md) o [armonico](docs/technical/strain-wave.md). |
| Trasmettere il moto tra assi concorrenti o sghembi | Coppia [conica](docs/technical/bevel-pair.md), [ipoide](docs/technical/hypoid.md) o [di ingranaggi frontali](docs/technical/face-gears.md), oppure [vite senza fine e ruota](docs/technical/worm.md). |
| Ripartire il moto o azionare una slitta | [Differenziale conico](docs/technical/differential.md) o [pignone e cremagliera](docs/technical/rack.md) a corsa limitata. |

**Conosci già il rapporto desiderato?** Nei modelli compatibili a stadio singolo, apri [Trova combinazioni…](docs/user-guide.md#find-geometric-combinations)
sotto il selettore del modello. La ricerca rapida confronta soluzioni entro i limiti d’ingombro. In quella avanzata
imposti intervalli e passi. Prima di applicare una proposta verifica se la ricerca è completa.

**Ti serve un altro stadio?** Scegli **Aggiungi stadio** nel catalogo. Con [Gestisci stadi](docs/user-guide.md#combine-stages)
puoi disporre fino a quattro stadi compatibili. Passa dai risultati del singolo stadio a quelli dell’assieme.

## Esamina il progetto sul desktop

Usa **Opzioni di visualizzazione** per sezioni e viste esplose. Apri **Strumenti** per i controlli disponibili sul modello.

| Strumento | Come usarlo |
|---|---|
| [Componenti e misura](docs/user-guide.md#components-and-surface-measurements) | Isola un pezzo, misura la distanza fra due superfici o verifica gli 80 mm fra i centri dei fori. Prepara la [scheda di controllo](docs/component-sheets.md) del pezzo. |
| [Interferenze](docs/user-guide.md#check-interference) | Esamina due pezzi nella posizione campionata in cui si avvicinano di più. |
| [Metrologia](docs/user-guide.md#theoretical-gear-metrology) | Calcola la quota Wildhaber su più denti o la misura sui rulli. Leggi i margini di contatto teorici e verifica sul pezzo l’accesso assiale dello strumento. |
| [Gioco operativo](docs/user-guide.md#solve-working-backlash) | Prima di applicare la modifica, confronta l’interasse e il **Ricoprimento utile** nelle colonne **Attuale** e **Proposta**. |
| [Distinta componenti](docs/user-guide.md#bill-of-materials) | Verifica le quantità e le misure indicate per cuscinetti e viti. Individua i collegamenti da definire in CAD. |
| [Rapporto di calcolo](docs/user-guide.md#calculation-report-and-model-notes) | Verifica velocità, coppie e quote della dentatura con le [equazioni di riferimento](docs/technical/calculations.md). |
| [Note del modello](docs/user-guide.md#calculation-report-and-model-notes) | Leggi le ipotesi di calcolo, gli avvisi sulla geometria e i requisiti di montaggio. |

I capitoli del rapporto sono nella lingua scelta. **Testo integrale**, **Copia tutto** e **Salva TXT**
restituiscono il rapporto di calcolo originale completo in inglese.

**Prima di costruire i pezzi:** RatioLab descrive geometrie nominali e moto ideale. Le misure sulle superfici
dipendono dal campionamento e tra due posizioni può sfuggire una collisione. Le cifre visualizzate non fissano
le tolleranze di lavorazione. Consulta i [limiti del modello](docs/user-guide.md#accuracy-and-limitations) e verifica accoppiamenti, fissaggi, resistenza e durata.

## Esporta e prosegui in CAD

[Esporta](docs/user-guide.md#save-load-and-export) l’assieme o i pezzi selezionati come solidi **STEP**, mesh **STL**
o profili **SVG/DXF**, anche senza un CAD. Il pacchetto completo include progetto, distinta e calcoli.

Sul desktop puoi lavorare offline o inviare il modello a [SolidCraft](docs/user-guide.md#create-in-solidcraft) o ad
[Autodesk Fusion](docs/fusion360.md). Il modulo incluso per Fusion riceve solidi STEP e parametri.
Completa i vincoli dell’assieme in CAD. Con il [server MCP locale](docs/mcp.md) incluso, un agente può
modificare i progetti ed esportare file senza aprire l’app.

L’[app web](docs/web-app.md) esegue i calcoli nel browser con WebAssembly, Web Workers e WebGL.
Conserva i file JSON scaricati: se cancelli i dati del sito puoi perdere le bozze. Collegamenti CAD
nativi e aggiornamenti dell’app sono funzioni desktop. Il server MCP si avvia fuori dal browser.

## Scarica e installa

La **versione desktop 0.2.7** include Python, GTK, le librerie necessarie, nove lingue e i caratteri per cinese e tamil.

| Il tuo computer | Download | Installazione |
|---|---|---|
| Windows 11, Intel/AMD a 64 bit | [Setup Windows](https://github.com/NoOneExceptEnderk/RatioLab/releases/download/v0.2.7/RatioLab-0.2.7-windows-x86_64-setup.exe) | Apri il file scaricato; al termine avvia RatioLab dal menu Start. |
| macOS 15+, Apple Silicon (M1 o successivi) | [DMG Apple Silicon](https://github.com/NoOneExceptEnderk/RatioLab/releases/download/v0.2.7/RatioLab-0.2.7-macos-arm64.dmg) | Apri il DMG e trascina RatioLab in Applicazioni. |
| macOS 15+, Intel | [DMG Intel](https://github.com/NoOneExceptEnderk/RatioLab/releases/download/v0.2.7/RatioLab-0.2.7-macos-x86_64.dmg) | Apri il DMG e trascina RatioLab in Applicazioni. |
| Ubuntu 24.04+ / Linux compatibile, x86-64 | [Pacchetto Debian/Ubuntu](https://github.com/NoOneExceptEnderk/RatioLab/releases/download/v0.2.7/ratiolab_0.2.7_amd64.deb) · [Installer per altri Linux](https://github.com/NoOneExceptEnderk/RatioLab/releases/download/v0.2.7/RatioLab-0.2.7-linux-x86_64.run) | Apri il `.deb` con il gestore software; per il `.run` segui la guida. |

Linux richiede glibc 2.39 o successiva. Serve un driver grafico compatibile.
L’installer Windows non ha ancora una firma del produttore; l’app macOS ha
firma ad-hoc e non è notarizzata da Apple. Il sistema può mostrare un avviso o bloccare l’avvio.

[Guida all’installazione e alla disinstallazione](docs/installation.md) · [Tutti i file e i checksum](https://github.com/NoOneExceptEnderk/RatioLab/releases/tag/v0.2.7) · [Changelog](CHANGELOG.md)

## Documentazione

- **Progetti guidati:** [Riduttore epicicloidale](docs/tutorials/planetary-gear-generator.md) · [Riduttore cicloidale](docs/tutorials/cycloidal-drive-generator.md) · [Altri esempi](examples/) · [Esercizi illustrati sugli strumenti per desktop 0.2.2](docs/tutorials/tools.md)
- **Area di lavoro:** [Indice delle guide](docs/README.md) · [Impostazioni e temi](docs/preferences.md) · [Tastiera e mouse](docs/keyboard-shortcuts.md)
- **Riferimenti tecnici in inglese:** [Collegamenti in ingresso e in uscita](docs/technical/io-models.md) · [Lavorazioni in testa al dente](docs/tooth-tips.md) · [Motore Rust e precisione numerica](docs/technical/rust-kernel.md)

## Comunità

Visita il [sito](https://ratiolab.dev) o condividi un progetto su [Discord](https://discord.gg/G8NVHNg6J). Per [segnalare un problema](https://github.com/NoOneExceptEnderk/RatioLab/issues), indica versione, sistema operativo e passaggi per riprodurlo.
Allega un esempio se puoi. Per le traduzioni poco chiare indica la lingua e allega una schermata.

[Contribuisci con esempi, documentazione, traduzioni o codice](CONTRIBUTING.md) · [Guida allo sviluppo](docs/development.md) · [Sorgenti](src/) · [Test](tests/) · [Documentazione](docs/)

[![Sostieni RatioLab su Ko-fi](https://ko-fi.com/img/githubbutton_sm.svg)](https://ko-fi.com/X0M22AB2SK)

## Licenza

Copyright © 2026 **NoOneExceptEnderk**. Licenza [GNU GPL, solo versione 3](LICENSE) (`GPL-3.0-only`).
Vedi [COPYRIGHT](COPYRIGHT) per attribuzioni e avvisi. Le dipendenze mantengono le proprie licenze.
