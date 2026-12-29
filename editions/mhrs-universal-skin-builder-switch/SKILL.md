---
name: mhrs-universal-skin-builder-switch
description: 仅制作 Nintendo Switch / NSW 手机移植版 外观。将完整人形 PMX 或带贴图 ZIP 转为 NSW 女性公会十字 pl279 外观。支持静态、自动局部物理和 Blender 手绘回传，离线验证，不安装。
---
# MHRS Universal Skin Builder 5.3.0-rc.3—switch

只输出 Nintendo Switch / NSW 手机移植版，资源前缀 natives/NSW/，TEX.28 使用 BC7-GOB。用户需要另一个平台请使用对应技能，不得通过仅改名、替换目录来跨端。请核对 manifest.platform、verification.platform、贴图及 PAK 全路径哈希。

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
