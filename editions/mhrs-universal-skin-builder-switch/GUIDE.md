# 制作与排障 · Switch / NSW 手机移植版 · 6.0.0-rc.4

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
