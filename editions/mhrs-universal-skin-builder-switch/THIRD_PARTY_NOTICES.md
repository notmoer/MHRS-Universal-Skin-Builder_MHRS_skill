# 第三方与来源清单 / Third-party notices

|范围|来源与分发说明|
|---|---|
|项目自有程序与文档|GNU GPL version 3 only，随附完整 LICENSE。保留已有署名及修改声明。|
|格式、切线和纹理实现|沿用早期 MHRS Skin Builder 的开发资料，包括 `pak_io.py`、`mesh_v4.py`、`pmx_parse.py`、`tangent_v4.py`、`tex_io.py`。现有资料不足以独立证明全部历史代码许可；发布前须逐项确认作者授权、版权声明和 GPL 兼容性，不确定时暂缓公开。|
|`assets/bone_samples/`|既有骨骼参考 JSON、示例和测量数据，运行时使用。不是游戏网格。核实这些数据的来源和分发权后再公开。|
|Python / NumPy / Pillow|外部依赖，未捆绑。分别参考 Python Software Foundation License、NumPy BSD-3-Clause 和 Pillow HPND 及各发行版随附声明。|
|Blender / RE Chain Editor|仅使用本地安装，未捆绑程序或插件代码。遵守相应版本的上游许可。|
|游戏和模型|名称、商标、模型、贴图及模组归各自权利人。源码归档不含游戏模板二进制。Skill 版的 pl279 模板是单独素材，不以本项目 GPL 重新许可。|

No blanket permission to redistribute user or game assets is granted by the software license. Verify the provenance of inherited code and reference data before public distribution.

Motion uses external SciPy (BSD-3-Clause) and Lua 5.4 (MIT). Neither is bundled.

**方法来源与改编声明**：Monster Hunter Modding Skills（用户提供的 `monster-hunter-modding-skills-main.zip`，SHA-256 `91705435b8902ec76489bdbf8b5c6fcc852dd42a3caf2320beb69bfbbd224f72`）。原文档 [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)。本版将核心 binding、paired-geometry、offline-audit、iteration、fluffy 和 Rise rig-and-skin、layered-clothing、materials、chain 的方法中文改写并适配到 pl279 双端流程，非原作者背书。该署名与许可仅涉及文档来源，不授予游戏资源或第三方工具再分发权。
