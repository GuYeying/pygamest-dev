# ozz_skin_blend —— egui 滑杆调三路混合，蒙皮网格直接画出来
#
# 和 ozz_blend.py（2D 骨骼线）的分工：那份看**混合数学**，这份看**混合接到
# 蒙皮上**——同一套 pose 喂给 ozz 的骨矩阵，再进顶点着色器做 LBS。
#
# 三路混合，两条链路：
#   walk 底层、run 底层   三根滑杆各 0..1；walk/run 归一到 1 当底
#   aim  上层（mask 上半身）  上半身在"走路/跑步的上半身 ↔ 持枪"之间插值，
#                         下半身一位不动
#
# 底层和顶层都用 blend，不用 fold。fold 的权重公式是 p_i = e_i·Π(1-e_k)
# （层叠覆盖、后层优先），第一层会被后层稀释，缺额补给 rest；rest 是绑定
# 姿态、手臂水平外展，所以 [walk 0.5, run 0.5] 实测变成
# walk 0.5 + run 0.25 + rest 0.25 —— 那 25% 的 T-pose 手臂就是
# "0.5/0.5 时手臂向外伸直"的真凶。blend(base, pose, w) 的 base 是满权重，
# 恰好给出 (1-w)·base + w·pose，不掺 rest；带 mask 时又自然是覆盖语义。
#
# 蒙皮这条链有三段，各占一段注释：
#   1. 逆绑定：这份 mixamo glb 的 skins() 是空的（skin 的 joint 表比展平骨架
#      多出 11 个骨），所以不等引擎补，直接拿每根骨的静止世界矩阵求逆——
#      绑定姿态下 骨世界 × 逆绑定 = I，顶点原地不动。
#   2. 顶点：mesh(layout=...) 一次拿到按 layout 排好的 vertex_bytes/index_bytes，
#      顶点里带 joints/weights（mixamo 是 4 骨影响）。
#   3. 每帧：混合出 pose → model_matrices_padded 上传 bone 数组；逆绑定常量，
#      建场景时传一次。
#
# 按键：空格 暂停/继续 · B 骨骼线 · ESC 退出
# 命令行：argv[1..3] = walk run aim 初值（截图/回归用），argv[4]="still" 定格
import sys

import pygame
import pygame_gui as egui
import pygame_modelparse
import pygame_ozz

W, H = 1120, 760
BASE = "../../assets/3dmodels/gltf/mixamo"

# 顶点属性（顺序即字节顺序）与 wgpu 顶点格式，两行一一对齐
ATTRS = ["position", "normal", "uv", "color", "joints", "weights"]
LAYOUT = ["float32x3", "float32x3", "float32x2", "float32x3",
          "float32x4", "float32x4"]
MAX_BONES = 64        # mixamo 53 骨，取 64 对齐着色器数组长度

WGSL = """
struct Camera { mvp: mat4x4<f32> };
struct Model { model: mat4x4<f32> };
struct Mtl {
    color: vec4<f32>,
    params: vec4<f32>,      // (metallic, roughness, has_tex, 骨骼数)
};

@group(0) @binding(0) var<uniform> camera: Camera;
@group(0) @binding(1) var<uniform> model: Model;
@group(0) @binding(2) var<uniform> mtl: Mtl;
@group(0) @binding(3) var albedo: texture_2d<f32>;
@group(0) @binding(4) var albedo_samp: sampler;
@group(0) @binding(5) var<uniform> bones: array<mat4x4<f32>, 64>;
@group(0) @binding(6) var<uniform> ibm: array<mat4x4<f32>, 64>;

struct VIn {
    @location(0) pos: vec3<f32>,
    @location(1) nrm: vec3<f32>,
    @location(2) uv: vec2<f32>,
    @location(3) col: vec3<f32>,
    @location(4) joints: vec4<f32>,
    @location(5) weights: vec4<f32>,
};

struct VOut {
    @builtin(position) pos: vec4<f32>,
    @location(0) nrm: vec3<f32>,
    @location(1) uv: vec2<f32>,
    @location(2) col: vec3<f32>,
    @location(3) wpos: vec3<f32>,
};

@vertex
fn vs_main(v: VIn) -> VOut {
    var o: VOut;

    // 线性混合蒙皮：四路骨矩阵（骨世界 × 逆绑定）按权重加权
    let js = vec4<u32>(v.joints);
    var skinned = vec3<f32>(0.0);
    var skinned_n = vec3<f32>(0.0);
    var total = 0.0;
    for (var i = 0u; i < 4u; i = i + 1u) {
        let w = v.weights[i];
        if (w <= 0.0) { continue; }
        let j = js[i];
        if (j >= u32(mtl.params.w)) { continue; }
        let m = bones[j] * ibm[j];
        skinned = skinned + (m * vec4<f32>(v.pos, 1.0)).xyz * w;
        skinned_n = skinned_n + (m * vec4<f32>(v.nrm, 0.0)).xyz * w;
        total = total + w;
    }
    var p = v.pos;
    var n = v.nrm;
    if (total > 0.0001) {
        p = skinned / total;      // 权重和可能略偏差（量化/多组影响），归一
        n = normalize(skinned_n / total);
    }

    let w4 = model.model * vec4<f32>(p, 1.0);
    o.pos = camera.mvp * w4;
    o.nrm = normalize((model.model * vec4<f32>(n, 0.0)).xyz);
    o.uv = v.uv;
    o.col = v.col;
    o.wpos = w4.xyz;
    return o;
}

@fragment
fn fs_main(i: VOut) -> @location(0) vec4<f32> {
    let lin = mtl.color.rgb * i.col;
    let srgb = pow(max(lin, vec3<f32>(0.0)), vec3<f32>(0.4545));
    var base = vec4<f32>(srgb, mtl.color.a);
    if (mtl.params.z > 0.5) {
        let t = textureSample(albedo, albedo_samp, i.uv);
        base = vec4<f32>(base.rgb * t.rgb, base.a * t.a);
    }

    let n = normalize(i.nrm);
    let l1 = normalize(vec3<f32>(0.45, 0.80, 0.35));
    let l2 = normalize(vec3<f32>(-0.60, 0.25, 0.55));
    let d1 = max(dot(n, l1), 0.0);
    let d2 = max(dot(n, l2), 0.0) * 0.30;

    let eye = vec3<f32>(0.0, 0.0, 5.2);
    let view_dir = normalize(eye - i.wpos);
    let half_v = normalize(l1 + view_dir);
    let rough = clamp(mtl.params.y, 0.05, 1.0);
    let spec = pow(max(dot(n, half_v), 0.0), mix(96.0, 4.0, rough))
        * (1.0 - rough) * (0.25 + mtl.params.x);

    let amb = 0.20 + 0.08 * max(n.y, 0.0);
    let lit = base.rgb * (amb + 0.85 * d1 + 0.25 * d2)
        + vec3<f32>(spec) * (1.0 + base.rgb * mtl.params.x);
    return vec4<f32>(lit, base.a);
}
"""

# 骨骼线（raw overlay 专用）：只投影世界坐标，颜色常量。
# 走 raw overlay 是因为主屏批恒在 raw pass 之下（引擎"客人叠加"定约），
# 模型在 raw pass 里 —— gfxdraw 批画得再晚也会被模型盖住。
BONE_WGSL = """
struct Cam { mvp: mat4x4<f32> };

@group(0) @binding(0) var<uniform> cam: Cam;

@vertex
fn vs_main(@location(0) pos: vec3<f32>) -> @builtin(position) vec4<f32> {
    return cam.mvp * vec4<f32>(pos, 1.0);
}

@fragment
fn fs_main() -> @location(0) vec4<f32> {
    return vec4<f32>(1.0, 0.80, 0.30, 1.0);
}
"""

# 上半身：从 Spine 往上 + 两条手臂；feather=2 让过渡带沿子骨往下渗两节。
# 不含 Hips——mask 一旦碰到胯，下半身就会被持枪姿态拽走。
UPPER = [
    "mixamorig:Spine", "mixamorig:Spine1", "mixamorig:Spine2", "mixamorig:Neck",
    "mixamorig:Head",
    "mixamorig:LeftShoulder", "mixamorig:LeftArm", "mixamorig:LeftForeArm",
    "mixamorig:LeftHand",
    "mixamorig:RightShoulder", "mixamorig:RightArm", "mixamorig:RightForeArm",
    "mixamorig:RightHand",
]

# 对照用：只让两条手臂吃 aim，躯干和头颈一律不动。头朝向 0° 偏差，
# 代价是持枪时躯干不前倾（右手位置偏 ~3cm）。
UPPER_ARMS = [n for n in UPPER if "Shoulder" in n or "Arm" in n or "Hand" in n]

# 对照用：躯干和手臂都跟随持枪，只把 Neck/Head 摘掉，让头颈的局部姿态留在底层。
UPPER_NOHEAD = [n for n in UPPER if n not in ("mixamorig:Neck", "mixamorig:Head")]


def inv4(m):
    """4x4 列主矩阵求逆（高斯-约当，够小，启动时跑 53 次）"""
    a = [[m[c * 4 + r] for c in range(4)]
         + [1.0 if r == c else 0.0 for c in range(4)] for r in range(4)]
    for i in range(4):
        p = max(range(i, 4), key=lambda r: abs(a[r][i]))
        a[i], a[p] = a[p], a[i]
        piv = a[i][i]
        a[i] = [x / piv for x in a[i]]
        for r in range(4):
            if r != i and a[r][i] != 0.0:
                k = a[r][i]
                a[r] = [x - k * y for x, y in zip(a[r], a[i])]
    return [a[r][4 + c] for c in range(4) for r in range(4)]


def quat_of(m16):
    """4x4 列主矩阵 → 旋转四元数 (x, y, z, w)；列先归一（骨世界带缩放）"""
    cols = []
    for c in range(3):
        v = m16[c * 4:c * 4 + 3]
        n = (v[0] * v[0] + v[1] * v[1] + v[2] * v[2]) ** 0.5 or 1.0
        cols.append([x / n for x in v])
    m00, m10, m20 = cols[0]
    m01, m11, m21 = cols[1]
    m02, m12, m22 = cols[2]
    tr = m00 + m11 + m22
    if tr > 0.0:
        s = (tr + 1.0) ** 0.5 * 2.0
        return ((m21 - m12) / s, (m02 - m20) / s, (m10 - m01) / s, 0.25 * s)
    if m00 > m11 and m00 > m22:
        s = (1.0 + m00 - m11 - m22) ** 0.5 * 2.0
        return (0.25 * s, (m01 + m10) / s, (m02 + m20) / s, (m21 - m12) / s)
    if m11 > m22:
        s = (1.0 + m11 - m00 - m22) ** 0.5 * 2.0
        return ((m01 + m10) / s, 0.25 * s, (m12 + m21) / s, (m02 - m20) / s)
    s = (1.0 + m22 - m00 - m11) ** 0.5 * 2.0
    return ((m02 + m20) / s, (m12 + m21) / s, 0.25 * s, (m10 - m01) / s)


def qmul(a, b):
    """四元数乘（xyzw）：a * b（先 b 后 a 的旋转复合）"""
    ax, ay, az, aw = a
    bx, by, bz, bw = b
    return (aw * bx + ax * bw + ay * bz - az * by,
            aw * by - ax * bz + ay * bw + az * bx,
            aw * bz + ax * by - ay * bx + az * bw,
            aw * bw - ax * bx - ay * by - az * bz)


def qconj(q):
    return (-q[0], -q[1], -q[2], q[3])


def bone_lines(skel, pose):
    """骨段线（世界坐标，每骨一段两点）：扁平 [x,y,z × N]，lines 拓扑直用。

    世界坐标交给 raw overlay 管线的 mvp（cam.mvp × model_mat）投影——
    不走 gfxdraw 的 2D 取整路径，也不再受主屏批"模型之上/之下"的顺序影响。
    """
    mats = skel.model_matrices(pose).tolist()
    out = []
    for j, p in enumerate(skel.joint_parents()):
        if p < 0:
            continue
        for b in (p, j):
            out.extend((mats[b * 16 + 12], mats[b * 16 + 13], mats[b * 16 + 14]))
    return out


class Panel(egui.UiBase):
    def __init__(self):
        self.walk = 0.55
        self.run = 0.45
        self.aim = 0.35
        self.show_bones = False
        self.paused = False
        self.mask_desc = "13 骨 feather=2"
        self.patched = True

    def weights(self):
        s = self.walk + self.run
        if s < 1e-4:
            return 0.0, 0.0            # 两根都 0 = 底权重 0，rest 直接上
        return self.walk / s, self.run / s

    def draw(self, ui):
        ui.heading("三路混合 · 蒙皮")
        ui.label("walk / run 是底层（自动归一到 1）")
        self.walk = ui.slider_f32("走路 walk", self.walk, 0.0, 1.0)
        self.run = ui.slider_f32("跑步 run", self.run, 0.0, 1.0)
        ui.separator()
        self.aim = ui.slider_f32("持枪 aim（上半身 mask）", self.aim, 0.0, 1.0)
        ui.separator()

        ww, wr = self.weights()
        base = 1.0 if (ww + wr) > 1e-4 else 0.0
        ui.label(f"底权重 walk={ww:.2f} run={wr:.2f} 合计={base:.1f}")
        ui.label(f"上层 aim={self.aim:.2f} · mask {self.mask_desc}")
        ui.label("头颈朝向取底层（走跑），躯干取持枪" if self.patched
                 else "头颈不补丁：Neck/Head 直接吃 aim 权重")
        if base < 1.0:
            ui.colored("底权重 0：缺额由 rest 补——半蹲 T 姿", 240, 180, 120)
        self.show_bones = ui.checkbox("骨骼线", self.show_bones)
        self.paused = ui.checkbox("暂停", self.paused)


def open_assets():
    walk_doc = pygame_modelparse.load(f"{BASE}/walking.glb")
    me = walk_doc.mesh(layout=ATTRS)
    skel = pygame_ozz.Skeleton.from_bones(me["bones"])
    rest = skel.rest_pose()

    def clip_of(doc, anim, name, fps=30.0):
        return pygame_ozz.Clip.from_baked(skel, doc.bake(anim, fps), True, name)

    c_walk = clip_of(walk_doc, 1, "walk")
    c_run = clip_of(pygame_modelparse.load(f"{BASE}/running.glb"), 2, "run")
    c_gun = clip_of(pygame_modelparse.load(f"{BASE}/rifle_idle.glb"), 0, "guard")
    return walk_doc, me, skel, rest, c_walk, c_run, c_gun


def zero_root(p):
    """根骨平移清零：三份资产根骨 t 不同（running 是 (2.8,0,0)），
    混合前不归零会被加权成"半截偏移"，整个人偏出画面。"""
    trs = p.joint(0)
    p.set_joint(0, [0.0, 0.0, 0.0] + list(trs[3:]))
    return p


async def main():
    walk0 = float(sys.argv[1]) if len(sys.argv) > 1 else 0.55
    run0 = float(sys.argv[2]) if len(sys.argv) > 2 else 0.45
    aim0 = float(sys.argv[3]) if len(sys.argv) > 3 else 0.35
    flags = set(sys.argv[4:])
    still = "still" in flags
    # 相位同步默认开：walk 1.0s、run 0.7s 两个周期各按自己的 duration 取模，
    # 相位每 7 秒才重合一次，中间一直错拍——0.5/0.5 时两腿一前一后互相抵消，
    # 走起来忽快忽慢、一顿一顿。共用一条归一相位后输出周期单一，混得越多
    # 整体越接近跑步节奏。`nosync` 保留旧行为用于对比。
    nosync = "nosync" in flags
    at = None
    for f in flags:
        if f.startswith("at="):
            at = float(f[3:])

    screen = pygame.display.set_mode((W, H), gui=True)
    pygame.display.set_caption("ozz_skin_blend —— 滑杆三路混合 + 蒙皮")
    egui.set_font_scale(1.1)
    font = pygame.font.Font("cjk", 15)

    cam = pygame.render.game_camera_perspective(50.0, W, H, W, H, 0.1, 200.0)
    cam = cam.with_view(pygame.math.mat4_translation(0.0, -0.35, -5.2))
    screen.set_camera(cam)

    walk_doc, me, skel, rest, c_walk, c_run, c_gun = open_assets()
    # mask 四种口径，用来对比"名单+feather"和"逐骨权重表"的差别。
    if "arms" in flags:
        upper = skel.mask(UPPER_ARMS, 2)
        mask_desc = "8 骨（只手臂） feather=2"
    elif "nohead" in flags:
        upper = skel.mask(UPPER_NOHEAD, 2)
        mask_desc = "11 骨（去 Neck/Head） feather=2"
    elif "wtab" in flags:
        # 腰满、胸六成、上胸四成、头颈不吃——空间分布一次写清
        upper = pygame_ozz.Mask(
            skel, root="mixamorig:Spine", default=1.0,
            weights={"mixamorig:Spine1": 0.6, "mixamorig:Spine2": 0.4,
                     "mixamorig:Neck": 0.0, "mixamorig:Head": 0.0})
        mask_desc = "A 表 1/.6/.4/0/0"
    elif "wtab2" in flags:
        # 整条脊柱平均降到四成
        upper = pygame_ozz.Mask(
            skel, root="mixamorig:Spine", default=0.4,
            weights={"mixamorig:Neck": 0.0, "mixamorig:Head": 0.0})
        mask_desc = "B 表 躯干全 .4 / 头颈 0"
    else:
        upper = skel.mask(UPPER, 2)
        mask_desc = "13 骨 feather=2"
    s_walk, s_run, s_gun = c_walk.sampler(), c_run.sampler(), c_gun.sampler()
    dur_walk, dur_run = c_walk.duration(), c_run.duration()
    nbones = skel.num_joints()
    mats = walk_doc.materials()

    # ---- 逆绑定：skins() 为空（joint 表 64 > 骨架 53），直接对静止世界矩阵求逆
    ibm = []
    for b in me["bones"]:
        ibm += inv4(b["world"])

    # ---- 渲染资源 ----
    ac = pygame.render.access()
    shader = ac.shader(WGSL, label="skin")
    cam_buf = ac.buffer(64, label="camera")
    model_buf = ac.buffer(64, label="model")
    bones_buf = ac.buffer(MAX_BONES * 64, label="bones")
    ibm_buf = ac.buffer(MAX_BONES * 64, label="ibm")
    dummy_tex = pygame.image.placeholder_surface(4)

    # 居中 + 缩到球半径 1.6：一律放模型矩阵（蒙皮之后）。
    # 别在蒙皮前缩顶点——骨矩阵平移还是原始尺寸，摆姿势会把网格往中心拽。
    b = me["bounds"]
    scale = 1.6 / b["radius"]
    c = b["center"]
    model_mat = pygame.math.mat4_translation(-c[0] * scale, -c[1] * scale,
                                             -c[2] * scale)
    model_mat = model_mat.mul_mat4(pygame.math.mat4_scale(scale, scale, scale))

    groups = []
    for gi, g in enumerate(me["groups"]):
        mat = mats[g["material"]]
        mesh = ac.mesh(LAYOUT, vertices_bytes=me["vertex_bytes"][gi],
                       index_bytes=me["index_bytes"][gi], label=f"m{gi}")
        mat_buf = ac.buffer(32, label=f"mat{gi}")
        ac.write_buffer(mat_buf, list(mat["color"]) + [
            mat["metallic"], mat["roughness"], 0.0, float(nbones)])
        bind = ac.bind_group([
            (0, "uniform", cam_buf),
            (1, "uniform", model_buf),
            (2, "uniform", mat_buf),
            (3, "texture", dummy_tex),
            (4, "sampler", None),
            (5, "uniform", bones_buf),
            (6, "uniform", ibm_buf),
        ], label=f"bind{gi}")
        pipe = ac.pipeline(shader, mesh, [bind],
                           cull="none" if mat["double_sided"] else "back",
                           blend="opaque", depth_mode="standard",
                           depth_write=True, label=f"pipe{gi}")
        groups.append((pipe, bind, mesh))

    # ---- 骨骼线 overlay（LineList + 无深度；每骨一段两点）----
    bone_shader = ac.shader(BONE_WGSL, label="bones")
    bone_cam = ac.buffer(64, label="bone_camera")
    bone_bind = ac.bind_group([(0, "uniform", bone_cam)], label="bone_bind")
    bone_mesh = ac.mesh(["float32x3"], vertices=[0.0] * ((nbones - 1) * 2 * 3),
                        label="bone_lines")
    bone_pipe = ac.pipeline(bone_shader, bone_mesh, [bone_bind], topo="lines",
                            cull="none", depth_mode="disabled", blend="alpha",
                            label="bone_pipe")

    ac.write_buffer(ibm_buf, ibm)
    ac.write_buffer(model_buf, model_mat.to_cols_array())
    pygame.render.write_camera_mvp(cam_buf, cam.mvp())

    # 头颈骨号：混合完把这两根的世界旋转还原成底层（走跑）的
    SPINE2 = skel.joint_index("mixamorig:Spine2")
    NECK = skel.joint_index("mixamorig:Neck")
    HEAD = skel.joint_index("mixamorig:Head")

    panel = Panel()
    panel.mask_desc = mask_desc
    # 权重表自己就把头颈压到 0 了，不需要再打世界对齐补丁
    panel.patched = "nopatch" not in flags and "wtab" not in flags and "wtab2" not in flags
    panel.walk, panel.run, panel.aim = walk0, run0, aim0
    panel.show_bones = "bones" in flags
    clock = 0.0
    phase = 0.0          # 走/跑的共用归一相位（步态周期第几成，累加式推进）

    def hud(t, s, x, y, color=(210, 220, 235)):
        surf = font.render(s, True, color)
        pygame.gfxdraw.draw_surface(t, surf, transform=pygame.math.mat4_translation(
            -W * 0.5 + x + surf.get_size()[0] * 0.5, H * 0.5 - y, 0))

    while True:
        dt = 1.0 / 60.0
        for e in pygame.event.get():
            if e.type == pygame.event.QUIT:
                return
            if e.type == pygame.event.KEYDOWN:
                if e.key == pygame.key.K_ESCAPE:
                    return
                if e.key == pygame.key.K_SPACE:
                    panel.paused = not panel.paused
                if e.key == pygame.key.K_b:
                    panel.show_bones = not panel.show_bones
            egui.event(e)

        # ---- 采样 ----
        ww, wr = panel.weights()
        if nosync:
            if not still and not panel.paused:
                clock += dt
            if at is not None:
                clock = at
            p_walk = zero_root(s_walk.pose(s_walk.phase_at(clock)))
            p_run = zero_root(s_run.pose(s_run.phase_at(clock)))
        else:
            # 归一相位一律累加、不从 clock 推导：周期随滑杆变化（1.0s ↔ 0.7s），
            # 用 clock/t_cycle 算的话每拖一次滑杆相位就跳到别处，动画会一顿。
            # 累加时滑杆只改变推进速率，相位连续。
            t_cycle = dur_walk * ww + dur_run * wr
            if t_cycle < 1e-6:
                t_cycle = dur_walk
            if not still and not panel.paused:
                phase = (phase + dt / t_cycle) % 1.0
            if at is not None:
                phase = at % 1.0
            p_walk = zero_root(s_walk.pose(phase))
            p_run = zero_root(s_run.pose(phase))
        if not still and not panel.paused:
            clock += dt
        if at is not None:
            clock = at
        p_gun = zero_root(s_gun.pose(s_gun.phase_at(clock)))

        # ---- 组装：底走/跑加权，持枪按上半身 mask 叠上去 ----
        # 底层用 blend 而不是 fold：fold 的公式是 p_i = e_i·Π(1-e_k)，后层优先、
        # 前层被稀释，缺额补给 rest（绑定姿态的手臂是水平的）——[0.5, 0.5] 实测
        # 变成 walk0.5 + run0.25 + rest0.25，那 25% T-pose 就是"手臂向外伸直"。
        if ww + wr < 1e-4:
            base = rest
        else:
            base = pygame_ozz.blend(p_walk, p_run, wr, rest)

        pose = base
        if panel.aim > 0.0:
            pose = pygame_ozz.blend(base, p_gun, panel.aim, rest, upper)
        if panel.aim > 0.0 and panel.patched:
            # 头颈朝向取底层（走跑）的世界旋转——rifle_idle 是站立瞄准，头是
            # 前倾/侧转的；mask 带 Neck/Head 时会被 aim 权重拽过去。只换局部
            # 旋转不够（Spine2 还被持枪拧着，残差 ~26°），所以按世界旋转对齐：
            # Neck 局部 = inv(Spine2 世界) × 底层 Neck 世界，Head 同理接在
            # 新的 Neck 世界（= 底层 Neck 世界）上。
            mb = skel.model_matrices(base).tolist()
            mu = skel.model_matrices(pose).tolist()
            q_spine2 = quat_of(mu[SPINE2 * 16:SPINE2 * 16 + 16])
            q_neck = quat_of(mb[NECK * 16:NECK * 16 + 16])
            q_head = quat_of(mb[HEAD * 16:HEAD * 16 + 16])
            tn = pose.joint(NECK)
            pose.set_joint(NECK, list(tn[0:3])
                           + list(qmul(qconj(q_spine2), q_neck)) + list(tn[7:10]))
            th = pose.joint(HEAD)
            pose.set_joint(HEAD, list(th[0:3])
                           + list(qmul(qconj(q_neck), q_head)) + list(th[7:10]))

        ac.write_buffer(bones_buf, skel.model_matrices_padded(pose, MAX_BONES))

        with screen.render() as rt:
            rt.fill((12, 13, 20))
            with screen.raw_render(depth=True) as p:
                for pipe, bind, mesh in groups:
                    p.set_pipeline(pipe)
                    p.set_bind_group(0, bind)
                    p.draw_mesh(mesh)

            # 骨骼线：raw overlay（在主屏批与模型之上——引擎定约"客人叠加
            # 恒在游戏内容之上"），LineList + 无深度管线，世界坐标经
            # cam.mvp × model_mat 直投，不受网格遮挡 = 恒压最前。
            if panel.show_bones:
                ac.write_buffer(bone_cam,
                                cam.mvp().mul_mat4(model_mat).to_cols_array())
                ac.update_mesh(bone_mesh, bone_lines(skel, pose))
                with screen.raw_render(depth=False) as p:
                    p.set_pipeline(bone_pipe)
                    p.set_bind_group(0, bone_bind)
                    p.draw_mesh(bone_mesh)

            pygame.gfxdraw.clear_camera(rt)

            hud(rt, "blend：walk + run（底，加权） + 持枪（上半身 mask）", 18, H - 28,
                (150, 220, 255))
            hud(rt, "空格 暂停 · B 骨骼线 · ESC 退出", 18, H - 52, (255, 224, 130))
            rt.draw_ui(panel)

        pygame.display.flip()
        await pygame.tasks.yield_now()
