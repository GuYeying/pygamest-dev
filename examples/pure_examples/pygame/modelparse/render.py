# modelparse_render —— 通用模型渲染（自定义管线版）：pygame_modelparse 解析
# → 按材质分组 → mesh_builder 自定义布局（pos3 / normal3 / uv2 / color3）
# → 自定义 WGSL（颜色纹理 × 材质色 × 顶点色，金属度/粗糙度 + 双光源）
# → raw_render 提交。
#
# 与 load.py 的区别：那个验证「解析」，这个验证「一套能用的通用着色器」——
# 三份模型分别覆盖三种材质形态：
#   cesium_man.gltf  内嵌 JPEG 颜色贴图 + UV（贴图分支）
#   box_animated.gltf 两个纯色材质（材质色分支，外蓝内紫）
#   seymour.dae      4 个双面材质（缝合面不剔除，double_sided 分支）
# 按键：1-3 换模型 / R 自转 / T 贴图开关 / ESC 退出。
import sys

import pygame
import pygame_modelparse

M = pygame.math

W, H = 900, 640

MODELS = [
    ("cesium_man.gltf", "../../assets/3dmodels/gltf/khronos/cesium_man.gltf"),
    ("box_animated.gltf", "../../assets/3dmodels/gltf/khronos/box_animated.gltf"),
    ("seymour.dae", "../../assets/3dmodels/collada/seymour.dae"),
]

# 顶点布局：pos3 + normal3 + uv2 + color3 = 11 floats
STRIDE = 11

# 顶点 = 世界/模型空间；片元 = 贴图 × 材质 × 顶点色，两个方向光 +
# 简化 Blinn-Phong 高光（粗糙度控制高光宽度，金属度抬高基线反射）
# params = (metallic, roughness, has_tex, alpha_cutoff)
WGSL = """
struct Camera { mvp: mat4x4<f32> };
struct Model { model: mat4x4<f32> };
struct Mtl {
    color: vec4<f32>,
    params: vec4<f32>,
};

@group(0) @binding(0) var<uniform> camera: Camera;
@group(0) @binding(1) var<uniform> model: Model;
@group(0) @binding(2) var<uniform> mtl: Mtl;
@group(0) @binding(3) var albedo: texture_2d<f32>;
@group(0) @binding(4) var albedo_samp: sampler;

struct VIn {
    @location(0) pos: vec3<f32>,
    @location(1) nrm: vec3<f32>,
    @location(2) uv: vec2<f32>,
    @location(3) col: vec3<f32>,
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
    let w = model.model * vec4<f32>(v.pos, 1.0);
    o.pos = camera.mvp * w;
    o.nrm = normalize((model.model * vec4<f32>(v.nrm, 0.0)).xyz);
    o.uv = v.uv;
    o.col = v.col;
    o.wpos = w.xyz;
    return o;
}

@fragment
fn fs_main(i: VOut) -> @location(0) vec4<f32> {
    // glTF 材质因子是线性值，贴图与顶点色是 sRGB 编码：先在
    // 线性域乘因子，再转到 sRGB 和贴图同域（输出面按 sRGB 解释，
    // 不转的话纯色材质会整体偏暗——box 的蓝/紫就是活例子）
    let lin = mtl.color.rgb * i.col;
    let srgb = pow(max(lin, vec3<f32>(0.0)), vec3<f32>(0.4545));
    var base = vec4<f32>(srgb, mtl.color.a);
    if (mtl.params.z > 0.5) {
        let t = textureSample(albedo, albedo_samp, i.uv);
        base = vec4<f32>(base.rgb * t.rgb, base.a * t.a);
    }
    if (mtl.params.w >= 0.0 && base.a < mtl.params.w) {
        discard;
    }

    let n = normalize(i.nrm);
    let l1 = normalize(vec3<f32>(0.45, 0.80, 0.35));
    let l2 = normalize(vec3<f32>(-0.60, 0.25, 0.55));
    let d1 = max(dot(n, l1), 0.0);
    let d2 = max(dot(n, l2), 0.0) * 0.30;

    // 相机在 +z 看向原点（与 view 矩阵一致）
    let eye = vec3<f32>(0.0, 0.0, 5.2);
    let view_dir = normalize(eye - i.wpos);
    let half_v = normalize(l1 + view_dir);
    let rough = clamp(mtl.params.y, 0.05, 1.0);
    let spec_pow = mix(96.0, 4.0, rough);
    let spec = pow(max(dot(n, half_v), 0.0), spec_pow) * (1.0 - rough) * (0.25 + mtl.params.x);

    let amb = 0.20 + 0.08 * max(n.y, 0.0);
    let metal_tint = base.rgb * mtl.params.x;
    let lit = base.rgb * (amb + 0.85 * d1 + 0.25 * d2) + vec3<f32>(spec) * (1.0 + metal_tint);
    return vec4<f32>(lit, base.a);
}
"""


def normalize(pos):
    """全模型统一居中 + 缩放到球半径 1.6（组间共用同一变换）。"""
    n = len(pos) // 3
    lo = [min(pos[i::3]) for i in range(3)]
    hi = [max(pos[i::3]) for i in range(3)]
    ctr = [(lo[i] + hi[i]) * 0.5 for i in range(3)]
    # 按「离中心的球半径」归一，而不是最大边长——细长模型和人形在
    # 屏幕上看起来才是同一个尺幅（box 那种扁的也不会顶满屏）
    r = 0.0
    for i in range(n):
        dx = pos[i * 3] - ctr[0]
        dy = pos[i * 3 + 1] - ctr[1]
        dz = pos[i * 3 + 2] - ctr[2]
        d = (dx * dx + dy * dy + dz * dz) ** 0.5
        if d > r:
            r = d
    k = 1.6 / (r or 1.0)   # 球半径 1.6
    out = []
    for i in range(n):
        out.extend([(pos[i * 3] - ctr[0]) * k,
                    (pos[i * 3 + 1] - ctr[1]) * k,
                    (pos[i * 3 + 2] - ctr[2]) * k])
    return out


async def main():
    # 可选参数：起始模型序号（截图/回归用；正常玩按 1-3 换）
    start = int(sys.argv[1]) if len(sys.argv) > 1 else 0
    # 起始转角（弧度）——截图/回归固定初始视角用
    angle = float(sys.argv[2]) if len(sys.argv) > 2 else 0.0
    screen = pygame.display.set_mode((W, H))
    cjk = pygame.font.Font("cjk", 16)
    small = pygame.font.Font("cjk", 14)

    cam = pygame.render.game_camera_perspective(50.0, W, H, W, H, 0.1, 200.0)
    cam = cam.with_view(M.mat4_translation(0.0, -0.35, -5.2))
    screen.set_camera(cam)

    ac = pygame.render.access()
    shader = ac.shader(WGSL, label="model_shader")
    cam_buf = ac.buffer(64, label="cam")
    model_buf = ac.buffer(64, label="model")
    dummy = pygame.image.placeholder_surface(4)   # 无贴图材质的占位（永不采样）

    print("[modelparse-render] 逐模型建组（材质 → 网格 → 管线）")
    scenes = []
    for name, path in MODELS:
        m = pygame_modelparse.load(path)
        me = m.mesh()
        mats = m.materials()
        imgs = m.images()
        texs = [pygame.image.load_from_bytes(i["data"]) for i in imgs]

        pos = normalize(me["positions"].tolist())
        nrm = me["normals"].tolist()
        uvs = me["uvs"].tolist()
        col = me["colors"].tolist()
        idx_all = me["indices"].tolist()
        groups = []
        for g in me["groups"]:
            mat = mats[g["material"]]
            v0, vn = g["vertex_start"], g["vertex_count"]
            i0, ic = g["index_start"], g["index_count"]

            # 组内顶点 + 组内重编号索引（u16 上限；组内超过就跳过并报）
            verts = []
            for v in range(v0, v0 + vn):
                b = v * 3
                verts += pos[b:b + 3]
                verts += nrm[b:b + 3]
                verts += uvs[v * 2:v * 2 + 2]
                verts += col[b:b + 3]
            idx = [i - v0 for i in idx_all[i0:i0 + ic]]
            if vn > 65000:
                print(f"  跳过组 {g['material']}：组内 {vn} 顶点超 u16 上限")
                continue
            index_bytes = b"".join(i.to_bytes(2, "little") for i in idx)

            mesh = ac.mesh(["float32x3", "float32x3", "float32x2", "float32x3"],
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
            ], label=f"{name}-bind{g['material']}")

            # 参数 = (metallic, roughness, has_tex, alpha_cutoff)；
            # has_tex 放 1 但每帧按 T 键再写 0/1，贴图开关不需要重建管线
            has_tex = 1.0 if mat["color_image"] >= 0 else 0.0
            ac.write_buffer(mat_buf, list(mat["color"]) + [
                mat["metallic"], mat["roughness"], has_tex, mat["alpha_cutoff"]])

            pipe = ac.pipeline(
                shader, mesh, [bind],
                cull="none" if mat["double_sided"] else "back",
                blend="opaque",
                depth_mode="standard",
                depth_write=True,
                label=f"{name}-pipe{g['material']}",
            )
            groups.append({"mesh": mesh, "bind": bind, "pipe": pipe,
                           "mat": mat, "buf": mat_buf, "has_tex": has_tex,
                           "tris": ic // 3, "verts": vn})

        scenes.append({"name": name, "model": m, "groups": groups,
                       "textures": len(imgs)})
        print(f"== {name}  format={m.format()}  groups={len(groups)} "
              f"materials={len(mats)} images={len(imgs)} "
              f"tris={m.triangles()}")

    cur = start
    spin = not (len(sys.argv) > 3 and sys.argv[3] == "still")
    tex_on = True
    keys = [pygame.key.K_1, pygame.key.K_2, pygame.key.K_3]

    while True:
        for e in pygame.event.get():
            if e.type == pygame.event.QUIT:
                return
            if e.type == pygame.event.KEYDOWN:
                if e.key == pygame.key.K_ESCAPE:
                    return
                if e.key == pygame.key.K_r:
                    spin = not spin
                if e.key == pygame.key.K_t:
                    tex_on = not tex_on
                for i in range(len(keys)):
                    if e.key == keys[i]:
                        cur = min(i, len(scenes) - 1)

        if spin:
            angle += 0.008

        sc = scenes[cur]
        # quat_from_axis_angle 收**角度**（度）——弧度得自己换，
        # 不然 0.78 只等于 0.78°，看着像「矩阵没生效」
        model_mat = M.mat4_from_quat(
            M.quat_from_axis_angle(0.0, 1.0, 0.0, angle * 57.29578))
        pygame.render.write_camera_mvp(cam_buf, cam.mvp())
        ac.write_buffer(model_buf, model_mat)

        with screen.render() as rt:
            rt.fill((12, 13, 20))

            with screen.raw_render(depth=True) as p:
                p.push_debug_group("model")
                for g in sc["groups"]:
                    on = tex_on and g["has_tex"] > 0.5
                    ac.write_buffer(g["buf"], list(g["mat"]["color"]) + [
                        g["mat"]["metallic"], g["mat"]["roughness"],
                        1.0 if on else 0.0, g["mat"]["alpha_cutoff"]])
                    p.set_pipeline(g["pipe"])
                    p.set_bind_group(0, g["bind"])
                    p.draw_mesh(g["mesh"])
                p.pop_debug_group()

            # 会话级 set_camera 会让 2D 层也走 3D 投影——HUD 前必须摘相机，
            # 否则文字被投到场景外（第一版「什么都不显示」就是这个坑）
            pygame.gfxdraw.clear_camera(rt)

            lines = [
                f"modelparse 通用渲染 —— {sc['name']}",
                f"format={sc['model'].format()}  材质组={len(sc['groups'])}  "
                f"贴图={sc['textures']}  三角={sc['model'].triangles()}",
                "着色：贴图×材质色×顶点色 + 双光源 Blinn-Phong（粗糙度控高光）",
                f"贴图开关={tex_on}  自转={spin}   1-3 换模型  R 自转  T 贴图  ESC 退出",
            ]
            left = -W * 0.5 + 18
            top = H * 0.5 - 24
            for i, s in enumerate(lines):
                surf = (small if i else cjk).render(s, True, (214, 220, 236))
                sw = surf.get_size()[0]
                pygame.gfxdraw.draw_surface(
                    rt, surf,
                    transform=M.mat4_translation(left + sw * 0.5, top - i * 26, 0))

        pygame.display.flip()
        pygame.time.delay(8)
        await pygame.tasks.yield_now()
