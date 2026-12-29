# MHRS Universal Skin Builder

[English](README_EN.md) · 简体中文

**v5.3.0-rc.3 · PC / Steam 与 Switch / NSW**

## 项目介绍 / Overview

> **简单来说**，把带贴图的 PMX 模型和本项目的 Skill 压缩包一起交给 AI（如 DeepSeek）。在支持运行 Python 的环境里，准备好对应平台的模板后，AI 就能按 Skill 里的步骤自动制作外观。
>
> 如果遇到模型、贴图等问题，请在 [GitHub Issues](https://github.com/notmoer/MHRS-Universal-Skin-Builder_MHRS_skill/issues) 反馈，也可以联系 **1087819529** 或加入游戏交流群 **1104015645**。
>
> **In short**, give an AI assistant such as DeepSeek your PMX model, its textures and the Skill ZIP. With a Python environment and the matching platform templates, the assistant can follow the Skill instructions to build the outfit automatically.
>
> For model or texture issues, please report them on [GitHub Issues](https://github.com/notmoer/MHRS-Universal-Skin-Builder_MHRS_skill/issues), contact **1087819529**, or join the game discussion group **1104015645**.

把带贴图的人形 PMX 转换为《怪物猎人崛起：曙光》女性公会十字 `pl279` 外观候选。支持命令行和 AI 技能，离线制作，不自动安装或修改游戏文件。

The command line and AI skill both convert a rigged, textured humanoid PMX into an outfit for the female Guild Cross slot (`pl279`) in Monster Hunter Rise: Sunbreak. Conversion runs offline and leaves the game files untouched.

这是独立社区项目。请按**目标游戏**选版，而不是按运行 Python 的设备选版。例如，在电脑上为 Switch 制作外观也要下载 Switch 版。

Offline PMX outfit builder for the female Guild Cross slot. Choose the edition for the **target game**, not the machine running Python. This is an independent community project.

| 游戏目标 | 资源与贴图 | 使用说明 | English |
| --- | --- | --- | --- |
| PC / Steam | `natives/STM/` · linear BC7 | [PC 版](editions/mhrs-universal-skin-builder-pc/README.md) | [PC guide](editions/mhrs-universal-skin-builder-pc/README_EN.md) |
| Switch / NSW | `natives/NSW/` · GOB BC7 | [Switch 版](editions/mhrs-universal-skin-builder-switch/README.md) | [Switch guide](editions/mhrs-universal-skin-builder-switch/README_EN.md) |

两端的贴图排列和资源路径不同，不能只改名混用。公开版不含游戏模板、人物模型或贴图。请自备有权使用的兼容模板，参见 [PC 模板](editions/mhrs-universal-skin-builder-pc/docs/TEMPLATES.md) / [NSW 模板](editions/mhrs-universal-skin-builder-switch/docs/TEMPLATES.md)。

Renaming files cannot convert between the two texture layouts. Public downloads contain the tool, not a ready-to-install outfit. Supply your own model, textures and compatible templates that you have permission to use: [PC inventory](editions/mhrs-universal-skin-builder-pc/docs/TEMPLATES.md) · [Switch inventory](editions/mhrs-universal-skin-builder-switch/docs/TEMPLATES.md).

## 本次更新 / What’s new in v5.3.0-rc.3

**眼睛在预览里像两个黑洞？** 有些 PMX 在眼睛前放置了默认隐藏的表情或腮红贴花。旧版仍会导出这些面，预览时它们可能挡住眼睛，显示出背景色。眼睛贴图本身可能是完好的。

**Why did the eyes look like holes?** Some PMX models place hidden expression or blush decals in front of the eyes. Older builds exported these faces, which could obscure the eyes and show the preview background even when the eye textures were intact.

PC 和 Switch 版现在都会在减面前过滤 **PMX 材质漫反射 `alpha <= 0`** 的面，重算面索引和计数，不改原文件。判断依据是材质参数，不是贴图像素。如果某个材质初始 `alpha = 0`，即使切换表情后本应显示，也会被过滤。

Before decimation, both editions now exclude faces with **PMX material diffuse `alpha <= 0`** and rebuild the face ranges and counts in memory. This uses material alpha, not texture pixels. It also excludes initially hidden materials that a morph would reveal.

**如何复查 / How to check** — 使用原 PMX 和新输出目录重新制作，无需新增参数。查看 `pipeline_report.json` 的 `input.hidden_materials_removed` 数组：每项的 `name` 是材质名，`faces` 是移除的三角面数。`input.triangles` 为过滤后、减面前的三角面数。若没有剩余面，流程会在 `INPUT` 阶段停止；请核对源材质的可见性。

Rebuild from the original PMX into a fresh output directory. No new flag is needed. In `pipeline_report.json`, each entry in `input.hidden_materials_removed` lists the material `name` and removed triangle count (`faces`). `input.triangles` counts the triangles left before decimation. If none remain, the build stops at `INPUT`. Check the source material visibility.

透明并不等于不参与深度测试。旧版预览选中了离镜头更近的贴花，再把近乎透明的颜色与背景混合，后方的眼睛就无法显示。此前 Switch 的三个样本各过滤 4 个材质、286 个三角面（16,973 → 16,687），眼睛在预览中恢复显示。RC3 在双端用合成 PMX 复核了过滤逻辑，未做实机验证。

The closer decal won the depth test, so the preview blended it with the background instead of showing the eye behind it. In three earlier Switch samples, excluding 286 triangles across four materials per model (16,973 → 16,687) restored the eyes in the previews. RC3 regression tests used synthetic PMX data on both editions. In-game behavior remains unverified.

## 快速开始

### 使用 AI 技能 / Using the AI skill

在支持本地 Python 的技能环境中，按目标平台加载 [PC Skill](editions/mhrs-universal-skin-builder-pc/SKILL.md) 或 [Switch Skill](editions/mhrs-universal-skin-builder-switch/SKILL.md)。准备好模板和模型包后，可直接指定模式和需要返回的文件。

Load the matching skill in an environment that can run Python locally. Prepare the templates and model archive, then specify the mode and the files you want back. For example:

> 使用模式 3 将 `model.zip` 制作为高清静态外观。通过离线检查后返回外观包和验证报告，不要安装。<br>
> Use mode 3 to build a static outfit from `model.zip` with high-quality textures. If offline checks pass, return the outfit package and verification report without installing anything.

### 首次制作 / Quick start

1. **选包 / Choose a package** — 解压 `Skill` 后，进入同时包含 `scripts/` 和 `requirements.txt` 的目录。<br>
   Download the matching `Skill` ZIP from [Releases](https://github.com/notmoer/MHRS-Universal-Skin-Builder_MHRS_skill/releases), extract it and open a terminal in the folder containing `scripts/` and `requirements.txt`. If using the repository, open the matching folder under `editions/`. `Source` also includes tests and packaging tools. Use Python 3.10 or later (3.12 recommended).
2. **准备输入 / Prepare the input** — 把对应平台的模板文件直接放入 `template/`。示例中的 `model.zip` 包含 PMX 和贴图，需保留贴图相对路径。<br>
   Place the matching template files directly in `template/`. Put your PMX and textures in `model.zip`, preserving relative paths. If several models are present, specify one with `--select "models/hero.pmx"` using its actual path inside the ZIP.
3. **运行示例 / Run the example** — 下方命令依次安装依赖、检查静态模板、生成静态外观并独立回读。若有多个模型，用 `--select` 指定包内路径。每次运行都要换用不存在的输出目录。<br>
   The commands below install dependencies, check the static template, build the outfit and verify it independently. Choose a new output directory for every run and use the same path for `--out` and `--root`.

从 [Releases](https://github.com/notmoer/MHRS-Universal-Skin-Builder_MHRS_skill/releases) 选择对应平台的 `Skill` 工具包，或在本仓库 `editions/` 中进入对应目录。`Source` 另含完整测试和打包工具。推荐 Python 3.12，最低 3.10。准备好模板后运行：

```sh
python -m pip install -r requirements.txt
python -B scripts/doctor.py --require static
python -B scripts/run_pipeline.py --choice 3 --input model.zip --out output/demo --quality high
python -B scripts/verify_output.py --root output/demo
```

| 选择 | 结果 |
| --- | --- |
| `1` | 自动局部物理，需完整模板，实际部位以回读报告为准 |
| `2` | 导出 Blender 4.0+ 手绘工程，等待另存回传，不是最终成品 |
| `3` | 静态外观，保留人体动作，无局部物理；无需 Blender |

### 模式与回传 / Modes and resuming a project

切换模式时，按表修改检查参数和制作编号。物理成品复验时加上 `--require-physics`。<br>
When switching modes, change both the check and the build options as shown below. Add `--require-physics` when verifying a physics build.

| `--choice` | `doctor.py --require` | Result |
| --- | --- | --- |
| `1` | `physics` | Assign secondary motion automatically. Check the physics report for the parts that received weights. |
| `2` | `manual` | Export a Blender 4.0+ weight-painting project. `WAIT_BLEND` means the build is paused. |
| `3` | `static` | Follow body motion without independent secondary motion. No Blender installation is needed. |

**手绘回传 / Resume mode 2** — 在 Blender 中只绘制指定组的权重，另存为 `painted.blend`。保留原模型、拟合与减面设置，回传时不再传 `--choice`。下例沿用默认设置。

Paint only the indicated weight groups and save a copy as `painted.blend`. Keep the original model, fitting and decimation settings. Omit `--choice` when resuming. This example assumes the default fitting and decimation settings.

```sh
python -B scripts/run_pipeline.py --physics template --input model.zip --resume-blend painted.blend --out output/painted
python -B scripts/verify_output.py --root output/painted --require-physics
```

**检查结果 / Check the result** — 查看输出目录的 `pipeline_report.json`。`WAIT_BLEND` 不是成品；通过后在 `candidate/delivery/` 取包。PC 优先选散件 ZIP，Switch 按加载器要求选 PAK。

Check `pipeline_report.json` for `PUBLISH` and `publishable=true` before opening `candidate/delivery/`. Prefer the loose-file ZIP on PC or the PAK if required by your Switch loader. Never load both for the same outfit.

工具支持骨架适配、高密度模型减面、区域权重修复、图集重排和成品回读。结果在新输出目录下，`PUBLISH` 和 `publishable=true` 表示通过离线检查，**不代表游戏内验证**。PAK 和散件不要叠加加载。

The builder adapts the rig, simplifies dense meshes, repairs skin weights by region, repacks texture atlases and checks the exported files. Offline checks do not establish in-game compatibility.

## 当前版本局限 / Limitations in v5.3.0-rc.3

- **槽位与格式 / Slot and format** — 仅支持女性公会十字 `pl279`。不直接导入 FBX、VRM 或普通 `.blend`；回传仅接受本工具导出的工程。<br>
  Only the female Guild Cross slot (`pl279`) is supported. FBX, VRM and arbitrary Blender files are not direct inputs. Only projects exported by this tool can be resumed.
- **模板 / Templates** — 静态模式需要 8 个兼容文件；自动物理和手绘还需匹配的 CHAIN、JCNS，共 10 个。仅文件名相同不代表兼容。<br>
  Static builds need eight compatible files. Automatic and painted physics builds need ten, including matching CHAIN and JCNS files. Matching filenames alone are not enough.
- **物理与表情 / Physics and expressions** — 头发、裙摆、胸部能否独立摆动取决于源骨骼、权重与模板链。不会移植 PMX 刚体、关节、布料自碰撞或表情。<br>
  Hair, skirt and chest motion depends on the source rig, weights and template chains. PMX rigid bodies, joints, cloth self-collision and facial expressions are not transferred.
- **模型复杂度 / Mesh complexity** — 默认超过 26 万顶点或 49 万三角面时尝试减面。若无法保留必要边界或通过变形检查，制作可能停止。`--quality high` 只控制贴图质量。<br>
  By default, decimation starts above 260,000 vertices or 490,000 triangles. A build can stop if protected boundaries cannot be preserved or deformation checks fail. `--quality high` affects textures, not the mesh budget.
- **实机表现 / In-game behavior** — `runtime=UNVERIFIED` 表示尚未实机验证。请在目标游戏中检查贴图、下蹲和翻滚时的穿模、物理回弹及换装稳定性。<br>
  `runtime=UNVERIFIED` means the result has not been tested in-game. Check textures, clipping during crouches and rolls, secondary motion after sudden stops, and stability when changing equipment.

## 开发、许可和反馈

- [贡献与测试](CONTRIBUTING.md) · [维护说明](docs/MAINTAINERS.md) · [安全与隐私](SECURITY.md) · [行为规范](CODE_OF_CONDUCT.md)
- [GPL-3.0-only](LICENSE) · [来源与第三方声明](THIRD_PARTY_NOTICES.md) · [NOTICE](NOTICE.md)。软件许可不授予游戏资源或第三方模型的再分发权。
- 反馈请注明目标平台与版本，仅粘贴人工检查过的脱敏摘要，不要公开模型、原始日志或私有路径。
