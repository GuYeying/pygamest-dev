# probe_tests —— 探针 / 自检（跑一遍就知道接口在不在、返回什么）

这里的脚本**都不是玩法案例**：它们只打印、不（或几乎不）开窗，几十毫秒到几秒
跑完，适合塞进构建脚本或验收清单。

```powershell
..\..\target\release\python.exe .\verify_ds_codec.py
```

## 文件

| 文件 | 干什么 |
|---|---|
| `verify_ds_codec.py` | ds（Heap/SortedList/UnionFind）+ codec（sha256/zlib/base64）逐项断言 |
| `verify_math_parse_random.py` | math 标量面 / parse JSON+TOML / random 全口 |
| `verify_mask.py` | pygame.mask 核心口 |
| `verify_tasks.py` | tasks 调度器行为回归（重构后行为零变） |
| `verify_draw_state.py` | 状态参数化（blend/cull）像素真值 + 旧口删除核对 |
| `parity_check.py` | 2D/3D 绑定面 parity（同名同语义）逐项断言 |
| `mesh_index_check.py` | mesh index（u32 索引 / 查询 / 更新） |
| `compute_chain_probe.py` | 1D 波方程计算链 + wake uniform（GPU 波场可行性） |
| `dispatch_2d_probe.py` | compute dispatch 二维 y 维丢失取证 |
| `compute_probe.py` | GPU 粒子系统（storage → instanced 顶点缓冲） |
| `mesh_probe.py` | `.ozz` mesh 格式纯 Python 解码求解器 |
| `voxel_cam_probe.py` | 相机 MVP yaw 对称性纯数学验证 |
| `voxel_spin_probe.py` | 水平旋转歪斜的像素级对称性取证 |
| `letterbox_probe.py` | 窗口化 letterbox 校准 |
| `settings_probe.py` | SurfaceSettings / GpuSettings py 面 + 省内存形态对照 |
| `probe_animation_bindings.py` | **新增**：ozz / spine / live2d 绑定面逐个调用 + 未绑定接口哨兵 |
| `probe_feature_gates.py` | **新增**：构建能力位自检（桌宠三件套 / 多窗口 / 可选模块 / 托盘事件常量） |

## 两个新增探针的用法

```powershell
..\..\target\release\python.exe .\probe_feature_gates.py       # 这个构建带了什么
..\..\target\release\python.exe .\probe_animation_bindings.py  # 动画三模块能不能用
```

`probe_animation_bindings.py` 会把 `pygame_ozz` 的 `joint_basis_2d` /
`demo_skeleton_bytes` / `demo_animation_bytes` 打成 `绑定 = False`——这三项
Rust crate 有、Python 层没暴露，是"未绑定接口"的哨兵位。绑定补上后这里会
自动变 `True`，不用改探针。
