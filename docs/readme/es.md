# RatioLab

RatioLab es una aplicación gratuita y de código abierto para el diseño paramétrico de engranajes y reductores.
Cambia el número de dientes, observa el movimiento de la transmisión en 3D y exporta las piezas para CAD o impresión 3D.

**[Abrir en el navegador](https://ratiolab.dev/app/)** · [Instalar la aplicación de escritorio](#download-and-install) · [Probar el ejemplo 20/60](#your-first-gear-pair) · [Guía de usuario en inglés](../user-guide.md)

<picture>
  <source media="(prefers-reduced-motion: reduce)" srcset="../../assets/screenshots/ratiolab-banner.png">
  <img src="../../assets/screenshots/ratiolab-banner.gif" alt="Reductor planetario 4:1 en RatioLab: 20 rpm de entrada y 5 rpm de salida. La animación muestra los controles de movimiento debajo de los resultados.">
</picture>

[Ver el reductor planetario en movimiento (GIF)](../../assets/screenshots/ratiolab-banner.gif?raw=true)

[English](../../README.md) · [Italiano](../../README.it.md) · Español · [Français](fr.md) · [Deutsch](de.md) · [Português (Portugal)](pt.md) · [Русский](ru.md) · [简体中文](zh-CN.md) · [தமிழ்](ta.md)

Si la interfaz está en inglés, elige **Language → Español**. El menú **Idioma** ofrece nueve opciones.
La aplicación de escritorio y el navegador recuerdan tu elección por separado. Esta preferencia se guarda fuera de los proyectos.

Esta página describe el código fuente actual, incluidas las nuevas herramientas de escritorio. La versión en línea puede variar. Consulta las [novedades](../../CHANGELOG.md).
La versión de escritorio **0.2.6** guarda los proyectos en JSON. Si compilas la aplicación de escritorio a partir del código fuente actual, el formato predeterminado para los proyectos nuevos es `.rtlb`.

<a id="your-first-gear-pair"></a>

## Tu primer par de engranajes

¿A qué velocidad gira una rueda de 60 dientes si la mueve un piñón de 20?

1. Descarga el [proyecto 20/60](../../examples/tools-01-base.config.json). En GitHub, elige **Download raw file**.
   En RatioLab, elige **Archivo → Abrir proyecto…** y selecciona el archivo `.json` que has guardado.
   Si prefieres empezar de cero, selecciona **Reductor de ejes paralelos** y **Dientes rectos** en el catálogo y pulsa **Usar modelo**.
2. En **Dimensiones**, configura el par de engranajes rectos de dentado exterior: 20 dientes en el piñón, 60 en la rueda y módulo de **2 mm**.
   En **Geometría avanzada del diente**, deja **Incremento de la distancia entre ejes** en **0 mm**.
   Para que el piñón gire a **1500 rpm**, escribe `1500` en el campo **Velocidad de entrada** y pulsa Intro.
3. Pulsa **Reproducir** y luego **Pausa**. Arrastra el control deslizante de fase para seguir el movimiento de los dientes mientras engranan.
   [Ver una captura del área de trabajo completa](../../assets/screenshots/workspace.png).

Por cada tres vueltas del piñón, la rueda da una: la **reducción es de 3:1**.
La relación entre la velocidad de entrada y la de salida es **−3:1**. El signo negativo indica que el piñón y la rueda giran en sentidos opuestos.
Comprueba que la rueda gira a **−500 rpm** y que la distancia entre ejes es de **80 mm**: `2 × (20 + 60) / 2`.

Prueba con **750 rpm** de entrada. La salida pasa a **−250 rpm** y se mantienen la relación de transmisión y la distancia entre ejes.
Compara los resultados con **Deshacer** y **Rehacer**. Después, guarda una copia con **Archivo → Guardar como…**.
Para [intercambiar proyectos editables con la aplicación web](../web-app.md#use-the-workspace), añade la extensión `.json` al nombre del archivo.

## Elige la transmisión

Consulta la [tabla de las 15 familias de mecanismos](../user-guide.md#active-catalog) o haz clic en la miniatura del modelo en RatioLab para abrir el catálogo ilustrado.

| Objetivo | Modelos de partida |
|---|---|
| Diseñar una sola rueda dentada | Rueda de dientes rectos, helicoidal o [de doble hélice](../technical/variants.md#double-helical-joined-and-separated), con las hélices unidas o separadas por una ranura central. |
| Conectar dos ejes paralelos | [Reductor de ejes paralelos](../technical/parallel.md) o [reductor de dentado interior](../technical/fixed-internal-root.md). |
| Mantener la entrada y la salida en el mismo eje | Reductor [planetario](../technical/variants.md#planetary-paired-internal-contact), [Wolfrom / 3K](../technical/wolfrom.md), [cicloidal](../tutorials/cycloidal-drive-generator.md) o [armónico](../technical/strain-wave.md). |
| Transmitir el movimiento entre ejes que se cortan o se cruzan | Par de engranajes [cónicos](../technical/bevel-pair.md), [hipoides](../technical/hypoid.md) o [frontales](../technical/face-gears.md), o bien [tornillo sin fin y corona](../technical/worm.md). |
| Repartir el movimiento o accionar una corredera | [Diferencial cónico](../technical/differential.md) o [piñón y cremallera](../technical/rack.md) de recorrido limitado. |

**¿Ya sabes qué relación de transmisión necesitas?** En los modelos compatibles de una sola etapa, abre [Buscar combinaciones…](../user-guide.md#find-geometric-combinations)
debajo del selector de modelos. Usa **Búsqueda rápida** para comparar diseños que se ajusten al espacio disponible.
Con **Búsqueda avanzada** puedes definir intervalos y pasos. Antes de aplicar una propuesta, comprueba si la búsqueda ha finalizado.

**¿Necesitas otra etapa?** Elige **Añadir etapa** en el catálogo. Con [Gestionar etapas](../user-guide.md#combine-stages)
puedes ordenar hasta cuatro etapas compatibles. Alterna entre los resultados de cada etapa y los totales del conjunto.

## Revisa el diseño en la aplicación de escritorio

Abre **Opciones de visualización** para ver secciones y vistas explosionadas. En **Herramientas** encontrarás las comprobaciones disponibles para tu modelo.

| Herramienta | Qué puedes comprobar |
|---|---|
| [Componentes y medición…](../user-guide.md#components-and-surface-measurements) | Aísla una pieza, mide la distancia entre superficies o comprueba los 80 mm entre los centros de los agujeros. Prepara una [ficha de inspección](../component-sheets.md) de la pieza. |
| [Comprobar interferencias…](../user-guide.md#check-interference) | Examina dos piezas en la posición muestreada en la que más se acercan. |
| [Metrología de engranajes…](../user-guide.md#theoretical-gear-metrology) | Calcula la cota Wildhaber sobre varios dientes o la medida sobre rodillos. Revisa los márgenes teóricos de contacto y comprueba en la pieza real si el instrumento tiene acceso axial. |
| [Calcular juego operativo…](../user-guide.md#solve-working-backlash) | Indica el juego operativo deseado para calcular la distancia entre ejes. Antes de aplicar el cambio, compara esa distancia y el **Grado de recubrimiento útil** en las columnas **Actual** y **Propuesta**. |
| [Lista de materiales](../user-guide.md#bill-of-materials) | Comprueba las cantidades y dimensiones de los rodamientos y elementos de fijación especificados. Identifica las uniones que aún debes definir en CAD. |
| [Informe de cálculo](../user-guide.md#calculation-report-and-model-notes) | Contrasta las velocidades, los pares y las cotas del dentado con las [ecuaciones de referencia](../technical/calculations.md). |
| [Notas del modelo](../user-guide.md#calculation-report-and-model-notes) | Revisa las hipótesis de cálculo, los avisos sobre la geometría y los requisitos de montaje del diseño. |

El lector muestra los capítulos en el idioma de la interfaz. Con **Texto completo**, **Copiar todo** y **Guardar TXT**
puedes consultar, copiar o guardar el informe de cálculo original íntegro en inglés.

**Antes de fabricar las piezas:** RatioLab modela la geometría nominal y el movimiento ideal. En el reductor armónico, la deformación se prescribe sin calcular la respuesta elástica.
Las mediciones se basan en un muestreo de las superficies. Una colisión entre dos posiciones muestreadas puede pasar inadvertida.
La precisión de los valores en pantalla no determina las tolerancias de fabricación. Consulta los [límites del modelo](../user-guide.md#accuracy-and-limitations)
y verifica los ajustes, la retención de las piezas y, cuando corresponda, las dimensiones de los chaveteros. Comprueba también la resistencia y la vida útil en las condiciones de servicio previstas.

## Exporta el diseño y continúa en CAD

[Exporta](../user-guide.md#save-load-and-export) el conjunto o las piezas seleccionadas como sólidos **STEP**, mallas **STL**
o perfiles **SVG/DXF** sin necesidad de una aplicación CAD. El paquete completo incluye el proyecto, las listas de componentes y los cálculos.

En la aplicación de escritorio puedes trabajar sin conexión o enviar el modelo a [SolidCraft](../user-guide.md#create-in-solidcraft) o a
[Autodesk Fusion](../fusion360.md). El complemento incluido para Fusion recibe los sólidos STEP y los parámetros.
Termina de definir las restricciones del ensamblaje en CAD. El [servidor MCP local](../mcp.md) incluido permite que un agente
edite proyectos y exporte archivos sin abrir la aplicación.

La [aplicación web](../web-app.md) realiza los cálculos en tu navegador con WebAssembly, Web Workers y WebGL.
Conserva los archivos JSON descargados: si borras los datos del sitio, puedes perder los borradores. Las conexiones nativas con CAD
y las actualizaciones de la aplicación son funciones de la versión de escritorio. El servidor MCP se ejecuta fuera del navegador.

<a id="download-and-install"></a>

## Descarga e instalación

La **versión de escritorio 0.2.6** incluye Python, GTK, todas las bibliotecas necesarias, nueve idiomas y fuentes para chino y tamil.

| Tu equipo | Descarga | Instalación |
|---|---|---|
| Windows 11, Intel/AMD de 64 bits | [Instalador de Windows](https://github.com/NoOneExceptEnderk/RatioLab/releases/download/v0.2.6/RatioLab-0.2.6-windows-x86_64-setup.exe) | Abre el instalador y luego inicia RatioLab desde el menú Inicio. |
| macOS 15 o posterior, Apple Silicon (M1 o posterior) | [DMG para Apple Silicon](https://github.com/NoOneExceptEnderk/RatioLab/releases/download/v0.2.6/RatioLab-0.2.6-macos-arm64.dmg) | Abre el DMG y arrastra RatioLab a Aplicaciones. |
| macOS 15 o posterior, Intel | [DMG para Intel](https://github.com/NoOneExceptEnderk/RatioLab/releases/download/v0.2.6/RatioLab-0.2.6-macos-x86_64.dmg) | Abre el DMG y arrastra RatioLab a Aplicaciones. |
| Ubuntu 24.04 o posterior u otra distribución de Linux compatible, x86-64 | [Paquete para Debian/Ubuntu](https://github.com/NoOneExceptEnderk/RatioLab/releases/download/v0.2.6/ratiolab_0.2.6_amd64.deb) · [Otro instalador para Linux](https://github.com/NoOneExceptEnderk/RatioLab/releases/download/v0.2.6/RatioLab-0.2.6-linux-x86_64.run) | Abre el archivo `.deb` con el instalador de software. Para el archivo `.run`, sigue la guía de instalación. |

Linux requiere glibc 2.39 o posterior. Todos los sistemas requieren un controlador gráfico compatible.
El instalador de Windows no está firmado. La aplicación para macOS lleva una firma ad hoc sin notarización de Apple.
Es posible que el sistema muestre un aviso de editor desconocido o bloquee el inicio.

[Guía de instalación, requisitos y desinstalación](../installation.md) · [Todos los archivos de la versión y sus sumas de verificación](https://github.com/NoOneExceptEnderk/RatioLab/releases/tag/v0.2.6) · [Historial de cambios](../../CHANGELOG.md)

## Documentación

Las guías principales y las referencias técnicas están en inglés.

- **Proyectos paso a paso:** [Reductor planetario](../tutorials/planetary-gear-generator.md) · [Reductor cicloidal](../tutorials/cycloidal-drive-generator.md) · [Más ejemplos](../../examples/) · [Ejercicios ilustrados de Herramientas para la versión de escritorio 0.2.2](../tutorials/tools.md)
- **Área de trabajo:** [Índice de la documentación](../README.md) · [Ajustes y temas](../preferences.md) · [Teclado y ratón](../keyboard-shortcuts.md)
- **Referencias técnicas:** [Conexiones de entrada y salida](../technical/io-models.md) · [Mecanizado de la cabeza de los dientes](../tooth-tips.md) · [Motor de cálculo en Rust y precisión numérica](../technical/rust-kernel.md)

## Comunidad

Visita el [sitio web](https://ratiolab.dev) o comparte tu diseño en [Discord](https://discord.gg/G8NVHNg6J).
Al [informar de un problema](https://github.com/NoOneExceptEnderk/RatioLab/issues), indica la versión de RatioLab, el sistema operativo
y los pasos para reproducirlo. Si puedes, adjunta un proyecto de ejemplo. Si una traducción resulta confusa, indica el idioma y adjunta una captura de pantalla.

[Aporta ejemplos, documentación, traducciones o código](../../CONTRIBUTING.md) · [Compilar desde el código fuente](../development.md) · [Código fuente](../../src/) · [Pruebas](../../tests/) · [Documentación](../)

[![Apoya a RatioLab en Ko-fi](https://ko-fi.com/img/githubbutton_sm.svg)](https://ko-fi.com/X0M22AB2SK)

## Licencia

Copyright © 2026 **NoOneExceptEnderk**. Distribuido bajo la [licencia GNU GPL, solo versión 3](../../LICENSE) (`GPL-3.0-only`).
Consulta [COPYRIGHT](../../COPYRIGHT) para ver las atribuciones y los avisos. Los componentes de terceros conservan sus propias licencias.
