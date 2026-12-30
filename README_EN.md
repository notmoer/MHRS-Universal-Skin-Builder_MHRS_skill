# MHRS Universal Skin Builder

[简体中文](README.md) · English

[**Download v6.0.0-rc.5**](https://github.com/notmoer/MHRS-Universal-Skin-Builder_MHRS_skill/releases/tag/v6.0.0-rc.5) · PC / Steam · Switch / NSW

## 项目介绍 / Overview

> **In short**, give an AI assistant such as DeepSeek your PMX model, its textures and the Skill ZIP. With a Python environment and the matching Skill ZIP, the assistant can follow the Skill instructions to build the outfit automatically.
>
> For model or texture issues, please report them on [GitHub Issues](https://github.com/notmoer/MHRS-Universal-Skin-Builder_MHRS_skill/issues), contact **1087819529**, or join the game discussion group **1104015645**.
>
> **简单来说**，把带贴图的 PMX 模型和本项目的 Skill 压缩包一起交给 AI（如 DeepSeek）。在支持运行 Python 的环境里，解压对应平台的 Skill 后，AI 就能按 Skill 里的步骤自动制作外观。
>
> 如果遇到模型、贴图等问题，请在 [GitHub Issues](https://github.com/notmoer/MHRS-Universal-Skin-Builder_MHRS_skill/issues) 反馈，也可以联系 **1087819529** 或加入游戏交流群 **1104015645**。

把带贴图的人形 PMX 转换为《怪物猎人崛起：曙光》女性公会十字 `pl279` 外观候选。支持命令行和 AI 技能，离线制作，不自动安装或修改游戏文件。

Convert a rigged, textured humanoid PMX into a Monster Hunter Rise: Sunbreak female Guild Cross `pl279` outfit candidate. Supports command-line and AI-skill workflows, runs offline, and never installs or modifies game files automatically.

这是独立社区项目。请按**目标游戏**选版，而不是按运行 Python 的设备选版。例如，在电脑上为 Switch 制作外观也要下载 Switch 版。

Choose the edition for the **target game**, not the machine running Python. This is an independent community project.

| 目标 / Target | 资源 / Resources | 使用说明 / Quick start | 制作与排障 / Guide |
|---|---|---|---|
| PC / Steam | `natives/STM/` · linear BC7 | [PC](editions/mhrs-universal-skin-builder-pc/README.md) | [PC](editions/mhrs-universal-skin-builder-pc/GUIDE.md) |
| Switch / NSW | `natives/NSW/` · GOB BC7 | [Switch](editions/mhrs-universal-skin-builder-switch/README.md) | [Switch](editions/mhrs-universal-skin-builder-switch/GUIDE.md) |

## RC4 · 制作入口 / Workflow

- **Skill**：已内置本平台 pl279 的十个资源及校验清单。只需准备带贴图的人形 PMX 和 Python 环境。**Source**：供开发，包含测试及独立 Motion 工具，不含模板二进制。
- **Skill** bundles ten platform-specific pl279 files plus their inventory. Supply your rigged PMX and textures. **Source** includes tests and standalone Motion tools, but no game binaries.
- `README.md` 快速开始、`SKILL.md` AI 规则、`GUIDE.md` 操作及排障。AI 使用 [PC Skill](editions/mhrs-universal-skin-builder-pc/SKILL.md) 或 [Switch Skill](editions/mhrs-universal-skin-builder-switch/SKILL.md)。
- 模式 / Modes: 1 自动物理 / Automatic physics · 2 Blender 手绘 / Weight painting · 3 静态外观 / Static. 没有选择不自动制作。每次换新输出目录。Use a fresh output directory for each run.

在解压后的 Skill 根目录运行，示例为静态外观。Run from the extracted Skill root (Python 3.10+, static example):

```sh
python -m pip install -r requirements.txt
python -B tool.py doctor --require static
python -B tool.py build --choice 3 --input model.zip --out output/demo01 --quality high
python -B tool.py verify --root output/demo01 --json output/demo01/recheck.json
```

自动物理保留模板骨链和模型修形，不附加 Lua。接缝证据不足时先确认处理方式，`LegUnverified` 或 `SKIPPED` 不等于已修复。只交付离线验收通过的结果。PAK 与散件 ZIP 二选一。

Automatic builds retain template physics and local mesh corrections without a separate Lua script. Unverified or skipped seams are not passes. Use either the PAK or the loose-file ZIP after offline validation, not both.

## 当前版本局限 / Limitations in v6.0.0-rc.5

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
