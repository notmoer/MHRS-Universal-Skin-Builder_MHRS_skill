# CHANGELOG

## 6.0.0-rc.5 — PC & Switch

- 内容补充来源：[GoldenWish239/monster-hunter-modding-skills](https://github.com/GoldenWish239/monster-hunter-modding-skills)（原文档 CC BY 4.0，中文改写与流程适配）。
- 改进同区模板蒙皮、多层衣片修形、模板物理链匹配及材质依赖回读。新增 `tool.py regress`，比较两次完整输出的资源与动作表现。
- Improved skinning, layered garment fitting, physics chain mapping and material checks. Compare full builds with `tool.py regress`.

## 6.0.0-rc.4 — PC & Switch

- 发行版 Skill 内置各自平台的 pl279 十件模板与清单。源码仓库和 Source ZIP 不含模板二进制。
- `tool.py` 统一九个子命令，合并输入检查、模板登记、腿缝复查、脱敏摘要，复用报告读取与文件哈希。
- Skill 只保留 README、SKILL、GUIDE 三份制作说明；测试和独立 Motion 工具保留在 Source。
- Skill releases bundle verified pl279 templates and three guides. Use `python -B tool.py --help` for all nine commands. Source remains template-free.

## 6.0.0-rc.3 — PC & Switch

- 已能基本识别裙摆骨骼，初步支持裙摆物理。使用匹配的模板骨链和蒙皮权重定位裙面，不再单靠材质名称。
- 将裙腿相交检测与局部修形整合到自动制模流程，直接写入模型，不再随自动制模成品附加 Lua。腿缝证据和裙面修正分别验收。
- Basic skirt bone recognition and initial template-based skirt physics. Local mesh corrections are baked during conversion and checked across 11 poses. No extra Lua file in automatic builds. Offline checks only; clipping can remain.

## 6.0.0-rc.2 — PC & Switch

- 修复 BC7 透明遮罩的零值偏差，按材质名和贴图名清理眼区低透明残留，保留虹膜和高光。[眼部对比图](docs/images/eye-comparison-6.0.0-rc.2.jpg)
- 自动物理在已有裙骨上采样双侧大腿和后摆，生成可选 `Pl279Motion.lua`。自然下垂和动态碰撞补偿需手动启用；不改变原模板骨表。
- Fix zero-opacity encoding and clean up eye masks. Automatic physics now generates optional drape and rear-panel thigh collision support on existing skirt bones. Offline checks only; not tested in-game.

## 6.0.0 — PC & Switch

- 新增：原流程自动匹配腰臀连续反向边，统一缝点位置与量化蒙皮，独立回读成品 UV 拆点。教程第 7 节说明 `diagnostics.waist_seams`。
- 修正：纯同材质、同源权重的 UV 拆点不再单独触发腰部锁定。关节重试处理局部牵拉，恢复部分 DJ 系列源骨名识别。
- 包含未独立发布的 RC9：按拟合后位置计算骨段和肩袖分区，修正前臂飘带误绑及双层衣片分离。源骨报告升级为 `PMX-RIG-2`。
- Integrated waist and hip seam repair and readback. Includes RC9 fitted bone measurements, sleeve and ribbon fixes. No extra utility or CLI flag. Local tests: 182 per edition; not verified in-game.

## 5.3.0-rc.8 — PC & Switch

- 包含未单独发布的 RC7：人体蒙皮改由对应平台 pl279 模板表面提供，局部物理挂接现有兼容链。RC8 在拟合时去除无权重控制骨的影响、合并同目标权重，保留必要锚点和原 PMX。
- 长裤模型可能没有独立袜口。自动物理缺少双侧证据时，可选 `--seam-action skip` 跳过缺失的接缝、关联膝带分区和碰撞专项。`SKIPPED` 不是通过；已有配对和核心校验仍生效。
- 跳过专项不能解决动作拉伸。新增外套与腰带识别，`panel_rebind` 按独立衣片调整模板支撑，修复测试男模在深蹲、翻滚等动作下的应变超限。双端内置中文修复教程。
- Includes RC7 template-based skin transfer. RC8 folds redundant influences, adds explicit skipping for missing leg checks and retries isolated garment panels without relaxing pose gates. Both editions include a repair tutorial.
- 本地带模板每端 170 项通过，六组构建与独立回读通过。Offline only; no in-game verification.

## 5.3.0-rc.6 — PC & Switch

- 每次新制作先选模式。仅自动物理启用双腿专项修复；接缝不完整时可继续诊断或导出带标记的当前版本。新增失败阶段、修复尝试与验证记录。
- 包含 RC5 的跨材质袜口配对与双侧支撑修复。独立回读增加分腿站姿；裙面修形需逐姿态不恶化并保留蒙皮。
- Every build asks for a mode. Only automatic physics runs the leg checks. Unresolved seams offer retry or labeled export. Includes RC5 cuff alignment, independent stance checks and guarded skirt correction.

## 5.3.0-rc.4 — PC & Switch

- 为女性公会十字 pl279 增加可选的裙面修形与腿部动态补偿，减少大腿穿模。使用 `scripts/run_motion.py`，普通外观制作流程不变。
- Optional skirt fitting and leg-driven compensation reduce thigh clipping. Use `scripts/run_motion.py` with a calibrated profile. The standard build options remain available.

## 5.3.0-rc.3 — PC & Switch

- 修复部分 PMX 隐藏贴花在预览中遮挡眼睛的问题。减面前过滤漫反射 `alpha <= 0` 的材质面，保留材质顺序，重算面索引与计数。
- `input.hidden_materials_removed` 数组逐项记录材质名 `name` 和移除的三角面数 `faces`。`input.triangles` 为过滤后、减面前的计数。若无剩余面，在 `INPUT` 阶段停止。
- Both editions now exclude faces with PMX material diffuse `alpha <= 0` before decimation to prevent hidden decals from obscuring the eyes. The report lists affected materials and triangle counts. A build with no remaining faces stops at `INPUT`. In-game behavior remains unverified.

## 5.3.0-rc.2—PC
- 独立 PC / Steam 版，BC7-linear，natives/STM/。平台进入配置、TEX、清单、回读与交付名称，不混用成品。
## 5.3.0-rc.1
- 分离源码发行与本地模型版，取消旧工程目录搜索和本地测试数据依赖。引入环境诊断、模板指纹清单、脱敏反馈、公开发行检查和社区文档。
- Pillow 下限调整至 10.1；Windows 批处理不再暂停。保留三种制作方式及原验收标准。
## 5.2.0-pmx-regions.rc1
- 增加静态低密度连体衣片、混合鞋袜和皮肤的分区权重重建。保留源拓扑及贴图，无效的重复密集投影预设不再占用轮次。
- 增加最差边长、最差材质、失败项较少的历史轮次及分阶段排障建议。减面前记录未匹配骨骼，拟合前报告缺失双侧锚点；贴图兼容唯一 Unicode 规范等价名称。
## 5.1.0-pmx-density.rc3
- 新增 --choice 1/2/3 和 先选再制作.sh，先确定一次制作方式再执行；保留原拟合后选择和手绘回传入口。
- 默认顶点预算受保护边界阻挡时允许保留不超过 30 万顶点；显式预算不调整。三角上限、验证阈值不变。
- 按最终半精度 UV、镜像方向与源点索引预检实际绘制块，超限时在相同透明类型的槽位之间移动完整贴图组，重新排图集并复算，最多 12 次。
## 5.1.0-pmx-density.rc2
- 拟合后提供 1 自动物理、2 Blender 手绘、3 无局部物理成品。第三项直接交付，跳过物理资源加载和 Blender，不影响减面、基础动作或五件偏移。
- 静态成品回读检查主网格不得给 MhBone_* 正权重，资源不得带 CHAIN / JCNS。物理失败不静默回退。
## 5.1.0-pmx-density.rc1
- 骨骼拟合前默认自动减面，目标 26 万点 / 49 万三角。仅在内存处理 PMX，增加受保护区域、材质、UV、骨骼、面翻转、重复面和超预算阻断。
- 扩充中文衣料识别；减面输入隔离发丝躯干权重，对独立高密度衣片的多骨支撑作局部收敛。保留旧版姿态、实物回读与物理门槛。
- density_report.json 记录原始和简化统计，合集 repair_report.json 同步。V5.0 RC3 询问、手绘回传、自动链选择继续可用。
## 5.0.0-pmx-template.rc3
- 两个一键入口默认拟合后询问；非交互退出 4 表示等待选择。明确选是沿用 RC2，选否交付骨架和网格工程并等待回传。
- 新增手绘比例层、基础骨及网格一致性校验，回传重建后回读核对。Blender 仅用于手动分支。不会将 Blender 布料、刚体或新骨转换为 CHAIN。
## 5.0.0-pmx-template.rc2
- 自动链默认调用本机已核验的 RE Chain Editor 文件读取模块；内置解码逐组对照，冲突阻断。新增 --chain-backend auto/plugin/builtin 和可选 MHRS_CHAIN_PLUGIN 本地插件根目录。制作与独立复验均报告实际选择。保持原模板、权重策略和静态入口。
## 5.0.0-pmx-template.rc1
- 新增一键物理制作.sh：按带权源骨名、解剖挂点、空间和层级将 hair/skirt/breast 的支撑权重分给已核验的模板链。明确指定的每一项均为必需，不支持的部位不得静默降级。
- 固定校验原模板 MESH/CHAIN48/JCNS21；解析 33 组、89 个链节点（86 个在调色板中），排除腰后专用长链。未改模板参数，未移植 PMX 求解器。
- 新增近零边保护、部位加权图、物理审计轨迹、成品回读重算和独立部位 FK 扰动。保留 V4.7 静态入口和既有门槛。仅离线候选。
## 4.7.0-pmx-stable.1
- 新增离线诊断、热点衣装识别、参数锁定、最多六轮独立试算与修复报告。
- 新增粗糙度反转和可选镜面指数近似，列明未转换参数。保留原发布条件。
## 4.6.0-pmx-stable.1
- 增加源 PMX 骨骼计算、父链和十项比例样本。原始测量、成品权重及五件偏移一并交付，独立校验模型、映射和外观一致性。
## 4.5.0-pmx-stable.1
- 内置女性骨骼基准和格式样本；根据成品腰件的实际局部绑定和逐模型权重生成五件 JSON 与模型骨架报告。
- 新增回读重算、五件完整性检查和外观骨骼联合交付压缩包，不改 PAK 路径和原动作验收。
## 4.4.0-pmx-stable.1
- 校验文件逆绑定并以双精度相对矩阵做预检和独立回读，新增 idle 位置漂移检查。
- 同位手捩骨跟随腕部；袖口、领衬识别及密集袜缘异常腰骨权重的局部处理。
- 保留 4.3 接缝、肘膝响应、11 姿态与硬上限。
## 4.3.0-pmx-stable.1
- 成品回读新增十个部位的有效权重检查和独立肘膝动作检查；保留原十一姿态及硬上限。
- 源和导出阶段使用统一的接缝规则，限制跨位置层、跨材质及跨法线合并。
- 正权重无有效映射或冲突边缺少共同躯干证据时阻断，禁止就近猜骨、丢失未映射权重和强制上脊柱连接。
- 优先保护指甲和皮肤，扩展中日英衣装词。新增 tests/replay43.py 用于相同用例的双版本验证。
## 4.2.0-pmx-stable.1
- 补充中日英、VRoid、Mixamo、UE、Biped、Rigify 骨名；支持精确骨名覆盖与逐骨诊断。
- 新增姿态预检、独立衣装小部件绑定、连续衣片的局部权重投影；已通过的样本保持默认流程。
- 拟合模式和松弛参数接入实际算法。原 11 姿态、硬上限、发布门与 PAK 复验保持不变。
## 4.1.0-pmx-stable.1
- 真实 PMX 模型、目录及 ZIP 入口；支持自动查找本机模板，保留显式模板选项。
- 静态父骨归并、逐段拟合、量化权重修复、局部索引及逐面回读、MDF 依名称重排、BC7 TEX.28。
- 从 PAK 重读 11 个动作和预览；失败不发布候选，独立校验不信任先前的 PASS。
- 不含动态物理或非 PMX 导入，不自动安装。
## 4.0.0-universal-dev.1
- 新建独立通用 Skill 工作区；加入配置校验、安全归档、ModelIR、强制发布门、旧版负对照审计与独立校验器。
- 真实支持 PMX 解析、ZIP 安全检查、ModelIR 输出、doctor 与模板清单校验。
- 通用网格/骨架重定向/物理链/材质/成品预览/多格式仍为 BLOCKED，拒绝发布假成品。
