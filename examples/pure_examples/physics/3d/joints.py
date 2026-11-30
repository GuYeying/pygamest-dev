# 3d/joints.py —— 3D 关节五型
#
# 3D 的关节多一个"轴"的概念：revolute 绕 axis 转、prismatic 沿 axis 滑。
#
#   1  spring     弹簧吊球（rest_length / stiffness / damping）
#   2  revolute   道闸，绕 z 轴 ±0.04 锁死，按一下电动抬杆
#   3  prismatic  活塞，沿 x 轴滑动，限位即行程
#   4  rope       摆球，max_distance 是绳长上限
#   5  fixed      焊接哑铃，落地不散
#
# 按键：1~5 对应上面各关节的动作
#
# 坐标契约：米制、y 向上、原点在世界中心；rotation 收欧拉角 (rx, ry, rz)
import pygame
import pygame_physics as phys

W, H = 960, 640

CLOSED, MOTOR, FREE = 0, 1, 2


async def main():
    screen = pygame.display.set_mode((W, H))
    clock = pygame.time.Clock()
    world = phys.PhysicsWorld3D()

    # ── 地面 ──────────────────────────────────────────────────────
    world.insert(phys.RigidBodyBuilder3D("fixed", translation=(0, -0.5, 0)),
                 phys.ColliderBuilder3D("cuboid", hx=5.0, hy=0.5, hz=4.0))

    # ── 1 弹簧：上方锚点 + 吊球（anchor 缺省在质心，所以线是竖直的）────
    spring_anchor = world.insert(
        phys.RigidBodyBuilder3D("fixed", translation=(-3.4, 3.6, 0.0)),
        phys.ColliderBuilder3D("ball", radius=0.1))[0]
    spring_bob = world.insert(
        phys.RigidBodyBuilder3D("dynamic", translation=(-3.4, 1.6, 0.0)),
        phys.ColliderBuilder3D("ball", radius=0.28, density=1.0))[0]
    world.create_joint("spring", spring_anchor, spring_bob,
                       rest_length=2.0, stiffness=300.0, damping=6.0)

    # ── 2 道闸：立柱 + 抬杆，绕 z 轴；anchor2 取杆的左端才像闸机 ────────
    post = world.insert(phys.RigidBodyBuilder3D("fixed", translation=(-1.4, 1.0, 2.2)),
                        phys.ColliderBuilder3D("capsule", half_height=1.0,
                                               radius=0.09))[0]
    leaf = world.insert(phys.RigidBodyBuilder3D("dynamic", translation=(-0.3, 1.95, 2.2)),
                        phys.ColliderBuilder3D("cuboid", hx=1.1, hy=0.06, hz=0.08,
                                               density=0.4))[0]
    gate = world.create_joint("revolute", post, leaf, axis=(0, 0, 1),
                              anchor1=(0.0, 0.95, 0.0), anchor2=(-1.1, 0.0, 0.0),
                              limits=(-0.04, 0.04))
    gate_state = CLOSED

    def gate_cycle():
        nonlocal gate_state
        gate_state = (gate_state + 1) % 3
        if gate_state == CLOSED:
            world.set_joint_limits(gate, "ang_x", -0.04, 0.04)
            world.set_joint_motor(gate, "ang_x", 0.0, None, 0.0)
            world.set_joint_enabled(gate, True)
        elif gate_state == MOTOR:
            world.set_joint_limits(gate, "ang_x", 0.0, 1.5)
            world.set_joint_motor(gate, "ang_x", 2.0, None, 2500.0)
        else:
            world.set_joint_enabled(gate, False)
        print(f"[gate] 状态 {gate_state}  限位={world.joint_limits(gate, 'ang_x')}")

    # ── 3 活塞：沿 x 轴滑动，limits 是米制行程 ───────────────────────
    rail_base = world.insert(phys.RigidBodyBuilder3D("fixed", translation=(1.6, 1.4, 1.4)),
                             phys.ColliderBuilder3D("cuboid", hx=0.12, hy=0.3, hz=0.3))[0]
    rail_head = world.insert(phys.RigidBodyBuilder3D("dynamic", translation=(2.6, 1.4, 1.4)),
                             phys.ColliderBuilder3D("cuboid", hx=0.3, hy=0.2, hz=0.2,
                                                    density=0.8))[0]
    rail = world.create_joint("prismatic", rail_base, rail_head, axis=(1, 0, 0),
                              limits=(0.0, 1.8), motor_max_force=900.0)
    rail_out = True

    # ── 4 绳索：摆球（只拉不推）────────────────────────────────────
    rope_anchor = world.insert(phys.RigidBodyBuilder3D("fixed", translation=(3.8, 3.8, 0.6)),
                               phys.ColliderBuilder3D("ball", radius=0.1))[0]
    rope_ball = world.insert(phys.RigidBodyBuilder3D("dynamic", translation=(4.6, 2.2, 0.6)),
                             phys.ColliderBuilder3D("ball", radius=0.28,
                                                    density=1.0))[0]
    world.create_joint("rope", rope_anchor, rope_ball, max_distance=1.9)

    # ── 5 焊接：两个方块焊成哑铃 ────────────────────────────────────
    weld_a = world.insert(phys.RigidBodyBuilder3D("dynamic", translation=(0.4, 4.6, -1.2)),
                          phys.ColliderBuilder3D("cuboid", hx=0.25, hy=0.25, hz=0.25,
                                                 density=0.8))[0]
    weld_b = world.insert(phys.RigidBodyBuilder3D("dynamic", translation=(1.4, 4.6, -1.2)),
                          phys.ColliderBuilder3D("cuboid", hx=0.25, hy=0.25, hz=0.25,
                                                 density=0.8))[0]
    world.create_joint("fixed", weld_a, weld_b)

    # ── 调试线（3D 必须带深度附件，draw_debug_3d 内部处理）──────────────
    draw = phys.DebugDraw3D(collider_shapes=True, joints=True)
    sink = phys.LineSink3D()
    renderer = phys.DebugLinesRenderer3D(eye=(0.6, 2.6, 5.4), target=(0.2, 1.3, 0.6),
                                         fov=1.0)

    while True:
        dt = clock.tick(60) / 1000.0
        for e in pygame.event.get():
            if e.type == pygame.event.QUIT:
                return
            if e.type == pygame.event.KEYDOWN:
                if e.key == pygame.key.K_ESCAPE:
                    return
                if e.key == pygame.key.K_1:
                    world.apply_impulse(spring_bob, (1.5, 3.0, 0.0))
                if e.key == pygame.key.K_2:
                    gate_cycle()
                if e.key == pygame.key.K_3:
                    rail_out = not rail_out
                    aim = 1.7 if rail_out else 0.1
                    world.set_joint_motor(rail, "lin_x", None, aim, 900.0)
                    print(f"[rail] 目标位置 {aim} 米")
                if e.key == pygame.key.K_4:
                    world.apply_impulse(rope_ball, (0.0, 0.0, 2.2))
                if e.key == pygame.key.K_5:
                    world.apply_impulse(weld_a, (0.0, 5.0, 0.0))

        world.step_frame(dt)
        phys.collect3d(world, draw, sink)
        with screen.render() as t:
            t.fill((232, 236, 243))
            t.draw_debug_3d(renderer, sink)
        pygame.display.flip()
        await pygame.tasks.yield_now()

