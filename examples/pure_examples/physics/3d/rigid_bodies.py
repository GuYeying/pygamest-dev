# 3d/rigid_bodies.py —— 3D 刚体基础
#
# 与 2D 同一套概念，多一个轴：
#   · 刚体类型 dynamic / fixed / kinematic
#   · 形状族 cuboid / ball / capsule / cylinder / cone / round_cuboid / compound
#   · 材质（密度 → 质量、摩擦、弹性）与四种施力
#   · 复合形状（compound）：一个碰撞体由多个子形状拼成，质量按子形状累加
#
# 按键：1 全部上抛   2 给哑铃一个绕 z 的力矩   空格 从上方丢球
#
# 坐标契约：米制、y 向上、原点在世界中心；rotation 收欧拉角 (rx, ry, rz)
import pygame
import pygame_physics as phys

W, H = 960, 640


async def main():
    screen = pygame.display.set_mode((W, H))
    clock = pygame.time.Clock()
    world = phys.PhysicsWorld3D()                   # 缺省 gravity=(0,-9.81,0)、dt=1/60

    # ── 场地：地面 + 后墙 + 左墙 ────────────────────────────────────
    world.insert(phys.RigidBodyBuilder3D("fixed", translation=(0, -0.5, 0)),
                 phys.ColliderBuilder3D("cuboid", hx=4.0, hy=0.5, hz=4.0))
    world.insert(phys.RigidBodyBuilder3D("fixed", translation=(0, 1.2, -4.0)),
                 phys.ColliderBuilder3D("cuboid", hx=4.0, hy=1.2, hz=0.2))
    world.insert(phys.RigidBodyBuilder3D("fixed", translation=(-4.0, 1.2, 0)),
                 phys.ColliderBuilder3D("cuboid", hx=0.2, hy=1.2, hz=4.0))

    # ── 形状族：一排落地，形状不同、堆叠姿态不同 ─────────────────────
    shapes = [
        ("cuboid", phys.ColliderBuilder3D("cuboid", hx=0.3, hy=0.3, hz=0.3, density=1.0)),
        ("ball", phys.ColliderBuilder3D("ball", radius=0.32, density=1.0)),
        ("capsule", phys.ColliderBuilder3D("capsule", half_height=0.3, radius=0.2,
                                           density=1.0)),
        ("cylinder", phys.ColliderBuilder3D("cylinder", half_height=0.3, radius=0.28,
                                            density=1.0)),
        ("cone", phys.ColliderBuilder3D("cone", half_height=0.3, radius=0.3,
                                        density=1.0)),
        ("round_cuboid", phys.ColliderBuilder3D("round_cuboid", hx=0.3, hy=0.3, hz=0.3,
                                                border_radius=0.1, density=1.0)),
    ]
    bodies = []
    for i, (name, collider) in enumerate(shapes):
        x = -2.9 + i * 1.15
        b = world.insert(phys.RigidBodyBuilder3D("dynamic", translation=(x, 2.4, 1.0)),
                         collider)[0]
        bodies.append((name, b))

    # ── 复合形状：一根横杆 + 两端配重球（一个碰撞体三个子形状）──────────
    dumbbell = world.insert(
        phys.RigidBodyBuilder3D("dynamic", translation=(0.0, 3.4, 2.2)),
        phys.ColliderBuilder3D("compound", parts=[
            phys.ColliderBuilder3D("cuboid", hx=0.75, hy=0.05, hz=0.05, density=0.5),
            phys.ColliderBuilder3D("ball", radius=0.2, translation=(0.75, 0, 0),
                                   density=2.0),
            phys.ColliderBuilder3D("ball", radius=0.2, translation=(-0.75, 0, 0),
                                   density=2.0),
        ]))[0]

    # ── 材质对照：冰面块 vs 橡胶块（同坡度、同质量，滑的距离不同）────────
    world.insert(phys.RigidBodyBuilder3D("fixed", translation=(-2.0, 0.35, -1.8),
                                         rotation=(-0.28, 0, 0)),
                 phys.ColliderBuilder3D("cuboid", hx=1.6, hy=0.06, hz=0.9))
    world.insert(phys.RigidBodyBuilder3D("dynamic", translation=(-2.4, 1.0, -1.8),
                                         rotation=(-0.28, 0, 0)),
                 phys.ColliderBuilder3D("cuboid", hx=0.22, hy=0.22, hz=0.22,
                                        friction=0.02, density=1.0))
    world.insert(phys.RigidBodyBuilder3D("dynamic", translation=(-1.2, 1.0, -1.8),
                                         rotation=(-0.28, 0, 0)),
                 phys.ColliderBuilder3D("cuboid", hx=0.22, hy=0.22, hz=0.22,
                                        friction=1.2, density=1.0))

    # ── 调试线：透视相机 + 深度附件（3D 硬契约，draw_debug_3d 内含）──────
    draw = phys.DebugDraw3D(collider_shapes=True, contacts=True)
    sink = phys.LineSink3D()
    renderer = phys.DebugLinesRenderer3D(eye=(0.0, 2.4, 4.4), target=(0.0, 0.9, 0.1),
                                         fov=1.0)

    frame = 0
    while True:
        dt = clock.tick(60) / 1000.0
        for e in pygame.event.get():
            if e.type == pygame.event.QUIT:
                return
            if e.type == pygame.event.KEYDOWN:
                if e.key == pygame.key.K_ESCAPE:
                    return
                if e.key == pygame.key.K_1:                 # 上抛（冲量）
                    for _, b in bodies:
                        world.apply_impulse(b, (0.0, 5.0, 0.0))
                if e.key == pygame.key.K_2:                 # 力矩冲量（绕 z）
                    world.apply_torque_impulse(dumbbell, (0.0, 0.0, 4.0))
                if e.key == pygame.key.K_SPACE:             # 从上方丢球
                    world.insert(phys.RigidBodyBuilder3D("dynamic",
                                                         translation=(0.6, 5.0, 1.6)),
                                 phys.ColliderBuilder3D("ball", radius=0.22,
                                                        density=1.0))

        world.step_frame(dt)
        frame += 1
        if frame % 60 == 0:                                  # 每秒一次概览
            masses = "  ".join(f"{n} {world.mass(b):.2f}kg" for n, b in bodies)
            print(f"[frame {frame}] {masses}  刚体 {world.num_bodies()}  "
                  f"碰撞体 {world.num_colliders()}")

        phys.collect3d(world, draw, sink)
        with screen.render() as t:
            t.fill((232, 236, 243))
            t.draw_debug_3d(renderer, sink)
        pygame.display.flip()
        await pygame.tasks.yield_now()

