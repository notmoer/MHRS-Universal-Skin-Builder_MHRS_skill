# 开发与发行

`run_pipeline.py` 组织输入和发布；`density51.py` 处理几何预算；`rig.py` / `garment.py` / `regions52.py` / `relax.py` 生成候选权重；`repair.py` 限次尝试；`chain50.py` / `physics50.py` / `manual50.py` 处理局部骨；`surface.py`、`geometry.py` 打包资源；`diagnose.py`、`verify_output.py`、`core/gate.py` 负责离线验收。不要通过修改门槛掩盖失败。

```sh
python -B scripts/doctor.py
python -B -m unittest discover -s tests -v
python -B tools/package.py --out dist  # Source only
python -B tools/package.py --out release --template PATH  # Source + Skill (verified ten-file inventory only)
```

源码版缺少外部模板时模板专项测试会跳过；这不等于完整制作成功。配套资源环境另跑 `python -B tests/replay43.py --template PATH --control CONTROL.zip`，并用独立输出复验成品。`tool.py reports` 仅本地分诊；对外仅使用 `tool.py bug` 的摘要。不要上传自动生成的原始输出。

## 公开前核对

- 只使用干净的 Source 包，解压后将含 README 和 `.github/` 的目录内容作为仓库根。不使用 Local 包、旧项目的 Git 历史、模型和模板目录。
- 核对 `THIRD_PARTY_NOTICES.md` 所列历史代码和参考 JSON 的授权、署名与修改记录。检查 `tools/public-files.txt` 和待提交文件清单。清单新增条目须人工复核。打包器不替代版权或隐私审查。
- 配置 GitHub 私密漏洞报告和分支保护。CI 在推送与 PR 时执行。Release 工作流仅手动触发，要求现有且与 VERSION 一致的 `v` 前缀标签；验证成功后建立草稿，人工审核后发布。禁止将私有素材加入工作流。
- 只发布源代码、公开技能 ZIP 和校验值。发布前确认相应源码可获取、CHANGELOG 已更新、归档能独立解压。该流程不需要给转换程序任何凭据。
