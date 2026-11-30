# 3d/inverse_kinematics.py —— 3D 逆运动学
#
# 三节机械臂放在 z=0 平面上，末端追一颗跟鼠标走的目标球。
# 3D 的 IK 与 2D 同一口（solve_ik），区别只在于：
#   · 目标位置是三分量
#   · 关节 axis 要显式给 (0, 0, 1)（绕 z 轴转动）
#   · 多给一个 angle 参数就会连朝向一起解（这里不给，只解位置，臂更自由）
#
# 坐标契约：米制、y 向上、原点在世界中心
import pygame
import pygame_physics as phys

W, H = 960, 640

N, LINK = 3, 0.95
BASE = (-2.4, 0.4, 0.0)


async def main():
    screen = pygame.display.set_mode((W, H))
    clock = pygame.time.Clock()
    world = phys.PhysicsWorld3D()

    # ── 底座 ──────────────────────────────────────────────────────
    base = world.insert(phys.RigidBodyBuilder3D("fixed", translation=BASE),
                        phys.ColliderBuilder3D("cuboid", hx=0.2, hy=0.2, hz=0.2,
                                               sensor=True))[0]

    # ── 臂：每节一个盒体，逐节多体 revolute 串起来（axis 绕 z）───────────
    segments, parent, tip, angle = [], base, BASE, 0.0
    for i in range(N):
        angle += 0.12
        c, s = pygame.math.cos(angle), pygame.math.sin(angle)
        seg = world.insert(
            phys.RigidBodyBuilder3D("dynamic",
                                    translation=(tip[0] + c * LINK / 2, tip[1] + s * LINK / 2,
                                                 BASE[2]),
                                    rotation=(0.0, 0.0, angle), can_sleep=False),
            phys.ColliderBuilder3D("cuboid", hx=LINK / 2, hy=0.06, hz=0.06,
                                   sensor=True))[0]
        world.create_multibody_joint(
            "revolute", parent, seg, axis=(0.0, 0.0, 1.0),
            anchor1=(0.0, 0.0, 0.0) if i == 0 else (LINK / 2, 0.0, 0.0),
            anchor2=(-LINK / 2, 0.0, 0.0),
            limits=(-2.6, 2.6))
        segments.append(seg)
        parent = seg
        tip = (tip[0] + c * LINK, tip[1] + s * LINK, BASE[2])

    # ── 目标球：跟着鼠标瞬移（kinematic + sensor）────────────────────
    target = world.insert(phys.RigidBodyBuilder3D("kinematic", translation=tip),
                          phys.ColliderBuilder3D("ball", radius=0.12, sensor=True))[0]

    draw = phys.DebugDraw3D(collider_shapes=True, joints=True)
    sink = phys.LineSink3D()
    renderer = phys.DebugLinesRenderer3D(eye=(0.0, 1.0, 6.2), target=(0.4, 0.6, 0.0),
                                         fov=0.95)

    while True:
        dt = clock.tick(60) / 1000.0
        for e in pygame.event.get():
            if e.type == pygame.event.QUIT:
                return
            if e.type == pygame.event.KEYDOWN and e.key == pygame.key.K_ESCAPE:
                return

        # 画布坐标 → 世界 x/y（镜头正对 z=0 平面，直接线性映射即可）
        mx, my = pygame.mouse.get_pos()
        goal = ((mx - W / 2) / (H / 9.0), 0.4 + (H / 2 - my) / (H / 9.0), BASE[2])
        world.set_translation(target, goal)

        world.solve_ik(segments[-1], goal, offset=(LINK / 2, 0.0, 0.0))

        world.step_frame(dt)
        phys.collect3d(world, draw, sink)
        with screen.render() as t:
            t.fill((232, 236, 243))
            t.draw_debug_3d(renderer, sink)
        pygame.display.flip()
        await pygame.tasks.yield_now()

