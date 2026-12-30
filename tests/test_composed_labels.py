# SPDX-FileCopyrightText: 2026 NoOneExceptEnderk
# SPDX-License-Identifier: GPL-3.0-only
"""Composed presentation strings and ambiguous catalog entries in both runtimes."""
import json
import os
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import ui_language


FUSION = ('Fusion add-in installed in {arg0}. Stop and restart RatioLabBridge if it was already running. '
          'In Fusion open Utilities > Scripts and Add-Ins > Add-Ins, then run RatioLabBridge.')
UPDATE = ('Update helper stopped: {message0}. Choose Update now to prepare a fresh package. '
          'Log: {arg1} Result: {arg2}')
QUICK = '{value}. i={arg1}; {message2}; {arg3}'


# Keep the abbreviated catalog independent of any future exact UI captions.
MESSAGES = {
    'Shaft {arg0}': 'Albero {arg0}',
    'Shaft {arg0}: {arg1} rpm': 'Albero {arg0}: {arg1} rpm',
    'Shaft bore diametral allowance': 'Gioco diametrale del foro per l’albero',
    'Shaft bearings': 'Cuscinetti dell’albero',
    'Shaft supports': 'Supporti degli alberi',
    'Inputs / outputs: ': 'Ingressi/uscite: ',
    '{arg0} → {arg1} · {arg2} fixed': '{arg0} → {arg1} · {arg2} fisso',
    'Sun → Planet carrier · Ring fixed': 'Solare → Portasatelliti · Corona a telaio',
    'Pinion → Wheel': 'Pignone → Ruota',
    'Wheel': 'Ruota',
    'Stage {arg0}': 'Stadio {arg0}',
    'Stage {arg0} {arg1}': 'Stadio {arg0} {arg1}',
    'Stage {arg0} · {arg1}': 'Stadio {arg0} · {arg1}',
    'Stage {arg0} · {message0}': 'Stadio {arg0} · {message0}',
    'Stage {arg0} · mesh {arg1}': 'Stadio {arg0} · Ingranamento {arg1}',
    'At {arg0} rpm input': 'Ingresso {arg0} rpm',
    'At {value} rpm input': 'Con {value} rpm in ingresso',
    'Input: {arg0} rpm\nOutput: {arg1} rpm': 'Ingresso {arg0} rpm\nUscita {arg1} rpm',
    'Rack travel · {arg0} mm': 'Corsa · {arg0} mm',
    'Rack travel · {arg0}{arg1} mm': 'Spostamento · {arg0}{arg1} mm',
    'Configuration saved: {arg0}': 'Configurazione salvata: {arg0}',
    'Unknown parameter: ': 'Parametro sconosciuto: ',
    'Unknown parameter: {arg0}': 'Parametro sconosciuto: «{arg0}»',
    'Unknown CAD source parameter: {arg0}': 'Parametro CAD sconosciuto: «{arg0}»',
    'Unknown engine method: {arg0}': 'Metodo sconosciuto: «{arg0}»',
    'Could not open the folder: {message0}': 'Impossibile aprire: {message0}',
    'Could not open the folder: {arg0}': 'Apertura fallita: {arg0}',
    'The export folder is no longer available: {arg0}': 'Cartella non disponibile: «{arg0}»',
    FUSION: 'Componente Fusion in «{arg0}». Riavvia il componente e apri le utilità.',
    'Backlash proposal · TXT + JSON · {arg0}': 'Gioco · TXT + JSON · «{arg0}»',
    'Selected theoretical measurement · TXT + JSON · {arg0}': 'Misura · TXT + JSON · «{arg0}»',
    'Fusion connected. Active design: {arg0}': 'Fusion connesso. Progetto: «{arg0}»',
    '● Connected · {arg0}': '● Connesso · «{arg0}»',
    'Verified package ready. {arg0}': 'Pacchetto verificato. «{arg0}»',
    UPDATE: 'Aggiornamento interrotto: {message0}. Registro: «{arg1}» Esito: «{arg2}»',
    'Could not start the update: {message0} Log: {arg1}': 'Errore: {message0} Registro: «{arg1}»',
    'Selected components only · {arg0} source positions · nominal mm · {arg1}':
        'Componenti · {arg0} posizioni · mm · «{arg1}»',
    'Selected components only · 1 source position · nominal mm · {arg0}':
        'Componenti · 1 posizione · mm · «{arg0}»',
    'Opened': 'Progetto aperto:',
    'Opened {arg0}{arg1}': 'Aperto {arg0}{arg1}',
    'Future exports will be saved in {arg0}': 'Destinazione: «{arg0}»',
    'Folder set for this session: {arg0}. Preference could not be saved: {arg1}':
        'Cartella: «{arg0}». Preferenza non salvata: {arg1}',
    'BOM TXT, CSV and JSON saved in {arg0}': 'Distinta in «{arg0}»',
    'Production and inspection PDFs exported · {arg0}': 'PDF esportati · {arg0}',
    'STEP in millimetres: assembly and {arg0} components saved in {arg1}':
        'STEP: assieme e {arg0} componenti in «{arg1}»',
    'STL in millimetres: {arg0} and {arg1} components in {arg2} · folder {arg3}':
        'STL: {arg0} e {arg1} componenti in {arg2} · cartella {arg3}',
    'SVG/DXF in millimetres saved in {arg0} · see profiles.json':
        'SVG/DXF in millimetri in {arg0} · vedi profiles.json',
    'Model created. BOM TXT/CSV/JSON saved in {arg0}. Native CSV export failed: {message1}.':
        'Modello creato. Distinta in {arg0}. Errore CSV: {message1}.',
    'Completed poses: {arg0}': 'Pose completate: {arg0}',
    'Application: {message0}; applied revision: {arg1}': 'Applicazione: {message0}; revisione: {arg1}',
    'Revision: {arg0}': 'Revisione: {arg0}',
    'Construction: {arg0}': 'Costruzione: {arg0}',
    '{message0} · step ≤ {arg1}°\nContact threshold: {arg2} mm ({arg3} µm)\nPair checks: {arg4}':
        '{message0} · passo ≤ {arg1}°\nSoglia: {arg2} mm ({arg3} µm)\nVerifiche: {arg4}',
    '{arg0} bearings': '{arg0} cuscinetti',
    '  Shaft {arg0}: {arg1} rpm': '  Asse {arg0}: {arg1} rpm',
    '{arg0}: {arg1} mm\nGauge Ø {arg2} mm · contact R {arg3} mm':
        '{arg0}: {arg1} mm\nCalibro Ø {arg2} mm · contatto R {arg3} mm',
    '{arg0}\n{arg1}: {arg2} mm\nGauge Ø {arg3} mm · contact R {arg4} mm':
        '{arg0}\n{arg1}: {arg2} mm\nCalibro Ø {arg3} mm · contatto R {arg4} mm',
    'over gauges: {arg0} mm\nGauge Ø {arg1} mm · contact R {arg2} mm':
        'Sopra sfere: {arg0} mm\nSfere Ø {arg1} mm · contatto R {arg2} mm',
    'Wildhaber · W{arg0} = {arg1} mm\nContact R {arg2} mm · symmetric flat jaws\n'
    'Useful involute root/tip margins {arg3}/{arg4} mm':
        'Wildhaber · W{arg0} = {arg1} mm\nContatto R {arg2} mm · becchi piani\nMargini {arg3}/{arg4} mm',
    'RatioLab theoretical gauge measurement': 'Misura teorica RatioLab',
    'W{arg0} = {arg1} mm\nContact R {arg2} mm · symmetric flat jaws':
        'Misura W{arg0} = {arg1} mm\nR di contatto {arg2} mm · becchi simmetrici',
    'Contact R {arg0} mm · symmetric flat jaws': 'Raggio {arg0} mm · becchi piani',
    'Complete finite search': 'Ricerca completa',
    '{message0}\n{arg1}/{arg2} candidates · {arg3} retained proposals':
        '{message0}\nCombinazioni: {arg1}/{arg2} · Proposte: {arg3}',
    'Bore {arg0}': 'Foro {arg0}',
    'Bore diameter': 'Diametro del foro',
    'Stage {value} pinion topping removal': 'Asportazione sul pignone dello stadio {value}',
    'Stage {arg0} ': 'Stadio {arg0} ',
    'Stage {value} · Parallel · {arg0} rpm': 'Stadio {value} · Assi paralleli · {arg0} rpm',
    'Stage 1 pinion topping removal [mm]': 'Stadio 1 · Asportazione sul pignone [mm]',
    ' · Use Up/Down to step': ' · Usa Su/Giù',
    'Step size': 'Incremento',
    'Increase': 'Aumenta',
    'Increase {message0}': 'Aumenta il valore di «{message0}»',
    'Decrease': 'Riduci',
    'Decrease {message0}': 'Riduci il valore di «{message0}»',
    'Select': 'Seleziona',
    'Select {arg0}': 'Selezionare «{arg0}»',
    'Wheel teeth': 'Denti della ruota',
    'Pinion teeth · stage {arg0}': 'Denti del pignone · stadio {arg0}',
    'Wheel teeth · stage {arg0}': 'Denti della ruota · stadio {arg0}',
    'Sun teeth · stage {arg0}': 'Denti del solare (stadio {arg0})',
    'Sun teeth · stage 2': 'Denti del solare del secondo stadio',
    'Planet count · stage {arg0}': 'Numero satelliti · Stadio {arg0}',
    'Pinion teeth · stage {value} {arg1}': 'Stadio {value} · pignone: {arg1}',
    'Wheel teeth · stage {value} {arg1}': 'Stadio {value} · ruota: {arg1}',
    'Sun teeth · stage {value} {arg1}': 'Stadio {value} · solare: {arg1}',
    'Planet teeth · stage {value} {arg1}': 'Stadio {value} · satellite: {arg1}',
    'Pinion teeth {value}': 'Pignone: {value}',
    'Wheel teeth {value}': 'Ruota: {value}',
    'Planet count {value}': 'Satelliti: {value}',
    'Sun teeth · input {value}': 'Solare in ingresso: {value}',
    'First planet teeth {value}': 'Primo satellite: {value}',
    '{value} mm axial': '{value} mm assiali',
    '{value} mm along Z': '{value} mm lungo Z',
    QUICK: '{value}. i={arg1} ; {message2} ; {arg3}',
    '{arg0}. i={arg1}; error={arg2}%; XYZ={arg3} mm; changes={arg4}':
        '{arg0}. i={arg1}; errore={arg2}%; XYZ={arg3} mm; modifiche={arg4}',
    '{message0}; {arg1}': 'Troppo generico: {message0}; {arg1}',
    'Normal module': 'Modulo normale',
    'Intermediate shaft {value} diameter': 'Diametro albero intermedio {value}',
    'Intermediate shaft {arg0} diameter [mm]': 'Albero intermedio {arg0}: diametro [mm]',
    '{message0} · stage {arg1}': '{message0} · stadio {arg1}',
    '{message0} range: To': 'Limite superiore di {message0}',
    '{message0} custom grid': 'Griglia per {message0}',
    'Detail: {message0}': 'Detail: {message0}',
    'Diagram: {message0}': 'Schema: {message0}',
    'Explain {message0}': 'Spiega «{message0}»',
    'minimum {arg0}, maximum {arg1}': 'minimo {arg0}, massimo {arg1}',
    'minimum {arg0}': 'minimo {arg0}',
    'maximum {arg0}': 'massimo {arg0}',
    ' · shaft bore Ø{arg0} mm': ' · foro per albero Ø{arg0} mm',
    'Flange Ø{arg0} mm{message1} · {arg2} × Ø{arg3} mm through':
        'Flangia Ø{arg0} mm{message1} · {arg2} × Ø{arg3} mm passanti',
}
TABLES = {'forward': MESSAGES, 'reverse': dict(reversed(MESSAGES.items()))}
CASES = {
    'Shaft bore diametral allowance · mm': 'Gioco diametrale del foro per l’albero · mm',
    '  Shaft bore diametral allowance [mm]\t': '  Gioco diametrale del foro per l’albero [mm]\t',
    'Shaft bore diametral allowance · mm': 'Gioco diametrale del foro per l’albero · mm',
    'Inputs / outputs: Sun → Planet carrier · Ring fixed': 'Ingressi/uscite: Solare → Portasatelliti · Corona a telaio',
    'Inputs / outputs: Pinion → Wheel': 'Ingressi/uscite: Pignone → Ruota',
    'Shaft 1: +1500 rpm\nShaft 2: −500.00000000001 rpm': 'Albero 1: +1500 rpm\nAlbero 2: −500.00000000001 rpm',
    'Shaft bearings / Shaft supports': 'Cuscinetti dell’albero / Supporti degli alberi',
    'Shaft 1 · Shaft 2 · Shaft 3': 'Albero 1 · Albero 2 · Albero 3',
    'Input: +1500 rpm\nOutput: −500 rpm': 'Ingresso +1500 rpm\nUscita −500 rpm',
    'Input: +5 rpm\nOutput: −2 rpm\nInput: −2 rpm\nOutput: +1 rpm':
        'Ingresso +5 rpm\nUscita −2 rpm\nIngresso −2 rpm\nUscita +1 rpm',
    'Stage 3 / Stage 4': 'Stadio 3 / Stadio 4',
    'Stage 3 · Wheel': 'Stadio 3 · Ruota',
    'Stage 3 · mesh 1': 'Stadio 3 · Ingranamento 1',
    'At −2,500000000003e+12 rpm input': 'Con −2,500000000003e+12 rpm in ingresso',
    'At Wheel rpm input': 'Ingresso Wheel rpm',
    'Rack travel · −6.255 mm': 'Corsa · −6.255 mm',
    'Configuration saved: /tmp/{message0}/Wheel · Shaft 2.json': 'Configurazione salvata: /tmp/{message0}/Wheel · Shaft 2.json',
    'Configuration saved: /tmp/{arg1}.json\nWheel': 'Configurazione salvata: /tmp/{arg1}.json\nWheel',
    'Configuration saved: /tmp/A · Configuration saved: B.json':
        'Configurazione salvata: /tmp/A · Configuration saved: B.json',
    'Opened Wheel · Opened {arg0}.json\nWheel': 'Aperto Wheel · Opened {arg0}.json\nWheel',
    ' Opened   ': ' Aperto   ',
    'Future exports will be saved in ': 'Destinazione: «»',
    'Future exports will be saved in   ': 'Destinazione: «  »',
    'Unknown parameter: Increase (Wheel)\nWheel teeth · stage 2  ':
        'Parametro sconosciuto: «Increase (Wheel)\nWheel teeth · stage 2  »',
    'Future exports will be saved in /tmp/A\nWheel': 'Destinazione: «/tmp/A\nWheel»',
    'BOM TXT, CSV and JSON saved in /tmp/B\nWheel': 'Distinta in «/tmp/B\nWheel»',
    'Folder set for this session: /tmp/A. Preference could not be saved: Wheel. Preference could not be saved: EIO':
        'Cartella: «/tmp/A. Preference could not be saved: Wheel». Preferenza non salvata: EIO',
    ' Future exports will be saved in   /tmp/{arg0} · Future exports will be saved in /tmp/Wheel  ':
        ' Destinazione: «  /tmp/{arg0} · Future exports will be saved in /tmp/Wheel  »',
    'Production and inspection PDFs exported · /tmp/{message0}\nWheel · Step size':
        'PDF esportati · /tmp/{message0}\nWheel · Step size',
    'STEP in millimetres: assembly and 2 components saved in /tmp/A\nWheel':
        'STEP: assieme e 2 componenti in «/tmp/A\nWheel»',
    'STL in millimetres: A\nWheel.stl and 2 components in B\nWheel · folder /tmp/C\nWheel':
        'STL: A\nWheel.stl e 2 componenti in B\nWheel · cartella /tmp/C\nWheel',
    'STL in millimetres: Gear and Wheel.stl and 2 components in Gear and Wheel-parts · folder /tmp/Wheel':
        'STL: Gear and Wheel.stl e 2 componenti in Gear and Wheel-parts · cartella /tmp/Wheel',
    'SVG/DXF in millimetres saved in /tmp/A\nWheel · see profiles.json':
        'SVG/DXF in millimetri in /tmp/A\nWheel · vedi profiles.json',
    'Model created. BOM TXT/CSV/JSON saved in /tmp/{message1}\nWheel. Native CSV export failed: Wheel.':
        'Modello creato. Distinta in /tmp/{message1}\nWheel. Errore CSV: Ruota.',
    'Model created. BOM TXT/CSV/JSON saved in /tmp/A. Native CSV export failed: Wheel. Native CSV export failed: Wheel.':
        'Modello creato. Distinta in /tmp/A. Native CSV export failed: Wheel. Errore CSV: Ruota.',
    'Configuration saved: Gear · Configuration saved: Test.json':
        'Configurazione salvata: Gear · Configuration saved: Test.json',
    'Configuration saved: Bore diameter · Step size': 'Configurazione salvata: Bore diameter · Step size',
    'Future exports will be saved in 3 · Step size': 'Destinazione: «3 · Step size»',
    'Future exports will be saved in {arg0} · Step size': 'Destinazione: «{arg0} · Step size»',
    'Configuration saved: {arg0} range: To': 'Configurazione salvata: {arg0} range: To',
    'Unknown parameter: Axis\nWheel': 'Parametro sconosciuto: «Axis\nWheel»',
    ' Unknown parameter: Wheel  ': ' Parametro sconosciuto: «Wheel  »',
    'Unknown engine method: Wheel · Unknown engine method: {arg1}\r\nWheel  ':
        'Metodo sconosciuto: «Wheel · Unknown engine method: {arg1}\r\nWheel  »',
    'Could not open the folder: The export folder is no longer available: /tmp/A\nCould not open the folder: Wheel':
        'Impossibile aprire: Cartella non disponibile: «/tmp/A\nCould not open the folder: Wheel»',
    'Detail: Unknown parameter: Wheel · Detail: Wheel  ': 'Detail: Parametro sconosciuto: «Wheel · Detail: Wheel  »',
    'Detail: Wheel · Detail: Wheel': 'Detail: Ruota · Detail: Ruota',
    'Diagram: Shaft bearings / Diagram: Shaft supports':
        'Schema: Cuscinetti dell’albero / Schema: Supporti degli alberi',
    'Explain Shaft bearings · Explain Shaft supports':
        'Spiega «Cuscinetti dell’albero» · Spiega «Supporti degli alberi»',
    'Explain Shaft bearings\r\nExplain Shaft supports':
        'Spiega «Cuscinetti dell’albero»\r\nSpiega «Supporti degli alberi»',
    'Explain Shaft bearings\u0085 · Explain Shaft supports':
        'Spiega «Cuscinetti dell’albero\u0085» · Spiega «Supporti degli alberi»',
    'Explain Shaft bearings\ufeff · Explain Shaft supports':
        'Spiega «Cuscinetti dell’albero\ufeff» · Spiega «Supporti degli alberi»',
    'Detail: Could not open the folder: The export folder is no longer available: /tmp/A\nDetail: Wheel':
        'Detail: Impossibile aprire: Cartella non disponibile: «/tmp/A\nDetail: Wheel»',
    'Application: Wheel; applied revision: None\nRevision: Wheel\nConstruction: {\'Wheel\': \'Bore\'}\nWheel':
        'Applicazione: Ruota; revisione: None\nRevisione: Wheel\nCostruzione: {\'Wheel\': \'Bore\'}\nRuota',
    "Construction: {'Wheel': 'X · Construction: Wheel'}\nWheel":
        "Costruzione: {'Wheel': 'X · Construction: Wheel'}\nRuota",
    "Construction: {'Wheel': 'X · Construction: Wheel'}\u0085":
        "Costruzione: {'Wheel': 'X · Construction: Wheel'}\u0085",
    "Construction: {'Wheel': 'X · Construction: Wheel'}\ufeff":
        "Costruzione: {'Wheel': 'X · Construction: Wheel'}\ufeff",
    FUSION.format(arg0='/tmp/A · Wheel · B/ratiolab'):
        'Componente Fusion in «/tmp/A · Wheel · B/ratiolab». Riavvia il componente e apri le utilità.',
    FUSION.format(arg0='/tmp/A\nWheel · Fusion add-in installed in {message0}  '):
        'Componente Fusion in «/tmp/A\nWheel · Fusion add-in installed in {message0}  ». '
        'Riavvia il componente e apri le utilità.',
    'Backlash proposal · TXT + JSON · Wheel\nWheel  ': 'Gioco · TXT + JSON · «Wheel\nWheel  »',
    'Selected theoretical measurement · TXT + JSON · /tmp/{value}\r\nWheel':
        'Misura · TXT + JSON · «/tmp/{value}\r\nWheel»',
    'Fusion connected. Active design: A · Fusion connected. Active design: Wheel  ':
        'Fusion connesso. Progetto: «A · Fusion connected. Active design: Wheel  »',
    '● Connected · Wheel · ● Connected · Wheel\nWheel  ': '● Connesso · «Wheel · ● Connected · Wheel\nWheel  »',
    'Unknown CAD source parameter: {arg0}\nWheel  ': 'Parametro CAD sconosciuto: «{arg0}\nWheel  »',
    UPDATE.format(message0='Wheel', arg1='/tmp/Wheel\nWheel', arg2='A · Update helper stopped: {arg1}  '):
        'Aggiornamento interrotto: Ruota. Registro: «/tmp/Wheel\nWheel» Esito: «A · Update helper stopped: {arg1}  »',
    'Verified package ready. run --arg="Wheel"\nWheel · Step size  ':
        'Pacchetto verificato. «run --arg="Wheel"\nWheel · Step size  »',
    'Could not start the update: Wheel Log: /tmp/{message0} Log: Wheel\nWheel  ':
        'Errore: Ruota Registro: «/tmp/{message0} Log: Wheel\nWheel  »',
    'Selected components only · 2 source positions · nominal mm · /tmp/A\nWheel  ':
        'Componenti · 2 posizioni · mm · «/tmp/A\nWheel  »',
    'Selected components only · 1 source position · nominal mm · Wheel\nWheel  ':
        'Componenti · 1 posizione · mm · «Wheel\nWheel  »',
    'Completed poses: 10 · step ≤ 30°\nContact threshold: 0.01 mm (10 µm)\nPair checks: 60':
        'Pose completate: 10 · passo ≤ 30°\nSoglia: 0.01 mm (10 µm)\nVerifiche: 60',
    'Completed poses: 10\nWheel': 'Pose completate: 10\nRuota',
    ' Stage 2 · Shaft bearings': ' Stadio 2 · Cuscinetti dell’albero',
    ' Stage 1 · Parallel · 500 rpm ': ' Stadio 1 · Assi paralleli · 500 rpm ',
    ' Stage 1 pinion topping removal ': ' Asportazione sul pignone dello stadio 1 ',
    ' Stage 1 · Parallel · −2.5e+4 rpm ': ' Stadio 1 · Assi paralleli · −2.5e+4 rpm ',
    ' Stage 1 · Parallel · 500 rpm ': ' Stadio 1 · Assi paralleli · 500 rpm ',
    ' Stage 1 pinion topping removal ': ' Asportazione sul pignone dello stadio 1 ',
    '  Shaft 1: 2 rpm  ': '  Asse 1: 2 rpm  ',
    ' Increase ': ' Aumenta ',
    'Increase   ': 'Aumenta   ',
    '\u2009Decrease \u2009\t': '\u2009Riduci \u2009\t',
    'Select  ': 'Seleziona  ',
    '\tSelect \r\n': '\tSeleziona \r\n',
    'Increase Wheel': 'Aumenta il valore di «Ruota»',
    'Decrease Wheel teeth · stage 2': 'Riduci il valore di «Denti della ruota · stadio 2»',
    'Select Wheel  ': 'Selezionare «Wheel  »',
    'Diagram: ': 'Schema: ',
    'Revision: ': 'Revisione: ',
    ' Wheel teeth · stage 2 ': ' Denti della ruota · stadio 2 ',
    'Pinion teeth · stage 3   ': 'Denti del pignone · stadio 3   ',
    '\tWheel teeth · stage 2 \u00a0': '\tDenti della ruota · stadio 2 \u00a0',
    ' Sun teeth · stage 2 ': ' Denti del solare del secondo stadio ',
    '\u2009Sun teeth · stage 3\u2009': '\u2009Denti del solare (stadio 3)\u2009',
    'Sun teeth · stage 4 \r\n': 'Denti del solare (stadio 4) \r\n',
    ' Wheel teeth · stage 2 051 ': ' Stadio 2 · ruota: 051 ',
    'Wheel teeth · stage 2 (Wheel)': 'Denti della ruota · stadio 2 (Wheel)',
    'Wheel teeth · stage 2 1.5': 'Denti della ruota · stadio 2 1.5',
    'Planet count · stage 3 4': 'Numero satelliti · Stadio 3 4',
    'Wheel teeth · stage 2 · Wheel teeth · stage 3':
        'Denti della ruota · stadio 2 · Denti della ruota · stadio 3',
    ' Pinion teeth · stage 2 17 · Wheel teeth · stage 2 51  ': ' Stadio 2 · pignone: 17 · Stadio 2 · ruota: 51  ',
    'Pinion teeth 20 · Wheel teeth 60': 'Pignone: 20 · Ruota: 60',
    'Pinion teeth · stage 2 17': 'Stadio 2 · pignone: 17',
    'Pinion teeth · stage 2 17 · Wheel teeth · stage 2 51': 'Stadio 2 · pignone: 17 · Stadio 2 · ruota: 51',
    'Pinion teeth · stage 2 17 · Wheel teeth · stage 2 51': 'Stadio 2 · pignone: 17 · Stadio 2 · ruota: 51',
    'Pinion teeth · stage 2 17 · Wheel teeth · stage 2 51': 'Stadio 2 · pignone: 17 · Stadio 2 · ruota: 51',
    'Sun teeth · stage 2 18 · Planet teeth · stage 2 36 · Planet count 3':
        'Stadio 2 · solare: 18 · Stadio 2 · satellite: 36 · Satelliti: 3',
    'Sun teeth · input 18 · First planet teeth 36': 'Solare in ingresso: 18 · Primo satellite: 36',
    'Pinion teeth 20 · Wheel teeth 60 · Pinion teeth · stage 2 17 · Wheel teeth · stage 2 51 · '
    'Pinion teeth · stage 3 19 · Wheel teeth · stage 3 57 · Pinion teeth · stage 4 21 · Wheel teeth · stage 4 63':
        'Pignone: 20 · Ruota: 60 · Stadio 2 · pignone: 17 · Stadio 2 · ruota: 51 · '
        'Stadio 3 · pignone: 19 · Stadio 3 · ruota: 57 · Stadio 4 · pignone: 21 · Stadio 4 · ruota: 63',
    'Unknown parameter: Pinion teeth · stage 2 17 · Wheel teeth · stage 2 51':
        'Parametro sconosciuto: «Pinion teeth · stage 2 17 · Wheel teeth · stage 2 51»',
    "1. i=-3; 124 × 60 mm · 26 mm axial; {'hardware_mode': ('none', 'standard')}":
        "1. i=-3 ; 124 × 60 mm · 26 mm assiali ; {'hardware_mode': ('none', 'standard')}",
    "2. i=+2.333; Ø 54 mm · 26.111 mm along Z; {'Wheel': 'Bore'}":
        "2. i=+2.333 ; Ø 54 mm · 26.111 mm lungo Z ; {'Wheel': 'Bore'}",
    "12. i=−1.2e+06; Ø 5e-6 mm · 2.3E-7 mm axial; {'Wheel': 'Wheel; Wheel · Wheel · {arg1}'}":
        "12. i=−1.2e+06 ; Ø 5e-6 mm · 2.3E-7 mm assiali ; {'Wheel': 'Wheel; Wheel · Wheel · {arg1}'}",
    "2. i=+2.333; Ø 54 mm · 26.111 mm along Z; {'Wheel': 'Bore; error=1%; XYZ=x mm; changes=Wheel'}":
        "2. i=+2.333 ; Ø 54 mm · 26.111 mm lungo Z ; {'Wheel': 'Bore; error=1%; XYZ=x mm; changes=Wheel'}",
    "Construction: {'Wheel': 'Bore'}\n1. i=+1e-10; 2 × 4 mm · 6 mm axial; {}\nWheel":
        "Costruzione: {'Wheel': 'Bore'}\n1. i=+1e-10 ; 2 × 4 mm · 6 mm assiali ; {}\nRuota",
    "3. i=+2; error=0%; XYZ=(1, 2, 3) mm; changes={'Wheel': 'Bore'}":
        "3. i=+2; errore=0%; XYZ=(1, 2, 3) mm; modifiche={'Wheel': 'Bore'}",
    'Wheel; Bore': 'Wheel; Bore',
    'Wheel. i=-3; Ø 54 mm · 26 mm axial; {}': 'Wheel. i=-3; Ø 54 mm · 26 mm axial; {}',
    '0. i=-3; Ø 54 mm · 26 mm axial; {}': '0. i=-3; Ø 54 mm · 26 mm axial; {}',
    '1. i=3; Ø 54 mm · 26 mm axial; {}': '1. i=3; Ø 54 mm · 26 mm axial; {}',
    '1. i=+-3; Ø 54 mm · 26 mm axial; {}': '1. i=+-3; Ø 54 mm · 26 mm axial; {}',
    '1. i=+2e; Ø 54 mm · 26 mm axial; {}': '1. i=+2e; Ø 54 mm · 26 mm axial; {}',
    '1. i=+2; Ø 54 mm · 26 mm axial; Wheel': '1. i=+2; Ø 54 mm · 26 mm axial; Wheel',
    '1. i=+2; Wheel; {}': '1. i=+2; Wheel; {}',
    '\u0085Stage 2 · Shaft bearings': '\u0085Stadio 2 · Cuscinetti dell’albero',
    '\ufeffStage 2 · Shaft bearings': '\ufeffStadio 2 · Cuscinetti dell’albero',
    'Bore diameter · Step size\u0085': 'Diametro del foro · Incremento\u0085',
    'Bore diameter · Step size\ufeff': 'Diametro del foro · Incremento\ufeff',
    'Input: +5 rpm\r\nOutput: −2 rpm': 'Ingresso +5 rpm\r\nUscita −2 rpm',
    'Wheel\n  Input: +5 rpm\nOutput: −2 rpm\nWheel': 'Ruota\n  Ingresso +5 rpm\nUscita −2 rpm\nRuota',
    'Wheel\n  Input: +5 rpm\nOutput: −2 rpm  \nWheel': 'Ruota\n  Ingresso +5 rpm\nUscita −2 rpm  \nRuota',
    'Future exports will be saved in /tmp/A\r\nWheel': 'Destinazione: «/tmp/A\r\nWheel»',
    '  Shaft 1: 2 rpm': '  Asse 1: 2 rpm',
    ' over gauges: 35.1 mm\nGauge Ø 4 mm · contact R 20 mm':
        ' Sopra sfere: 35.1 mm\nSfere Ø 4 mm · contatto R 20 mm',
    'RatioLab theoretical gauge measurement\nover gauges: 35.1 mm\nGauge Ø 4 mm · contact R 20 mm':
        'Misura teorica RatioLab\nSopra sfere: 35.1 mm\nSfere Ø 4 mm · contatto R 20 mm',
    'W3 = 15.25 mm\nContact R 20 mm · symmetric flat jaws':
        'Misura W3 = 15.25 mm\nR di contatto 20 mm · becchi simmetrici',
    'Wildhaber · W3 = 15.25 mm\nContact R 20 mm · symmetric flat jaws':
        'Wildhaber · W3 = 15.25 mm\nRaggio 20 mm · becchi piani',
    'Wildhaber · W3 = 15.250402 mm\nContact R 20.281829 mm · symmetric flat jaws\n'
    'Useful involute root/tip margins 1.475491/1.718171 mm\n\nRatioLab theoretical gauge measurement\n'
    'Wheel\nk=4: W_k 21.154665 mm · contact R 21.565919 mm\n':
        'Wildhaber · W3 = 15.250402 mm\nContatto R 20.281829 mm · becchi piani\n'
        'Margini 1.475491/1.718171 mm\n\nMisura teorica RatioLab\nRuota\n'
        'k=4: W_k 21.154665 mm · contact R 21.565919 mm\n',
    'Complete finite search\n4/4 candidates · 2 retained proposals\nWheel':
        'Ricerca completa\nCombinazioni: 4/4 · Proposte: 2\nRuota',
    'Bore diameter · minimum 0, maximum 100': 'Diametro del foro · minimo 0, massimo 100',
    'Bore diameter · minimum −1.2e-6': 'Diametro del foro · minimo −1.2e-6',
    'Bore diameter, maximum 100': 'Diametro del foro, massimo 100',
    'Bore diameter · Step size': 'Diametro del foro · Incremento',
    'Intermediate shaft 2 diameter [mm]': 'Albero intermedio 2: diametro [mm]',
    'Pinion teeth · stage 3 · minimum 10, maximum 100': 'Denti del pignone · stadio 3 · minimo 10, massimo 100',
    'Normal module · stage 2 · minimum 0, maximum 100': 'Modulo normale · stadio 2 · minimo 0, massimo 100',
    'Shaft bearings · stage 2 · minimum 0, maximum 100':
        'Cuscinetti dell’albero · stadio 2 · minimo 0, massimo 100',
    'Bore diameter range: To': 'Limite superiore di Diametro del foro',
    'Wheel\nBore diameter range: To': 'Ruota\nLimite superiore di Diametro del foro',
    'Stage 1 pinion topping removal [mm] custom grid': 'Griglia per Stadio 1 · Asportazione sul pignone [mm]',
    'Future exports will be saved in Wheel range: To': 'Destinazione: «Wheel range: To»',
    'Stage 1 pinion topping removal · minimum 0, maximum 100':
        'Asportazione sul pignone dello stadio 1 · minimo 0, massimo 100',
    'Stage 1 pinion topping removal · Step size': 'Asportazione sul pignone dello stadio 1 · Incremento',
    'Stage 1 pinion topping removal · mm': 'Asportazione sul pignone dello stadio 1 · mm',
    'Stage 2 pinion topping removal · mm': 'Asportazione sul pignone dello stadio 2 · mm',
    'Stage 2 pinion topping removal [mm] · Step size': 'Asportazione sul pignone dello stadio 2 [mm] · Incremento',
    'Stage 1 pinion topping removal [mm] · Step size': 'Stadio 1 · Asportazione sul pignone [mm] · Incremento',
    'Stage 1 pinion topping removal [mm] · Use Up/Down to step':
        'Stadio 1 · Asportazione sul pignone [mm] · Usa Su/Giù',
    'Flange Ø45.9 mm · shaft bore Ø6 mm · 6 × Ø4.5 mm through':
        'Flangia Ø45.9 mm · foro per albero Ø6 mm · 6 × Ø4.5 mm passanti',
    'Flange Ø45.9 mm · 6 × Ø4.5 mm through': 'Flangia Ø45.9 mm · 6 × Ø4.5 mm passanti',
    'Detail: Wheel': 'Detail: Ruota',
    'Detail: ' * 2000 + '{arg1}': 'Detail: ' * 2000 + '{arg1}',
    'Input: +5 rpm\nOutput: −2 rpm\n' * 1000: 'Ingresso +5 rpm\nUscita −2 rpm\n' * 1000,
}


class ComposedLabelTests(unittest.TestCase):
    def test_long_list_of_independent_labels(self):
        labels = ['Stage 1', 'Stage 2'] * 250
        expected = ['Stadio 1', 'Stadio 2'] * 250
        self.assertEqual(ui_language.translate(' · '.join(labels), 'it'), ' · '.join(expected))

    def test_native_labels_in_either_catalog_order(self):
        with patch.dict(ui_language.catalog()['translations'], TABLES):
            self.addCleanup(ui_language._templates.cache_clear)
            self.addCleanup(ui_language.translate.cache_clear)
            for code in TABLES:
                for raw, expected in CASES.items():
                    with self.subTest(code=code, raw=raw):
                        self.assertEqual(ui_language.translate(raw, code), expected)

    def test_browser_labels_in_either_catalog_order(self):
        node = os.environ.get('RATIOLAB_TEST_NODE') or shutil.which('node') or shutil.which('nodejs')
        if not node:
            self.skipTest('Node.js required for browser translations')
        script = Path(__file__).with_name('webapp_technical_translations.mjs')
        with TemporaryDirectory() as folder:
            catalog, cases = Path(folder)/'catalog.json', Path(folder)/'cases.json'
            catalog.write_text(json.dumps({'translations': TABLES}))
            cases.write_text(json.dumps([[raw, dict.fromkeys(TABLES, value)] for raw, value in CASES.items()]))
            result = subprocess.run([node, '--experimental-vm-modules', script, cases, catalog],
                                    text=True, capture_output=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
