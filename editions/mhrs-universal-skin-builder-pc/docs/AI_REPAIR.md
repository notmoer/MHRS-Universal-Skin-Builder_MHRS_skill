# AI 修复入口｜先判断是断层还是穿模

[源骨精简、模板对齐和修复教程](REBIND_TUTORIAL.md)：精简不同性别、体型人形 PMX 的源骨映射，对齐并重绑女性公会十字 f/pl279 模板；不改原模型。

**一句话任务**：按目标平台加载本技能，从原始 PMX 与贴图开始，保留用户选择的制作模式。仅选 1 时自动处理跨材质腿缝与裙腿相交，只处理证据完整的区域。返回预览、接缝数值及验证结果。禁止改原模型、安装或降低验收标准。

| 观察到的症状 | 先检查 | 处理 |
| --- | --- | --- |
| 大腿和袜口之间透出背景、腿段横移 | 袜口闭环、腰腿权重、源模型与旧修补版本 | 本页流程。不要先推裙或调贴图 |
| 腿连续，但裙面被腿穿过 | `pipeline_report.json → leg_collision` 的分区与逐姿态相交统计 | 仅接受相交总数下降且各姿态均不增加的局部修形。与 `leg_review` 分开判断，缺证据不猜修；自动物理保留模板物理，不附加 Lua，不自动切到独立开发工具 Motion |
| 关节弯曲错误、左右反向 | `bone_map.json` 的 anchor、target、match 和 weighted_vertices | 核对左右、父链、髋膝踝坐标，不要按编号批量重绑 |
| 只有透明区域缺失 | 原 PMX 的材质透明度、缺图和 UV | 看 `input.hidden_materials_removed`，确认是否误隐藏实体面 |
| 只有游戏错、离线复验正常 | 单一包、骨骼配置、其他覆盖及动作插件 | 同一视角逐项对照，先保留可回滚副本，不改游戏目录 |

## 每次新制作必须先让用户选择

先展示下列三个单选项，等待本次回答。支持交互选择器的 AI 使用原生按钮；否则在对话里列出编号。不要沿用上次选择、把沉默当同意、根据模型或旧配置代选。示例命令不是授权。仅咨询、只读分析和同一任务内的复验不重复询问。手绘回传沿用该工程的手绘方式。

1. **自动制作物理骨骼**：包含双腿接缝检查、符合条件的错绑修复、裙腿相交检测与安全修形。没有有效映射不猜绑；不是通用刚体求解器。
2. **Blender 手绘物理骨骼**：生成手绘工程，等待回传；不执行自动双腿碰撞修复。
3. **静态外观**：仅保留人体动作及基础蒙皮，跳过双腿碰撞专项、局部物理和 Motion。

未选择时立即停止。用户选定后才将数字传入 `--choice`。无交互终端返回 `AWAIT_CHOICE` 和退出码 4；这不是错误，AI 不能替用户重试。`--physics template` 本身不代表用户已选 1。每个新模型独立选择，不能把本次选择写成默认值。

## 没有可靠接缝时，再给三个选项

仅在自动模式出现 `AWAIT_SEAM_CHOICE` 时，先展示 `leg_review.reason` 和已命中侧别，再向用户提问：**未找到可靠的双侧接缝，继续修复、导出当前版本，还是没有该部件，跳过专项？**

1. **继续修复** → 保留这次原始输入、模式和参数，在全新输出目录追加 `--seam-action repair`。扩展袜类名称识别，复查闭环、侧别与骨骼支撑。仍无证据时再次询问；不要重复无变化的命令。根据诊断请用户补充原模型、材质名或明确映射。
2. **导出当前版本** → 仅用户明确选择后，在全新输出目录追加 `--seam-action export`。保留当前可用结果，缺乏证据时不再推裙或猜绑。必须通过基础检查、物理要求与 11 姿态；不能绕过实际检测失败。导出包有 `LegUnverified` 标记，说明“接缝未完整验证”。

3. **没有该部件，跳过专项** → 仅在用户确认后换新目录追加 `--seam-action skip`。保留模型、已选物理及已有配对的验证；缺失的袜口、关联膝带分区和碰撞不制作。`SKIPPED` 不是通过，`check_legs.py` 返回 2。不要把它写成静态 `--choice 3`。

二次选项与制作方式是不同问题。未回答二次问题时停止，不创建成品。非交互环境保留第一次报告，用新目录重跑；禁止预先设置默认导出。普通入口看到 `leg_review.status=OFFLINE_PASS` 后再核对 `check_legs.py --both`。`leg_collision` 单独记录碰撞结果，`NO_PAIR` 不是零穿模。特殊动态预设使用 Motion 命令时也只能在选择 1 后执行，子构建的等待问题由外层转交；两轮视为同一制作。

## 每次异常先查原因再修复

1. 区分等待、真实错误和检查未覆盖。普通制作查看 `pipeline_report.json`、`diagnosis.json`（如有）和 `repair_report.json`；运行 `python -B scripts/check_reports.py 输出目录`。动态制作查看 `motion_report.json` 的失败步骤和对应日志。
2. 先复现最早失败环节，记录证据。模板和平台不符先配套；贴图路径缺失先核对源包；骨名丢失查映射和父链；形变超限查最差边、材质、动作；断层查双侧配对，裙腿相交查逐姿态统计。不要把不同问题混为一类。
3. 在用户选定的方式内修复。能确定的只修改副本问题点；遇到多解或缺少资源时请求最少必要材料。自动搜索最多 6 次，从同一基线试算；拒绝重写原模型、无依据整片绑腰、强套其他模型预设、静默降级或放宽验证。
4. 新目录重跑并独立回读，汇报“原因、采取的修复、前后证据、剩余问题”。普通导出也要检查 `exit 0`、`PUBLISH`、`ok=true`、`gate.publishable=true`、11 姿态、关节探针、指定物理部位及文件哈希。未通过只给诊断；离线通过不代表实机通过。


## 操作顺序

1. 核对 PC/STM 或 Switch/NSW、可用模板和制作方式。只有截图时不能确认权重；索要原 PMX 与贴图，已有成品时同时核对源 SHA256。优先使用原模，不叠加旧版整片绑腰脚本。
2. 在支持运行 Python 的环境解压，进入含 `scripts/` 的目录。下面是选 1 且找到双侧接缝后的示例；静态改用 `--require static`、`--choice 3`，复验去掉 `--require-physics` 且不运行 `check_legs.py`。模式 2 等待手绘回传，不是成品。每次使用新的输出目录。

```sh
python -B scripts/doctor.py --require physics
python -B scripts/run_pipeline.py --input model.zip --out output/leg01 --quality high --choice 1 --repair auto
python -B scripts/verify_output.py --root output/leg01 --require-physics --json output/leg01/recheck.json
python -B scripts/check_legs.py output/leg01 --both
```

3. `rig.leg_seams` 中 `side` 是模型自身左右。`recovered=true` 表示识别到整圈腰骨主导，`false` 表示预防性对齐；`band_vertices` 是过渡带调整数量。`paired_hip_helper` 只处理与髋点一致、同腰部父节点、左右成对的 MF_bottom 辅助骨，不会替换拟合锚点。仅在 `--choice 1 --repair auto` 且无显式骨映射时自动调整接缝。无需修改 PMX。
4. 回读 `verification.json` 的 `diagnostics.leg_seams`：原有 11 姿态及额外 `stance`，每侧 `min_support=255`，全姿态最大距离 ≤0.1 mm。`check_legs.py` 返回 0 才能报告已验证；2 表示缺证据或未通过。单侧问题可不传 `--both`，仍需核对报告侧别。普通模型没有命中不是构建失败，也不代表腿缝已验证。
5. 没有匹配时先检查袜材质名称、两侧是否为反向共边闭环、源几何是否本就缺面、是否存在显式覆盖或减面。对照时使用原始未减面模型和新目录。无法唯一配对时，不自动焊接相邻裙摆，不强行整腿单骨，不输出“已修复”。保留失败报告，重新校准后再试。

## 交付模板

平台 / 模式 / 原模指纹；症状与证据；命中左右和点对数；最大分离毫米数；退出码、PUBLISH、gate.publishable、11 姿态；未验证事项。若构建失败，仅交诊断。接缝证据不足必须弹出“继续修复 / 导出当前版本 / 跳过缺失专项”，第二项允许在常规验收通过后交付带标记版本。实机需复查道具箱站姿、左右抬腿、蹲下、奔跑和翻滚。

**English:** For visible gaps between the stocking and thigh, use the normal pipeline with automatic repair, not skirt simulation. Check the original PMX, run the commands above and require both sides for bilateral symptoms. Exit 2 is inconclusive or failed. Never treat a generic build pass as proof of seam closure.


首次选择 1 不附加 `--seam-action`。等待退出码 4 时先取用户答复，再以相同输入和设置更换输出目录，三选一追加 `--seam-action repair`、`--seam-action export` 或 `--seam-action skip`，不要对等待目录运行成品复验。
