# RatioLab

O RatioLab é uma aplicação gratuita e de código aberto para o projeto paramétrico de engrenagens e redutores.
Altere o número de dentes, observe em 3D o movimento da transmissão e exporte as peças para CAD ou impressão 3D.

**[Abrir no navegador](https://ratiolab.dev/app/)** · [Instalar no computador](#download-and-install) · [Experimentar o par 20/60](#your-first-gear-pair) · [Guia do utilizador em inglês](../user-guide.md)

<picture>
  <source media="(prefers-reduced-motion: reduce)" srcset="../../assets/screenshots/ratiolab-banner.png">
  <img src="../../assets/screenshots/ratiolab-banner.gif" alt="Redutor planetário de relação 4:1 no RatioLab: 20 rpm à entrada e 5 rpm à saída, no mesmo sentido. Na animação, os controlos do movimento aparecem por baixo dos resultados.">
</picture>

[Ver o redutor planetário em movimento (GIF)](../../assets/screenshots/ratiolab-banner.gif?raw=true)

[English](../../README.md) · [Italiano](../../README.it.md) · [Español](es.md) · [Français](fr.md) · [Deutsch](de.md) · Português (Portugal) · [Русский](ru.md) · [简体中文](zh-CN.md) · [தமிழ்](ta.md)

Se a interface estiver em inglês, escolha **Language → Português (Portugal)**. O menu **Idioma** oferece nove opções.
A aplicação para computador e o navegador guardam a preferência de forma independente, fora dos ficheiros de projeto.

Esta página descreve as funcionalidades do código-fonte atual, incluindo as novas ferramentas da aplicação para computador.
A versão disponível no site pode ser diferente. Consulte o [histórico de alterações](../../CHANGELOG.md).

A versão estável **0.2.6** para computador guarda os projetos em JSON.
Na aplicação para computador compilada a partir do código-fonte atual, o formato predefinido para novos projetos é `.rtlb`.

<a id="your-first-gear-pair"></a>

## O seu primeiro par de engrenagens

Um pinhão de 20 dentes aciona uma roda de 60 dentes. Qual é a velocidade de rotação da roda?

1. Transfira o [projeto 20/60](../../examples/tools-01-base.config.json). No GitHub, escolha **Download raw file**.
   No RatioLab, escolha **Ficheiro → Abrir projeto…** e selecione o ficheiro `.json` que guardou.
   Para começar do zero, selecione **Redutor de eixos paralelos** e **Dentes retos** no catálogo e clique em **Usar modelo**.
2. Em **Dimensões**, confirme os dados das duas rodas de dentado exterior: 20 dentes no pinhão, 60 na roda e módulo de **2 mm**.
   Em **Geometria avançada dos dentes**, mantenha o **Aumento da distância entre eixos** em **0 mm**.
   Para o pinhão rodar a **1 500 rpm**, introduza `1500` no campo **Velocidade de entrada** e prima Enter.
3. Clique em **Iniciar** e depois em **Pausa**. Arraste o cursor de fase para acompanhar o engrenamento dos dentes.
   [Veja a área de trabalho completa](../../assets/screenshots/workspace.png).

A roda dá uma volta por cada três voltas do pinhão: é uma **redução de 3:1**.
A relação de transmissão com sinal, obtida dividindo a velocidade de entrada pela de saída, é **−3:1**.
O sinal negativo indica que o pinhão e a roda giram em sentidos opostos.
Confirme a velocidade de saída de **−500 rpm** e a distância entre eixos de **80 mm**: `2 × (20 + 60) / 2`.

Experimente agora **750 rpm** à entrada. A velocidade de saída passa para **−250 rpm**.
A relação de transmissão e a distância entre eixos mantêm-se.
Use **Anular** e **Refazer** para comparar os resultados. Guarde uma cópia com **Ficheiro → Guardar como…**.
Para [editar o mesmo projeto no computador e no navegador](../web-app.md#use-the-workspace), use a extensão `.json`.

## Escolher a transmissão

Consulte a [tabela das 15 famílias de mecanismos](../user-guide.md#active-catalog) ou clique na miniatura do modelo no RatioLab para abrir o catálogo ilustrado.

| Objetivo | Modelos a considerar |
|---|---|
| Projetar uma roda dentada | Roda de dentes retos, de dentes helicoidais ou [de dupla hélice](../technical/variants.md#double-helical-joined-and-separated), com as hélices unidas ou separadas por uma ranhura. |
| Ligar dois veios paralelos | [Redutor de eixos paralelos](../technical/parallel.md) ou [par de engrenagens de dentado interior](../technical/fixed-internal-root.md). |
| Manter a entrada e a saída no mesmo eixo | Redutor [planetário](../technical/variants.md#planetary-paired-internal-contact), [Wolfrom / 3K](../technical/wolfrom.md), [cicloidal](../tutorials/cycloidal-drive-generator.md) ou [harmónico](../technical/strain-wave.md). |
| Transmitir movimento entre eixos concorrentes ou cruzados | Par de engrenagens [cónicas](../technical/bevel-pair.md), [hipoides](../technical/hypoid.md) ou [com roda frontal](../technical/face-gears.md), ou ainda [parafuso sem-fim e roda](../technical/worm.md). |
| Repartir o movimento ou acionar uma corrediça | [Diferencial cónico](../technical/differential.md) ou [pinhão e cremalheira](../technical/rack.md) de curso limitado. |

**Já sabe que relação de transmissão pretende?** Nos modelos compatíveis de um só estágio, abra [Encontrar combinações…](../user-guide.md#find-geometric-combinations)
por baixo do seletor de modelos. A **Pesquisa rápida** compara soluções dentro dos limites de espaço definidos.
Na **Pesquisa avançada**, pode definir intervalos e incrementos. Antes de aplicar uma proposta, confirme que a pesquisa terminou.

**Precisa de mais um estágio?** Escolha **Adicionar estágio** no catálogo. Em [Gerir estágios](../user-guide.md#combine-stages),
pode ordenar até quatro estágios compatíveis e alternar entre os resultados de cada estágio e os totais do conjunto.

## Verificar o projeto no computador

Use **Opções de visualização** para ver cortes e vistas explodidas. Abra **Ferramentas** para aceder às verificações disponíveis para o modelo.

| Ferramenta | O que verificar |
|---|---|
| [Componentes e medição…](../user-guide.md#components-and-surface-measurements) | Isole uma peça, meça a distância entre superfícies ou confirme os 80 mm entre os centros dos furos. Prepare uma [ficha de inspeção](../component-sheets.md) para a peça. |
| [Verificar interferências…](../user-guide.md#check-interference) | Entre as posições analisadas, identifique aquela em que as duas peças mais se aproximam e examine o par. |
| [Metrologia de engrenagens…](../user-guide.md#theoretical-gear-metrology) | Calcule a cota de Wildhaber sobre vários dentes ou a cota sobre rolos. Consulte as margens teóricas de contacto e confirme na peça se há espaço para introduzir o instrumento na direção axial. |
| [Calcular folga de funcionamento…](../user-guide.md#solve-working-backlash) | Introduza a folga de funcionamento pretendida para calcular a distância entre eixos. Antes de aplicar a alteração, compare essa distância e o **Grau de recobrimento útil** nas colunas **Atual** e **Proposto**. |
| [Lista de materiais](../user-guide.md#bill-of-materials) | Confirme as quantidades e dimensões dos rolamentos e elementos de fixação especificados. Identifique as ligações que falta definir em CAD. |
| [Relatório de cálculo](../user-guide.md#calculation-report-and-model-notes) | Verifique as velocidades, os binários e as cotas do dentado com base nas [equações de referência](../technical/calculations.md). |
| [Notas do modelo](../user-guide.md#calculation-report-and-model-notes) | Consulte as hipóteses de cálculo, os avisos sobre a geometria e os requisitos de montagem. |

O leitor apresenta os capítulos no idioma escolhido. Selecione **Texto integral** para ler o relatório de cálculo original em inglês.
Os comandos **Copiar tudo** e **Guardar TXT** também usam o relatório completo em inglês.

**Antes de fabricar as peças:** o RatioLab modela a geometria nominal e o movimento ideal. No redutor harmónico,
a deformação é imposta e o modelo não calcula a resposta elástica sob carga. As medições baseiam-se na amostragem
das superfícies. Podem ocorrer colisões entre duas posições analisadas. O número de casas decimais apresentado não define as tolerâncias de fabrico.

Estas verificações não certificam a segurança do conjunto nem a sua aptidão para fabrico.
Consulte os [limites do modelo](../user-guide.md#accuracy-and-limitations) e confirme os ajustamentos, as dimensões dos rasgos de chaveta e a retenção dos componentes.
Verifique a resistência e a vida útil nas condições de serviço previstas.

## Exportar e continuar o projeto em CAD

Use [Exportar](../user-guide.md#save-load-and-export) para guardar o conjunto ou as peças selecionadas como sólidos **STEP**,
malhas **STL** ou perfis **SVG/DXF**, mesmo sem uma aplicação CAD. O pacote completo inclui o projeto, as listas de componentes e os cálculos.

No computador, pode trabalhar sem ligação à Internet ou enviar modelos para o [SolidCraft](../user-guide.md#create-in-solidcraft)
ou o [Autodesk Fusion](../fusion360.md). O suplemento incluído para o Fusion recebe os sólidos STEP e os parâmetros.
Defina em CAD as restantes restrições de montagem. O [servidor MCP local](../mcp.md) incluído permite a um agente editar projetos e exportar ficheiros sem abrir a aplicação.

A [aplicação web](../web-app.md) faz os cálculos localmente no navegador com WebAssembly, Web Workers e WebGL.
Conserve os ficheiros JSON transferidos: ao limpar os dados do site, pode perder os rascunhos.
As ligações nativas a sistemas CAD e as atualizações da aplicação são exclusivas da versão para computador.
O servidor MCP funciona separadamente do navegador.

<a id="download-and-install"></a>

## Transferir e instalar

A **versão 0.2.6 para computador** inclui Python, GTK, todas as bibliotecas necessárias, nove idiomas e tipos de letra para chinês e tâmil.
Não precisa de transferir o código-fonte nem de instalar ferramentas de desenvolvimento.

| O seu computador | Transferência | O que fazer |
|---|---|---|
| Windows 11, Intel/AMD de 64 bits | [Instalador para Windows](https://github.com/NoOneExceptEnderk/RatioLab/releases/download/v0.2.6/RatioLab-0.2.6-windows-x86_64-setup.exe) | Abra o instalador e depois inicie o RatioLab a partir do menu Iniciar. |
| macOS 15+, Apple Silicon (M1 ou mais recente) | [DMG para Apple Silicon](https://github.com/NoOneExceptEnderk/RatioLab/releases/download/v0.2.6/RatioLab-0.2.6-macos-arm64.dmg) | Abra o DMG e arraste o RatioLab para Aplicações. |
| macOS 15+, Intel | [DMG para Intel](https://github.com/NoOneExceptEnderk/RatioLab/releases/download/v0.2.6/RatioLab-0.2.6-macos-x86_64.dmg) | Abra o DMG e arraste o RatioLab para Aplicações. |
| Ubuntu 24.04+ / Linux compatível, x86-64 | [Pacote Debian/Ubuntu](https://github.com/NoOneExceptEnderk/RatioLab/releases/download/v0.2.6/ratiolab_0.2.6_amd64.deb) · [Outro instalador para Linux](https://github.com/NoOneExceptEnderk/RatioLab/releases/download/v0.2.6/RatioLab-0.2.6-linux-x86_64.run) | Abra o ficheiro `.deb` com o seu instalador de software. Para o ficheiro `.run`, siga o guia de instalação. |

Em Linux, é necessária a glibc 2.39 ou posterior. Todos os sistemas requerem um controlador gráfico compatível.
O instalador para Windows não está assinado. A aplicação para macOS tem uma assinatura ad hoc, sem notarização da Apple.
O sistema pode apresentar um aviso de editor desconhecido ou impedir a abertura da aplicação.

[Guia de instalação, requisitos e desinstalação](../installation.md) · [Todos os ficheiros da versão e somas de verificação](https://github.com/NoOneExceptEnderk/RatioLab/releases/tag/v0.2.6) · [Histórico de alterações](../../CHANGELOG.md)

## Documentação

Os principais guias e as referências técnicas estão em inglês.

- **Projetos passo a passo:** [Redutor planetário](../tutorials/planetary-gear-generator.md) · [Redutor cicloidal](../tutorials/cycloidal-drive-generator.md) · [Mais exemplos](../../examples/) · [Exercícios ilustrados com as ferramentas da versão 0.2.2 para computador](../tutorials/tools.md)
- **Área de trabalho:** [Índice da documentação](../README.md) · [Definições e temas](../preferences.md) · [Teclado e rato](../keyboard-shortcuts.md)
- **Referências técnicas:** [Ligações de entrada e saída](../technical/io-models.md) · [Cabeça dos dentes](../tooth-tips.md) · [Motor de cálculo em Rust e precisão numérica](../technical/rust-kernel.md)

## Comunidade

Visite o [site do RatioLab](https://ratiolab.dev) ou partilhe um projeto no [Discord](https://discord.gg/G8NVHNg6J).
Ao [comunicar um problema](https://github.com/NoOneExceptEnderk/RatioLab/issues), indique a versão do RatioLab, o sistema operativo e os passos para reproduzir o problema. Se possível, anexe um projeto de exemplo.
Se uma tradução for pouco clara, indique o idioma e anexe uma captura de ecrã.

[Contribuir com exemplos, documentação, traduções ou código](../../CONTRIBUTING.md) · [Compilar a partir do código-fonte](../development.md) · [Código-fonte](../../src/) · [Testes](../../tests/) · [Documentação](../)

[![Apoie o RatioLab no Ko-fi](https://ko-fi.com/img/githubbutton_sm.svg)](https://ko-fi.com/X0M22AB2SK)

## Licença

Copyright © 2026 **NoOneExceptEnderk**. Licenciado nos termos da [GNU GPL, apenas na versão 3](../../LICENSE) (`GPL-3.0-only`).
Consulte [COPYRIGHT](../../COPYRIGHT) para conhecer as atribuições e os avisos legais. Os componentes de terceiros mantêm as respetivas licenças.
