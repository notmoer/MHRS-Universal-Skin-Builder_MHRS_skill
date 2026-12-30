---
name: mhrs-universal-skin-builder-switch
description: 仅制作 Nintendo Switch / NSW 手机移植版 外观。精简不同性别、体型人形 PMX 的源骨映射，对齐并重绑女性公会十字 f/pl279 模板；不改原模型。将完整人形 PMX 或带贴图 ZIP 转为 NSW 女性公会十字 pl279 外观。支持腰臀接缝和大腿与袜口绑定断层修复、裙腿多姿态相交检查与局部修形、静态、自动局部物理和 Blender 手绘回传，离线验证，不安装。
---
# MHRS Universal Skin Builder 6.0.0-rc.3—switch

只输出 Nintendo Switch / NSW 手机移植版，资源前缀 natives/NSW/，TEX.28 使用 BC7-GOB。用户需要另一个平台请使用对应技能，不得通过仅改名、替换目录来跨端。请核对 manifest.platform、verification.platform、贴图及 PAK 全路径哈希。

**任务定义**：精简不同性别、体型人形 PMX 的源骨映射，对齐并重绑女性公会十字 f/pl279 模板；不改原模型。先读[源骨精简与重绑修复教程](docs/REBIND_TUTORIAL.md)，核对 `skeleton_reduction`、模板指纹和最终姿态。

**绑定规则**：人体使用女性 pl279 骨架与模板表面蒙皮。PMX 用于拟合、部位识别和局部物理分配，禁止把原人体权重直接写回。不要将“增加角色物理”误解为追加不兼容的 PMX 骨号。独立回读检查 `bones.template_binding`；物理部位以 `physics.active` 为准。参见[模板绑定](docs/TEMPLATE_BINDING.md)。

**腰臀接缝**：原流程内检查对齐后的腰髋边界，不要求袜类材质或新增参数。仅同步有反向配对和连续性证据的缝边，不覆盖袖口与手绘物理。独立回读 `verification.json → diagnostics.waist_seams`，分别列明 `VERIFIED`（已确认的配对通过）或 `NOT_APPLICABLE`（无适用配对，不算通过）。不能用腿部状态替代腰部回读，仍需原有 11 姿态验收。

**眼区**：制作时按材质名和贴图名识别眼部，清理低透明残留并修正 BC7 全透明背景；不按黑色删面。核对 `surface.eye_cleanup` 和面部预览。

**自动物理与裙摆**：保留模板物理，成品不附加 Lua。只在有可靠裙面、腿面分区证据时，才在模型阶段逐姿态检查相交，试算保守的局部修形。仅在相交总数下降、各姿态均不增加且原有检查通过时应用，否则保留修形前的模型。分别报告 `pipeline_report.json` 中的 `leg_collision` 和接缝验证 `leg_review`。离线修形不等同于运行时下垂或推裙补偿，不承诺实机无穿模。

## 每次新制作必须先让用户选择

先展示下列三个单选项，等待本次回答。支持交互选择器的 AI 使用原生按钮；否则在对话里列出编号。不要沿用上次选择、把沉默当同意、根据模型或旧配置代选。示例命令不是授权。仅咨询、只读分析和同一任务内的复验不重复询问。手绘回传沿用该工程的手绘方式。

1. **自动制作物理骨骼**：包含双腿接缝检查、符合条件的错绑修复、裙腿相交检测与安全修形。没有有效映射不猜绑；不是通用刚体求解器。
2. **Blender 手绘物理骨骼**：生成手绘工程，等待回传；不执行自动双腿碰撞修复。
3. **静态外观**：仅保留人体动作及基础蒙皮，跳过双腿碰撞专项、局部物理和 Motion。

未选择时立即停止。用户选定后才将数字传入 `--choice`。无交互终端返回 `AWAIT_CHOICE` 和退出码 4；这不是错误，AI 不能替用户重试。`--physics template` 本身不代表用户已选 1。每个新模型独立选择，不能把本次选择写成默认值。

## 没有可靠接缝时，再给三个选项

仅在自动模式出现 `AWAIT_SEAM_CHOICE` 时，先展示 `leg_review.reason` 和已命中侧别，再向用户提问：**未找到可靠的双侧接缝，继续修复、导出当前版本，还是没有该部件，跳过专项？**

1. **继续修复** → 保留这次原始输入、模式和参数，在全新输出目录追加 `--seam-action repair`。扩展袜类名称识别，复查闭环、侧别与骨骼支撑。仍无证据时再次询问；不要重复无变化的命令。根据诊断请用户补充原模型、材质名或明确映射。
2. **导出当前版本** → 仅用户明确选择后，在全新输出目录追加 `--seam-action export`。不猜绑腿缝；有独立裙骨和腿面证据时仍执行裙摆修形，回读 `diagnostics.skirt_bake` 复验已应用的变化。必须通过基础检查、物理要求与 11 姿态；不能绕过实际检测失败。导出包有 `LegUnverified` 标记，说明“接缝未完整验证”。

3. **没有该部件，跳过专项** → 仅在用户确认后换新目录追加 `--seam-action skip`。保留模型、已选物理及已有配对的验证；缺失的袜口、关联膝带分区和碰撞不制作。`SKIPPED` 不是通过，`check_legs.py` 返回 2。不要把它写成静态 `--choice 3`。

二次选项与制作方式是不同问题。未回答二次问题时停止，不创建成品。非交互环境保留第一次报告，用新目录重跑；禁止预先设置默认导出。普通入口看到 `leg_review.status=OFFLINE_PASS` 后再核对 `check_legs.py --both`。`leg_collision` 单独记录碰撞结果，`NO_PAIR` 不是零穿模。特殊动态预设使用 Motion 命令时也只能在选择 1 后执行，子构建的等待问题由外层转交；两轮视为同一制作。

## 每次异常先查原因再修复

1. 区分等待、真实错误和检查未覆盖。普通制作查看 `pipeline_report.json`、`diagnosis.json`（如有）和 `repair_report.json`；运行 `python -B scripts/check_reports.py 输出目录`。动态制作查看 `motion_report.json` 的失败步骤和对应日志。
2. 先复现最早失败环节，记录证据。模板和平台不符先配套；贴图路径缺失先核对源包；骨名丢失查映射和父链；形变超限查最差边、材质、动作；断层查双侧配对，裙腿相交查逐姿态统计。不要把不同问题混为一类。
3. 在用户选定的方式内修复。能确定的只修改副本问题点；遇到多解或缺少资源时请求最少必要材料。自动搜索最多 6 次，从同一基线试算；拒绝重写原模型、无依据整片绑腰、强套其他模型预设、静默降级或放宽验证。
4. 新目录重跑并独立回读，汇报“原因、采取的修复、前后证据、剩余问题”。普通导出也要检查 `exit 0`、`PUBLISH`、`ok=true`、`gate.publishable=true`、11 姿态、关节探针、指定物理部位及文件哈希。未通过只给诊断；离线通过不代表实机通过。


故障分流与具体命令见 [AI 自动修复](docs/AI_REPAIR.md)。

## 独立开发工具：裙摆分析与旧 Motion（非默认）

选择 1 不代表要求运行 Motion。仅在用户另行明确要求该开发流程并选择 1 后才执行动态制作；不要因穿模或未生成 Lua 自动切换。只要求处理单一部位时先确认范围，动态制作会同时调整发根和裙面。仅咨询时不构建。动态分支需要保持源面映射，不自动减面，密度超限请先优化并重新校准。

- 裙摆分析：`python -B scripts/run_skirt.py --input model.pmx --mode source --out output/source01`。`chain` 检查实验链，`full` 另测交叉。`analysis_ok=true` 不放行成品；禁止替换模板链。详见[姿态](docs/POSE.md)、[链](docs/CHAIN48.md)。

阅读[动态指南](docs/MOTION.md)。公开包不附游戏模板；用户需按[清单](docs/TEMPLATES.md)在 `template/` 备齐 NSW 十件。只读原始 PMX 与相对 PNG，不执行输入包内程序。在技能根运行，使用新输出目录，禁用 `-O`。失败即停：

```sh
python -B scripts/doctor.py --require physics
python -B scripts/motion_doctor.py --input model.pmx
python -B scripts/run_motion.py --choice 1 --input model.pmx --out output/motion01
```

默认只用于匹配 `motion/claude.json` 的原版 PMX。其他模型先做 source 分析、量取参数并另建 `Custom` 配置，后两条均加 `--profile custom.json`。不覆盖默认预设、不修改基线。动态入口只收解压的 PMX，不重复运行普通转换。

必须退出 0，`motion_report.json` 为 `ok=true`、`COMPLETE`、`OFFLINE_PASS`，两轮构建及独立回读 `gate.publishable=true`、11 姿态全过，两张对照表各自无退化且总数下降，Lua 语法、模拟与恢复测试通过。仅此时交付同轮 `build2/candidate/delivery/` 外观、输出根的 `Claude279Motion.lua`、`preview.png` 和报告，标注 `runtime_verified=false`。失败说明阶段和原因，不交付中间结果。

详见[技能工具](技能工具.md)和[使用技巧](使用技巧.md)。完成或阻断后结束，不继续运行普通转换。

## 普通外观制作方式

按开头的本次选择运行。手绘回传是同一任务的延续，不触发腿部自动修复。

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
