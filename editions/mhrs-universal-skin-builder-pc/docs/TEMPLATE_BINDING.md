# pl279 模板绑定与角色物理 / Template binding and local physics

[源骨精简、模板对齐和修复教程](REBIND_TUTORIAL.md)：精简不同性别、体型人形 PMX 的源骨映射，对齐并重绑女性公会十字 f/pl279 模板；不改原模型。

**主骨架只用对应平台的女性公会十字 pl279。** 人体先转移模板蒙皮，再按角色部位增加局部物理影响。每次新制作仍需先选择方式，不因识别到裙摆就替用户开启物理。

## 处理顺序

1. **拟合而非复制。** PMX 的髋、膝、肩、肘、脚踝等锚点用于尺寸与姿势对齐。源权重仍参与几何拟合、左右与身体分区、接缝定位和局部附件识别。此工具仍需有骨骼和可识别锚点的 PMX，不是无骨模型自动建骨工具。
2. **重绑身体。** 读取模板的骨架、绑定矩阵、蒙皮表和实际表面权重。将模板原有 `MhBone_*` 的影响沿父链折回人体支撑骨，避免把模板自带披挂直接投到角色皮肤。头颈、躯干、左右手臂、左右腿各自从对应区域最多 24 个模板顶点插值，再做接缝保护和姿态优化。不是依赖源骨号逐个改名。保持八槽、总和 255、最多六个正影响。
3. **追加局部影响。** 选择 1 后，自动识别角色模型有权重的头发、裙摆、胸部及其方向、链深和侧别，分别从 `Head_00`、`Waist_00`、`Spine_01` 的支撑份额拆分到对应 pl279 兼容链。选择 2 时在导出的工程手绘后回传。选择 3 不产生局部动态权重或 CHAIN/JCNS。不能识别的部位不要假称启用。
4. **独立检查。** `pipeline_report.json` 的 `rig.template_binding`、`bone_map.json` 和 `candidate/manifest.json` 记录模板和权重流哈希、分区覆盖和拟合后最近模板顶点的距离。`verification.json` 的 `bones.template_binding` 必须与之匹配；同时检查骨架未变、物理回算、11 姿态和有关接缝。`physics.active` 才表示最终启用的部位，`local_mounts` 仅是静态支撑点数。

## 需要裙摆时

仅在用户选 1 后，若明确要求裙摆，加入 `--physics-parts skirt`；需同时启用三类则用 `--physics-parts hair,skirt,breast`。未找到可靠双侧接缝时按提示再选继续修复、导出当前版本或跳过缺失专项，不要预选导出。指定部位缺少证据会阻断。若裙摆跟腿、袖子跟身或手指错位，先查源模型拟合锚点和分区，再核对模板覆盖、权重预览和动作检查。距离分位数不是穿模量，长发、宽裙、武器装饰和极端体型应另外人工复核。

**限制：** 追加的是角色网格上的物理影响，复用兼容的 pl279 骨槽和物理资源，不把 PMX 整套骨架、刚体和关节写入游戏，不向模板末尾任意新增骨号。无模板或模板权重异常时停止，不降级为直接复制源人体蒙皮。旧版输出请用对应版本工具复验。通过离线检查不代表已在游戏中验证。

## English

The female Guild Cross pl279 skeleton, bind matrices and skin palette remain authoritative. Source PMX weights help fit the rest pose and identify anatomical zones and attachments; they are not copied as the final body blend. Body weights come from the corresponding template surface. Existing local influences are first collapsed to their anatomical parents. Automatic or painted physics then adds character-specific influence on compatible template chains. This does not append arbitrary PMX bone IDs or import PMX rigid-body simulation. Verify the binding fingerprint, `physics.active`, all poses and seams before in-game tests.
