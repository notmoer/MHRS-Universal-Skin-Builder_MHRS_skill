# 源骨精简与 pl279 重绑：从失败报告到成品复验

目标是把不同性别、不同体型的带骨人形 PMX 对齐到**女性公会十字 f/pl279**。这不会把目标改成男性装备槽。工具在内存里构造精简拟合骨架，原 PMX、贴图和骨表保持不变。最终游戏骨架、绑定矩阵及可用骨号来自同端模板。

## 1　先判断程序停在哪里

进入有 `SKILL.md` 和 `scripts/` 的目录，按 `docs/TEMPLATES.md` 准备对应平台的模板。PC 使用 STM，Switch/NSW 移植版使用 NSW。用独立文件夹保留原包、贴图相对路径及每次输出。以下命令在技能根目录执行，以 `input/body.pmx` 为例，替换成实际文件名。不要重复使用示例输出目录。

```sh
python -B scripts/doctor.py --require physics
python -B scripts/inspect_input.py --input input/body.pmx
```

静态改用 `--require static`。若 ZIP 含多个 PMX，先区分人体、武器和道具，用 `--select` 指定相对包根的主体路径。检查模板、骨架、贴图和正权重；模板缺失先补同端文件，不能换目录名冒充转端。

| 现象 | 先查什么 | 决定下一步 |
|---|---|---|
| `AWAIT_CHOICE` / 4 | 新制作方式未选 | 询问 1 自动、2 手绘、3 静态，不代选 |
| `AWAIT_SEAM_CHOICE` / 4 | `leg_review.reason`、`sides` | 按第 2 节选择，不是崩溃 |
| `WAIT_BLEND` | 工程是否另存、回传 | 按 `SKILL.md` 用原模型、原拟合设置和 `--resume-blend` 续做，不再传 `--choice` |
| `RIG` 阻断 | `bone_map.json` | 区分缺锚点、错误父链和正权重悬空 |
| `PHYSICS` 阻断 | 物理部位、CHAIN / JCNS、后端 | 核对带权局部骨和模板，不能把缺失指定部位算成通过 |
| `SEARCH` 阻断 | `repair_report.json` 的尝试和最差边 | 按第 4 节定位，不要只重复跳过 |
| `VERIFY`、`BUNDLE` 或其他阻断 | `pipeline_report.json` 的 `stage`、`error` | 先查最早真实异常；中间产物不是成品 |

## 2　没有袜口或膝带时，如何只跳过专项

用户已选自动物理后，首次不要预填接缝决定：

```sh
python -B scripts/run_pipeline.py --choice 1 --input input/body.pmx --quality high --out output/auto01
```

若等待接缝决定，先展示原因、已识别侧别。**未识别不等于一定没有**：整条长裤可能没有独立袜口，也可能是命名不同。由用户选择：

1. **继续修复** `--seam-action repair`：有独立接缝但名称特殊时，扩展别名并复查闭环和同侧支撑。仍无证据就停下来，不无限重试。
2. **导出当前版本** `--seam-action export`：保留当前方案，常规验收通过后文件名含 `LegUnverified`。不得宣称已验证腿缝。
3. **没有该部件，跳过专项** `--seam-action skip`：不做缺失的袜口、相关膝带分区和裙腿碰撞专项，不删衣物面，不改成静态。已有单侧配对仍要回读；双侧已配对时不会用此参数规避校验。`SKIPPED` 不等于通过，也不是零穿模。

只有在本次确认第 3 项后，才用原输入和相同设置换新目录运行：

```sh
python -B scripts/run_pipeline.py --choice 1 --input input/body.pmx --quality high --seam-action skip --out output/auto02
python -B scripts/check_reports.py output/auto02
```

第二次问答的第 3 项不是 `--choice 3`。后者是静态外观，不应附加接缝或物理参数。`region_scan.eligible=false` 表示某种分区策略无证据，非独立错误；静态流程不会显示自动模式的接缝问答。

## 3　检查源骨删减与对齐

1. 检查 `bone_map.json` 的 `missing`、`unmapped_weighted`、`bones`。对照左右肩、肘、腕、髋、膝、踝及头、腰、躯干。正权重不能因骨名不认识就丢弃。`match=unmatched` 但 `route=parent` 有合法支撑，不必强行改名。父链循环、缺失真实锚点应先在建模软件里修复副本。
2. 若仅为别名问题，确认源骨名称唯一、位置和解剖作用一致，再在副本中建 `map.json`。例如确实位于左上臂起点的自定义骨可映射为 `{"自定义左上臂":"L_Arm_01"}`。将 `--bone-map map.json` 附在原命令上，换新目录。不要把道具、帽子或裙骨指定成人体锚点。显式映射优先，自动腿缝调整受限。
3. 查看 `skeleton_reduction`：`source_bones` 是原骨数，`unused_controls` 是无正权重骨数，`weighted_source_bones` 是有权重的源骨数。多个源骨沿映射归并到同一人体支撑，在顶点上合并重复贡献。`fit_targets` 是实际有权重的拟合目标数，**不是成品骨架总数**。检查 `weighted_source_bones = fit_targets + folded_bones`。拟合仍保留必要锚点的位置，局部物理仍用源骨身份识别。
4. 在 `rig.template_binding` 查分区覆盖、模板和权重流指纹。`source_body_weight_copy=false` 表示最终人体权重从模板表面取得。躯干距离偏大可能来自外套、背饰、体型差，不是穿模毫米数。局部物理仅复用兼容链，不新增任意游戏骨号，不迁移 PMX 刚体与关节。

## 4　动作应变仍超标怎么办

举例：长裤角色没有袜类材质，跳过后仍报 `squat:e.p95>baseline`。前者是可选专项，后者是真实形变超限。按下列顺序排查：

1. 在 `diagnosis.json` 或 `repair_report.json` 锁定失败姿态。看 `attempts[].failed_poses` 中的 `metrics`、`baseline`、`worst`、`edge_mm`、`contributors`。最差边和误差贡献最大材质不一定相同。若减面已执行，索引指向简化后网格。
2. 弯腰先看外套与内衬的胸腰过渡；深蹲、翻滚看腰带是否受大腿牵拉，鞋壳是否同时受小腿和脚尖驱动；挥砍看肩袖、手臂与饰件交界。用同一镜位观察，不凭角色性别断定根因。
3. 自动修复最多六轮。符合条件时 `panel_rebind` 在模板蒙皮上按连通衣片收敛支撑，处理低位鞋壳、短附件和躯干衣片；排除手指及与非衣料共享的岛。看 `attempts[].regions` 和 `selected`。该策略不是把整条腿或所有衣片绑到腰。模板转换、关节探针、权重及姿态验收不变。
4. 若仍失败，复制源工程，一次只修一处：检查父链、左右反向、跨关节的错误权重或意外焊接，保留原贴图路径，归一化后导出新 PMX。或仅对照 `--fit compatible`，不要同时改权重和拟合设置。保留两次报告；无改善就回退副本。不要调大验收阈值、把整片固定到腰、偷偷取消物理或用失败产物交付。

## 5　从真正的成品复验

仅当主流程返回 0 且 `stage=PUBLISH`，检查 `ok=true`、`publishable=true`、`verification.json` 里的 `gate.publishable=true`，再运行：

```sh
python -B scripts/verify_output.py --root output/auto02 --require-physics --json output/auto02/recheck.json
python -B scripts/check_legs.py output/auto02 --both
```

静态复验去掉 `--require-physics`，不运行腿缝专项。独立回读须与首次记录的 PAK/ZIP 哈希、模板绑定指纹一致；核对 11 姿态、4 个关节探针及所选物理部位 `physics.active`。`check_legs.py` 的 `OFFLINE_PASS` 才是腿缝通过；明确跳过时 `SKIPPED` 返回 2 表示未覆盖，`REVIEW_REQUIRED` 返回 2 表示需复查，不要只看退出码。缺失部件不是可忽略真正失败的理由。

交付时写清平台、模式、精简前后骨数、修复策略、复验结果和未覆盖项。游戏内另测换装、奔跑、深蹲、翻滚、挥砍、肩袖与手指、腰带和鞋口；未完成前保持 `runtime=UNVERIFIED`。


## 6　按对齐后的静止模型核对骨骼

1. `bone_map.json → alignment` 记录拟合模式、躯干宽度与 `aligned_rest_m`（米）。原始 PMX 坐标只用于求拟合变换、识别源骨和对照，不直接与游戏空间比较。`source_skeleton.json` 升级为 `PMX-RIG-2`。旧版输出请用原版本回读，重建时另选新目录。
2. 检查 `bones[].aligned_m`、`parent_vector_m` 与 `parent_distance_m`。每个源骨使用与网格相同的对应骨段变换；无映射且无权重的控制骨仅做整体坐标变换。`segments` 内 `source_m` 是整体缩放参考值，`aligned_m` 是分段对齐后的长度，`difference_m = aligned_m - target_m`。不要再次乘缩放系数。
3. `rig.template_binding.rezoned` 表示按对齐后的肩肘轴修正的分区顶点数，`ribbon_vertices` 表示有同侧前臂连接证据的长衣带顶点数。两项不是越多越好。只在服装阶段同步跨材质的完全重合三角面，不合并仅相互接触的衣料。`panel_aligned` 在原预算内尝试，不能代替动作验收。
4. 实机对照同一视角的站立、抬臂、拔刀、握拳及翻滚。重点看肩袖连接、外套与内衬、飘带根部。袖带只跟随前臂，不新增摆动链；手指动作不应再拖动长带。若仍露肩或破面，分别检查源网格开口、材质背面与动作时的分离，不能仅凭静止图判断原因。

## 7　跟踪腰臀接缝：为什么侧面看起来像缺了一块贴图？

1. **先区分现象。** 用同一镜位观察侧后腰、裤腰、腰带上下沿和后中线。若静止时边缘接近，弯腰或抬腿时露出背景，优先核对位置与权重；若仅从背面看不见，检查三角面朝向和背面剔除；若图案在同一处始终透明，核对 UV、材质和贴图 Alpha。不要仅凭截图把整张贴图改为不透明。
2. **按原流程制作。** 从 `bone_map.json → alignment` 确认使用对齐后的模型空间。工具依据模板髋腰位置查找方向相反、可连续配对的边界。单个近邻点、交叠衣层或刻意留空的开口本身不是接缝证据。只对可靠配对同步位置和蒙皮权重，并调整局部过渡，不强行拉近其他边，不覆盖袖口、手绘权重或局部物理。无需新增命令，不以袜类材质为条件。
3. **分别核对结果。** 按第 5 节独立回读，比较 `verification.json` 和新回读报告的 `diagnostics.waist_seams`。`VERIFIED` 只说明已配对的缝边通过；`NOT_APPLICABLE` 表示无适用配对，既不是修复成功也不是自动失败。字段缺失时先检查运行版本和流程是否已到回读阶段。腿缝状态、11 姿态与整体发布条件仍须按原规则分别核对。
4. **若仍有开口。** 先比对实际加载的包与报告哈希，再查看是否有第二条未配对边、重复分片或源网格缺面。检查对应边的分段、方向和两侧骨骼影响。在源工程副本中修复明确异常，保持分片的 UV 与有意分开的衣层，换新目录重建。若动作超限，按第 4 节检查应变，不放宽阈值，不把整片锁到腰骨。
5. **交付时说明范围。** 写明腰臀与腿缝各自状态，保留原包和前后报告。离线检查不是布料碰撞模拟，也不能证明所有角度无破面；仍应在游戏中复查站立、深蹲、翻滚和原问题动作。
