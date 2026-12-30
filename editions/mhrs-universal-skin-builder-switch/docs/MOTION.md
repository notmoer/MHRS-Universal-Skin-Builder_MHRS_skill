# MHRS Universal Skin Builder v6.0.0-rc.3 · NSW 旧 Motion 独立开发工具

[返回首页](../README.md) · [模板](TEMPLATES.md) · [姿态](POSE.md) · [实验链](CHAIN48.md)

**非默认流程。** 普通自动物理保留模板物理，不生成额外 Lua。下列脚本、依赖、报告和对照测试仅适用于用户明确要求的独立 Motion 开发流程，且本次须已选择 1。退出 4 先按提示询问，不自动导出。两轮子构建共用同一任务的接缝决定，参见 [接缝处理](AI_REPAIR.md)。

## 从原始模型开始

公开包不含游戏模板。把十个兼容 NSW 文件直接放进 `template/`。准备 Python 3.10+、包内依赖、SciPy、`lua5.4`、`luac5.4` 及受支持的本地 RE Chain Editor。使用原始 PMX 和相邻 `textures/`、可选 `PBR/` 下的 PNG。不要把 7z 或已修形副本送入动态入口。以下命令从技能根执行，每一步成功后再继续：

```sh
python -B scripts/doctor.py --require physics
python -B scripts/motion_doctor.py --input model.pmx
python -B scripts/run_motion.py --choice 1 --input model.pmx --out output/motion01
```

`motion_doctor.py` 不制作成品。检查 `ready=true` 且退出码为 0 再开工。若返回 2，逐项处理 `blocked`；插件复核失败时检查 `MHRS_CHAIN_PLUGIN` 与模板。预检可追加 `--out output/motion01` 检查路径，不会创建目录。不要把输出放在 `textures/` 或 `PBR/` 中。

## 定制模型 / Custom profile

默认 `motion/claude.json` 只适用于匹配原 PMX 指纹的模型。其他模型先运行 `python -B scripts/run_skirt.py --mode source --input model.pmx --out output/inspect01`，核对骨骼、材质与裙链。另存配置为 `custom.json`，不改内置预设。

| 字段 | 量取方式 |
| --- | --- |
| `name`、`source_sha256` | 名称用 `Custom`；对未改动的 PMX 文件本身计算 SHA-256，移除复制来的 `fitted_sha256`。 |
| `head`、`scalp_y` | 唯一头骨名和发根锁定高度，使用源 PMX 坐标。 |
| `fade`、`strand_length` | 头皮过渡距离与发束长度，均为正值且小于 10000。 |
| `side_fit` | `top > waist > hem`；`center_z` 为前后中心，`width` 和 `unit` 为正，`0 < scale <= 0.15`。这是局部遮罩系数，不是整裙缩放。 |

需要 Y 向上、以 X=0 为左右中心、两字节骨索引、可识别的发丝与裙面，以及左右 `足D`、`ひざD` 对应的跟骨胶囊。动态制作还要求原引擎的 hair、skirt、breast 映射通过。只替换指纹不能适配新骨架。预检与制作使用同一配置：

```sh
python -B scripts/doctor.py --require physics
python -B scripts/motion_doctor.py --input model.pmx --profile custom.json
python -B scripts/run_motion.py --choice 1 --input model.pmx --profile custom.json --out output/custom01
```

## 两轮外观，一份动态脚本

1. `FIT` 只调整裙面外侧 X 坐标，向接缝与混权区渐退，回读验证原权重。`fitted_build` 提供发丝映射。
2. `hair` 对只有头骨与发丝影响的点重分配源权重；`build2` 再生成外观。锁定点回读必须为 `Head_00=255`。`locked` 是唯一源点，`vertex_copies` 计入拆点副本，不要相加。
3. `verify` 独立回读，`motion` 用成品权重生成裙面采样和发梢节点。发梢跟随移动速度产生滞后，停步衰减；腿部按髋膝和膝踝段估计四个胶囊，接近裙面时局部推开。它不是原生 CLSP，不修改战斗判定，也不求解肩背与发丝的完整碰撞。

## 验收与恢复

比较 `motion_report.json` 的 `fit.poses`（原模型与修形后）及 `model_test.json` 的 `poses`（同轮外观补偿关与开）。每项是裙腿三角面相交对数，不是穿模概率。两表分别要求 11 项齐全、逐项不增加且总数下降；不能跨表相减。两轮构建和 `verified.json` 都需回读通过，另检查 Lua 语法、开关隔离、急停衰减和模拟恢复。只有退出 0、`ok=true`、`COMPLETE / OFFLINE_PASS` 才使用最终外观与同轮脚本。

从 `build2/candidate/delivery/` 选 NSW 外观，搭配输出根的 `Claude279Motion.lua`；不要直接运行 `motion.in.lua`。仅在兼容的 REFramework 环境启用，默认关闭，限单机主角色。槽位检查不能区分同槽的不同外观。逐项测试微风和推裙，换装前关闭；异常时停用脚本并恢复旧外观、骨骼与补丁顺序。`runtime_verified=false` 表示连续动作及实际回调仍待实机复测。
