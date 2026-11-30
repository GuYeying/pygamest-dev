# 2d/rigid_bodies.py —— 2D 刚体基础
#
# 这一篇只看"刚体本身"：三种刚体类型（dynamic / fixed / kinematic）、
# 碰撞体形状族、材质（密度 / 摩擦 / 弹性）、以及四种施力方式
#（冲量 / 定点冲量 / 持续力 / 力矩冲量）。
#
# 按键：1 全部推一把   2 给旋转体一个力矩   鼠标左键 在光标处丢球
# 坐标契约：米制、y 向上、原点在视口中心（画布 800×600，1 米 = 50 px）
import pygame
import pygame_physics as phys

W, H, PPM = 800, 600, 50.0


async def main():
    screen = pygame.display.set_mode((W, H))
    clock = pygame.time.Clock()
    world = phys.PhysicsWorld()                     # 缺省 gravity=(0,-9.81)、dt=1/60

    # ── 场地：地面 + 两侧墙（fixed = 无限质量，永不动）───────────────
    for pos, half in (((0.0, -5.2), (8.0, 0.3)), ((-7.7, -1.5), (0.2, 4.0)),
                      ((7.7, -1.5), (0.2, 4.0))):
        world.insert(phys.RigidBodyBuilder("fixed", translation=pos),
                     phys.ColliderBuilder("cuboid", hx=half[0], hy=half[1]))

    # ── 形状族：同样的下落高度，形状不同 → 落地姿态不同 ──────────────
    # 每个形状一个刚体；density 决定质量（质量 = 面积 × 密度）
    shapes = [
        ("cuboid", phys.ColliderBuilder("cuboid", hx=0.35, hy=0.35, density=1.0)),
        ("ball", phys.ColliderBuilder("ball", radius=0.35, density=1.0)),
        ("capsule", phys.ColliderBuilder("capsule", half_height=0.35, radius=0.22,
                                         density=1.0)),
        ("round_cuboid", phys.ColliderBuilder("round_cuboid", hx=0.35, hy=0.35,
                                              border_radius=0.12, density=1.0)),
    ]
    bodies = []
    for i, (name, collider) in enumerate(shapes):
        x = -6.0 + i * 1.5
        body = world.insert(
            phys.RigidBodyBuilder("dynamic", translation=(x, 2.6)), collider)[0]
        bodies.append((name, body))

    # ── 材质对照：低摩擦冰面块 vs 高摩擦橡胶块 vs 高弹性弹球 ──────────
    # 从同一斜坡顶端松手：冰面块一路滑到底，橡胶块半途停住
    world.insert(phys.RigidBodyBuilder("fixed", translation=(-2.4, 0.4), rotation=0.22),
                 phys.ColliderBuilder("cuboid", hx=2.2, hy=0.08))
    world.insert(phys.RigidBodyBuilder("dynamic", translation=(-3.4, 1.5), rotation=0.22,
                                       lock_rotations=True),
                 phys.ColliderBuilder("cuboid", hx=0.3, hy=0.3, friction=0.02,
                                      density=1.0))
    world.insert(phys.RigidBodyBuilder("dynamic", translation=(-3.4, 2.4), rotation=0.22,
                                       lock_rotations=True),
                 phys.ColliderBuilder("cuboid", hx=0.3, hy=0.3, friction=1.2,
                                      density=1.0))
    # 弹性 0.9 的球落地几乎不损失速度（弹性 = 反弹系数）
    world.insert(phys.RigidBodyBuilder("dynamic", translation=(1.2, 3.6)),
                 phys.ColliderBuilder("ball", radius=0.28, restitution=0.9, density=1.0))

    # ── kinematic：速度直驱、不受重力、也推不动 —— 当"自动扶梯"用 ──────
    lift = world.insert(
        phys.RigidBodyBuilder("kinematic", translation=(5.6, -3.4), linvel=(0.0, 0.9)),
        phys.ColliderBuilder("cuboid", hx=1.1, hy=0.12))[0]
    world.insert(phys.RigidBodyBuilder("dynamic", translation=(5.6, -2.9)),
                 phys.ColliderBuilder("cuboid", hx=0.28, hy=0.28, density=0.5))

    # ── 调试线三件套（每帧复用，零分配）─────────────────────────────
    draw = phys.DebugDraw(collider_shapes=True, contacts=True)
    sink = phys.LineSink()
    renderer = phys.DebugLinesRenderer()
    renderer.set_mvp(pygame.math.mat4_scale(2.0 * PPM / W, 2.0 * PPM / H, 1.0))

    frame = 0
    while True:
        dt = clock.tick(60) / 1000.0
        for e in pygame.event.get():
            if e.type == pygame.event.QUIT:
                return
            if e.type == pygame.event.KEYDOWN:
                if e.key == pygame.key.K_ESCAPE:
                    return
                if e.key == pygame.key.K_1:                  # 冲量：瞬间改速度
                    for _, b in bodies:
                        world.apply_impulse(b, (0.0, 6.0))
                if e.key == pygame.key.K_2:                  # 力矩冲量：瞬间加角速度
                    world.apply_torque_impulse(bodies[0][1], 3.0)
            if e.type == pygame.event.MOUSEBUTTONDOWN:       # 光标处丢一颗球
                mx, my = pygame.mouse.get_pos()
                world.insert(
                    phys.RigidBodyBuilder("dynamic",
                                          translation=((mx - W / 2) / PPM,
                                                       (H / 2 - my) / PPM)),
                    phys.ColliderBuilder("ball", radius=0.22, density=1.0))

        # 扶梯到顶就掉头（kinematic 的位移完全由速度决定）
        if abs(world.translation(lift)[1] + 3.4) > 2.6:
            world.set_linvel(lift, (0.0, -world.linvel(lift)[1]))

        world.step_frame(dt)
        physics_report(world, bodies, frame)
        frame += 1

        phys.collect(world, draw, sink)
        with screen.render() as t:
            t.fill((236, 239, 244))
            t.draw_debug(renderer, sink)                     # 叠加通道：会话之后、flip 之前
        pygame.display.flip()
        await pygame.tasks.yield_now()


def physics_report(world, bodies, frame):
    """每半秒打印一次质量与状态——形状不同、密度相同 → 质量不同。"""
    if frame % 30:
        return
    parts = [f"{name} {world.mass(b):.2f}kg" for name, b in bodies]
    print(f"[frame {frame}] " + "  ".join(parts)
          + f"  刚体 {world.num_bodies()}  碰撞体 {world.num_colliders()}")
