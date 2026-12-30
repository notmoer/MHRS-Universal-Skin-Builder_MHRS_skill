# 制作与排障 · Switch / NSW 手机移植版 · 6.0.0-rc.5

## 1. 准备和选择

Skill 包内 `template/` 对应女性公会十字 `NSW`，含 6 个 MESH、USER、MDF、CHAIN48、JCNS 和清单。`--template` 显式路径优先，其次环境变量 `MHRS_PL279_TEMPLATE`，最后包内模板。若旧环境变量指向别版，请清除或显式指定当前 `template`。检查、制作、复验应使用同一份模板。Source 用户可将同端 Skill 的模板单独存放，向三个步骤传入同一 `--template PATH`。`tool.py template --source PATH --out output/ref01` 只登记清单，不复制资源。

将 PMX 和相对路径贴图一起压缩，保留子目录。先运行 `python -B tool.py inspect --input model.zip`；多个模型用 `--select 角色/主体.pmx` 指明主体。检查 `input.hidden_materials_removed`，初始透明度为零的贴花也会被滤掉。不要执行模型包中的脚本。

|选择|doctor --require|build 选项|结果|
|---|---|---|---|
|自动局部物理|physics|`--choice 1`|沿用兼容模板骨链；可加 `--physics-parts hair,skirt` 强制两项均有效|
|手绘|manual|`--choice 2`|需要 Blender 4.0+。等待 `pl279.blend` 回传，不是成品|
|静态|static|`--choice 3`|保留人体动作，不加局部物理；不要指定物理部位|

详细命令运行 `python -B tool.py 子命令 --help`。手绘只修改已有物理组，另存后以相同输入、模板和预算继续，不能再次指定 `--choice`：

```sh
python -B tool.py build --physics template --resume-blend painted.blend --input model.zip --out output/paint02 --quality high
```

## 2. 绑定、接缝与裙摆

人体按 pl279 模板对齐，局部物理取决于实际权重与兼容挂点。若出现拉伸，核对 `skeleton_reduction`、`bones.template_binding`、材质分区与最差姿态，不能把 PMX 骨号直接写入模板。不要删衣片换取验收通过。

- **腿缝**：`AWAIT_SEAM_CHOICE` 表示缺少双侧闭环证据。先读 `leg_review.reason`，由使用者选择，在新输出目录重跑。同一命令加 `--seam-action repair` 扩展识别，`export` 导出带 `LegUnverified` 标记的版本，`skip` 只跳过确实不存在的专项。不要把跳过或未确认记作成功。
- **腰臀**：查看 `diagnostics.waist_seams`，只把 `VERIFIED` 视为已配对区域通过；`NOT_APPLICABLE` 不代表修好。区分贴图透明、原网格破面与动作分离。
- **裙摆**：`leg_collision` 单独统计裙腿交叉。只有总数下降且各姿态不恶化才应用，复验看 `diagnostics.skirt_bake`。`NO_PAIR` 不代表零穿模。分析源裙骨可用 `python -B tool.py skirt --mode source --input model.pmx --out output/skirt01`，分析结果不放行外观。离线避让不是实时碰撞求解。

## 3. 回读与交付

```sh
python -B tool.py reports output/demo01
python -B tool.py verify --root output/demo01 --require-physics --json output/demo01/recheck.json
python -B tool.py legs output/demo01 --both
```

静态复验去掉 `--require-physics` 并跳过腿缝专项；`legs --both` 仅用来核实已配对双腿。腿缝 `OFFLINE_PASS` 才是该项通过。`reports` 只做报告分诊，不能代替 `verify`。首次与复验必须匹配平台、模板指纹及 PAK/ZIP 哈希。检查退出码 0、`PUBLISH`、`ok=true`、`gate.publishable=true`、11 姿态和 4 关节探针。物理模式另查 `physics_status=PASS` 和指定部位。预览和结果均未自动做游戏验证。

通过后解压 `candidate/delivery/` 合集，按平台选 PAK 或散件 ZIP 之一，勿叠加两份。NSW 手机移植版使用含完整路径的 PAK，补丁编号需连续。

## 4. 失败定位

退出 4 或 `WAIT_BLEND` 先补选择或回传；`INPUT` 先查目录、贴图、材质透明度；`SEARCH` 看 `repair_report.json` 失败策略、坏边和衣片支撑；`VERIFY` 排查模板、平台与候选是否同轮。失败保留诊断，另开目录重试，不降低标准。用 `python -B tool.py bug output/demo01` 生成精简摘要，人工复核再分享，不公开模型及未脱敏的原报告。旧 Motion 仅在 Source 提供。

## 5. 从输入到成品：按失败阶段定位

### 5.1 绑定和权重

先对齐静止位，检查身体左右、单位、父子方向和完整矩阵，而不只看骨名。源骨重名或左右证据冲突时回查 `bone_map.json`，提供明确映射后另开输出目录；不能靠同一父骨让两侧同时动。人体不沿用 PMX 权重，检查 `candidate/manifest.json → template_binding`：

- `pl279_surface_v2` 在头、躯干、左右手臂同区 LOD0 中预选近面，检查法向与距离后按最近点重心插值。只检查最近 12 个面心候选，距离上限 35 mm，法向余弦下限 0.15；不是全局最近曲面保证。
- 已识别的衣物、腿区、远点和无可靠投影处保留分区核插值。看 `zones` 中 `projected_vertices`、`kernel_vertices` 和 P95 距离；这是初始转移统计，不等于最终物理受影响顶点数。`packing` 记录每点最多 6 个影响下的剪枝与舍入；回读骨表指纹、权重和、4 个探针及各动作。远点集中时优先查拟合，不能全局放宽阈值。

### 5.2 衣片与物理一起查

先分清腿面、外层、内衬、饰边、同位反面。固定镜头对比静止、蹲伏、跑、翻滚；只在某个视角消失先核对剔除、法线和透明通道。不要用删内衬、全衣焊点、重画整腿解决贴图或反面问题。

1. `candidate/physics_report.json → plan` 查看 `bind_arc_v1` 的源链、根带衰减、拒绝分束、深度与目标链长。依据父序、侧别与方向选链，按模板绑定弧长分配；只从对应支撑骨划出权重，辅助节点不强塞进蒙皮表。手绘以回传结果为准，静态无此报告。
2. 查 `active` 各部位的 `strip_probes` 正负扰动及对侧串动；指定部位缺失不得静默改为静态。核验 CHAIN48、JCNS 与模板字节一致。此处不转换 PMX 刚体或关节，不模拟游戏求解器。
3. 自动模式在 `pipeline_report.json → leg_collision` 有可测分区时才尝试修形。`layer_guard` 在 6 mm 内结合三个角点一一对应、法向与厚度，区分 `matched_pairs`、`reverse_pairs`、`duplicate_pairs`。锁定跨非裙面的伙伴，同组位移但不合并 UV 或骨骼。匹配数不是穿模数，零匹配不是单层证明。
4. `trials` 看逐次拒绝原因：`skin_changed` 是重新分配后权重变了，`layer_regression` 是局部层间检查失败。保留原有逐姿态不增、合计严格下降、峰值不超 2 mm 的限制；还要求绑定态及 11 姿态未新增被测非腿面严格交叉、配对层未翻转或超限漂移。已应用才从 `diagnostics.skirt_bake` 复算。`NO_SAFE_IMPROVEMENT` 保留原形，`LAYER_INCOMPLETE` 不作已检查声明。共面、异拓扑内衬、帧间和实际物理仍要人工复核。

### 5.3 贴图依赖和成品

按 PMX 相对路径保留目录；规范化后同名冲突先消歧。同目录检查法线、粗糙度与打包图，NRMR 需要真实 Alpha，分通道缩放。缺图先看 `surface.materials` 的选择证据；近看正常远看异常另查 mip 与 LOD，不重刷权重。

`verification.json → materials` 从实际 MESH 绘制段核对七槽名称、面数与 MDF，按模板重建允许的引用，检查着色器、参数与 UseNRRT。循 `slots[].bindings` 追到 35 张包内 TEX 的尺寸、通道、mip 和摘要。`PASS` 仅限模板及打包资源，`external_status=INCOMPLETE` 明列未核实的原游戏依赖。只有同端、同版本原生资源可用于补证。

`integrity` 记录清单摘要、平台根与唯一落点；拒绝路径别名、重名、文件夹冲突、链接、重键及 PAK/ZIP/清单不符。只针对单个候选；`installed_conflicts=NOT_CHECKED` 不代表机器上没有同路径 MOD。安装前人工对照现有覆盖顺序，保留上一个可用包和配置。如异常，仅撤回本轮文件，单独恢复原包复测。

### 5.4 同平台版本回归

不要覆盖旧目录。用同一 PMX、贴图、平台模板、选择、预算和质量在独立目录重建；先分别用对应版本 `verify`，再用新版：

```sh
python -B tool.py regress output/old output/new
```

传入含完整报告和 `candidate/` 的输出根，不是合集 ZIP。命令复查报告、实际双容器与清单，比较资源变更、保留的物理部位、接缝、探针和逐姿态相交。旧版已烘焙且保留面索引时，用同一批旧版源面在两个成品上回放，以免漏掉退出分区的衣片。其他情况看 `scope`：只比较报告时，核对面数相同也不能证明面身份相同。手工复核 `changed` 中的每项预期差异，尤其是材质改动。没有旧版的 `material_plan` 不可伪造，旧包请用原版校验，升级需重建。

退出 0 `NO_REGRESSION_MEASURED` 仅表示可比项未恶化；2 `INCOMPLETE` 缺证据或不可比；3 `REGRESSION` 发现退化。后两种不要宣布升级验收通过。额外记录实机版本、装备切换、远近视角和动作；未测保持 `UNVERIFIED`。

**方法来源与改编声明**：Monster Hunter Modding Skills（用户提供的 `monster-hunter-modding-skills-main.zip`，SHA-256 `91705435b8902ec76489bdbf8b5c6fcc852dd42a3caf2320beb69bfbbd224f72`）。原文档 [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)。本版将核心 binding、paired-geometry、offline-audit、iteration、fluffy 和 Rise rig-and-skin、layered-clothing、materials、chain 的方法中文改写并适配到 pl279 双端流程，非原作者背书。该署名与许可仅涉及文档来源，不授予游戏资源或第三方工具再分发权。
