# leak_tests —— 泄漏回归（长跑 + 外部采样）

判据只有一个：**`live_alloc` / `live_bytes` 不呈线性上涨**。

跑法（在 `examples/leak_tests/` 目录下）：

```powershell
$env:PYGAMEST_MEMTRACE = "1"
..\..\target\release\python.exe .\leak_a_newtex.py      # 跑到 9000 帧；Ctrl+C 或关窗
```

`PYGAMEST_MEMTRACE=1` 会在控制台周期性打出存活分配数，外部脚本采样画线即可
（仓根 `mc_bench.ps1` 一类采样脚本可复用）。没有 MEMTRACE 时这些案例依然能跑，
只是只能看"崩不崩"。

## 文件

| 文件 | 覆盖的路径 |
|---|---|
| `leak_a_newtex.py` | 每帧新 Surface（新纹理）→ draw_surface |
| `leak_b_sametex.py` | 同一 Surface 反复贴（纹理缓存复用面） |
| `leak_c_compute.py` | 计算管线每帧新 buffer |
| `leak_d_egui.py` | egui 界面每帧重建 |
| `leak_e_writes.py` | 每帧写 buffer（宿主写路径） |
| `leak_f_render.py` | 渲染 pass 反复建 |
| `leak_g_fontnone.py` | `Font(None)` 默认字体每帧 render |
| `leak_h_camera_pipeline.py` | 相机 + 自定义管线组合 |
| `leak_i_gfx3d.py` | gfx3d mesh 反复提交 |
| `leak_io_net_video.py` | io 写读 / net 连接 / video 打开 |
| `leak_j_voxel_tilemap.py` | 体素 + TMX 图层 |
| `leak_k_mixer.py` | mixer 通道/音效 |
| `leak_k2_fluidworld.py` | 流体世界 |
| `leak_l_av_net.py` | **新增**：Sound 造了就丢 / Video open 就放 / TCP 连上就 close（对应 `pure_examples/pygame/` 新批案例的三条链路） |

资产相对路径按**脚本所在目录**解析——`leak_io_net_video.py` 里的视频走
`../pure_examples/assets/video/bbb_10s.mp4`。
