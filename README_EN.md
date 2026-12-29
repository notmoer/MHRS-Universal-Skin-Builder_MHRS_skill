# MHRS Universal Skin Builder

[简体中文](README.md) · English

**v5.3.0-rc.3 · PC / Steam and Switch / NSW**

## 项目介绍 / Overview

> **In short**, give an AI assistant such as DeepSeek your PMX model, its textures and the Skill ZIP. With a Python environment and the matching platform templates, the assistant can follow the Skill instructions to build the outfit automatically.
>
> For model or texture issues, please report them on [GitHub Issues](https://github.com/notmoer/MHRS-Universal-Skin-Builder_MHRS_skill/issues), contact **1087819529**, or join the game discussion group **1104015645**.
>
> **简单来说**，把带贴图的 PMX 模型和本项目的 Skill 压缩包一起交给 AI（如 DeepSeek）。在支持运行 Python 的环境里，准备好对应平台的模板后，AI 就能按 Skill 里的步骤自动制作外观。
>
> 如果遇到模型、贴图等问题，请在 [GitHub Issues](https://github.com/notmoer/MHRS-Universal-Skin-Builder_MHRS_skill/issues) 反馈，也可以联系 **1087819529** 或加入游戏交流群 **1104015645**。

把带贴图的人形 PMX 转换为《怪物猎人崛起：曙光》女性公会十字 `pl279` 外观候选。支持命令行和 AI 技能，离线制作，不自动安装或修改游戏文件。

Convert a rigged, textured humanoid PMX into a Monster Hunter Rise: Sunbreak female Guild Cross `pl279` outfit candidate. Supports command-line and AI-skill workflows, runs offline, and never installs or modifies game files automatically.

这是独立社区项目。请按**目标游戏**选版，而不是按运行 Python 的设备选版。例如，在电脑上为 Switch 制作外观也要下载 Switch 版。

Choose the edition for the **target game**, not the machine running Python. This is an independent community project.

| Game target | Resources & textures | Guide | 中文 |
| --- | --- | --- | --- |
| PC / Steam | `natives/STM/` · linear BC7 | [PC guide](editions/mhrs-universal-skin-builder-pc/README_EN.md) | [PC 版](editions/mhrs-universal-skin-builder-pc/README.md) |
| Switch / NSW | `natives/NSW/` · GOB BC7 | [Switch guide](editions/mhrs-universal-skin-builder-switch/README_EN.md) | [Switch 版](editions/mhrs-universal-skin-builder-switch/README.md) |

两端的贴图排列和资源路径不同，不能只改名混用。公开版不含游戏模板、人物模型或贴图。请自备有权使用的兼容模板，参见 [PC 模板](editions/mhrs-universal-skin-builder-pc/docs/TEMPLATES.md) / [NSW 模板](editions/mhrs-universal-skin-builder-switch/docs/TEMPLATES.md)。

The two editions use different texture layouts and resource paths and cannot be interchanged by renaming. Public builds do not include game templates, character models, or textures. Supply your own compatible templates that you are entitled to use; see [PC templates](editions/mhrs-universal-skin-builder-pc/docs/TEMPLATES.md) / [NSW templates](editions/mhrs-universal-skin-builder-switch/docs/TEMPLATES.md).

## What’s new in v5.3.0-rc.3 / 本次更新

**Why did the eyes look like holes?** Some PMX models place hidden expression or blush decals in front of the eyes. Older builds exported these faces, which could obscure the eyes and show the preview background even when the eye textures were intact.

**眼睛在预览里像两个黑洞？** 有些 PMX 在眼睛前放置了默认隐藏的表情或腮红贴花。旧版仍会导出这些面，预览时它们可能挡住眼睛，显示出背景色。眼睛贴图本身可能是完好的。

Before decimation, both editions now exclude faces with **PMX material diffuse `alpha <= 0`** and rebuild the face ranges and counts in memory. This uses material alpha, not texture pixels. It also excludes initially hidden materials that a morph would reveal.

PC 和 Switch 版现在都会在减面前过滤 **PMX 材质漫反射 `alpha <= 0`** 的面，重算面索引和计数，不改原文件。判断依据是材质参数，不是贴图像素。如果某个材质初始 `alpha = 0`，即使切换表情后本应显示，也会被过滤。

**How to check / 如何复查** — Rebuild from the original PMX into a fresh output directory. No new flag is needed. In `pipeline_report.json`, each entry in `input.hidden_materials_removed` lists the material `name` and removed triangle count (`faces`). `input.triangles` counts the triangles left before decimation. If none remain, the build stops at `INPUT`. Check the source material visibility.

使用原 PMX 和新输出目录重新制作，无需新增参数。查看 `pipeline_report.json` 的 `input.hidden_materials_removed` 数组：每项的 `name` 是材质名，`faces` 是移除的三角面数。`input.triangles` 为过滤后、减面前的三角面数。若没有剩余面，流程会在 `INPUT` 阶段停止；请核对源材质的可见性。

The closer decal won the depth test, so the preview blended it with the background instead of showing the eye behind it. In three earlier Switch samples, excluding 286 triangles across four materials per model (16,973 → 16,687) restored the eyes in the previews. RC3 regression tests used synthetic PMX data on both editions. In-game behavior remains unverified.

透明并不等于不参与深度测试。旧版预览选中了离镜头更近的贴花，再把近乎透明的颜色与背景混合，后方的眼睛就无法显示。此前 Switch 的三个样本各过滤 4 个材质、286 个三角面（16,973 → 16,687），眼睛在预览中恢复显示。RC3 在双端用合成 PMX 复核了过滤逻辑，未做实机验证。

## Quick start

### 使用 AI 技能 / Using the AI skill

在支持本地 Python 的技能环境中，按目标平台加载 [PC Skill](editions/mhrs-universal-skin-builder-pc/SKILL.md) 或 [Switch Skill](editions/mhrs-universal-skin-builder-switch/SKILL.md)。准备好模板和模型包后，可直接指定模式和需要返回的文件。

Load the matching skill in an environment that can run Python locally. Prepare the templates and model archive, then specify the mode and the files you want back. For example:

> 使用模式 3 将 `model.zip` 制作为高清静态外观。通过离线检查后返回外观包和验证报告，不要安装。<br>
> Use mode 3 to build a static outfit from `model.zip` with high-quality textures. If offline checks pass, return the outfit package and verification report without installing anything.

### 首次制作 / First build

解压目标平台的 `Skill`，进入同时包含 `scripts/` 和 `requirements.txt` 的目录。把模板文件直接放入 `template/`，把 PMX 和贴图按原相对路径打包为 `model.zip`。多模型包请用 `--select "models/hero.pmx"` 指定实际路径。每次使用新的输出目录。

Open a terminal in the folder containing `scripts/` and `requirements.txt`. Place the matching template files directly in `template/`. Pack the PMX and its textures in `model.zip` without changing relative paths. For multiple models, use `--select "models/hero.pmx"` with the actual path. Use a fresh output directory for every run.

下方命令依次安装依赖、检查静态模板、制作静态外观并独立回读。推荐 Python 3.12，最低 3.10。开发与测试可下载 `Source`。

Pick the matching `Skill` bundle for your platform from [Releases](https://github.com/notmoer/MHRS-Universal-Skin-Builder_MHRS_skill/releases), or open the relevant directory under `editions/` in this repository. `Source` also includes the full tests and packaging tools. Python 3.12 is recommended; 3.10 is the minimum. After preparing a template, run:

```sh
python -m pip install -r requirements.txt
python -B scripts/doctor.py --require static
python -B scripts/run_pipeline.py --choice 3 --input model.zip --out output/demo --quality high
python -B scripts/verify_output.py --root output/demo
```

| Choice | Result |
| --- | --- |
| `1` | Automatic local physics; requires a complete template, and actual parts are determined by the read-back report |
| `2` | Exports a Blender 4.0+ painting project and waits for save-back; this is not a finished outfit |
| `3` | Static outfit that keeps body motion without local physics; Blender is not required |

### 模式与回传 / Modes and resuming a project

切换模式时，按表修改检查参数和制作编号。物理成品复验时加上 `--require-physics`。<br>
When switching modes, change both the check and the build options as shown below. Add `--require-physics` when verifying a physics build.

| `--choice` | `doctor.py --require` | 制作方式 |
| --- | --- | --- |
| `1` | `physics` | 自动分配局部物理权重，实际部位以报告为准。 |
| `2` | `manual` | 用 Blender 4.0+ 手绘权重，出现 `WAIT_BLEND` 后按下方步骤继续。 |
| `3` | `static` | 随人体骨架运动，无独立摆动，无需 Blender。 |

**手绘回传 / Resume mode 2** — 在 Blender 中只绘制指定组的权重，另存为 `painted.blend`。保留原模型、拟合与减面设置，回传时不再传 `--choice`。下例沿用默认设置。

Paint only the indicated weight groups and save a copy as `painted.blend`. Keep the original model, fitting and decimation settings. Omit `--choice` when resuming. This example assumes the default fitting and decimation settings.

```sh
python -B scripts/run_pipeline.py --physics template --input model.zip --resume-blend painted.blend --out output/painted
python -B scripts/verify_output.py --root output/painted --require-physics
```

**检查结果 / Check the result** — 查看输出目录的 `pipeline_report.json`。`WAIT_BLEND` 不是成品；通过后在 `candidate/delivery/` 取包。PC 优先选散件 ZIP，Switch 按加载器要求选 PAK。

Check `pipeline_report.json` for `PUBLISH` and `publishable=true` before opening `candidate/delivery/`. Prefer the loose-file ZIP on PC or the PAK if required by your Switch loader. Never load both for the same outfit.

The tool supports skeleton adaptation, high-density mesh decimation, regional skin-weight repair, atlas repacking, and output read-back. Results are written to a new output directory. `PUBLISH` and `publishable=true` mean offline checks passed and **do not represent in-game validation**. Do not load PAK and loose files together.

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

## Development, license, and feedback

- [Contributing & tests](CONTRIBUTING.md) · [Maintainer notes](docs/MAINTAINERS.md) · [Security & privacy](SECURITY.md) · [Code of Conduct](CODE_OF_CONDUCT.md)
- [GPL-3.0-only](LICENSE) · [Third-party notices](THIRD_PARTY_NOTICES.md) · [NOTICE](NOTICE.md). The software license does not grant redistribution rights for game assets or third-party models.
- When reporting issues, include the target platform and version, and paste only a manually reviewed, sanitized summary. Do not publish models, raw logs, or private paths.
