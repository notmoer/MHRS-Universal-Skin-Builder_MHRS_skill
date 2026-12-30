**6.0.0-rc.3—PC | PC / Steam** ・ 资源 `natives/STM/`，贴图 `BC7-linear`。PC：优先使用散件 ZIP（根目录 natives/STM/），交给兼容 MHRS 的 PC 模组管理器。PAK 为独立校验及兼容加载器备选，不能直接当作 NS 补丁包。 不自动安装。

腰臀接缝检查已并入原拟合和成品回读，无需新增参数，不依赖袜类材质。查看 `verification.json → diagnostics.waist_seams`：`VERIFIED` 仅覆盖确认的缝边，`NOT_APPLICABLE` 表示无适用配对。详见下方教程第 7 节。

[源骨精简、模板对齐和修复教程](docs/REBIND_TUTORIAL.md)：精简不同性别、体型人形 PMX 的源骨映射，对齐并重绑女性公会十字 f/pl279 模板；不改原模型。

[AI 自动纠错与腿部断层验收](docs/AI_REPAIR.md) · 双腿错位请先走接缝诊断，不要先推裙。

# MHRS Universal Skin Builder

[绑定说明](docs/TEMPLATE_BINDING.md)：按 pl279 模板转移人体蒙皮，再将角色裙摆、头发等局部区域挂接到兼容物理链。仍需要已绑定的人形 PMX 和对应平台模板。

[English](README_EN.md) · [中文教程](中文使用说明.md) · [准备模板](docs/TEMPLATES.md) · [排障](故障与修复.md) · [版本变化](CHANGELOG.md)

将带贴图的人形 PMX 转换为《怪物猎人崛起：曙光》STM 资源结构的**女性公会十字 pl279 外观候选**。支持命令行和 [AI 技能](SKILL.md)。转换离线运行，不自动安装，不修改游戏或存档。不适用于其他装备槽或 Switch 版资源。

**先看版本**：公开源码包不包含原始 MESH、MDF、物理链或人物模型。使用有权使用的本地模板，或在已有配套的本地版中直接运行。原生模板不是要转换的 PMX。程序输出不是游戏实机验证结果。

[技能工具](技能工具.md) · [使用技巧](使用技巧.md) · [旧 Motion 独立开发工具（非默认）](docs/MOTION.md)

**每次制作先选**：1 自动制作物理骨骼（含双腿碰撞相关修复）；2 Blender 手绘；3 静态外观。未选则等待。选 1 时若接缝不可靠，先选“继续修复”、“导出当前版本”或“跳过缺失专项”。跳过仅用于缺少证据，仍须核心验收。第二项仍需通过基础验收，并标注双腿接缝未完整验证。下方为已选择 3 的示例。

**自动物理**保留模板物理，不附加 Lua。拟合时只检查能可靠区分的裙面和腿面。局部修形须减少多姿态相交总数，且不能让任一姿态的相交数增加。`leg_collision` 与腿缝验证分开看；离线修形不等于游戏中的实时推裙或下垂补偿。

## 快速开始

建议 Python 3.12（最低 3.10），在解压后的项目根运行。依赖安装会使用 pip 的软件源；已配置好依赖可跳过。Windows 把 `python3` 换成 `python`。

```sh
python3 -m venv .venv
# Linux / macOS / Android Ubuntu
. .venv/bin/activate
# Windows CMD 使用 .venv\Scripts\activate.bat
python -m pip install -r requirements.txt
python -B scripts/doctor.py --require static
python -B scripts/run_pipeline.py --choice 3 --input model.zip --out output/demo --quality high
python -B scripts/verify_output.py --root output/demo
```

缺模板请看[模板清单](docs/TEMPLATES.md)。`--out` 必须是新目录。含多个模型时补 `--select '人物/模型.pmx'`。也可以执行 `sh 先选再制作.sh 3 --input model.zip --out output/demo` 或 `build.cmd --choice 3 --input model.zip --out output/demo`。

|选择|动作|需要|
|---|---|---|
|1|自动局部物理；可用 `--physics-parts hair,skirt,breast` 指定必需的子集|完整模板；插件可选|
|2|生成手绘工程后暂停，按说明绘制并回传|完整模板、Blender 4.0+|
|3|无局部物理，保留人体骨骼、五件偏移|基础模板，不需 Blender|

回传时使用 `python -B scripts/run_pipeline.py --physics template --input model.zip --resume-blend painted.blend --out output/painted`，沿用原拟合和减面选项。仅支持本工具导出的手绘工程，不复刻 PMX 物理求解器。

成功确认 `pipeline_report.json` 为 `PUBLISH`、`publishable=true`，并核对独立验收报告。合集在 `candidate/delivery/`，其中 PAK 和散件 ZIP 二选一。手绘 `WAIT_BLEND` 不是成品。请在本地验证穿模、动作和切换装备。

## 维护与许可

- [架构、测试和发布](docs/MAINTAINERS.md) · [贡献](CONTRIBUTING.md) · [安全](SECURITY.md) · [行为规范](CODE_OF_CONDUCT.md) · [路线图](ROADMAP.md)
- 代码采用 [GNU GPL 第 3 版，仅此版本](LICENSE)（SPDX `GPL-3.0-only`），无担保。历史来源、参考数据与外部资源见 [NOTICE](NOTICE.md) 和 [第三方说明](THIRD_PARTY_NOTICES.md)。不要提交游戏资源、个人工作目录或真实模型及转换结果。
