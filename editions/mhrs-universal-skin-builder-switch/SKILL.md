---
name: mhrs-universal-skin-builder-switch
description: 仅制作 Nintendo Switch / NSW 手机移植版 外观。将完整人形 PMX 或带贴图 ZIP 转为 NSW 女性公会十字 pl279 外观。支持大腿穿模分析、裙摆动态补偿、发根重绑、静态、自动局部物理和 Blender 手绘回传，离线验证，不安装。
---
# MHRS Universal Skin Builder 5.3.0-rc.4—switch

只输出 Nintendo Switch / NSW 手机移植版，资源前缀 natives/NSW/，TEX.28 使用 BC7-GOB。用户需要另一个平台请使用对应技能，不得通过仅改名、替换目录来跨端。请核对 manifest.platform、verification.platform、贴图及 PAK 全路径哈希。

## 大腿穿模与动态制作

仅在明确请求动态制作或裙摆分析时走本节，不再要求选择普通外观模式。只要求处理单一部位时先确认范围，动态制作会同时调整发根和裙面。仅咨询时不构建。动态分支需要保持源面映射，不自动减面，密度超限请先优化并重新校准。

- 裙摆分析：`python -B scripts/run_skirt.py --input model.pmx --mode source --out output/source01`。`chain` 检查实验链，`full` 另测交叉。`analysis_ok=true` 不放行成品；禁止替换模板链。详见[姿态](docs/POSE.md)、[链](docs/CHAIN48.md)。

阅读[动态指南](docs/MOTION.md)。公开包不附游戏模板；用户需按[清单](docs/TEMPLATES.md)在 `template/` 备齐 NSW 十件。只读原始 PMX 与相对 PNG，不执行输入包内程序。在技能根运行，使用新输出目录，禁用 `-O`。失败即停：

```sh
python -B scripts/doctor.py --require physics
python -B scripts/motion_doctor.py --input model.pmx
python -B scripts/run_motion.py --input model.pmx --out output/motion01
```

默认只用于匹配 `motion/claude.json` 的原版 PMX。其他模型先做 source 分析、量取参数并另建 `Custom` 配置，后两条均加 `--profile custom.json`。不覆盖默认预设、不修改基线。动态入口只收解压的 PMX，不重复运行普通转换。

必须退出 0，`motion_report.json` 为 `ok=true`、`COMPLETE`、`OFFLINE_PASS`，两轮构建及独立回读 `gate.publishable=true`、11 姿态全过，两张对照表各自无退化且总数下降，Lua 语法、模拟与恢复测试通过。仅此时交付同轮 `build2/candidate/delivery/` 外观、输出根的 `Claude279Motion.lua`、`preview.png` 和报告，标注 `runtime_verified=false`。失败说明阶段和原因，不交付中间结果。

详见[技能工具](技能工具.md)和[使用技巧](使用技巧.md)。完成或阻断后结束，不继续运行普通转换。

## 普通外观制作方式

先识别用户的模型和选择。用户已指定制作方式时不用再问；否则让用户单选一次：1 自动局部物理成品，2 Blender 手绘工程，3 无局部物理成品。无答复则等待；不得用静态代替物理。回传本工具工程直接走回传分支。

## 隐藏材质检查
- 输入阶段自动过滤 PMX 漫反射 `alpha <= 0` 的材质面，避免隐藏贴花挡住眼睛。无需额外开关，不修改源文件，也不要按贴图透明像素删除其他面。
- 检查 `pipeline_report.json` 中的 `input.hidden_materials_removed` 数组。若非空，说明每项的材质名 `name` 和移除三角面数 `faces`；`input.triangles` 是过滤后、减面前的三角面数。初始隐藏、依赖表情显示的材质也受影响。
- 如果全部面被过滤，流程在 `INPUT` 阶段停止。提示检查源材质的漫反射 alpha，不交付空模型。预览通过不代表已实机验证。

## 准备
- S 为本文件所在目录，M 为原 PMX、目录或含相对贴图的 ZIP，R 为全新的独立输出目录，均用绝对路径。不要把工具本身或模板当作 M，不执行模型包中的脚本。不要写入游戏、存档或已安装技能目录。仅离线处理，不自动安装、下载或上传。
- 在 S 下运行 `python -B scripts/doctor.py --require static`，物理用 `physics`，手绘用 `manual`。本地版默认用内置女性 pl279 模型及模板；源码版需自备兼容模板，参见 docs/TEMPLATES.md。显式选用模板时检查和构建均传 `--template`。不要寻找个人工作区。

## 制作
- 在 S 下执行 `python -B scripts/run_pipeline.py --choice N --input M --out R --quality high`，N 替换为唯一选项，M/R 替换为上述路径。保留用户的预算、质量和模板选项。多模型不明确先用 `scripts/inspect_input.py --input M`，要求确认主体后用 `--select`。
- 1：默认至少一个物理部位有效；用户指定部位时追加 `--physics-parts hair,skirt,breast` 的相应子集。优先已核验的本地插件，否则内置读取。返回 active、inactive 和审计信息。不是 PMX 刚体求解器。
- 2：要求 WAIT_BLEND、publishable=false，交付 pl279.blend 与手动添加与回传.txt；告知用户只画现有物理组、另存回传。回传时沿用原输入及预算，改用 `python -B scripts/run_pipeline.py --physics template --resume-blend B --input M --out R --quality high`，B 为回传文件；不自动覆盖手绘结果。
- 3：静态成品，保留正常骨骼跟随及五件偏移，不带局部物理权重。不要指定物理后端或强制部位。
- 默认超过 26 万点或 49 万三角才减面，保护区导致无法达到默认点预算时上限 30 万；显式预算不可放宽。低模混权先保留精度，默认自动修复，不能靠删衣片、覆盖用户参数或放宽动作标准通过。

## 验收
1、3 和成功回传均需主流程 exit 0、PUBLISH、publishable=true、独立回读通过、11 姿态与 4 关节探针通过、五件偏移和源骨验证通过、合集指纹一致。物理还需 physics_status=PASS，要求的每个部位有效；静态为 NOT_APPLICABLE。优先交付 bundle.path 的合集和预览，注明减面和修复记录、只经过离线验证。PAK 和散件 ZIP 二选一。失败查看 repair_report.json 和《故障与修复.md》，只报告确有证据的原因，不发布残件；不要公开原始报告或模型。
