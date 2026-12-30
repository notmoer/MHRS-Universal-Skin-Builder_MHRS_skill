# CHANGELOG

## 6.0.0-rc.5—switch — 蒙皮、多层衣物与成品回归 / Skinning, layered garments and package regression

- 同区近面重心转移与核回退；补充调色表、权重剪枝、映射与完整变换检查。
- 模板物理按绑定弧长匹配并校验双向扰动。裙面修形保护内衬、反向面与共位点，逐姿态回读。
- 增强同目录贴图选择与分通道缩放；核对 MESH/MDF/TEX 依赖、候选落点和清单摘要。
- `tool.py regress` 对照两个完整输出；保持实机未验证。旧版输出仅用于对照，升级时重新构建。

## 6.0.0-rc.4—switch

- 发行版 Skill 内置 NSW pl279 十件模板和 SHA-256 清单，统一使用 `tool.py`，制作说明合为三份。Source 不含模板，保留独立 Motion 与测试。

## 6.0.0-rc.3—switch

- RC2 的动态补偿需在游戏中另行启用脚本。自动物理现保留原模板物理，不再附带 `Pl279Motion.lua`。旧 Motion 命令仅供独立开发，默认不运行。
- 在模型阶段，对能可靠区分的裙面和腿面逐姿态统计相交三角形对数。仅当总数下降、各姿态均不增加且原有验收通过时，才应用局部修形。`leg_collision` 与接缝验证分开报告。离线修形不等同于运行时动态补偿，仍需实机复测。
- RC2 required a separate script for in-game compensation. Automatic builds now retain template physics without shipping `Pl279Motion.lua`. Legacy Motion remains a separate, opt-in development tool.
- During fitting, the builder counts intersecting triangle pairs across poses where it can reliably identify skirt and leg surfaces. It applies a local adjustment only if the total falls, no pose worsens and existing checks pass. `leg_collision` is separate from seam verification. Offline fitting cannot replace live script responses or in-game testing.

## 6.0.0-rc.2—switch

- 清理眼区透明遮挡。基于既有骨骼实现自动物理下垂，并补偿后裙摆与大腿的碰撞。
- 运行时需启用同轮生成的 Lua 脚本才能应用动态补偿。离线检查不等于实机验证。
- Cleans up transparent layers that obscure the eyes. Adds automatic drape and rear skirt–thigh collision compensation using existing bones.
- Enable the Lua script from the same build for runtime adjustments. Offline checks do not replace in-game testing.

> GitHub 标签变更 / Tag change: `v6.0.0` → `v6.0.0-rc.1`.

## 6.0.0—switch

- 腰臀接缝纳入已有拟合、修复和独立回读流程。按对齐后腰髋区域的反向边与连续性证据同步位置和蒙皮，调整局部过渡，不强拉无证据的边界。
- 无新增命令或参数，不要求袜类材质，不覆盖袖口和手绘物理。保留 11 姿态与腿缝验证。教程第 7 节说明 `diagnostics.waist_seams` 的检查范围及排障步骤。
- Waist and hip seams are checked on the exported mesh. `VERIFIED` applies to matched seams only; `NOT_APPLICABLE` is not a pass. Offline checks do not replace in-game testing.

## 5.3.0-rc.9—switch

- 使用分段拟合后的坐标复算源骨、父子向量、骨段差值和裙链方向。报告 PMX-RIG-2，旧版成品请用对应版本复验。
- 根据对齐后的肩肘轴修正肩袖分区，保留跨肩衣片的权重过渡，袖带跟随前臂，避免末端被手指牵引。重合的不同衣料双层面按位置核对，新增 panel_aligned 重试。验收门槛不变，实机待验证。
- Use fitted rest positions for bone measurements and sleeve support. Protect forearm ribbons from fingertip binding and preserve shoulder transitions. Offline validation only.

## 5.3.0-rc.8—switch

- 允许在自动物理缺少双侧接缝证据时选择跳过缺失专项，保留已识别的接缝回读。跳过不等于验证通过。
- 拟合前剔除不参与蒙皮的源控制骨并归并同目标影响，保留参考锚点和局部骨身份。补充外套、腰带识别和独立衣片重绑，改善不同体型在深蹲、翻滚时的应变。详见[修复教程](docs/REBIND_TUTORIAL.md)。
- Fold source influences onto the female pl279 reference. Retry noisy garment panels without relaxing pose gates. Explicitly skip missing leg checks, never detected failures. Includes an illustrated-by-example repair walkthrough in Chinese.

## 5.3.0-rc.7—switch

- 人体蒙皮从 pl279 模板分区转移，角色局部物理在主绑定后挂接。新增模板指纹和分区报告、回读校验与回归用例。
- Transfer body weights from pl279, attach character-specific physics and verify the template and skin stream fingerprints.

## 5.3.0-rc.6—switch

- 每次新制作先选择。自动物理包含双腿接缝和裙腿检查；手绘、静态不启用专项。无可靠接缝时等待用户决定，新增原因诊断记录。
- Ask before every build. Only automatic physics enables leg repair. Unresolved seams now offer retry or labeled export.

## 5.3.0-rc.5—switch

- 新增跨材质袜口闭环保护、成对髋辅助骨识别、11 姿态及分腿接缝复验、AI 排障入口。
- Added split-cuff alignment, paired hip helper mapping and independent seam verification.

## 5.3.0-rc.4—switch

- 为女性公会十字 pl279 增加可选的裙面修形与腿部动态补偿，减少大腿穿模。使用 `scripts/run_motion.py`，普通外观制作流程不变。
- Optional skirt fitting and leg-driven compensation reduce thigh clipping. Use `scripts/run_motion.py` with a calibrated profile. The standard build options remain available.

## 5.3.0-rc.3—switch

- 修复部分 PMX 隐藏贴花在预览中遮挡眼睛的问题。减面前过滤漫反射 `alpha <= 0` 的材质面，保留材质顺序，重算面索引与计数。
- `input.hidden_materials_removed` 数组逐项记录材质名 `name` 和移除的三角面数 `faces`。`input.triangles` 为过滤后、减面前的计数。若无剩余面，在 `INPUT` 阶段停止。游戏内表现未验证。

## 5.3.0-rc.2—switch
- 独立 Nintendo Switch / NSW 手机移植版 版，BC7-GOB，natives/NSW/。平台进入配置、TEX、清单、回读与交付名称，不混用成品。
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
