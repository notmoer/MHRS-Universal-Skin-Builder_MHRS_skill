# MHRS Universal Skin Builder

**v5.3.0-rc.2 · PC / Steam and Switch / NSW**

Convert a rigged, textured humanoid PMX into a Monster Hunter Rise: Sunbreak female Guild Cross `pl279` outfit candidate. Supports command-line and AI-skill workflows, runs offline, and never installs or modifies game files automatically.

Choose the edition for the **target game**, not the machine running Python. This is an independent community project.

| Game target | Resources & textures | Guide | 中文 |
| --- | --- | --- | --- |
| PC / Steam | `natives/STM/` · linear BC7 | [PC guide](editions/mhrs-universal-skin-builder-pc/README_EN.md) | [PC 版](editions/mhrs-universal-skin-builder-pc/README.md) |
| Switch / NSW | `natives/NSW/` · GOB BC7 | [Switch guide](editions/mhrs-universal-skin-builder-switch/README_EN.md) | [Switch 版](editions/mhrs-universal-skin-builder-switch/README.md) |

The two editions use different texture layouts and resource paths and cannot be interchanged by renaming. Public builds do not include game templates, character models, or textures. Supply your own compatible templates that you are entitled to use; see [PC templates](editions/mhrs-universal-skin-builder-pc/docs/TEMPLATES.md) / [NSW templates](editions/mhrs-universal-skin-builder-switch/docs/TEMPLATES.md).

## Quick start

Pick the matching `Skill` bundle for your platform from [Releases](https://github.com/notmoer/MHRS-Universal-Skin-Builder_MHRS_skill/releases), or open the relevant directory under `editions/` in this repository. `Source` also includes the full tests and packaging tools. Python 3.12 is recommended; 3.10 is the minimum. After preparing a template, run:

```sh
python -m pip install -r requirements.txt
python -B scripts/doctor.py --require static
python -B scripts/run_pipeline.py --choice 3 --input model.zip --out output/demo --quality high
python -B scripts/verify_output.py --root output/demo
```

| Choice | Result |
| --- | --- |
| `1` | Automatic local physics; requires a complete template, and actual parts are determined by the read-back report |
| `2` | Exports a Blender 4.0+ painting project and waits for save-back; this is not a finished outfit |
| `3` | Static outfit that keeps body motion without local physics; Blender is not required |

The tool supports skeleton adaptation, high-density mesh decimation, regional skin-weight repair, atlas repacking, and output read-back. Results are written to a new output directory. `PUBLISH` and `publishable=true` mean offline checks passed and **do not represent in-game validation**. Do not load PAK and loose files together.

## Development, license, and feedback

- [Contributing & tests](CONTRIBUTING.md) · [Maintainer notes](docs/MAINTAINERS.md) · [Security & privacy](SECURITY.md) · [Code of Conduct](CODE_OF_CONDUCT.md)
- [GPL-3.0-only](LICENSE) · [Third-party notices](THIRD_PARTY_NOTICES.md) · [NOTICE](NOTICE.md). The software license does not grant redistribution rights for game assets or third-party models.
- When reporting issues, include the target platform and version, and paste only a manually reviewed, sanitized summary. Do not publish models, raw logs, or private paths.
