# RatioLab

RatioLab est un logiciel libre et gratuit de conception paramétrique d’engrenages et de réducteurs.
Modifiez le nombre de dents, observez en 3D le mouvement de la transmission et exportez les pièces pour la CAO ou l’impression 3D.

**[Ouvrir dans le navigateur](https://ratiolab.dev/app/)** · [Installer l’application de bureau](#download-and-install) · [Essayer l’exemple 20/60](#your-first-gear-pair) · [Guide d’utilisation en anglais](../user-guide.md)

<picture>
  <source media="(prefers-reduced-motion: reduce)" srcset="../../assets/screenshots/ratiolab-banner.png">
  <img src="../../assets/screenshots/ratiolab-banner.gif" alt="Réducteur planétaire 4:1 dans RatioLab : 20 tr/min en entrée, 5 tr/min en sortie. L’animation montre les commandes de mouvement sous les résultats.">
</picture>

[Voir le réducteur planétaire en mouvement (GIF)](../../assets/screenshots/ratiolab-banner.gif?raw=true)

[English](../../README.md) · [Italiano](../../README.it.md) · [Español](es.md) · Français · [Deutsch](de.md) · [Português (Portugal)](pt.md) · [Русский](ru.md) · [简体中文](zh-CN.md) · [தமிழ்](ta.md)

Pour passer de l’anglais au français, choisissez **Language → Français**. Le menu **Langue** propose neuf langues.
L’application de bureau et le navigateur mémorisent chacun votre choix, indépendamment de vos projets.

Cette page décrit les fonctionnalités disponibles dans le code source actuel, dont les nouveaux outils de l’application de bureau. La version en ligne peut différer. Consultez les [nouveautés](../../CHANGELOG.md).
La version de bureau stable **0.2.6** enregistre les projets au format JSON. Si vous compilez l’application de bureau à partir des sources actuelles, le format par défaut des nouveaux projets est `.rtlb`.

<a id="your-first-gear-pair"></a>

## Votre premier engrenage

À quelle vitesse tourne une roue de 60 dents entraînée par un pignon de 20 dents ?

1. Téléchargez le [projet 20/60](../../examples/tools-01-base.config.json). Sur GitHub, cliquez sur **Download raw file** pour télécharger le fichier brut.
   Dans RatioLab, choisissez **Fichier → Ouvrir un projet…** et sélectionnez le fichier `.json` enregistré.
   Pour partir de zéro, sélectionnez **Réducteur à arbres parallèles** puis **Denture droite** dans le catalogue et cliquez sur **Utiliser ce modèle**.
2. Dans **Dimensions**, vérifiez les paramètres de l’engrenage extérieur à denture droite : pignon de 20 dents, roue de 60 dents, module de **2 mm**.
   Dans **Géométrie avancée des dents**, laissez l’augmentation de l’entraxe à **0 mm**.
   Pour faire tourner le pignon à **1 500 tr/min**, saisissez `1500` dans le champ de vitesse d’entrée et appuyez sur Entrée.
3. Cliquez sur **Démarrer**, puis sur **Pause**. Faites glisser le curseur de phase pour suivre les dents au cours de l’engrènement.
   [Voir la capture de l’espace de travail complet](../../assets/screenshots/workspace.png).

La roue fait un tour pour trois tours du pignon, soit une **réduction de 3:1**.
Le rapport signé entre la vitesse d’entrée et la vitesse de sortie est de **−3:1**. Le signe moins indique que le pignon et la roue tournent en sens opposés.
Vérifiez la vitesse de sortie de **−500 tr/min** et l’entraxe de **80 mm** : `2 × (20 + 60) / 2`.

Essayez **750 tr/min** en entrée. La vitesse de sortie passe à **−250 tr/min**. Le rapport et l’entraxe restent inchangés.
Comparez les résultats avec **Annuler** et **Rétablir**, puis choisissez **Fichier → Enregistrer sous…** pour conserver une copie.
Pour [échanger des projets modifiables avec l’application web](../web-app.md#use-the-workspace), terminez le nom du fichier par `.json`.

## Choisir une transmission

Consultez le [tableau des 15 familles de mécanismes](../user-guide.md#active-catalog) ou cliquez sur la vignette du modèle dans RatioLab pour ouvrir le catalogue illustré.

| Objectif | Modèles à envisager |
|---|---|
| Concevoir une roue dentée | Roue à denture droite, à denture hélicoïdale ou [à double hélice](../technical/variants.md#double-helical-joined-and-separated). Les deux hélices peuvent être jointives ou séparées par une gorge centrale. |
| Relier deux arbres parallèles | [Réducteur à arbres parallèles](../technical/parallel.md) ou [à denture intérieure](../technical/fixed-internal-root.md). |
| Garder l’entrée et la sortie sur le même axe | Réducteur [planétaire](../technical/variants.md#planetary-paired-internal-contact), [Wolfrom / 3K](../technical/wolfrom.md), [cycloïdal](../tutorials/cycloidal-drive-generator.md) ou [harmonique](../technical/strain-wave.md). |
| Relier des arbres d’axes concourants ou gauches | [Couple conique](../technical/bevel-pair.md), [couple hypoïde](../technical/hypoid.md), [engrenage à roue de face](../technical/face-gears.md) ou [roue et vis sans fin](../technical/worm.md). |
| Répartir le mouvement ou entraîner un coulisseau | [Différentiel conique](../technical/differential.md) ou [pignon et crémaillère](../technical/rack.md) à course limitée. |

**Vous connaissez le rapport à atteindre ?** Pour les modèles compatibles à un seul étage, ouvrez [Trouver des combinaisons…](../user-guide.md#find-geometric-combinations)
sous le sélecteur de modèle. La **Recherche rapide** compare les solutions qui respectent vos contraintes d’encombrement.
La **Recherche avancée** permet de définir les plages de valeurs et les pas. Avant d’appliquer une proposition, vérifiez si la recherche a couvert toutes les combinaisons prévues.

**Il vous faut un étage de plus ?** Dans le catalogue, choisissez **Ajouter un étage**. Avec [Gérer les étages](../user-guide.md#combine-stages),
vous pouvez ordonner jusqu’à quatre étages compatibles. Passez des résultats de chaque étage à ceux de l’ensemble de la transmission.

## Contrôler le modèle dans l’application de bureau

Utilisez les **Options d’affichage** pour les vues en coupe et les vues éclatées. Ouvrez **Outils** pour accéder aux contrôles propres à votre modèle.

| Outil | Points à vérifier |
|---|---|
| [Composants / mesure…](../user-guide.md#components-and-surface-measurements) | Isolez une pièce, mesurez la distance entre deux surfaces ou vérifiez que les axes des deux alésages sont espacés de 80 mm. Préparez une [fiche de contrôle](../component-sheets.md) pour la pièce. |
| [Vérifier les interférences…](../user-guide.md#check-interference) | Examinez deux pièces dans la position échantillonnée où la distance entre elles est minimale. |
| [Métrologie des engrenages…](../user-guide.md#theoretical-gear-metrology) | Calculez la cote Wildhaber sur plusieurs dents ou la cote sur piges. Consultez les marges de contact théoriques, puis vérifiez sur la pièce réelle que l’instrument peut accéder à la denture dans le sens axial. |
| [Calculer le jeu de fonctionnement…](../user-guide.md#solve-working-backlash) | Saisissez le jeu de fonctionnement souhaité pour calculer l’entraxe. Avant d’appliquer la modification, comparez l’entraxe et le **Rapport de conduite utile** dans les colonnes **Actuel** et **Proposé**. |
| [Nomenclature](../user-guide.md#bill-of-materials) | Vérifiez les quantités et les dimensions des roulements et des éléments de fixation spécifiés. Repérez les liaisons à compléter en CAO. |
| [Rapport de calcul](../user-guide.md#calculation-report-and-model-notes) | Vérifiez les vitesses, les couples et les cotes de denture à l’aide des [équations de référence](../technical/calculations.md). |
| [Notes du modèle](../user-guide.md#calculation-report-and-model-notes) | Consultez les hypothèses de calcul, les avertissements sur la géométrie et les exigences de montage. |

Le lecteur présente les chapitres dans la langue de l’interface. **Texte intégral** affiche le rapport de calcul original en anglais.
Les commandes **Copier tout** et **Enregistrer en TXT** reprennent l’intégralité de ce rapport en anglais, quel que soit le chapitre ouvert.

**Avant de fabriquer les pièces :** RatioLab modélise la géométrie nominale et le mouvement idéal. Les mesures entre surfaces reposent sur une géométrie échantillonnée.
Une collision entre deux positions échantillonnées peut passer inaperçue. La précision d’affichage ne définit pas les tolérances de fabrication.
Pour un réducteur harmonique, la déformation est imposée, sans calcul élastique. Consultez les [limites du modèle](../user-guide.md#accuracy-and-limitations)
et vérifiez les ajustements, le maintien en position, la résistance mécanique et la durée de vie dans les conditions de service prévues.

## Exporter et poursuivre la conception en CAO

[Exportez](../user-guide.md#save-load-and-export) l’assemblage ou les pièces sélectionnées sous forme de solides **STEP**, de maillages **STL**
ou de profils **SVG/DXF**, même sans logiciel de CAO. Le dossier d’export complet comprend le projet, les listes de composants et les calculs.

Dans l’application de bureau, vous pouvez travailler hors ligne ou envoyer vos modèles à [SolidCraft](../user-guide.md#create-in-solidcraft)
ou à [Autodesk Fusion](../fusion360.md). Le complément fourni pour Fusion reçoit les solides STEP et les paramètres.
Complétez les contraintes d’assemblage dans le logiciel de CAO. Le [serveur MCP local](../mcp.md) fourni permet à un agent de modifier
des projets et d’exporter des fichiers sans ouvrir l’application.

L’[application web](../web-app.md) effectue les calculs localement dans le navigateur à l’aide de WebAssembly, de Web Workers et de WebGL.
Conservez les fichiers JSON téléchargés : effacer les données du site peut supprimer vos brouillons.
Les connexions natives aux logiciels de CAO et les mises à jour de l’application sont propres à la version de bureau.
Le serveur MCP fonctionne indépendamment du navigateur.

<a id="download-and-install"></a>

## Télécharger et installer

La **version de bureau 0.2.6** comprend Python, GTK, toutes les bibliothèques nécessaires, neuf langues et les polices pour le chinois et le tamoul.

| Votre ordinateur | Téléchargement | Marche à suivre |
|---|---|---|
| Windows 11, Intel/AMD 64 bits | [Programme d’installation Windows](https://github.com/NoOneExceptEnderk/RatioLab/releases/download/v0.2.6/RatioLab-0.2.6-windows-x86_64-setup.exe) | Ouvrez le programme d’installation, puis lancez RatioLab depuis le menu Démarrer. |
| macOS 15 ou ultérieur, puce Apple (M1 ou plus récente) | [DMG pour Apple Silicon](https://github.com/NoOneExceptEnderk/RatioLab/releases/download/v0.2.6/RatioLab-0.2.6-macos-arm64.dmg) | Ouvrez le DMG et faites glisser RatioLab dans le dossier Applications. |
| macOS 15 ou ultérieur, Intel | [DMG pour Intel](https://github.com/NoOneExceptEnderk/RatioLab/releases/download/v0.2.6/RatioLab-0.2.6-macos-x86_64.dmg) | Ouvrez le DMG et faites glisser RatioLab dans le dossier Applications. |
| Ubuntu 24.04+ ou distribution Linux compatible, x86-64 | [Paquet Debian/Ubuntu](https://github.com/NoOneExceptEnderk/RatioLab/releases/download/v0.2.6/ratiolab_0.2.6_amd64.deb) · [Autre programme d’installation Linux](https://github.com/NoOneExceptEnderk/RatioLab/releases/download/v0.2.6/RatioLab-0.2.6-linux-x86_64.run) | Ouvrez le fichier `.deb` avec votre gestionnaire de logiciels. Pour le fichier `.run`, suivez le guide d’installation. |

Sous Linux, il faut glibc 2.39 ou une version ultérieure. Un pilote graphique compatible est nécessaire sur tous les systèmes.
Le programme d’installation Windows n’est pas signé. L’application macOS porte une signature ad hoc sans notarisation par Apple.
Votre système peut signaler un éditeur inconnu ou bloquer le lancement.

[Guide d’installation, configuration requise et désinstallation](../installation.md) · [Tous les fichiers de la version et leurs sommes de contrôle](https://github.com/NoOneExceptEnderk/RatioLab/releases/tag/v0.2.6) · [Journal des modifications](../../CHANGELOG.md)

## Documentation

Les principaux guides et les références techniques sont en anglais.

- **Projets guidés :** [Réducteur planétaire](../tutorials/planetary-gear-generator.md) · [Réducteur cycloïdal](../tutorials/cycloidal-drive-generator.md) · [Autres exemples](../../examples/) · [Exercices illustrés sur les outils de la version de bureau 0.2.2](../tutorials/tools.md)
- **Espace de travail :** [Index de la documentation](../README.md) · [Paramètres et thèmes](../preferences.md) · [Clavier et souris](../keyboard-shortcuts.md)
- **Références techniques :** [Liaisons d’entrée et de sortie](../technical/io-models.md) · [Usinage des têtes de dents](../tooth-tips.md) · [Moteur Rust et précision numérique](../technical/rust-kernel.md)

## Communauté

Consultez le [site web](https://ratiolab.dev) ou partagez un projet sur [Discord](https://discord.gg/G8NVHNg6J).
Pour [signaler un problème](https://github.com/NoOneExceptEnderk/RatioLab/issues), indiquez votre version de RatioLab, votre système d’exploitation
et les étapes pour reproduire le problème. Si possible, joignez un exemple de projet. Pour une traduction peu claire, précisez la langue et joignez une capture d’écran.

[Contribuer par des exemples, de la documentation, des traductions ou du code](../../CONTRIBUTING.md) · [Compiler à partir des sources](../development.md) · [Code source](../../src/) · [Tests](../../tests/) · [Documentation](../)

[![Soutenir RatioLab sur Ko-fi](https://ko-fi.com/img/githubbutton_sm.svg)](https://ko-fi.com/X0M22AB2SK)

## Licence

Copyright © 2026 **NoOneExceptEnderk**. RatioLab est distribué sous [licence GNU GPL version 3 uniquement](../../LICENSE) (`GPL-3.0-only`).
Consultez [COPYRIGHT](../../COPYRIGHT) pour les attributions et les mentions légales.
Les composants tiers conservent leurs propres licences.
