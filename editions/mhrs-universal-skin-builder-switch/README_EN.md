**6.0.0-rc.3—switch | Nintendo Switch / NSW 手机移植版** — `natives/NSW/`, TEX.28 `BC7-GOB`. Use the matching game loader. Not tested in-game.

Waist and hip seams are checked during fitting and verified on the exported mesh. No extra option or stocking material is required. Only continuous, oppositely oriented boundary pairs are eligible. In `verification.json → diagnostics.waist_seams`, `VERIFIED` applies only to the selected seams; `NOT_APPLICABLE` means no eligible pairs, not a pass. Leg checks and all 11 pose gates still apply as before.

[AI leg repair and verification](docs/AI_REPAIR.md) · `python -B scripts/check_legs.py output/leg01 --both`

# MHRS Universal Skin Builder

Reduce redundant source bone influences for rigged bodies of different proportions and sexes. Retarget to female pl279 only. [Repair tutorial (Chinese)](docs/REBIND_TUTORIAL.md) · [Template binding](docs/TEMPLATE_BINDING.md): Body weights come from the pl279 template. Local physics uses the character's own attachment regions on compatible game chains. A rigged PMX and matching templates are required.

[简体中文](README.md) · [Template inventory](docs/TEMPLATES.md) · [Contributing](CONTRIBUTING.md)

Offline PMX outfit conversion for the female Guild Cross slot `pl279` in the NSW resource layout of Monster Hunter Rise: Sunbreak. This independent project is not affiliated with Capcom. No game installation, save editing or automatic uploads. The source distribution does not ship reference meshes. Provide the matching local template you are entitled to use. A reference mesh is not an input character.

[Tools](技能工具.md) · [Practical tips](使用技巧.md) · [Legacy Motion (standalone, opt-in development tool)](docs/MOTION.md)

Choose a mode for every new build: 1 automatic physics with leg and skirt checks, 2 Blender painting, or 3 static. No selection means no build. Only mode 1 runs automatic leg repair. When bilateral seam evidence is missing, choose **Continue repair**, **Export current version** or **Skip missing checks** (`--seam-action skip`). Skipping is not a pass; existing pairs and core gates are still checked. Export still requires all ordinary checks and carries an unverified seam label.

**Automatic physics** keeps the template physics and adds no Lua script. During fitting, the builder checks reliably identified skirt and leg surfaces across multiple poses. It accepts a local adjustment only if the total intersection count drops and no pose gets worse. Read `leg_collision` separately from seam verification. This offline adjustment does not reproduce real-time drape or skirt displacement.

## Quick start

Run from the extracted project root with Python 3.10+ (3.12 recommended), preferably in a virtual environment:

```sh
python -m pip install -r requirements.txt
python -B scripts/doctor.py --require static
python -B scripts/run_pipeline.py --choice 3 --input model.zip --out output/example
python -B scripts/verify_output.py --root output/example
```

Place the template files directly under `template/`, or pass `--template` to all commands. Use a complete humanoid PMX with its original relative texture paths. Choose **1** for template-based secondary motion, **2** for a paintable Blender 4.0+ project, or **3** for a static outfit following the body rig. Modes 1 and 2 need both physics files. The optional editor is not required for the built-in parser. To resume, use `--physics template --resume-blend painted.blend` instead of `--choice`, retaining the same source, fitting settings and a new output path. Only generated projects are supported. No arbitrary FBX/VRM conversion.

Check `pipeline_report.json` for `PUBLISH` and `publishable=true`; a `WAIT_BLEND` handoff is not a finished outfit. `candidate/delivery/` contains the bundle. Do not combine loose files and the PAK. Offline verification does not establish game compatibility or prevent clipping. Never post raw build reports, paths, meshes, textures or user projects in public issues.

Code: [GPL-3.0-only](LICENSE). Game assets and third-party materials retain their own rights. See [third-party notices](THIRD_PARTY_NOTICES.md).
