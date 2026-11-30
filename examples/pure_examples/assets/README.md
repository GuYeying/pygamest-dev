# 示例素材（pure_examples 用）

本目录只放**案例脚本要读的第三方素材**。代码与本项目同协议（MIT OR
Apache-2.0），**素材各归其源**，逐目录许可如下；上游自带的 README 原文
保留在各自子目录里，改了路径别丢。

| 目录 | 内容 | 来源 | 许可 | 是否随仓分发 |
|---|---|---|---|---|
| `3dmodels/bin/`、`3dmodels/collada/`、`3dmodels/doc/`、`3dmodels/icon/` | ozz 样例骨架/动画二进制、collada、IK 图解 | [ozz-animation](https://github.com/guillaumeblanc/ozz-animation) 测试资产 | MIT | 是 |
| `3dmodels/bin/quaternius/` | Universal Animation Library | [Quaternius](https://quaternius.com/packs/universalanimationlibrary.html)（Paul Laulhe，经 ozz-animation 转授权） | CC0 | 是 |
| `3dmodels/bin/pab/`、`3dmodels/collada/pab/` | ProAnimationBank 动作库 | [ProAnimationBank](http://www.proanimationbank.com/)（作者授权 ozz-animation 转授权） | 随 ozz 项目协议（MIT） | 是 |
| `3dmodels/bin/versioning/` | ozz 版本兼容性样例 | ozz-animation | MIT | 是 |
| `3dmodels/gltf/khronos/` | box_animated / cesium_man / rigged_simple / triangle 等 | [Khronos glTF 2.0 样例](https://github.com/KhronosGroup/glTF-Sample-Models)（Cesium 捐赠） | CC BY 4.0 / CC0（逐文件见子目录 README） | 是，须保留署名 |
| `3dmodels/gltf/sketchfab/ruby/` | Ruby Rose | [Sketchfab](https://skfb.ly/6QSUK)（Christoph Schoch） | CC BY 4.0 | 是，须保留署名 |
| `spineboy/` | spineboy-ess（json + skel + atlas + 纹理） | [EsotericSoftware/spine-runtimes](https://github.com/EsotericSoftware/spine-runtimes) examples/spineboy | **Spine Runtimes License（非开源）**——见 `spineboy/LICENSE`：仅限集成演示，不得当游戏资产发布 | 是（随 LICENSE 原文） |
| `models/` | Live2D Cubism 官方示例模型（Hiyori 等） | [Live2D 官网样例页](https://www.live2d.com/en/learn/sample/) | **Live2D Free Material License Agreement 4.1.1 禁止再配布** | **否**——已 gitignore，本地自测自行下载 |
| `audio/sample-3s.wav`、`audio/sample-speech-1m.wav` | 音频解码/内存回归夹具 | [SampleLib 样例库](https://samplelib.com/)（站方原创测试文件，自由使用） | 自由使用（改/改作/商用均可，AS IS 无担保） | 是 |
| `video/bbb_10s.mp4` | Big Buck Bunny（Sunflower 版）10s 片段 | [test-videos.co.uk](https://test-videos.co.uk/) 转码，原片 Blender Foundation | CC BY 3.0（文件内嵌 "Blender Foundation 2008, Janus Bager Kristensen 2013"） | 是，须保留署名 |
| `video/sample-5s-360p.mp4` | 5s 360p 视频解码夹具 | 疑与上面音频同批取自 [SampleLib](https://samplelib.com/)（命名同一套），待确认；文件内嵌元信息仅 "ISO Media file produced by Google Inc." | 若确为 SampleLib：自由使用 | 是（见下方说明） |

## 两个声明

**Live2D（已撤出仓库）**：Hiyori 等官方样例模型属 Live2D Inc. 版权素材，
Free Material License Agreement 4.1.1「再配布の禁止」明确禁止把素材
本体（含放进互联网上第三方可访问的服务器/仓库）再分发；4.1.7 另限制
「不得与 Live2D 竞品中间件组合使用」。因此本仓**不分发**这些模型文件，
`models/` 整目录 gitignore；要从案例里看效果，请自行去官网样例页同意
条款后下载到 `models/Hiyori/`。渲染出画面时按官方要求署名：
"This content uses sample data owned and copyrighted by Live2D Inc."

**Spine（随仓分发，附许可）**：spineboy 是 Esoteric Software 的样例工程
素材，不是开源美术；随仓分发只为验证绑定能否正确加载/渲染，并随
`spineboy/LICENSE` 附上 Spine Runtimes License 与版权声明原文。做商业
产品前必须换成自有素材。

**待办（合规缺口，非阻塞）**：`video/sample-5s-360p.mp4` 是否与 audio 同源
（SampleLib）尚待确认——它的内嵌元信息写的是 "ISO Media file produced by
Google Inc."，与 SampleLib 自称"内容全部为本项目原创"对不上，若不是同源
请补来源或替换。audio 两个 wav 已确认取自 SampleLib，站方许可为「下载后
随意使用（修改、改作、商用皆可），按现状提供不担保」。
