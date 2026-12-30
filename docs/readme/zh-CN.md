# RatioLab

RatioLab 是一款免费开源的齿轮与减速器参数化设计软件。你可以调整齿数，在 3D 视图中观察传动机构的运转，再导出零件模型，用于 CAD 设计或 3D 打印。

**[打开网页版](https://ratiolab.dev/app/)** · [安装桌面版](#download-and-install) · [试用 20/60 齿轮副示例](#your-first-gear-pair) · [用户指南（英文）](../user-guide.md)

<picture>
  <source media="(prefers-reduced-motion: reduce)" srcset="../../assets/screenshots/ratiolab-banner.png">
  <img src="../../assets/screenshots/ratiolab-banner.gif" alt="RatioLab 中的行星齿轮箱：减速比为 4:1，输入转速为 20 rpm，输出转速为 5 rpm，输入轴与输出轴同向旋转。动画中，运动控制栏位于计算结果下方。">
</picture>

[查看行星齿轮箱运转动画（GIF）](../../assets/screenshots/ratiolab-banner.gif?raw=true)

[English](../../README.md) · [Italiano](../../README.it.md) · [Español](es.md) · [Français](fr.md) · [Deutsch](de.md) · [Português (Portugal)](pt.md) · [Русский](ru.md) · 简体中文 · [தமிழ்](ta.md)

**语言**菜单提供九种界面语言。若当前界面为英文，选择 **Language → 简体中文** 即可切换到中文。桌面版和网页版分别保存语言偏好，这项设置不写入项目文件。

本页以当前源代码为准，涵盖桌面版新增的工具。已上线的网页版功能可能有所不同，详情见[更新日志](../../CHANGELOG.md)。
桌面稳定版 **0.2.6** 以 JSON 格式保存项目。用当前源代码构建的桌面版默认以 `.rtlb` 格式保存新项目。

<a id="your-first-gear-pair"></a>

## 设计第一对齿轮

用一个 20 齿的小齿轮带动一个 60 齿的大齿轮，大齿轮的转速和转向如何？

1. 在 GitHub 上打开 [20/60 示例项目](../../examples/tools-01-base.config.json)，单击 **Download raw file** 下载文件。
   在 RatioLab 中选择“**文件 → 打开项目…**”，选中刚下载的 `.json` 文件。
   也可以从头建模：单击左上角的模型缩略图，在模型目录中依次选择**平行轴减速器**和**直齿**，再单击**使用模型**。
2. 在**尺寸**选项卡中设置或核对这对外啮合直齿轮的参数：小齿轮 20 齿，大齿轮 60 齿，模数 **2 mm**。
   展开**高级齿形几何**，确认中心距增量为 **0 mm**。
   在计算结果下方的输入转速框中键入 `1500` 并按回车键，将小齿轮的转速设为 **1500 rpm**。
3. 单击**播放**，再单击**暂停**。拖动参考相位滑块，观察轮齿进入和退出啮合的过程。
   [查看完整的工作区截图](../../assets/screenshots/workspace.png)。

小齿轮每转 3 圈，大齿轮转 1 圈，**减速比为 3:1**。带符号的传动比（输入转速与输出转速之比）为 **−3:1**，负号表示两轮转向相反。
大齿轮的转速应为 **−500 rpm**。两轴的中心距应为 **80 mm**，计算式为 `2 × (20 + 60) / 2`。

将输入转速改为 **750 rpm**。此时输出转速变为 **−250 rpm**，传动比和中心距保持不变。
用**撤销**和**重做**对比两次结果，然后选择“**文件 → 另存为...**”保存副本。
如需[在桌面版和网页版之间交换可编辑的项目](../web-app.md#use-the-workspace)，请将文件扩展名设为 `.json`。

## 选择传动机构

查阅 [15 类机构一览表](../user-guide.md#active-catalog)，或在 RatioLab 中单击模型缩略图，打开带插图的模型目录。

| 设计目标 | 可选模型 |
|---|---|
| 设计单个齿轮 | 直齿轮、斜齿轮或[双斜齿轮](../technical/variants.md#double-helical-joined-and-separated)。双斜齿轮上两段旋向相反的轮齿可以直接相接，也可以用中间槽隔开。 |
| 连接两根平行轴 | [平行轴减速器](../technical/parallel.md)或[内啮合齿轮副](../technical/fixed-internal-root.md)。 |
| 使输入轴与输出轴同轴 | [行星齿轮箱](../technical/variants.md#planetary-paired-internal-contact)、[Wolfrom / 3K 减速器](../technical/wolfrom.md)、[摆线减速器](../tutorials/cycloidal-drive-generator.md)或[谐波减速器](../technical/strain-wave.md)。 |
| 在相交轴或交错轴之间传递运动 | [锥齿轮副](../technical/bevel-pair.md)、[准双曲面齿轮副](../technical/hypoid.md)、[面齿轮副](../technical/face-gears.md)或[蜗杆与蜗轮](../technical/worm.md)。 |
| 分配运动或驱动直线滑台 | [锥齿轮差速器](../technical/differential.md)（腕部型或经典型）或行程有限的[齿轮齿条机构](../technical/rack.md)。 |

**已知目标传动比？** 在模型选择器下方单击“[查找组合…](../user-guide.md#find-geometric-combinations)”。此功能适用于部分单级模型。
**快速搜索**会在指定的外形尺寸限制内比较方案。用**高级搜索**可以逐项设置参数范围和步长。应用方案前，先确认搜索是否覆盖了整个设定范围。

**需要多级传动？** 在模型目录中选择**添加一级**。在弹出的窗口中按需调整各级的顺序，再次单击**添加一级**确认。之后可通过“[管理传动级](../user-guide.md#combine-stages)”重新排列各级。最多可组合四个兼容的传动级。
你可以分别查看各级的计算结果，也可以查看整个装配体的汇总结果。

## 在桌面版中检查设计

在**显示选项**中查看剖视图和爆炸图。打开**工具**菜单，选择适用于当前模型的检查工具。

| 工具 | 检查方法 |
|---|---|
| [零部件 / 测量…](../user-guide.md#components-and-surface-measurements) | 单独显示某个零件，测量两个表面上所选点之间的距离，或核对示例中两个轴孔的中心距是否为 80 mm。还可以为单个零件制作[检验表](../component-sheets.md)。 |
| [检查干涉…](../user-guide.md#check-interference) | 找出两个零件间距最小的采样位置，检查它们在该处是否发生干涉。 |
| [齿轮测量…](../user-guide.md#theoretical-gear-metrology) | 按跨齿数计算公法线长度，或按量棒直径计算跨棒尺寸。核对理论接触点到有效渐开线两端的余量，并在实物上确认量具能否沿轴向就位。 |
| [计算工作侧隙…](../user-guide.md#solve-working-backlash) | 输入所需的工作侧隙，计算相应的中心距。应用更改前，对比**当前值**和**建议值**两列中的中心距和**有效重合度**。 |
| [物料清单](../user-guide.md#bill-of-materials) | 核对已选轴承和紧固件的规格与数量，查看哪些连接部位还需在 CAD 中完善。 |
| [计算报告](../user-guide.md#calculation-report-and-model-notes) | 对照[计算公式](../technical/calculations.md)核对转速、转矩和轮齿尺寸。 |
| [模型说明](../user-guide.md#calculation-report-and-model-notes) | 查看本设计的计算假设、几何警告和装配要求。 |

报告阅读器的前四章使用所选的界面语言。选择**全文**可查看完整的英文计算报告原文。在任一章节使用**全部复制**或**保存 TXT**，得到的都是完整的英文原文。

**加工前请注意：** RatioLab 模拟的是名义几何形状和理想运动。表面测量基于采样数据，干涉检查可能漏掉相邻采样位置之间的碰撞。
谐波传动采用预设的变形，不求解弹性响应。显示精度不能作为加工公差。
仅凭模拟结果无法判定机构能否安全运行。请先了解[精度与适用范围](../user-guide.md#accuracy-and-limitations)，再根据实际工况校核配合、固定方式、强度、承载能力和使用寿命。

## 导出模型与连接 CAD

无需安装 CAD 软件，即可将整个装配体或选定的零件[导出](../user-guide.md#save-load-and-export)为 **STEP** 实体、**STL** 网格或 **SVG/DXF** 轮廓。完整导出包还包含项目文件、零部件清单和计算结果。

桌面版支持离线工作，也可以将模型发送到 [SolidCraft](../user-guide.md#create-in-solidcraft) 或 [Autodesk Fusion](../fusion360.md)。
随附的 Fusion 插件可接收 STEP 实体和模型参数。请在 CAD 中补全装配约束。
通过随附的[本地 MCP 服务器](../mcp.md)，智能体可以在不启动图形界面的情况下编辑项目和导出文件。

[网页版](../web-app.md)使用 WebAssembly、Web Workers 和 WebGL 在浏览器中进行本地计算和渲染。
请保留下载的 JSON 文件，清除网站数据可能会删除草稿。原生 CAD 连接和应用更新仅在桌面版中提供。MCP 服务器独立于浏览器运行。

<a id="download-and-install"></a>

## 下载与安装

**桌面稳定版 0.2.6** 支持九种界面语言，安装包已包含 Python、GTK、所有必需的库以及显示中文和泰米尔文所需的字体。无需下载源代码或安装开发工具。

| 系统与处理器 | 下载 | 安装步骤 |
|---|---|---|
| Windows 11，64 位 Intel/AMD | [Windows 安装程序](https://github.com/NoOneExceptEnderk/RatioLab/releases/download/v0.2.6/RatioLab-0.2.6-windows-x86_64-setup.exe) | 运行安装程序，然后从“开始”菜单启动 RatioLab。 |
| macOS 15 或更高版本，Apple 芯片（M1 或更新型号） | [Apple 芯片版 DMG](https://github.com/NoOneExceptEnderk/RatioLab/releases/download/v0.2.6/RatioLab-0.2.6-macos-arm64.dmg) | 打开 DMG，将 RatioLab 拖入“应用程序”文件夹。 |
| macOS 15 或更高版本，Intel | [Intel 版 DMG](https://github.com/NoOneExceptEnderk/RatioLab/releases/download/v0.2.6/RatioLab-0.2.6-macos-x86_64.dmg) | 打开 DMG，将 RatioLab 拖入“应用程序”文件夹。 |
| Ubuntu 24.04 或更高版本，或兼容的 Linux 发行版，x86-64 | [Debian/Ubuntu 软件包](https://github.com/NoOneExceptEnderk/RatioLab/releases/download/v0.2.6/ratiolab_0.2.6_amd64.deb) · [其他 Linux 发行版安装程序](https://github.com/NoOneExceptEnderk/RatioLab/releases/download/v0.2.6/RatioLab-0.2.6-linux-x86_64.run) | 用系统的软件安装工具打开 `.deb` 文件。使用 `.run` 文件时，请按安装指南操作。 |

各平台的安装包通过相应平台的自动化检查后才会发布，检查结果见发布说明。
Linux 需要 glibc 2.39 或更高版本。所有系统都需要兼容的显卡驱动程序。
Windows 安装程序未签名；macOS 版采用临时签名，未经 Apple 公证。系统可能会显示“未知发布者”警告或阻止应用启动。

[安装指南、系统要求与卸载方法](../installation.md) · [全部发布文件及校验和](https://github.com/NoOneExceptEnderk/RatioLab/releases/tag/v0.2.6) · [更新日志](../../CHANGELOG.md)

## 文档

主要指南和技术参考以英文编写。桌面版 0.2.2 的工具图文教程提供简体中文版，部分操作与当前版本有所不同。

- **项目实例：** [行星齿轮箱](../tutorials/planetary-gear-generator.md) · [摆线减速器](../tutorials/cycloidal-drive-generator.md) · [更多示例](../../examples/) · [桌面版 0.2.2 工具图文教程](../tutorials/tools.md)
- **工作区：** [文档索引](../README.md) · [设置与主题](../preferences.md) · [键盘和鼠标操作](../keyboard-shortcuts.md)
- **技术参考：** [输入与输出连接](../technical/io-models.md) · [齿顶加工](../tooth-tips.md) · [Rust 计算引擎与数值精度](../technical/rust-kernel.md)

## 社区

访问[官方网站](https://ratiolab.dev)，或在 [Discord](https://discord.gg/G8NVHNg6J) 上分享设计。
[报告问题](https://github.com/NoOneExceptEnderk/RatioLab/issues)时，请注明 RatioLab 版本、操作系统和复现步骤，并尽可能附上示例项目。如遇到表意不清的翻译，请注明界面语言并附上截图。

[贡献示例、文档、翻译或代码](../../CONTRIBUTING.md) · [从源代码构建](../development.md) · [源代码](../../src/) · [测试](../../tests/) · [文档](../)

[![在 Ko-fi 上支持 RatioLab](https://ko-fi.com/img/githubbutton_sm.svg)](https://ko-fi.com/X0M22AB2SK)

## 许可证

版权所有 © 2026 **NoOneExceptEnderk**。本软件按 [GNU GPL 第 3 版](../../LICENSE)（仅限第 3 版，`GPL-3.0-only`）授权。
署名和相关声明见 [COPYRIGHT](../../COPYRIGHT)。第三方组件保留各自的许可证。
