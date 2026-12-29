# MHRS Universal Skin Builder

[English](README_EN.md) · 简体中文

**v5.3.0-rc.2 · PC / Steam 与 Switch / NSW**

把带贴图的人形 PMX 转换为《怪物猎人崛起：曙光》女性公会十字 `pl279` 外观候选。支持命令行和 AI 技能，离线制作，不自动安装或修改游戏文件。

Offline PMX outfit builder for the female Guild Cross slot. Choose the edition for the **target game**, not the machine running Python. This is an independent community project.

| 游戏目标 | 资源与贴图 | 使用说明 | English |
| --- | --- | --- | --- |
| PC / Steam | `natives/STM/` · linear BC7 | [PC 版](editions/mhrs-universal-skin-builder-pc/README.md) | [PC guide](editions/mhrs-universal-skin-builder-pc/README_EN.md) |
| Switch / NSW | `natives/NSW/` · GOB BC7 | [Switch 版](editions/mhrs-universal-skin-builder-switch/README.md) | [Switch guide](editions/mhrs-universal-skin-builder-switch/README_EN.md) |

两端的贴图排列和资源路径不同，不能只改名混用。公开版不含游戏模板、人物模型或贴图。请自备有权使用的兼容模板，参见 [PC 模板](editions/mhrs-universal-skin-builder-pc/docs/TEMPLATES.md) / [NSW 模板](editions/mhrs-universal-skin-builder-switch/docs/TEMPLATES.md)。

## 快速开始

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

工具支持骨架适配、高密度模型减面、区域权重修复、图集重排和成品回读。结果在新输出目录下，`PUBLISH` 和 `publishable=true` 表示通过离线检查，**不代表游戏内验证**。PAK 和散件不要叠加加载。

## 开发、许可和反馈

- [贡献与测试](CONTRIBUTING.md) · [维护说明](docs/MAINTAINERS.md) · [安全与隐私](SECURITY.md) · [行为规范](CODE_OF_CONDUCT.md)
- [GPL-3.0-only](LICENSE) · [来源与第三方声明](THIRD_PARTY_NOTICES.md) · [NOTICE](NOTICE.md)。软件许可不授予游戏资源或第三方模型的再分发权。
- 反馈请注明目标平台与版本，仅粘贴人工检查过的脱敏摘要，不要公开模型、原始日志或私有路径。
