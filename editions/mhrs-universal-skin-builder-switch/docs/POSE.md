# 裙腿相交检查与源顶点差分

这是 PMX 导入阶段的静态诊断。它不需要成品，不读取或写入游戏目录，不改动原验证器，也不模拟 CHAIN。读回的是模板 MESH 的骨架和调色板，不是成品蒙皮。不能用 `NO_STRICT_CROSSINGS` 或 `IMPROVED` 替代完整验收。

在技能根目录运行（Python、NumPy 和 Pillow 版本见 requirements.txt）：

```sh
python3 -B tests/test_skirt_pose.py
OPENBLAS_NUM_THREADS=1 PYTHONPATH=scripts python3 -B - /path/to/model.pmx /path/to/new-report <<'PY'
from pathlib import Path
import sys, skirt_pose
pmx, out = map(Path,sys.argv[1:])
out.mkdir(exist_ok=False)
r = skirt_pose.run(Path('template'),pmx,out)
print(r['status'],r['recommendations'])
PY
```

## 数据和判据

1. `run_pipeline.select` 只接收单个 PMX，按原规则过滤隐藏面；`V4Mesh` 解析 `f_wst279.mesh.2109148288`，`geometry.validate` 验证模板。使用 `rig.convert` 默认 balanced 模式，按 PMX 顶点顺序拟合，8 个字节权重槽、和 255、至多 6 个非零。未执行后续 relax、减面、链骨绑定或引擎碰撞。大模型超出原普通导入限制会停止。
2. 在 `materials` 核对实际分区。明确裙材质整片候选；下装、dress 等泛称还要求至少一个面顶点受裙骨影响 ≥10%。避开装饰、蕾丝、裤装等命名。身体材质中至少 2 个顶点的左右大腿/小腿合计权重 ≥64/255 才算腿面。没有可靠的两组面时返回 `UNAVAILABLE`，不凭空生成代理碰撞体；可能漏掉使用自定义名称或删腿的模型。人工复核混合材质、袜子和多层裙。
3. 使用 `diagnose.POSES` 原 11 个姿态和 `_Rig.fk`，仅对选中区域做相同的线性混合蒙皮。32³ 网格连接三角形包围盒，过滤无交集的包围盒，双方顶点必须跨越对方平面，平面截线区间必须有正长度重叠，最终按三角形对去重。平面及线段容差为拟合坐标 1e-8，法向叉积阈值 1e-10。单侧网格展开超过 250 万项或单姿态候选超过 2000 万项时停止，不返回残缺计数。
4. `pose_report.json` 记录每姿态 `pairs`（交叉面**对**数）、`skirt_faces`、`leg_faces`（各自去重面数），以及删隐藏面后的全局三角索引，均从 0 开始。`pose_before.png` 展示每姿态 XY 和 ZY 两个线框投影，蓝色为腿、绿色为裙，交叉区域腿面金色、裙面红色。图中投影重叠不等于相交，计数来自三维几何。

不测穿入深度，不把接触、共面、退化面、完全包含或动作中间帧计为交叉；交叉对数受网格密度影响，仅比较同拓扑的候选，下降不保证视觉上完全修好。

## 差分的筛选与应用

基础策略针对命中裙面沿源坐标 XZ 平面相对双腿包围盒中心轻微外扩，沿相邻面衰减五圈；同时锁定被其它可见部件共享的顶点及其同坐标点。候选参数及拒绝原因以 `trials` 为准。在 float32 坐标下检查修改面边长变化 ≤20% 加 1e-6、法线点积 ≥0.8。重跑 `rig.convert`，关节与权重字节必须不变。只有总面交叉对数严格下降、11 姿态的各自对数均不增加且再次测量一致，才选总数最小的候选输出 `pose_delta.json` 和 `pose_after.png`。未选中时 `after` 和 `delta_file` 为 null，不能当成零交叉。

例如 Claude 首轮径向外扩 0.2%：总交叉对数 2096 → 2078，但 `run` 从 680 增至 686，`roll` 从 192 增至 194，因此拒绝该候选。其余 0.5%、1.25%、2.5% 方案触发 `skin_changed`：原 PMX 权重虽未手改，拟合时依赖边长的平滑仍可能改变输出权重。该案例是拒绝条件示例，不是其它模型的固定基线。

差分结构：`source_sha256`、`vertex_count`、`space="pmx_source"`、`deltas=[[顶点序号,dx,dy,dz],...]`。先核对原文件 SHA-256、顶点数、索引唯一且不越界、差值有限；只对副本中的原 PMX 顶点位置按 `float32(old + delta)` 应用一次，顶点序号从 0 开始。不要写入拟合后的 MESH。同一原文件不能叠加多个候选差分。复核法线、形态键、接缝、饰品、厚度和剩余相交，重新导入副本并对比 11 姿态统计，再执行原完整验证和实机测试。回滚只需弃用副本。
