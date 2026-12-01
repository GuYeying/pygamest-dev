# modelparse_demo —— pygame_modelparse 加载/解析案例（polysmelt 适配层）：
# 一个入口把 60+ 种模型格式读成「一份 glTF 2.0 Document」，本案只演示
# 装配层真正用得到的那几个面：load / load_bytes / source_info / format /
# triangles / mesh / vertices / glb / save_glb / json。
# 渲染侧照旧走 gfxdraw（模型只供数，不接管渲染）：VertexBuf 吃位置流 +
# u16 索引，超 65535 顶点自动分块（一模型多 buf，同一 transform 逐块提交）。
# 按键：1-4 换模型 / W 线框 / R 自转 / ESC 退出。
import pygame
import pygame_modelparse

M = pygame.math

# 四份真实资产，横跨三种容器（glTF 文本 + .bin、COLLADA .dae），
# 都来自 Khronos / 老牌 DCC 导出，格式特征互不重复。
MODELS = [
    ("box_animated.gltf", "../../assets/3dmodels/gltf/khronos/box_animated.gltf"),
    ("cesium_man.gltf", "../../assets/3dmodels/gltf/khronos/cesium_man.gltf"),
    ("astro_max.dae", "../../assets/3dmodels/collada/astro_max.dae"),
    ("seymour.dae", "../../assets/3dmodels/collada/seymour.dae"),
]

MAX_VERTS = 65000     # u16 索引上限（65536）留点余量


def build_bufs(pos, idx):
    """位置流 + 索引 → [VertexBuf]。三角形按需切块，块内顶点重编号。"""
    bufs = []
    remap = {}
    pts = []
    ind = []

    def flush():
        if ind:
            b = pygame.gfxdraw.VertexBuf()
            b.add_points(pts)
            b.set_indices(ind)
            b.cull = "back"          # 模型数据是外向绕序，开剔除看实体
            bufs.append(b)
        remap.clear()
        del pts[:]
        del ind[:]

    for t in range(0, len(idx) - 2, 3):
        tri = idx[t:t + 3]
        need = [v for v in tri if v not in remap]
        if remap and len(remap) + len(need) > MAX_VERTS:
            flush()
        for v in tri:
            if v not in remap:
                remap[v] = len(remap)
                pts.extend(pos[v * 3:v * 3 + 3])
            ind.append(remap[v])
    flush()
    return bufs


def normalize(pos):
    """居中 + 缩放到半径 2 的球内（各模型单位差着量级：m / cm / inch）"""
    n = len(pos) // 3
    if n == 0:
        return pos
    lo = [min(pos[i::3]) for i in range(3)]
    hi = [max(pos[i::3]) for i in range(3)]
    ctr = [(lo[i] + hi[i]) * 0.5 for i in range(3)]
    ext = max(hi[i] - lo[i] for i in range(3)) or 1.0
    k = 2.0 / ext
    out = []
    for i in range(n):
        out.extend([(pos[i * 3] - ctr[0]) * k,
                    (pos[i * 3 + 1] - ctr[1]) * k,
                    (pos[i * 3 + 2] - ctr[2]) * k])
    return out


async def main():
    screen = pygame.display.set_mode((900, 640))
    cjk = pygame.font.Font("cjk", 16)
    small = pygame.font.Font("cjk", 14)

    print("[modelparse] 逐模型解析 + 全接口点验")
    entries = []
    for name, path in MODELS:
        m = pygame_modelparse.load(path)
        mesh = m.mesh()
        pos = normalize(mesh["positions"].tolist())
        bufs = build_bufs(pos, mesh["indices"].tolist())
        glb = m.glb()
        js = m.json()
        info = m.source_info()
        print(f"\n== {name}")
        print(f"  format()   -> {m.format()}")
        print(f"  triangles()-> {m.triangles()}   vertices()-> {m.vertices()}")
        print(f"  mesh()     -> prims={mesh['prims']} verts={mesh['vertices']} "
              f"idx={mesh['indices'].len()} bufs={len(bufs)}")
        print(f"  glb()      -> {len(glb)} bytes   json() -> {len(js)} chars")
        print(f"  source_info-> {info}")
        entries.append((name, m, bufs))

    # load_bytes：内存解析（本模块最小格式轴 obj——不落盘也能跑通）
    tri = pygame_modelparse.load_bytes(
        b"v 0 0 0\nv 1 0 0\nv 0 1 0\nf 1 2 3\n", "tri.obj")
    print(f"\n== load_bytes(obj) triangles()-> {tri.triangles()} "
          f"format()-> {tri.format()}")

    # save_glb：任意格式统一写回 GLB（交换/缓存口）
    out = "../../../../target/modelparse_out.glb"
    n = entries[0][1].save_glb(out)
    print(f"== save_glb -> {n} bytes  ({out})")

    cur = 0
    angle = 0.0
    spin = True
    wire = False

    cam = pygame.render.game_camera_perspective(50.0, 900, 640, 900, 640, 0.1, 100.0)
    view = M.mat4_translation(0.0, -0.6, -6.4)
    cam = cam.with_view(view)

    hints = "1-4 换模型   W 线框   R 自转   ESC 退出"
    # Key 是枚举对象（不可哈希、也不能比大小）——只能逐个 == 判定
    keys = [pygame.key.K_1, pygame.key.K_2, pygame.key.K_3, pygame.key.K_4]

    while True:
        for e in pygame.event.get():
            if e.type == pygame.event.QUIT:
                return
            if e.type == pygame.event.KEYDOWN:
                if e.key == pygame.key.K_ESCAPE:
                    return
                if e.key == pygame.key.K_w:
                    wire = not wire
                if e.key == pygame.key.K_r:
                    spin = not spin
                for i in range(len(keys)):
                    if e.key == keys[i]:
                        cur = min(i, len(entries) - 1)

        if spin:
            angle += 0.6

        name, m, bufs = entries[cur]
        rot = M.mat4_from_quat(M.quat_from_axis_angle(0.0, 1.0, 0.0, angle))

        with screen.render_depth() as rt:
            rt.fill((12, 13, 22))
            pygame.gfxdraw.set_camera(rt, cam)
            for b in bufs:
                pygame.gfxdraw.draw_batch(rt, b, color=(150, 190, 255),
                                          transform=rot, wireframe=wire)
            pygame.gfxdraw.clear_camera(rt)

            lines = [
                f"modelparse / polysmelt 0.23 —— {name}",
                f"format: {m.format()}",
                f"triangles: {m.triangles()}   vertices: {m.vertices()}",
                f"bufs(u16 分块): {len(bufs)}   线框: {wire}   自转: {spin}",
                hints,
            ]
            # 2D 层：原点在屏幕中心、+y 向上，draw_surface 是中心锚——
            # 左上角对齐就得自己算「左边界 + 半个字宽」
            w, h = screen.get_size()
            left = -w * 0.5 + 18
            top = h * 0.5 - 24
            for i, s in enumerate(lines):
                surf = (small if i else cjk).render(s, True, (215, 220, 235))
                sw = surf.get_size()[0]
                pygame.gfxdraw.draw_surface(
                    rt, surf,
                    transform=M.mat4_translation(left + sw * 0.5, top - i * 26, 0))

        pygame.display.flip()
        pygame.time.delay(8)
        await pygame.tasks.yield_now()
