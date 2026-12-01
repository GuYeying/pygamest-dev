# modelparse_anim —— 骨骼动画（modelparse 解析 + ozz 采样 + GPU 蒙皮渲染）
#
# 这条链是三段接起来的：
#   1. pygame_modelparse 把 glTF/COLLADA 读成 glTF Document，吐 mesh()（含
#      bones 骨架、每顶点 joints/weights、skins() 逆绑定矩阵）和 bake()
#      （动画按 fps 采样成每骨局部 TRS）
#   2. 那些数据喂 pygame_ozz 的 SkeletonBuilder / AnimationBuilder 写成
#      标准 .ozz 字节，Player 每帧 sample(ratio) 出**骨世界矩阵**
#   3. 自定义管线（对照 render.py）在顶点着色器里做蒙皮：
#      p' = Σ w_i · (骨世界矩阵_i × 逆绑定矩阵_i) · p
#
# 与 render.py 的区别：那个是静态姿态通用着色器，这个是**会动的**——
# 骨矩阵每帧从 ozz 拿，逆绑定只在建组时写一次。
#
# 两份资产：cesium_man 21 骨 + 贴图 + 2s 走路（形变明显，主案例）；
# rigged_simple 4 骨，动画是绕自身长轴的**扭转**——锥体左右对称，肉眼
# 几乎看不出形变，但骨矩阵确实在转（Bone.001 到 33°），用来验证小骨架
# 也不掉链子。
#
# 动画看着别扭时先跑同目录的 check_interp.py：它把 ozz 采样和 600fps 的
# 密集烘焙真值逐时间点比对（位置/旋转），能区分"数据错"和"资产本身就这样"。
# 两个容易踩的坑都发生在 ozz 写出侧，已在 AnimationBuilder 里处理：
# 存档 timepoints 必须是 0..1 的比例值（不是秒），同骨相邻键的四元数必须
# 在同一个半球（nlerp 没有最短路径判断，反号会绕长弧）。
#
# 还有一个坑在蒙皮这一侧：想让模型适配镜头，**不能**在蒙皮前把顶点缩小。
# 蒙皮 p' = Σ w·(world·ibm)·p 是仿射变换，平移分量是原始骨骼尺度，顶点
# 先缩到半径 1.6、骨矩阵仍按原始尺寸绕关节转，等于给每根骨多叠了
# (T_j(c)−c) 的位移，离几何中心越远被拽得越狠——一摆姿势整块网格就向中心
# 收缩、局部拉成一片"旗"。缩放和居中一律放进模型矩阵，蒙皮永远用原始坐标。
#
# 按键：1-2 换模型 / 空格 暂停 / R 重新播 / ESC 退出。
# 命令行可选：argv[1]=起始模型号 argv[2]=起始时间比例 argv[3]="still" 定格。
import sys

import pygame
import pygame_modelparse
import pygame_ozz

M = pygame.math
W, H = 900, 640
ASSETS = "../../assets/3dmodels/"

MODELS = [
    ("cesium_man.gltf", ASSETS + "gltf/khronos/cesium_man.gltf"),
    ("rigged_simple.gltf", ASSETS + "gltf/khronos/rigged_simple.gltf"),
]

# 顶点布局 pos3 + nrm3 + uv2 + col3 + joints4 + weights4（stride = 19 float）
MAX_BONES = 32       # 着色器里骨矩阵数组的长度（资产没这么多骨）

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
@group(0) @binding(5) var<uniform> bones: array<mat4x4<f32>, 32>;
@group(0) @binding(6) var<uniform> ibm: array<mat4x4<f32>, 32>;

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


def norm_params(pos):
    """只算"居中 + 缩到球半径 1.6"的参数，顶点本身不动。

    缩放宽高必须放在模型矩阵里（蒙皮之后），不能在蒙皮之前改顶点：
    蒙皮是仿射变换 p' = Σ w·(world·ibm)·p，其中平移分量是**未缩放**的
    骨骼尺度。顶点先缩到半径 1.6、骨矩阵仍按原始尺寸绕关节转，等价于给
    每根骨多叠了一个 (T_j(c)−c) 的位移，离几何中心越远、被拽得越狠——
    摆姿势时整块网格向中心收缩/拉伸，肩颈一圈直接拉成一片"旗"。
    """
    n = len(pos) // 3
    lo = [min(pos[i::3]) for i in range(3)]
    hi = [max(pos[i::3]) for i in range(3)]
    ctr = [(lo[i] + hi[i]) * 0.5 for i in range(3)]
    r = 0.0
    for i in range(n):
        dx, dy, dz = (pos[i * 3] - ctr[0], pos[i * 3 + 1] - ctr[1],
                      pos[i * 3 + 2] - ctr[2])
        d = (dx * dx + dy * dy + dz * dz) ** 0.5
        r = max(r, d)
    return 1.6 / (r or 1.0), ctr


def build_ozz(m, fps=24.0):
    """modelparse 的骨数据 → ozz 资产字节。"""
    me = m.mesh()
    bones = me["bones"]
    sb = pygame_ozz.SkeletonBuilder()
    for b in bones:
        sb.add_joint(b["name"], b["parent"], b["t"], b["r"], b["s"])
    skel = sb.to_bytes()

    anims = m.animations()
    baked = m.bake(0, fps)
    ab = pygame_ozz.AnimationBuilder(anims[0]["name"] if anims else "")
    nb = baked["bones"]
    for i, t in enumerate(baked["times"]):
        ab.add_frame(t, baked["locals"][i * nb * 10:(i + 1) * nb * 10])
    return sb, skel, ab.to_bytes(), baked


def inv_rigid(m):
    """刚体矩阵求逆（旋转部分转置 + 平移取反），不依赖 Mat4 有没有 inverse。"""
    c = m.to_cols_array()
    r = [[c[0], c[4], c[8]], [c[1], c[5], c[9]], [c[2], c[6], c[10]]]
    t = [c[12], c[13], c[14]]
    rt = [[r[j][i] for j in range(3)] for i in range(3)]
    ti = [-sum(rt[i][k] * t[k] for k in range(3)) for i in range(3)]
    return M.mat4_from_cols_array([
        rt[0][0], rt[1][0], rt[2][0], 0.0,
        rt[0][1], rt[1][1], rt[2][1], 0.0,
        rt[0][2], rt[1][2], rt[2][2], 0.0,
        ti[0], ti[1], ti[2], 1.0,
    ])


def rest_worlds(bones):
    """按 rest 局部 TRS 顺序乘出骨世界矩阵（父子关系已保证父在子前）。"""
    world = []
    for b in bones:
        loc = M.mat4_translation(b["t"][0], b["t"][1], b["t"][2])
        loc = loc.mul_mat4(M.mat4_from_quat(
            M.Quaternion(b["r"][0], b["r"][1], b["r"][2], b["r"][3])))
        loc = loc.mul_mat4(M.mat4_scale(b["s"][0], b["s"][1], b["s"][2]))
        if b["parent"] >= 0:
            loc = world[b["parent"]].mul_mat4(loc)
        world.append(loc)
    return world


async def main():
    start = int(sys.argv[1]) if len(sys.argv) > 1 else 0
    start_ratio = float(sys.argv[2]) if len(sys.argv) > 2 else 0.0
    still = len(sys.argv) > 3 and sys.argv[3] == "still"

    screen = pygame.display.set_mode((W, H))
    cjk = pygame.font.Font("cjk", 16)
    small = pygame.font.Font("cjk", 14)

    cam = pygame.render.game_camera_perspective(50.0, W, H, W, H, 0.1, 200.0)
    cam = cam.with_view(M.mat4_translation(0.0, -0.35, -5.2))
    screen.set_camera(cam)

    ac = pygame.render.access()
    shader = ac.shader(WGSL, label="skin_shader")
    cam_buf = ac.buffer(64, label="cam")
    model_buf = ac.buffer(64, label="model")
    bones_buf = ac.buffer(MAX_BONES * 64, label="bones")
    ibm_buf = ac.buffer(MAX_BONES * 64, label="ibm")
    dummy = pygame.image.placeholder_surface(4)

    scenes = []
    for name, path in MODELS:
        print(f"[anim] 解析 {name}")
        m = pygame_modelparse.load(path)
        me = m.mesh()
        mats = m.materials()
        imgs = m.images()
        texs = [pygame.image.load_from_bytes(i["data"]) for i in imgs]
        bones = me["bones"]
        skins = m.skins()

        sb, skel, anim, baked = build_ozz(m)
        player = pygame_ozz.player_from_bytes(skel, anim)
        player.sample(0.0)
        m0 = player.model_matrices()

        print(f"   format={m.format()} 三角={m.triangles()} 骨={sb.count()} "
              f"蒙皮={len(skins)} 动画帧={baked['frames']} "
              f"时长={player.duration():.2f}s 资产={len(skel)}B+{len(anim)}B")

        # 数值自检：ozz 采样出的骨世界矩阵 vs 用 bake 首帧局部 TRS 手乘一遍
        L = baked["locals"]
        world = []
        worst = 0.0
        for i in range(len(bones)):
            k = i * 10
            loc = M.mat4_translation(L[k], L[k + 1], L[k + 2])
            loc = loc.mul_mat4(M.mat4_from_quat(
                M.Quaternion(L[k + 3], L[k + 4], L[k + 5], L[k + 6])))
            loc = loc.mul_mat4(M.mat4_scale(L[k + 7], L[k + 8], L[k + 9]))
            if bones[i]["parent"] >= 0:
                loc = world[bones[i]["parent"]].mul_mat4(loc)
            world.append(loc)
            if i * 16 + 14 < len(m0):
                p = loc.transform_point3(M.Vector3(0.0, 0.0, 0.0))
                for c, got in enumerate((p.x, p.y, p.z)):
                    worst = max(worst, abs(got - m0[i * 16 + 12 + c]))
        print(f"   骨世界位置最大偏差 {worst:.5f}（ozz 采样 vs 手乘局部 TRS）")

        nsc, ctr = norm_params(me["positions"])
        pos = me["positions"]          # 原始尺度交给蒙皮，缩放放到模型矩阵
        rest = rest_worlds(bones)

        # 骨架世界矩阵与 glTF 的逆绑定矩阵不一定是同一套空间：polysmelt 内部
        # 是 Z-up，glTF 资产是 Y-up，差一个固定的旋转 C。rest 姿态下
        # rest_world × ibm 对所有骨都等于同一个 C——说明 IBM 是 Y-up 空间的，
        # 而骨世界矩阵是 Z-up 的。蒙皮矩阵要共轭成 C·(world·ibm)·C⁻¹，
        # 等价于把模型矩阵左乘 C⁻¹（顶点和骨都回到 Y-up），否则整具模型歪 90°。
        c = M.mat4_identity()
        model_mat = M.mat4_identity()
        covered = 0
        if skins:
            ci = skins[0]["joints"][0]
            c = rest[ci].mul_mat4(M.mat4_from_cols_array(
                skins[0]["inverse_bind"][0:16]))
            spread = 0.0
            for k, j in enumerate(skins[0]["joints"]):
                kk = rest[j].mul_mat4(M.mat4_from_cols_array(
                    skins[0]["inverse_bind"][k * 16:(k + 1) * 16]))
                aa, bb = kk.to_cols_array(), c.to_cols_array()
                spread = max(spread, max(abs(x - y) for x, y in zip(aa, bb)))
            # 蒙皮在原始尺度上算完，再统一做 校正 C / 缩放 / 居中。
            # 居中的中心点必须先过一遍 C⁻¹：C 是 Y-up→Z-up 的旋转，直接把
            # glTF 空间的中心减掉，等于往镜头方向推了一段（模型会变大跑偏）。
            # IBM 已经补过 C⁻¹，蒙皮结果回到 glTF 空间（Y-up），
            # 所以模型矩阵只做居中+缩放，不再需要 inv_c。
            inv_c = inv_rigid(c)
            oc = M.Vector3(ctr[0], ctr[1], ctr[2])
            model_mat = M.mat4_translation(-oc.x * nsc, -oc.y * nsc, -oc.z * nsc)
            model_mat = model_mat.mul_mat4(M.mat4_scale(nsc, nsc, nsc))
            covered = len(skins[0]["joints"])
            print(f"   空间差 C 一致性 {spread:.5f}，已用 C⁻¹ 校正模型矩阵")

        # 逆绑定：glTF 的 IBM 本来就是 rest 骨世界矩阵的逆（右乘 C），
        # 但一副 skin 只给被蒙皮的那几根骨（rigged_simple 只 2/4），
        # 其余用同一公式补齐，别让它们落到单位矩阵上「钉死不动」。
        ibm_flat = []
        for j in range(len(bones)):
            ibm_flat += inv_rigid(rest[j]).mul_mat4(c).to_cols_array()
        if skins:
            ibm = skins[0]["inverse_bind"]
            for k, j in enumerate(skins[0]["joints"]):
                ibm_flat[j * 16:(j + 1) * 16] = ibm[k * 16:(k + 1) * 16]
        # 顶点已被 polysmelt 烘成 Z-up（骨架根节点的旋转 C 进了顶点坐标），
        # 而 glTF 的 IBM 是 Y-up 的：骨世界矩阵里含 C，再右乘 Y-up 的 IBM，
        # 就把 C 带了两次，得到 S = C·(正确蒙皮矩阵)·C⁻¹ 的错位版本——绑定
        # 姿态看不出（S 恒为 C），一动起来整条肢体就被拧成一片。把 C⁻¹ 补在
        # IBM 右边，S 才是「骨骼绕关节转」的那一个，绑定姿态也回到单位阵。
        if skins:
            for j in range(len(bones)):
                ibm_flat[j * 16:(j + 1) * 16] = M.mat4_from_cols_array(
                    ibm_flat[j * 16:(j + 1) * 16]).mul_mat4(inv_c).to_cols_array()
        print(f"   逆绑定 {covered}/{len(bones)} 根来自 skin，其余按 rest 推导")

        groups = []
        for g in me["groups"]:
            mat = mats[g["material"]]
            v0, vn = g["vertex_start"], g["vertex_count"]
            i0, ic = g["index_start"], g["index_count"]
            if vn > 65000:
                continue
            verts = []
            for v in range(v0, v0 + vn):
                b = v * 3
                verts += pos[b:b + 3]
                verts += me["normals"][b:b + 3]
                verts += me["uvs"][v * 2:v * 2 + 2]
                verts += me["colors"][b:b + 3]
                verts += me["joints"][v * 4:v * 4 + 4]
                verts += me["weights"][v * 4:v * 4 + 4]
            idx = [i - v0 for i in me["indices"][i0:i0 + ic]]
            index_bytes = b"".join(i.to_bytes(2, "little") for i in idx)

            mesh = ac.mesh(["float32x3", "float32x3", "float32x2", "float32x3",
                            "float32x4", "float32x4"],
                           verts, index_bytes=index_bytes,
                           label=f"{name}-m{g['material']}")
            tex = texs[mat["color_image"]] if mat["color_image"] >= 0 else dummy
            mat_buf = ac.buffer(32, label=f"{name}-mat{g['material']}")
            bind = ac.bind_group([
                (0, "uniform", cam_buf),
                (1, "uniform", model_buf),
                (2, "uniform", mat_buf),
                (3, "texture", tex),
                (4, "sampler", None),
                (5, "uniform", bones_buf),
                (6, "uniform", ibm_buf),
            ], label=f"{name}-bind{g['material']}")
            has_tex = 1.0 if mat["color_image"] >= 0 else 0.0
            ac.write_buffer(mat_buf, list(mat["color"]) + [
                mat["metallic"], mat["roughness"], has_tex, float(len(bones))])
            pipe = ac.pipeline(
                shader, mesh, [bind],
                cull="none" if mat["double_sided"] else "back",
                blend="opaque", depth_mode="standard", depth_write=True,
                label=f"{name}-pipe{g['material']}")
            groups.append({"mesh": mesh, "bind": bind, "pipe": pipe,
                           "mat": mat, "buf": mat_buf, "has_tex": has_tex})

        scenes.append({"name": name, "model": m, "groups": groups,
                       "player": player, "bones": len(bones),
                       "ibm": ibm_flat, "duration": player.duration(),
                       "frames": baked["frames"], "textures": len(imgs),
                       "model_mat": model_mat})

    cur = start
    t = start_ratio * max(scenes[cur]["duration"], 1e-3)
    paused = still
    keys = [pygame.key.K_1, pygame.key.K_2]

    while True:
        dt = pygame.time.get_ticks() / 1000.0
        for e in pygame.event.get():
            if e.type == pygame.event.QUIT:
                return
            if e.type == pygame.event.KEYDOWN:
                if e.key == pygame.key.K_ESCAPE:
                    return
                if e.key == pygame.key.K_SPACE:
                    paused = not paused
                if e.key == pygame.key.K_r:
                    t = 0.0
                for i in range(len(keys)):
                    if e.key == keys[i]:
                        cur = min(i, len(scenes) - 1)
                        t = 0.0

        sc = scenes[cur]
        if not paused:
            t = (t + 0.016) % max(sc["duration"], 1e-3)
        ratio = min(t / max(sc["duration"], 1e-3), 1.0)

        # ozz 采样 → 骨世界矩阵；不足 MAX_BONES 的补单位矩阵
        sc["player"].sample(ratio)
        bm = sc["player"].model_matrices()
        bone_flat = bm + [1.0, 0.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0,
                          0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 0.0, 1.0] * (
            MAX_BONES - len(bm) // 16)
        pygame.render.write_camera_mvp(cam_buf, cam.mvp())
        ac.write_buffer(model_buf, sc["model_mat"].to_cols_array())
        ac.write_buffer(bones_buf, bone_flat)
        ac.write_buffer(ibm_buf, sc["ibm"])

        with screen.render() as rt:
            rt.fill((12, 13, 20))
            with screen.raw_render(depth=True) as p:
                p.push_debug_group("skin")
                for g in sc["groups"]:
                    p.set_pipeline(g["pipe"])
                    p.set_bind_group(0, g["bind"])
                    p.draw_mesh(g["mesh"])
                p.pop_debug_group()

            pygame.gfxdraw.clear_camera(rt)
            lines = [
                f"modelparse + ozz 骨骼动画 —— {sc['name']}",
                f"format={sc['model'].format()}  骨={sc['bones']}  "
                f"三角={sc['model'].triangles()}  贴图={sc['textures']}",
                f"动画帧={sc['frames']}  时长={sc['duration']:.2f}s  "
                f"进度={ratio * 100:.0f}%  暂停={paused}",
                "蒙皮：Σ w·(骨世界 × 逆绑定) 在顶点着色器算  1-2 换模型  空格 暂停  R 重播",
            ]
            left = -W * 0.5 + 18
            top = H * 0.5 - 24
            for i, s in enumerate(lines):
                surf = (small if i else cjk).render(s, True, (214, 220, 236))
                pygame.gfxdraw.draw_surface(
                    rt, surf,
                    transform=M.mat4_translation(left + surf.get_size()[0] * 0.5,
                                                 top - i * 26, 0))

        pygame.display.flip()
        pygame.time.delay(8)
        await pygame.tasks.yield_now()
