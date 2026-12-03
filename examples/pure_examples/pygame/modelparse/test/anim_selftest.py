# modelparse_anim 自检版 —— 骨骼动画（modelparse 解析 + ozz 采样 + GPU 蒙皮）
#
# **这是回归/取证用的版本，不是给开发者抄的模板**：它会打印数值自检、
# 支持 1-2 换模型、留着两处刻意的对照。日常怎么写看上一级的 anim.py。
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
# 动画看着别扭时先跑 ../check_interp.py：它把 ozz 采样和 600fps 的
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
# 还有一处是「怎么把数据塞进去」：顶点交错、索引、居中参数都不用自己循环。
# mesh(layout=[...]) 一次展平就同时给元数据（bones/groups/
# bounds）和两组现成字节——vertex_bytes 按 layout 排好、index_bytes 是基址
# 已减的 u16，直接 ac.mesh(...) 用。逆绑定是常量，建场景时写一次缓冲，
# 不进每帧循环。
#
# 按键：1-2 换模型 / 空格 暂停 / R 重新播 / ESC 退出。
# 命令行可选：argv[1]=起始模型号 argv[2]=起始时间比例 argv[3]="still" 定格。
import sys

import pygame
import pygame_modelparse
import pygame_ozz

M = pygame.math
W, H = 900, 640
ASSETS = "../../../assets/3dmodels/"

MODELS = [
    ("cesium_man.gltf", ASSETS + "gltf/khronos/cesium_man.gltf"),
    ("rigged_simple.gltf", ASSETS + "gltf/khronos/rigged_simple.gltf"),
]

# 顶点布局 pos3 + nrm3 + uv2 + col3 + joints4 + weights4（stride = 19 float）
MAX_BONES = 32       # 着色器里骨矩阵数组的长度（资产没这么多骨）
LAYOUT = ["float32x3", "float32x3", "float32x2", "float32x3",
          "float32x4", "float32x4"]          # wgpu 顶点格式（与 ATTRS 一一对应）
ATTRS = ["position", "normal", "uv", "color", "joints", "weights"]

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


def place_params(me):
    """居中 + 缩到球半径 1.6（顶点本身不动）。

    mesh()["bounds"] 直接给包围盒与包围球：center=(min+max)/2、
    radius=max|v−center|，和以前在 Python 里扫一遍顶点算出来的完全一样，
    只是这一遍已经在 C 里跑完了。

    缩放宽高必须放在模型矩阵里（蒙皮之后），不能在蒙皮之前改顶点：
    蒙皮是仿射变换 p' = Σ w·(world·ibm)·p，其中平移分量是**未缩放**的
    骨骼尺度。顶点先缩到半径 1.6、骨矩阵仍按原始尺寸绕关节转，等价于给
    每根骨多叠了一个 (T_j(c)−c) 的位移，离几何中心越远、被拽得越狠——
    摆姿势时整块网格向中心收缩/拉伸，肩颈一圈直接拉成一片"旗"。
    """
    b = me["bounds"]
    return 1.6 / (b["radius"] or 1.0), b["center"]


def build_ozz(m, me, fps=24.0):
    """modelparse 的 mesh()/bake() → ozz 资产字节（两步都是一次调用）。"""
    sb = pygame_ozz.SkeletonBuilder()
    sb.add_bones(me["bones"])          # 整批转关节，不用自己 for

    anims = m.animations()
    baked = m.bake(0, fps)
    ab = pygame_ozz.AnimationBuilder(anims[0]["name"] if anims else "")
    ab.add_baked(baked)                # 整批加帧，不用自己切片
    return sb, sb.to_bytes(), ab.to_bytes(), baked


async def main():
    start = int(sys.argv[1]) if len(sys.argv) > 1 else 0
    start_ratio = float(sys.argv[2]) if len(sys.argv) > 2 else 0.0
    still = len(sys.argv) > 3 and sys.argv[3] == "still"

    screen = pygame.display.set_mode((W, H))
    cjk = pygame.font.Font("cjk", 16)
    small = pygame.font.Font("cjk", 14)

    cam = pygame.render.game_camera_perspective(50.0, W, H, W, H, 0.1, 200.0)
    cam = cam.with_view(M.mat4_translation(0.0, -0.35, -5.2))
    # 3D 走 raw 管线自管矩阵；gfxdraw 仅 HUD（缺省像素正交）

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
        # 一次展平拿到全部：元数据（bones/groups/bounds）+ GPU 直喂的两条
        # bytes（顶点交错、u16 索引，每分组一条）。之后不再碰扁平数组。
        me = m.mesh(layout=ATTRS)
        mats = m.materials()
        imgs = m.images()
        texs = [pygame.image.load_from_bytes(i["data"]) for i in imgs]
        bones = me["bones"]
        skins = m.skins()

        sb, skel_b, anim_b, baked = build_ozz(m, me)
        skel = pygame_ozz.Skeleton.from_bytes(skel_b)
        clip = pygame_ozz.Clip.from_bytes(anim_b, skel, True)
        sampler = clip.sampler()
        m0 = skel.model_matrices(sampler.pose(0.0)).tolist()   # 自检要按下标比

        print(f"   format={m.format()} 三角={m.triangles()} 骨={sb.count()} "
              f"蒙皮={len(skins)} 动画帧={baked['frames']} "
              f"时长={clip.duration():.2f}s 资产={len(skel_b)}B+{len(anim_b)}B")

        # 数值自检：ozz 采样出的骨世界矩阵 vs 用 bake 首帧局部 TRS 手乘一遍
        L = baked["locals"].tolist()   # bake() 给 Array，这里要按下标取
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

        nsc, ctr = place_params(me)

        # 蒙皮所用的空间全部由引擎给齐：skins() 的 inverse_bind 里已经右乘过
        # 网格节点世界矩阵的逆，绑定姿态下 骨世界 × 逆绑定 = 单位阵，蒙皮结果
        # 直接落在场景空间。这里只做居中 + 缩放，不再自己拼任何校正旋转。
        model_mat = M.mat4_identity()
        covered = 0
        if skins:
            oc = M.Vector3(ctr[0], ctr[1], ctr[2])
            model_mat = M.mat4_translation(-oc.x * nsc, -oc.y * nsc, -oc.z * nsc)
            model_mat = model_mat.mul_mat4(M.mat4_scale(nsc, nsc, nsc))
            covered = len(skins[0]["joints"])

        # 逆绑定：inverse_bind_all 已经是**全骨**的（皮肤里那几根用文件里的，
        # 没进 skin 的按 rest 世界矩阵补），按骨骼号直接索引——案例里不再需要
        # 任何矩阵求逆。
        if skins:
            ibm_flat = skins[0]["inverse_bind_all"]
        else:
            eye16 = [1.0, 0.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0,
                     0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 0.0, 1.0]
            ibm_flat = eye16 * len(bones)

        # 绑定姿态自检：rest 骨世界（bones[j]["world"]，引擎一并给出）×
        # 逆绑定 必须是单位阵，否则蒙皮矩阵里还留着一个固定旋转，动画一动
        # 就会把顶点绕错轴拧。
        eye = M.mat4_identity().to_cols_array()
        spread = 0.0
        for j in range(len(bones)):
            kk = M.mat4_from_cols_array(bones[j]["world"]).mul_mat4(
                M.mat4_from_cols_array(ibm_flat[j * 16:(j + 1) * 16])
            ).to_cols_array()
            spread = max(spread, max(abs(x - y) for x, y in zip(kk, eye)))
        print(f"   绑定姿态自检 骨世界×逆绑定 与单位阵最大偏差 {spread:.5f}")
        print(f"   逆绑定 {covered}/{len(bones)} 根来自 skin，其余由引擎按 rest 补齐")

        groups = []
        for gi, g in enumerate(me["groups"]):
            mat = mats[g["material"]]
            if g["vertex_count"] > 65000:
                continue

            mesh = ac.mesh(LAYOUT,
                           vertices_bytes=me["vertex_bytes"][gi],
                           index_bytes=me["index_bytes"][gi],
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
                       "skel": skel, "sampler": sampler, "bones": len(bones),
                       "ibm": ibm_flat, "duration": clip.duration(),
                       "frames": baked["frames"], "textures": len(imgs),
                       "model_mat": model_mat})

    cur = start
    t = start_ratio * max(scenes[cur]["duration"], 1e-3)
    paused = still
    keys = [pygame.key.K_1, pygame.key.K_2]
    # 逆绑定是常量：建组时写一次就够，别在每帧循环里重复上传
    ac.write_buffer(ibm_buf, scenes[cur]["ibm"])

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
                        ac.write_buffer(ibm_buf, scenes[cur]["ibm"])

        sc = scenes[cur]
        if not paused:
            t = (t + 0.016) % max(sc["duration"], 1e-3)
        ratio = min(t / max(sc["duration"], 1e-3), 1.0)

        # ozz 采样 → 骨世界矩阵；不足 MAX_BONES 的补单位矩阵
        pose = sc["sampler"].pose(ratio)
        bm = sc["skel"].model_matrices(pose).tolist()   # 要拼单位阵，得是 list
        bone_flat = bm + [1.0, 0.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0,
                          0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 0.0, 1.0] * (
            MAX_BONES - len(bm) // 16)
        pygame.render.write_camera_mvp(cam_buf, cam.mvp())
        ac.write_buffer(model_buf, sc["model_mat"].to_cols_array())
        ac.write_buffer(bones_buf, bone_flat)

        with screen.render() as rt:
            rt.fill((12, 13, 20))
            with screen.raw_render(depth=True) as p:
                p.push_debug_group("skin")
                for g in sc["groups"]:
                    p.set_pipeline(g["pipe"])
                    p.set_bind_group(0, g["bind"])
                    p.draw_mesh(g["mesh"])
                p.pop_debug_group()

            # 3D 走 raw 管线自管矩阵；gfxdraw 仅 HUD（缺省像素正交）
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
