# modelparse_anim —— 骨骼动画：一个 glTF 进来，一个会动的人出去
#
# 三件事，各占一段：
#   1. 载入：mesh() 一次给元数据 + 顶点/索引字节；bounds 用来摆到镜头里
#   2. 动画：bones → ozz 骨架；bake() 采样 → ozz 动画；开一个 sampler
#   3. 每帧：sample(进度) → 上传骨世界矩阵 → 画
#
# 蒙皮在顶点着色器里做：p' = Σ w·(骨世界 × 逆绑定)·p。
# 逆绑定是常量，建场景时上传一次；每帧只传会变的骨世界矩阵。
#
# 要改顶点数据（自己刷权重之类）就走 mesh() 的 Array 出口：句柄在 Rust，
# 要逐元素处理时 .tolist() 一次；这里纯渲染，layout 直接拿字节，一行都不用拼。
#
# 按键：空格 暂停 / R 重播 / ESC 退出
# 命令行：argv[1]=起始进度 0..1，argv[2]="still" 定格（截图用）
import sys

import pygame
import pygame_modelparse
import pygame_ozz

M = pygame.math
W, H = 900, 640
NAME = "cesium_man"
MODEL = "../../assets/3dmodels/gltf/khronos/cesium_man.gltf"
FPS = 24.0

# 顶点属性（顺序即字节顺序）与对应的 wgpu 顶点格式，两行一一对齐
ATTRS = ["position", "normal", "uv", "color", "joints", "weights"]
LAYOUT = ["float32x3", "float32x3", "float32x2", "float32x3",
          "float32x4", "float32x4"]
MAX_BONES = 32        # 着色器里骨矩阵数组的长度（资产没这么多骨）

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

EYE16 = [1.0, 0.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0,
         0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 0.0, 1.0]


def open_model(path):
    """读模型 + 造骨架/动画 + 开 sampler。

    mesh(layout=...) 一次展平，同时拿到元数据（bones/groups/
    bounds）和两组现成字节：vertex_bytes 按 layout 排好、index_bytes 是基址
    已减的 u16，都能直接喂 ac.mesh。
    """
    m = pygame_modelparse.load(path)
    me = m.mesh(layout=ATTRS)

    sb = pygame_ozz.SkeletonBuilder()
    sb.add_bones(me["bones"])              # 整批转关节，父在子前的约束由它校验

    baked = m.bake(0, FPS)                 # 第 0 条动画，按 24fps 采样
    ab = pygame_ozz.AnimationBuilder(m.animations()[0]["name"])
    ab.add_baked(baked)                    # 整批加帧

    skel = pygame_ozz.Skeleton.from_bytes(sb.to_bytes())
    clip = pygame_ozz.Clip.from_bytes(ab.to_bytes(), skel, True)
    return m, me, skel, clip.sampler()


async def main():
    progress = float(sys.argv[1]) if len(sys.argv) > 1 else 0.0
    still = len(sys.argv) > 2 and sys.argv[2] == "still"

    screen = pygame.display.set_mode((W, H))
    font = pygame.font.Font("cjk", 16)

    cam = pygame.render.game_camera_perspective(50.0, W, H, W, H, 0.1, 200.0)
    cam = cam.with_view(M.mat4_translation(0.0, -0.35, -5.2))
    # 3D 走 raw 管线自管矩阵；gfxdraw 仅 HUD（缺省像素正交）

    ac = pygame.render.access()
    shader = ac.shader(WGSL, label="skin")
    cam_buf = ac.buffer(64, label="camera")
    model_buf = ac.buffer(64, label="model")
    bones_buf = ac.buffer(MAX_BONES * 64, label="bones")
    ibm_buf = ac.buffer(MAX_BONES * 64, label="ibm")
    dummy_tex = pygame.image.placeholder_surface(4)

    m, me, skel, sampler = open_model(MODEL)
    mats = m.materials()
    textures = [pygame.image.load_from_bytes(i["data"]) for i in m.images()]
    skins = m.skins()
    nbones = len(me["bones"])

    # 居中 + 缩到球半径 1.6，一律放模型矩阵（蒙皮之后）。
    # 别在蒙皮前缩顶点：骨矩阵的平移还是原始尺寸，摆姿势会把网格往中心拽。
    b = me["bounds"]
    scale = 1.6 / b["radius"]
    c = b["center"]
    model_mat = M.mat4_translation(-c[0] * scale, -c[1] * scale, -c[2] * scale)
    model_mat = model_mat.mul_mat4(M.mat4_scale(scale, scale, scale))

    # 逆绑定：全骨、按骨骼号索引（skin 没覆盖的骨由引擎补齐），常量传一次
    ibm = skins[0]["inverse_bind_all"] if skins else EYE16 * nbones

    # 每个 primitive（group）一份 mesh，各配自己的材质与贴图
    groups = []
    for gi, g in enumerate(me["groups"]):
        mat = mats[g["material"]]
        mesh = ac.mesh(LAYOUT, vertices_bytes=me["vertex_bytes"][gi],
                       index_bytes=me["index_bytes"][gi], label=f"m{gi}")

        ti = mat["color_image"]                # 贴图号（指向 images()），-1 = 没贴图
        tex = textures[ti] if ti >= 0 else dummy_tex
        mat_buf = ac.buffer(32, label=f"mat{gi}")
        ac.write_buffer(mat_buf, list(mat["color"]) + [
            mat["metallic"], mat["roughness"], 1.0 if ti >= 0 else 0.0, float(nbones)])
        bind = ac.bind_group([
            (0, "uniform", cam_buf),
            (1, "uniform", model_buf),
            (2, "uniform", mat_buf),
            (3, "texture", tex),
            (4, "sampler", None),
            (5, "uniform", bones_buf),
            (6, "uniform", ibm_buf),
        ], label=f"bind{gi}")
        pipe = ac.pipeline(shader, mesh, [bind],
                           cull="none" if mat["double_sided"] else "back",
                           blend="opaque", depth_mode="standard",
                           depth_write=True, label=f"pipe{gi}")
        groups.append((pipe, bind, mesh))

    ac.write_buffer(ibm_buf, ibm)
    ac.write_buffer(model_buf, model_mat.to_cols_array())

    duration = max(sampler.duration(), 1e-3)
    t = progress * duration
    paused = still

    while True:
        for e in pygame.event.get():
            if e.type == pygame.event.QUIT:
                return
            if e.type != pygame.event.KEYDOWN:
                continue
            if e.key == pygame.key.K_ESCAPE:
                return
            if e.key == pygame.key.K_SPACE:
                paused = not paused
            if e.key == pygame.key.K_r:
                t = 0.0

        if not paused:
            t = (t + 1.0 / 60.0) % duration
        ratio = t / duration

        # ozz 采样出骨矩阵，padded 补齐到着色器数组长度（空槽是单位阵）
        pose = sampler.pose(ratio)
        ac.write_buffer(bones_buf, skel.model_matrices_padded(pose, MAX_BONES))
        pygame.render.write_camera_mvp(cam_buf, cam.mvp())

        with screen.render() as rt:
            rt.fill((12, 13, 20))
            with screen.raw_render(depth=True) as p:
                for pipe, bind, mesh in groups:
                    p.set_pipeline(pipe)
                    p.set_bind_group(0, bind)
                    p.draw_mesh(mesh)

            # 3D 走 raw 管线自管矩阵；gfxdraw 仅 HUD（缺省像素正交）
            hud = f"{NAME}  骨={nbones}  进度 {ratio * 100:.0f}%  "
            hud += "暂停" if paused else "播放"
            surf = font.render(hud, True, (214, 220, 236))
            pygame.gfxdraw.draw_surface(
                rt, surf,
                transform=M.mat4_translation(
                    -W * 0.5 + 18 + surf.get_size()[0] * 0.5, H * 0.5 - 24, 0))

        pygame.display.flip()
        pygame.time.delay(8)
        await pygame.tasks.yield_now()
