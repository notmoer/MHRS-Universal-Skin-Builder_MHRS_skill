# 模板清单 / Template inventory

Only the female NSW pl279 reference layout is supported. Place files directly in `template/` or pass a folder with `--template`. Do not use an arbitrary original waist mesh: the reference expects seven material slots, one LOD and local 16-bit vertex windows.

### 静态 / Static (8)

```text
f_wst279.mesh.2109148288
f_wst279.mdf2.23
f_helm279.mesh.2109148288
f_body279.mesh.2109148288
f_arm279.mesh.2109148288
f_leg279.mesh.2109148288
f_shadow.mesh.2109148288
f_helm279.user.2
```

### 局部物理追加 / Physics additions (2)

```text
f_wst279.chain.48
f_wst279_drv.jcns.21
```

`--template` > `MHRS_PL279_TEMPLATE` > `template/` > `assets/template_pl279_nsw/`。显式路径错误不会静默回退。内置版 `template/pl279.inventory.json` 只列文件名、大小和哈希。替换外部模板应指定独立目录，不要改内置模板。物理模式另核对固定的 MESH、CHAIN 与 JCNS 哈希及骨架映射。

```sh
python -B scripts/doctor.py --require static
python -B scripts/doctor.py --require physics
python -B scripts/doctor.py --require manual
```

无 `--require` 只要求 Python 依赖和核心导入正常。`manual` 检查 Blender 命令存在，不代表版本或工程已验证。`--json` 仅写新文件。不要公开模板、含绝对路径的登记清单、用户模型或输出。Local edition is intended for local use, not a GitHub release asset.

Motion：`run_motion.py` 与 `motion_doctor.py` 使用 `template/`，也可将 `MHRS_PL279_TEMPLATE` 指向对应端模板绝对目录。`--template` 只适用于支持它的独立命令。插件可通过 `MHRS_CHAIN_PLUGIN` 指定本地插件绝对目录，不随包分发。
