# 双端仓库维护

PC 和 Switch 的工具是两个自包含的子目录。仓库根的工作流测试两端；各自 `.github` 目录仅在单独发布该目录为独立仓库时生效。

1. 先查阅 [来源清单](../THIRD_PARTY_NOTICES.md)，确认修改的代码和参考数据有权公开。禁止提交内置模板、个人模型、输出目录和未脱敏报告。
2. 在对应子目录运行 `python -B scripts/doctor.py`、`python -B -m unittest discover -s tests -v` 和 `python -B tools/package.py --out dist`。模板专项测试在不带外部资源时会跳过，不能视作游戏内通过。
3. 分别核对两个 `VERSION` 的基础版本相同且后缀正确。仓库统一使用不带平台后缀的标签，如 `v5.3.0-rc.6`。在已验证提交上准备预发行草稿，两个平台各附 Source 和 Skill，一并附覆盖四包的 SHA256SUMS.txt。
4. 检查资产文件名、下载校验值、完整源码和变更说明后再发布。不要把 ZIP 直接放在源码树里。源码目录内的旧版维护说明仅适用于单平台发行。

## RC4 发行约定

`python -B tools/package.py --out dist` 只生成 Source。发行时在两个平台目录分别加 `--template PATH`，使用已获分发许可且与本端 `tools/template-lock.json` 匹配的十件资源和清单。禁止把二进制模板提交到 Git。用干净目录解压 Skill，在不设置模板路径的环境运行 `python -B tool.py doctor --require physics`。

标题：`MHRS Universal Skin Builder vX.Y.Z-rc.N — 中文更新摘要 / English Summary`。正文按本版真实内容写「本次实现与调整 / Changes」，注明限制与验证范围。已发布附件保留原始版本及校验值。
