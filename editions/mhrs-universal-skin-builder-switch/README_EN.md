**5.3.0-rc.3—switch | Nintendo Switch / NSW 手机移植版** — `natives/NSW/`, TEX.28 `BC7-GOB`. Use the matching game loader. Not tested in-game.

# MHRS Universal Skin Builder

[简体中文](README.md) · [Template inventory](docs/TEMPLATES.md) · [Contributing](CONTRIBUTING.md)

Offline PMX outfit conversion for the female Guild Cross slot `pl279` in the NSW resource layout of Monster Hunter Rise: Sunbreak. This independent project is not affiliated with Capcom. No game installation, save editing or automatic uploads. The source distribution does not ship reference meshes. Provide the matching local template you are entitled to use. A reference mesh is not an input character.

## RC3: Hidden decals obscuring the eyes

Older builds could export hidden decals in front of the eyes, making them appear as background-colored holes in previews. RC3 filters faces with PMX material diffuse `alpha <= 0`, including initially hidden faces that a morph would reveal. It does not filter by texture pixel or modify the original PMX.

Rebuild into a new output directory with the same options. In `pipeline_report.json`, `input.hidden_materials_removed` is an array of material names (`name`) and removed triangle counts (`faces`). `input.triangles` counts triangles after filtering and before decimation. If all faces are filtered out, processing stops at `INPUT`. Check the source material visibility.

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
