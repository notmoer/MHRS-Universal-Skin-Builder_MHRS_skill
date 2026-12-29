# 贡献 / Contributing

先进入 `editions/mhrs-universal-skin-builder-pc` 或 `editions/mhrs-universal-skin-builder-switch` 目录，再执行下列命令。共用逻辑变更请复测两端。

1. 只提交有权按 GPL-3.0-only 提供的改动，并保留必要的第三方声明。提交即表示同意按此版本授权你的贡献。
2. 请用自行构造的小型数据复现问题，不能提交模型、贴图、模板、游戏文件、构建目录和未脱敏报告。Bug 可使用 `python -B scripts/export_bug_report.py 输出目录` 获取最小摘要，先人工检查再粘贴。
3. 每条自动修复需要适用条件、反例、改动区域和回退策略。保持姿态门槛，不得静默切换物理模式。避免硬编码人物名、材质编号和个人路径。
4. 运行 `python -B -m unittest discover -s tests -v` 和 `python -B scripts/doctor.py`；列出实际运行的平台及跳过的测试。未在游戏中确认的现象请注明。

Submit focused changes with synthetic tests, no personal assets. State what was tested, what was skipped and whether in-game behavior was actually observed. See [maintenance](docs/MAINTAINERS.md).
