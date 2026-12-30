# MHRS Universal Skin Builder · Switch / NSW 手机移植版

**6.0.0-rc.5—switch | Nintendo Switch / NSW 手机移植版** ・ 资源 `natives/NSW/`，贴图 `BC7-GOB`。Switch：优先按对应加载器要求使用 PAK；NSW 手机移植版补丁编号须接在现有连续链之后。散件 ZIP 用于审查与支持散件的环境。 不自动安装。

将带骨骼、相对路径贴图齐全的人形 PMX 转为《怪物猎人崛起：曙光》女性公会十字 `f/pl279` 外观。按目标游戏选包，不能跨平台改名混用。发行版 **Skill** 内置 pl279 十件模板与校验清单；**Source** 及仓库检出不含游戏二进制，需指定同端模板。无需独立 Lua，不自动安装。

同条件比较两次完整输出：`python -B tool.py regress 旧输出根 新输出根`。它不会安装 MOD。检查说明和判定范围见 [制作与排障 §5](GUIDE.md)。

## 快速开始 / Quick start

解压到新目录，进入含 `tool.py` 的目录。建议 Python 3.12（至少 3.10）。安装依赖后可离线转换；示例中的 `python` 可按系统换成 `python3`。不要用 `-O`。

```sh
python -m pip install -r requirements.txt
python -B tool.py doctor --require physics
python -B tool.py build --choice 1 --input model.zip --out output/demo01 --quality high
```

示例以已选自动物理为前提。每次新制作先选 1 自动物理、2 Blender 手绘或 3 静态。遇到等待选择不等于失败。始终用新输出目录。详见 [制作与排障](GUIDE.md) 和 [AI 操作规则](SKILL.md)。运行 `python -B tool.py --help` 查看入口。

**English.** Build a female Guild Cross outfit (`f/pl279`) from a rigged humanoid PMX with textures. This edition targets `NSW` / `BC7-GOB`. Use the Skill ZIP for the target game, not the host computer. It includes all ten template assets. Source users must supply a matching template. Install dependencies, then run the example above only for automatic physics. Choose 2 for Blender painting or 3 for static output. Always use a new output directory. Offline checks do not guarantee in-game behavior. Nothing is installed automatically.
