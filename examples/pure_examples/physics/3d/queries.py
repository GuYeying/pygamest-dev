# 3d/queries.py —— 3D 查询：射线、扫掠、范围、投影、接触、冲击力
#
# 3D 的查询口径与 2D 一致，只是点/方向都是三分量。
# 鼠标位置被映射到地面附近的一块工作面（真实项目里应做相机反投影，
# 这里为了少写矩阵就这么算了）。
#
# 按键：1 向下射线（含法线）  2 扫掠小球  3 范围球查询
#      4 单点查询            5 最近表面投影   6 接触对 + 冲击力事件
#
# 坐标契约：米制、y 向上、原点在世界中心
import pygame
import pygame_physics as phys

W, H = 960, 640


async def main():
    screen = pygame.display.set_mode((W, H))
    clock = pygame.time.Clock()
    world = phys.PhysicsWorld3D()

    # ── 地面 ──────────────────────────────────────────────────────
    world.insert(phys.RigidBodyBuilder3D("fixed", translation=(0, -0.2, 0)),
                 phys.ColliderBuilder3D("cuboid", hx=4.0, hy=0.2, hz=4.0))

    # ── 方块塔（冲击力事件来源）──────────────────────────────────────
    for i in range(5):
        world.insert(phys.RigidBodyBuilder3D("dynamic", translation=(-1.2, 0.35 + i * 0.62, 0)),
                     phys.ColliderBuilder3D("cuboid", hx=0.29, hy=0.29, hz=0.29,
                                            density=1.0, force_events=True,
                                            force_threshold=40.0))

    # ── 靶：一个大球（射线 / 投影的固定目标）─────────────────────────
    world.insert(phys.RigidBodyBuilder3D("fixed", translation=(2.0, 0.6, 0.4)),
                 phys.ColliderBuilder3D("ball", radius=0.6))

    # ── 斜面（扫掠查询会先撞它）────────────────────────────────────
    world.insert(phys.RigidBodyBuilder3D("dynamic", translation=(0.6, 1.6, -1.2),
                                         rotation=(0.4, 0.2, 0.0)),
                 phys.ColliderBuilder3D("cuboid", hx=0.8, hy=0.08, hz=0.5,
                                        density=1.0))

    draw = phys.DebugDraw3D(collider_shapes=True, contacts=True)
    sink = phys.LineSink3D()
    renderer = phys.DebugLinesRenderer3D(eye=(0.0, 2.8, 5.6), target=(0.0, 0.9, 0.0),
                                         fov=1.0)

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
                    run_query(world, e.key, cursor_in_world())
                if e.key == pygame.key.K_6:
                    report_contacts(world)

        world.step_frame(dt)
        phys.collect3d(world, draw, sink)
        with screen.render() as t:
            t.fill((232, 236, 243))
            t.draw_debug_3d(renderer, sink)
        pygame.display.flip()
        await pygame.tasks.yield_now()


def cursor_in_world():
    """画布 → z=0 附近的世界 x/y（y=0 是地面高度附近）。"""
    mx, my = pygame.mouse.get_pos()
    return ((mx - W / 2) / (H / 8.0), 1.2 + (H / 2 - my) / (H / 8.0), 0.0)


def run_query(world, key, at):
    x, y, z = at
    if key == pygame.key.K_1:
        hit = world.cast_ray_and_get_normal((x, y, z), (0.0, -1.0, 0.0), max_toi=12.0)
        if hit is None:
            print(f"[ray] ({x:.2f},{y:.2f}) 向下未命中")
        else:
            h, toi, nx, ny = hit[0], hit[1], hit[2], hit[3]
            print(f"[ray] 命中 collider {h}  距离 {toi:.3f} 米  法线 "
                  f"({nx:.2f},{ny:.2f})")
    elif key == pygame.key.K_2:
        hit = world.cast_shape((x, y, z), (0.0, -1.0, 0.0),
                               phys.ColliderBuilder3D("ball", radius=0.2), max_toi=1.0)
        print("[sweep]", "未命中" if hit is None else f"先撞 {hit[0]}：{hit[1]:.3f} 米处")
    elif key == pygame.key.K_3:
        hits = world.intersect_shape((x, y, z),
                                     phys.ColliderBuilder3D("ball", radius=0.6))
        print(f"[area] 覆盖 {len(hits)} 个碰撞体：{hits}")
    elif key == pygame.key.K_4:
        print(f"[point] 命中 {world.intersect_point((x, y, z))}")
    else:
        hit = world.project_point((x, y, z), max_dist=4.0)
        print("[project]", "附近没东西" if hit is None else
              f"surface 点 ({hit[1]:.2f},{hit[2]:.2f}) 在体内={hit[3]}")


def report_contacts(world):
    pairs = world.contact_pairs()
    print(f"[contacts] 共 {len(pairs)} 对")
    for h1, h2, points in pairs[:6]:
        print(f"    {h1} ↔ {h2}：{len(points)} 个接触点")
    for h1, h2, total, peak in world.drain_force_events():
        print(f"[force] {h1} ↔ {h2} 总力 {total:.1f}N 峰值 {peak:.1f}N")

