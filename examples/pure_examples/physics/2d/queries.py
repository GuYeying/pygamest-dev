# 2d/queries.py —— 查询全家桶：射线、扫掠、范围、投影、接触、事件
#
# 物理世界除了"推进"，还经常要"问"：前面有什么？这块区域里有谁？
# 这个点归谁管？两个东西贴在一起吗？撞的力气多大？
#
# 场景：一排方块塔 + 一个必须被射线打中的靶子。鼠标位置就是查询点。
# 按键：1 向下射线（含法线）      2 扫掠一个小球（cast_shape，预测碰撞）
#      3 范围查询（intersect_shape） 4 单点查询（intersect_point）
#      5 投影最近表面（project_point） 6 打印全部接触对与冲击力事件
#
# 坐标契约：米制、y 向上、原点在视口中心（画布 800×600，1 米 = 60 px）
import pygame
import pygame_physics as phys

W, H, PPM = 800, 600, 60.0


async def main():
    screen = pygame.display.set_mode((W, H))
    clock = pygame.time.Clock()
    world = phys.PhysicsWorld()

    # ── 场地 ──────────────────────────────────────────────────────
    world.insert(phys.RigidBodyBuilder("fixed", translation=(0.0, -4.6)),
                 phys.ColliderBuilder("cuboid", hx=6.8, hy=0.3))

    # ── 方块塔（接触对/冲击力事件的来源）─────────────────────────────
    for i in range(5):
        world.insert(phys.RigidBodyBuilder("dynamic", translation=(-1.4, -3.9 + i * 0.62)),
                     phys.ColliderBuilder("cuboid", hx=0.29, hy=0.29, density=1.0,
                                          force_events=True, force_threshold=40.0))

    # ── 靶：射线/投影的固定目标 ────────────────────────────────────
    world.insert(phys.RigidBodyBuilder("fixed", translation=(2.6, -2.4)),
                 phys.ColliderBuilder("ball", radius=0.5, friction=0.4))

    # ── 静止小球（单点/范围查询的显式目标）───────────────────────────
    world.insert(phys.RigidBodyBuilder("fixed", translation=(-4.4, -3.3)),
                 phys.ColliderBuilder("ball", radius=0.42))

    # ── 调试线 ────────────────────────────────────────────────────
    draw = phys.DebugDraw(collider_shapes=True, contacts=True)
    sink = phys.LineSink()
    renderer = phys.DebugLinesRenderer()
    renderer.set_mvp(pygame.math.mat4_scale(2.0 * PPM / W, 2.0 * PPM / H, 1.0))

    while True:
        dt = clock.tick(60) / 1000.0
        for e in pygame.event.get():
            if e.type == pygame.event.QUIT:
                return
            if e.type == pygame.event.KEYDOWN:
                if e.key == pygame.key.K_ESCAPE:
                    return
                if e.key in (pygame.key.K_1, pygame.key.K_2, pygame.key.K_3,
                             pygame.key.K_4, pygame.key.K_5):
                    at = cursor_in_meters()
                    run_query(world, e.key, at)
                if e.key == pygame.key.K_6:
                    report_contacts(world)

        world.step_frame(dt)
        phys.collect(world, draw, sink)
        with screen.render() as t:
            t.fill((236, 239, 244))
            t.draw_debug(renderer, sink)
        pygame.display.flip()
        await pygame.tasks.yield_now()


def cursor_in_meters():
    mx, my = pygame.mouse.get_pos()
    return ((mx - W / 2) / PPM, (H / 2 - my) / PPM)


def run_query(world, key, at):
    """把光标处的各种查询结果打出来——返回值都在元组里，按含义拆开用。"""
    x, y = at
    if key == pygame.key.K_1:
        # 射线：从光标竖直向下，返回 (碰撞体句柄, 命中距离) 或 None
        hit = world.cast_ray_and_get_normal((x, y), (0.0, -1.0), max_toi=12.0)
        if hit is None:
            print(f"[ray] ({x:.2f},{y:.2f}) 向下未命中")
        else:
            h, toi, nx, ny = hit
            print(f"[ray] 命中 collider {h}  距离 {toi:.3f} 米  法线 ({nx:.2f},{ny:.2f})")
    elif key == pygame.key.K_2:
        # 扫掠：把一个小球从光标沿 -y 推 1 米，谁先被撞到（不真的移动任何东西）
        hit = world.cast_shape((x, y), (0.0, -1.0),
                               phys.ColliderBuilder("ball", radius=0.2), max_toi=1.0)
        print("[sweep]", "未命中" if hit is None else
              f"先撞 {hit[0]}，{hit[1]:.3f} 米处，法线 ({hit[2]:.2f},{hit[3]:.2f})")
    elif key == pygame.key.K_3:
        # 范围：光标周围 0.6 米球体盖住了哪些碰撞体
        hits = world.intersect_shape((x, y), phys.ColliderBuilder("ball", radius=0.6))
        print(f"[area] ({x:.2f},{y:.2f}) 覆盖 {len(hits)} 个碰撞体：{hits}")
    elif key == pygame.key.K_4:
        # 单点：光标正好落在哪个碰撞体里
        hits = world.intersect_point((x, y))
        print(f"[point] ({x:.2f},{y:.2f}) 命中 {hits}")
    else:
        # 投影：把光标点挤到最近的碰撞体表面上
        hit = world.project_point((x, y), max_dist=4.0)
        print("[project]", "附近没东西" if hit is None else
              f"surface 点 ({hit[1]:.2f},{hit[2]:.2f}) 在体内={hit[3]}")


def report_contacts(world):
    """接触对与冲击力事件：h1/h2 是碰撞体句柄，力单位是牛顿。"""
    pairs = world.contact_pairs()
    print(f"[contacts] 共 {len(pairs)} 对")
    for h1, h2, points in pairs[:6]:                 # 只打前 6 对，免得刷屏
        print(f"    {h1} ↔ {h2}：{len(points)} 个接触点")
    for h1, h2, total, peak in world.drain_force_events():
        print(f"[force] {h1} ↔ {h2} 总力 {total:.1f}N 峰值 {peak:.1f}N")
