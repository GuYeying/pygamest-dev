# pygame_ozz 动画系统设计文档（Rust 核心 + Python 调用面）

> 状态：v2 定稿。相对 v1 的三处结构性改动：取消 `Blend` 描述对象（mode 变成 `blend()` 的参数）、`blend` / `fold` 多一个必填的栈级零位 `rest`、`extract_motion` 变成有状态的 `MotionExtractor`。

## 1. 目标与边界

**目标**：在 ozz-animation（C++）之上提供一层 Rust 封装，覆盖主流引擎骨骼动画运行时的底层能力：采样、快照、空间 Mask、Override/Additive 混合、多层折叠、根运动提取、权重过渡。上层状态机由调用方实现，本库只提供"零件"。

**不做**：状态机、动画图求值器、物理/布娃娃、资产导入管线、Retargeting（留接口）。

**核心原则**：

- 描述对象（`Skeleton` / `Clip` / `Mask` / `Transition`）不可变、可复用、不持有每帧数据。
- 每帧数据只有 `Pose` 快照、`Layer` 值对象和动态权重。
- **没有 `Blend` 类型**。剥掉 base（→ 栈级 `rest`）和 transition（→ `Transition`）之后，`Blend` 只剩 `mode` 一个字段，不值得开类型；`mode` 直接作为 `blend()` / `Layer` 的参数。
- `Mask` 与"混合方式"正交：同一个 `Mask` 可以配 override 层，也可以配 additive 层。
- Rust 侧用所有权表达"谁持有每帧数据"，用 `&` 借用表达"只读描述对象"。

## 2. 类型总览

| 类型 | 职责 | 生命周期 | 是否每帧变 | 内部数据 |
|---|---|---|---|---|
| `Skeleton` | 骨架 + 骨名/父索引/rest pose；一切合法性检查的锚点 | 全局一份 | 否 | ozz `Skeleton`，`Arc` 共享 |
| `Clip` | **关键帧资产**（一段烘焙好的动画），只描述"有哪些帧"，不含播放状态 | 资产级 | 否 | ozz `Animation` + `loop: bool` |
| `Sampler` | **Clip + 采样上下文**：把 `phase` 变成 `Pose`。内部持有 ozz `SamplingContext` 与输出缓冲 | 每个播放实例一个 | 是（scratch） | `&Clip` + `SamplingContext` |
| `Pose` | 一帧的局部 TRS 快照 | 每帧/池化 | 是 | `Vec<f32>`，ozz SoA（4 骨一组 40 f32） |
| `Mask` | 每骨空间权重（0~1，可带 feather 过渡带） | 建一次复用 | 否 | `Vec<Vec4>` |
| `Transition` | **权重包络计算器**：给定 `elapsed` 出权重，纯函数 | 建一次复用 | 否（状态在外部） | `duration` + `Curve` |
| `Layer<'a>` | 每帧组装的一层：pose + 权重 + 可选 mask + mode | 每帧临时 | 是 | 全借用，零拷贝 |
| `MotionExtractor` | **有状态**根运动提取：需要上一帧根才能算增量 | 每个角色一个 | 是 | `prev_root` |

被取消的：`Blend`（并入 `blend()` 参数）、`OzzPlayer`（退役，由调用方持 `Clip`/`Sampler`/`Pose`）。

## 3. 各类型设计

### 3.1 Skeleton

```rust
pub struct Skeleton {
    inner: Arc<ozz::Skeleton>,
    id: u64,              // 骨名序列 + 父索引 的稳定哈希
    rest: Vec<f32>,       // 预转置好的 SoA rest pose（n_soa * 40）
}

impl Skeleton {
    pub fn from_bones(bones: &[Bone]) -> Result<Self, SkeletonError>;
    pub fn from_bytes(bytes: &[u8]) -> Result<Self, SkeletonError>;

    pub fn num_joints(&self) -> usize;
    pub fn num_soa_joints(&self) -> usize;     // ceil(n/4)
    pub fn joint_names(&self) -> &[String];
    pub fn joint_parents(&self) -> &[i16];
    pub fn id(&self) -> u64;

    pub fn rest_pose(&self) -> Pose;           // 拷贝 560 f32，建一次复用
    pub fn check(&self, pose: &Pose) -> Result<(), PoseError>;

    pub fn mask(&self, names: &[&str], feather: u32) -> Result<Mask, MaskError>;

    pub fn model_matrices(&self, pose: &Pose) -> Result<Vec<[f32; 16]>, PoseError>;
    pub fn model_matrices_padded(&self, pose: &Pose, n: usize) -> Result<Array, PoseError>;
    pub fn joint_positions_xy(&self, pose: &Pose) -> Result<Array, PoseError>;
}
```

`id` 是"骨名按索引拼接 + 父索引"的稳定哈希，用来做跨骨架误用的廉价检查（不含 rest 数值，重命名/重排才会变）。

### 3.2 Clip

```rust
pub struct Clip {
    anim: Arc<ozz::Animation>,
    duration: f32,
    num_tracks: usize,
    loop_: bool,
    skel_id: u64,
}

impl Clip {
    pub fn from_baked(skel: &Skeleton, baked: &Baked, loop_: bool) -> Result<Self, ClipError>;
    pub fn from_bytes(bytes: &[u8], skel: &Skeleton) -> Result<Self, ClipError>;

    pub fn duration(&self) -> f32;
    pub fn num_tracks(&self) -> usize;
    pub fn is_loop(&self) -> bool;
    pub fn set_loop(&mut self, on: bool);

    pub fn sampler(&self) -> Sampler<'_>;
}
```

`loop` 的语义落在采样上：

- `loop = true`：`phase` 先 `fract()` 再采样，超出 1 继续循环。这正好治"`t / duration` 不取模被 clamp 在末帧"的停顿。
- `loop = false`：`phase` clamp 到 `[0, 1]`，末帧保持。

末帧是首帧的复制（闭环形态），**不要删**：删了周期会少一个间隔，整体快 6%。

### 3.3 Sampler

```rust
pub struct Sampler {
    anim: Arc<Animation>,
    ctx: SamplingContext,      // ozz 的 scratch，含内部输出 SoA 缓冲
    duration: f32,
    looped: bool,
    time: f32,                 // 内部时间轴（秒）
    speed: f32,                // 倍率，负数倒放
}

impl Sampler {
    // 无状态：相位由调用方给
    pub fn pose(&mut self, phase: f32) -> Pose;
    pub fn pose_into(&mut self, phase: f32, out: &mut Pose);

    // 有状态：自带一条时间轴
    pub fn advance(&mut self, dt: f32) -> f32;                 // time += dt*speed，返回相位
    pub fn advance_by(&mut self, dt: f32, speed: f32) -> f32;  // 本次用临时倍率
    pub fn seek(&mut self, seconds: f32);
    pub fn seek_phase(&mut self, phase: f32);
    pub fn time(&self) -> f32;
    pub fn phase(&self) -> f32;
    pub fn speed(&self) -> f32;
    pub fn set_speed(&mut self, speed: f32);
    pub fn finished(&self) -> bool;                            // 非循环播到头；循环恒假
    pub fn reset(&mut self);
}
```

两条用法**并存**，因为需求不同：

- 混合时两条动画要**相位对齐**（走跑共用一个归一相位），这时相位必须由调用方统一给，`pose(phase)` 那条路不能有内部时间轴。
- 单条播放只想要"推进一帧、给我相位"，`advance(dt)` 省掉调用方一个 `clock` 变量和一段取模代码。

`advance` 的归一规则与采样一致：循环取 `rem_euclid`（负数也对，倒放能绕回），非循环 clamp 到 `[0, duration]`。

为什么不是 `Clip::pose(phase)`：`SamplingContext` 是有状态的 scratch，且同一段 Clip 一帧内可能要按**两个不同相位**各采一次（过渡期相位对齐、time warping）。所以采样开关按"播放实例"计，不按资产计。`Sampler` 不是 `Sync`，一个实例只在一个线程用。

`pose()` 必须拷出独立 `Pose`，第二次采样覆盖内部缓冲不能影响已拿到的快照。

### 3.4 Pose

```rust
pub struct Pose {
    n_joints: usize,
    skel_id: u64,
    locals: Vec<f32>,      // n_soa * 40，4 骨一组：[t(x4) r(x4) s(x4)] × 分量分组
}

impl Pose {
    pub fn n_joints(&self) -> usize;
    pub fn skel_id(&self) -> u64;

    pub fn joint(&self, i: usize) -> JointTrs<'_>;
    pub fn set_joint(&mut self, i: usize, trs: JointTrs<'_>);

    pub fn to_locals(&self) -> Array;                      // AoS：n*10 个 f32（t3 r4 s3），给 Python/调试
    pub fn from_locals(skel: &Skeleton, a: &Array) -> Result<Pose, PoseError>;
    pub fn copy_from(&mut self, other: &Pose) -> Result<(), PoseError>;
}
```

- **不带 `Skeleton`**：只记 `n_joints` + `skel_id`。合法性由 `skel.check(pose)` 检查，所有吃骨架的入口（`blend` / `fold` / `model_matrices` / `mask` 应用 / `extract`）都先 check，不符返回 `PoseError::SkeletonMismatch`。
- **内部 SoA，边界转置**：想按骨读写走 `joint(i)` / `set_joint`，一次转 10 个分量；想整块导出走 `to_locals()`。不做 `locals: Vec<f32>` 的 AoS 存储——那和 ozz 的 `SoaTransform` 对不上，每次 `BlendingJob` 都要转一遍。
- 不实现 `Copy`，需要复用走 `out=` / `copy_from`。

### 3.5 Mask

```rust
pub struct Mask {
    n_joints: usize,
    skel_id: u64,
    names: Vec<String>,        // 调试 / 序列化
    weights: Vec<f32>,         // 逐骨，0..=1
}

pub struct MaskSpec<'a> {
    pub names: &'a [&'a str],      // 置 1.0
    pub indices: &'a [usize],      // 同上，按索引，省名字查找
    pub feather: u32,
    pub table: &'a [(&'a str, f32)],
    pub default: f32,
    pub root: Option<&'a str>,
}

impl Mask {
    pub fn new(skel: &Skeleton, names: &[&str], feather: u32) -> Result<Mask>;
    pub fn from_indices(skel: &Skeleton, indices: &[usize], feather: u32) -> Result<Mask>;
    pub fn from_table(skel: &Skeleton, table: &[(&str, f32)], default: f32, root: Option<&str>) -> Result<Mask>;
    pub fn build(skel: &Skeleton, spec: &MaskSpec) -> Result<Mask>;

    pub fn weight(&self, joint: usize) -> f32;
    pub fn n_joints(&self) -> usize;
    pub fn set_weight(&mut self, joint: usize, w: f32) -> Result<()>;   // 就地改，clamp
}
```

- 只含空间分布，不含时间维度；fade 时长/曲线属于 `Transition`。
- `feather` 沿骨骼层级从显式列出的骨向子骨方向做 0→1 过渡带，`0` = 硬边界。
- 建一次永久复用，可跨动画对、跨帧使用。
- 构造统一走 `Mask::build`，求值顺序：铺 `default` → `root` 子树外归零 → `names`/`indices` 置 1 → `feather` 铺过渡带 → `table` 覆盖。
- 按索引建表和按名建表实测**没有性能差**（4.4 vs 4.5 µs，53 骨）——加它是为了写法直接，不是因为快。真正便宜的是"整张表重建只要 4.4 µs"，动态遮罩每帧重建即可。
- Python 侧的 `Mask` 是 `Arc` 共享给 `Layer` 借用的，**不暴露 `set_weight`**；要改就重建。

### 3.6 Transition

```rust
pub struct Transition {
    duration: f32,
    curve: Curve,       // Linear / Smoothstep / Cubic / Custom(fn(f32)->f32)
}

#[derive(Clone, Copy)]
pub struct TransitionState { pub elapsed: f32 }

impl Transition {
    pub fn new(duration: f32, curve: Curve) -> Self;
    pub fn step(&self, elapsed: f32) -> f32;                 // 纯函数，clamp 到 [0,1]
    pub fn advance(&self, state: &mut TransitionState, dt: f32) -> f32;
    pub fn elapsed_for(&self, weight: f32) -> f32;           // 反解，用于反向/打断时接续
}
```

`elapsed_for` 解决"过渡被中途打断，权重不能跳"的问题：打断时用当前权重反解 `elapsed`，然后按新方向继续推进，权重曲线连续。

**退出突变**的根治办法不是混合器里的魔法，而是调用方守一条规则：**任何层要移除，先把权重走到 0 再摘除**。`fold` 保证 `weight == 0` 的层等价于不存在（不产生 NaN、不产生跳变）。

### 3.7 Layer

```rust
#[derive(Clone, Copy)]
pub enum BlendMode { Override, Additive }

#[derive(Clone, Copy)]
pub struct Layer<'a> {
    pub pose: &'a Pose,
    pub weight: f32,
    pub mask: Option<&'a Mask>,
    pub mode: BlendMode,
}
```

零堆分配，每帧现组装。等价于 Unity 的 Layer 栈 / UE 的 Layered Blend per Bone。

### 3.8 MotionExtractor

```rust
pub struct MotionExtractor {
    root_joint: usize,
    prev: Option<([f32; 3], [f32; 4])>,   // 上一帧根 t / r
}

pub struct MotionDelta {
    pub translation: [f32; 3],
    pub rotation: [f32; 4],
    pub velocity: [f32; 3],     // translation / dt，方便直接喂角色控制器
}

impl MotionExtractor {
    pub fn new(root_joint: usize) -> Self;
    pub fn reset(&mut self);
    pub fn extract(&mut self, pose: &Pose, dt: f32) -> (Pose, MotionDelta);
}
```

- 必须**有状态**：只有当前帧的 `Pose` 算不出增量，`extract_motion(pose, dt)` 这种纯函数签名不成立。
- 输出 `new_pose`（根平移归零，供蒙皮）+ `MotionDelta`（供角色控制器）。
- 切换 Clip / 瞬移 / 重生时必须 `reset()`，否则第一帧会出现一个巨大的假增量。

## 4. blend / fold：权重代数

```rust
pub fn blend(
    base: &Pose,
    pose: &Pose,
    w: f32,
    rest: &Pose,                 // 必填，keyword
    mask: Option<&Mask>,
    mode: BlendMode,
    out: Option<&mut Pose>,
) -> Result<Pose, BlendError>;

pub fn fold(
    layers: &[Layer<'_>],
    rest: &Pose,                 // 必填，栈级零位，一个栈一份
    out: Option<&mut Pose>,
) -> Result<Pose, BlendError>;
```

### 4.1 `rest` 是栈级零位（不是 addtive 专用参数）

一个参数一份含义，两个模式下都真实参与：

| 模式 | `rest` 的职责 |
|---|---|
| `Override` | 某骨累计权重 < 1 时，缺额按 `rest` 连续补齐 |
| `Additive` | `rest⁻¹∘pose` 的增量基准 |

`blend` 是 `fold` 的单层特例，两者走同一条求值路径，语义不分叉。

`rest` 强制 keyword：`base` 和 `rest` 都是 53 骨 Pose，位置传反 `check()` 拦不住，就是静默错。

### 4.2 每骨显式权重

对第 \(i\) 层、第 \(j\) 根骨，令 \(e_i^j = w_i \cdot m_i^j\)（\(m\) 为 mask 权重，无 mask 时取 1），则**绝对比例权重**为：

\[
p_i^j = e_i^j \cdot \prod_{k>i}\left(1 - e_k^j\right)
\]

- 两层时：\(p_0 = 1-w\)，\(p_1 = w\)，就是普通 lerp。
- 三层时：\(p_0=(1-w_1)(1-w_2)\)、\(p_1=w_1(1-w_2)\)、\(p_2=w_2\)。
- 恒有 \(\sum_i p_i^j \le 1\)，缺额 \(s^j = 1-\sum_i p_i^j\) 记到 `rest` 上。

这套换算直接消掉了 ozz `threshold`（默认 0.1）的硬拉回：权重和恒等于 1，不存在"低权重骨被拽回骨架 rest pose"的穿帮。实现时 `threshold` 传极小值（如 `1e-6`，仅为过 `validate`），行为上不生效。

### 4.3 Additive 层

- 一律在**所有 override 层求值完之后**按列表顺序叠加，不参与 `p_i` 的归一化。
- 输入是普通姿态，增量转换在 `blend`/`fold` 内部做：\(d_t = t_{pose} - t_{rest}\)、\(d_r = r_{rest}^{-1} \cdot r_{pose}\)、\(d_s = s_{pose} / s_{rest}\)。
- 叠加：\(t \mathrel{+}= d_t \cdot w m\)、\(r \mathrel{*}= \exp(d_r, w m)\)、\(s \mathrel{*}= 1 + (d_s - 1) w m\)。
- additive 层权重为 0 时不改变任何骨，天然支持淡出。

### 4.4 `out=` 缓冲复用

`out=Some(&mut pose)` 时原地覆写（不累加），n_joints / skel_id 不符直接报错。默认 `out=None` 新分配。60 fps 下每帧两三次混合，这个优化值得留。

## 5. Python 调用面

```python
skel  = pygame_ozz.Skeleton.from_bones(mesh["bones"])      # 或 from_bytes(...)
rest  = skel.rest_pose()                                    # 一次，整栈共用
upper = skel.mask(["mixamorig:Spine", "mixamorig:Spine1", "mixamorig:Spine2"], feather=1)

clip  = pygame_ozz.Clip.from_baked(skel, baked, loop=True)
smp_a = clip.sampler()
pose  = smp_a.pose(phase)                                   # phase 自动取模

out   = pygame_ozz.blend(walk, run, w, rest=rest, mask=None, mode="override", out=None)
out   = pygame_ozz.fold([pygame_ozz.Layer(walk, 1.0),
                         pygame_ozz.Layer(aim, 0.8, mask=upper)], rest=rest)
mats  = skel.model_matrices_padded(out, 64)
newp, motion = mx.extract(out, dt)
```

## 6. 两个目标场景

### 6.1 走 ↔ 跑 按速度混合

```python
w = clamp((speed - WALK_SPEED) / (RUN_SPEED - WALK_SPEED), 0, 1)
out = pygame_ozz.blend(walk_pose, run_pose, w, rest=rest)
```

- 两个 `Sampler` 各自推进相位；相位不同步时用 time warping 对齐（见 §9 待实现），否则过渡中会脚滑。
- 采样频率不一致（walk 25 帧 / run 18 帧）**不需要统一帧数**，各自按归一化相位取模即可。

### 6.2 走路 + 上半身持枪（含淡入淡出）

```python
w_aim = transition.advance(ts, dt)        # 0 → 1，0.2 s smoothstep
out = pygame_ozz.fold([
    Layer(walk_pose, 1.0),
    Layer(aim_pose, w_aim, mask=upper),
], rest=rest)
```

- 退出时反向走：`w_aim` 从当前值降到 0，降到 0 后再把这一层摘掉，绝不在权重非零时移除层。
- 中途打断用 `transition.elapsed_for(w_aim)` 接续，避免权重跳变。

### 6.3 素材侧必做的三项归一化

1. **根骨平移归零**：`running.glb` 的 `Armature` 平移是 `(2.8, 0, 0)`，另两份是 0，不归零混出来整体偏移。
2. **按骨索引对齐**：三份文件根节点名不同（`Armature` / `Armature.001` / `Armature.002`），但非根骨 rest 完全一致（max|Δ| ≤ 9.3e-5），按索引对齐即可，不要按名字匹配。
3. **相位取模**：`phase = (t / duration) % 1.0`，靠 `Clip.loop=True` 内部做，别在调用方 clamp。

## 7. 关键不变量

1. `Pose` 快照是**拷贝**，不是采样器内部缓冲的视图；不实现 `Copy`。
2. `Skeleton` / `Clip` / `Mask` / `Transition` 创建后不可变；`blend` / `fold` 只读它们。
3. `Pose` 不带 `Skeleton`，但记 `n_joints` + `skel_id`；所有吃骨架的入口先 `check`，不符报 `SkeletonMismatch`。
4. 每骨总权重恒为 1（缺额由 `rest` 补齐），ozz `threshold` 不参与实际行为。
5. `mask` 的 `n_joints` / `skel_id` 必须与输入一致，不匹配报错，不让 ozz 越界。
6. `mask` 一律生效：不存在"第一层忽略 mask"的特例；没盖到的骨由 `rest` 兜底。
7. `blend` 是 `fold` 的单层特例，两者同一条求值路径。
8. `weight == 0` 的层等价于不存在，不产生 NaN / 跳变；层的移除必须先走到 0。
9. additive 层在所有 override 层之后叠加，输入为普通姿态（增量转换在内部完成）。
10. `Clip.loop == true` 时 `phase` 内部取模；`false` 时 clamp。
11. `MotionExtractor` 是有状态的，切换动画 / 瞬移必须 `reset()`。

## 8. 与 ozz 的映射

| 本库 | ozz 对应 | 备注 |
|---|---|---|
| `Skeleton` | `ozz::Skeleton` | `joint_rest_poses()` / `num_soa_joints()` / `joint_parents()` |
| `Pose` | `LocalTransforms`（`Vec<SoaTransform>`） | 直接 `transmute` 40 f32，无逐骨拷贝 |
| `Clip` | `ozz::Animation` | 只有 `set_ratio`，没有 `set_time` |
| `Sampler` | `SamplingJob` + `SamplingContext` | 相位在采样前用掉 |
| `Mask` | `BlendingLayer.joint_weights: Vec<Vec4>` | SoA，`ceil(n/4)` 个 |
| `blend` / `fold` | `BlendingJob`（override layers + additive layers） | 语义照它对，但**不调它**：`BlendingJob` 强制要 `Skeleton` 才能补 rest，会把 `skel` 参数塞进每个混合调用；本版自实现 SoA 加权（`blend.rs`，约 100 行），缺额由 `rest` 连续补齐，不设 `threshold` |
| `model_matrices` | `LocalToModelJob` | |
| `MotionExtractor` | **无** | ozz 的 `motion_blending_job` 是轨迹混合，不是提取，自实现 |
| `Transition` | **无** | 自实现 |
| 相位同步 | **无** | 自实现时间缩放 |

## 9. 不在本版 / 待定

### 9.1 开发计划（按需补全）

这三项都不是缺陷，是"能力有缺口但当前跑得通"。**动画主链已经完整，不补这些也能做游戏**；按实际需求出现的先后补，不预设时间表。

| 项 | 现状 | 补的时候做什么 | 触发条件 |
|---|---|---|---|
| 轨道触发 | 上游有 `TrackTriggeringJob`，未封装 | 包一层，或项目侧存 `(秒, 名字)` 表查区间 | 需要按曲线值触发（呼吸值、蓄力进度） |
| 压缩 | 能读 f16 量化资产，不能自己生成 | 接 ozz C++ 工具集做离线压缩 | 动画上百条，或要压安装包 |
| IK | 上游有 two-bone / aim，未封装 | 包 `ik_two_bone_job`（约 100 行）+ rapier raycast 提供目标点 | 斜坡台阶上脚穿模、手要精确搭到某点 |

**轨道触发**：`TrackTriggeringJob` 是"浮点轨道跨阈值触发"，带 `Edge { ratio, rising }` / `threshold` / `max_cycles`。适合"按曲线值触发"，不适合"第 30 帧播脚步声"那种帧事件——后者自己存一张 `(秒, 名字)` 表查区间更直接。

**压缩**：上游 `Animation::from_archive` 能读 f16 量化资产（`Float3Key` / `QuaternionKey` 有 half 变体 + `simd_decompress`）；生成要 ozz 的 C++ 工具集——ozz-animation-rs 按上游定位只实现 runtime。当前 20 条动画合计 3.6 MB，先不做。

**IK 与 rapier 的分工**（真要补 IK 时先看这段，别重复造）：两者不重复，是上下游关系，不在一个层面上。

- **rapier 管"世界在哪"**：raycast / shape cast 查地面高度、查手的落点，以及 ragdoll 那种带碰撞和惯性的约束求解。
- **ozz 管"骨骼怎么弯"**：拿到目标点后解析求解，改的是 `Pose` 的局部旋转，不碰碰撞、不吃重力、不含惯性，一次算完。
- 典型串联：采样 → 混合 → rapier raycast 得到脚该踩的高度 → ozz two-bone 修正 → 蒙皮。
- 纯动画驱动的角色（本项目现状）用不到 rapier 的 IK；ragdoll 角色用不到 ozz 的 IK。两者可以同时存在，互不干扰。

### 9.2 不做
- **相位同步（time warping）**：`Sampler` 已支持一帧两采，warp 的比例计算留给下一版（先保证 `blend`/`fold` 主链正确）。
- **Retargeting**：`Mask` 按语义骨而非原始骨名生成，为跨骨架复用留口。同源资产（本项目三份 mixamo 53 骨）不需要。
- **Mirroring**：采样层或资产层做。
- **Ragdoll 混合**：物理姿态作为特殊 `Layer` 输入。
- **动画事件**：不做。要事件就自己存 `(秒, 名字)` 列表查区间，或者直接接上游 `TrackTriggeringJob`。
- **多输入混合空间**：不加类型。`fold` 本来就是 N 层，混合空间只是"权重怎么算"——按速度/方向算出 4 个权重再塞进 `fold` 即可，权重公式属于项目侧。
- **每骨 Blend Profile**：与 `Mask.feather` 对称的静态逐骨系数，可按需加。

## 10. 迁移影响

- `OzzPlayer` 退役，不留 shim：示例 `pure_examples/pygame/modelparse/anim.py` 改走 `Skeleton` / `Clip` / `Sampler` / `model_matrices_padded`。
- `pygame.gfxdraw.draw_ozz_bones(f, player, ...)` 改吃 `(skel, pose)` 或矩阵数组。
- crate 版本 0.1.3 → 0.2.0；`docs-zh/source/api/pygame_ozz.md` 重写。

## 11. 一句话总结

**`Skeleton` 是锚点、`Clip` 是资产、`Sampler` 是播放开关、`Pose` 是每帧快照、`Mask` 是空间分布、`Transition` 是权重包络、`Layer` 是每帧一层、`MotionExtractor` 是有状态的根运动出口；`blend`/`fold` 用 `rest` 作栈级零位把每骨权重补满 1，Override 与 Additive 只差一个 mode。**
