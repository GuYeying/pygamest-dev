# 3d/soft_body.py —— 3D 软体
#
# 四种形态：
#   cloth   布：origin + du/dv 两个方向向量给出平面网格，顶边两角钉住
#   cuboid  软方块（四面体网格，有体积）——摔到地上会压扁再弹回
#   sphere  软球（细分级别 particles）
#   rope    软绳
#
# 布上丢一颗刚体球：软体与刚体是普通的 collider 碰撞关系，不需要额外耦合。
#
# 按键：空格 往布中央丢一颗球   1 把软方块抬起来扔下   2 把布松开（取消钉住）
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
    world.insert(phys.RigidBodyBuilder3D("fixed", translation=(0, -0.5, 0)),
                 phys.ColliderBuilder3D("cuboid", hx=5.0, hy=0.5, hz=4.0))

    # ── 布：2.0 × 1.4 米，竖直挂在 y=4 处，顶边两端钉住 ─────────────────
    # origin = 网格原点（左上角），du 沿 +x（宽），dv 沿 -y（向下垂）
    cloth = world.insert_soft_body(
        phys.SoftBodyBuilder3D("cloth", origin=(-1.0, 4.0, 0.0),
                               du=(0.14, 0, 0), dv=(0, -0.14, 0), nu=15, nv=11,
                               pinned_particles=[0, 14], mass=0.5,
                               edge_frequency=22.0))

    # ── 软方块：3×3×3 四面体网格（有体积，摔了会扁）────────────────────
    jelly = world.insert_soft_body(
        phys.SoftBodyBuilder3D("cuboid", center=(-3.2, 2.6, 0.4),
                               half_extents=(0.55, 0.55, 0.55), nx=4, ny=4, nz=4,
                               edge_frequency=18.0, mass=0.6))

    # ── 软球：细分级 2（每面 2×2 细分），落在锥体上会被挤变形 ─────────────
    blob = world.insert_soft_body(
        phys.SoftBodyBuilder3D("sphere", center=(2.6, 3.4, 0.6), radius=0.7,
                               particles=2, edge_frequency=20.0, mass=0.5))
    world.insert(phys.RigidBodyBuilder3D("fixed", translation=(2.6, 0.5, 0.6)),
                 phys.ColliderBuilder3D("cone", half_height=0.5, radius=0.45))

    # ── 软绳：从柱顶垂下来 ─────────────────────────────────────────
    world.insert_soft_body(
        phys.SoftBodyBuilder3D("rope", start=(4.0, 3.6, -1.6), end=(4.0, -0.2, -1.6),
                               particles=12, edge_frequency=24.0, mass=0.2))

    # ── 调试线：软体线框 + 载荷着色 + 碰撞轮廓 ────────────────────────
    draw = phys.DebugDraw3D(collider_shapes=True, soft_bodies=True, soft_stress=True)
    sink = phys.LineSink3D()
    renderer = phys.DebugLinesRenderer3D(eye=(2.4, 3.0, 6.0), target=(0.0, 1.5, 0.0),
                                         fov=1.0)
    cloth_pinned = True

    while True:
        dt = clock.tick(60) / 1000.0
        for e in pygame.event.get():
            if e.type == pygame.event.QUIT:
                return
            if e.type == pygame.event.KEYDOWN:
                if e.key == pygame.key.K_ESCAPE:
                    return
                if e.key == pygame.key.K_SPACE:              # 布中央丢球
                    world.insert(phys.RigidBodyBuilder3D("dynamic",
                                                        translation=(0.0, 5.2, 0.4)),
                                 phys.ColliderBuilder3D("ball", radius=0.24,
                                                        density=1.5))
                if e.key == pygame.key.K_1:                  # 软方块抛起
                    world.apply_impulse(jelly, (0.0, 5.0, 0.0))
                if e.key == pygame.key.K_2:                  # 布松手 / 重新钉上
                    cloth_pinned = not cloth_pinned
                    for i in (0, 14):                        # 顶边左右两角
                        world.set_particle_pinned(cloth, i, cloth_pinned)
                    print(f"[cloth] 钉住 = {cloth_pinned}  "
                          f"粒子 {world.soft_body_particle_count(cloth)}")

        world.step_frame(dt)
        phys.collect3d(world, draw, sink)
        with screen.render() as t:
            t.fill((232, 236, 243))
            t.draw_debug_3d(renderer, sink)
        pygame.display.flip()
        await pygame.tasks.yield_now()

