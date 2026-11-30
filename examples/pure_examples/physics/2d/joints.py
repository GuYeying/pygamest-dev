# 2d/joints.py —— 2D 关节五型
#
# 每个 bays 演示一种关节，运行时都能改参数（限位 / 马达 / 开关）：
#   1  弹簧 spring     —— 锚点 + 悬挂质量块，刚度/阻尼决定回弹手感
#   2  铰链 revolute   —— 门，限位 0~90°，马达推开、断开自由摆
#   3  导轨 prismatic  —— 活塞，沿 x 轴滑动，限位决定行程
#   4  绳索 rope       —— 摆球，只拉不推（max_distance 是长度上限）
#   5  焊接 fixed      —— 两体焊成一体，落地不散
#
# 按键：1~5 对应上面各关节的动作   空格 给最右的摆球一个初速度
#
# 坐标契约：米制、y 向上、原点在视口中心（画布 900×600，1 米 = 55 px）
import pygame
import pygame_physics as phys

W, H, PPM = 900, 600, 55.0

DOOR_CLOSED, DOOR_MOTOR, DOOR_FREE = 0, 1, 2


async def main():
    screen = pygame.display.set_mode((W, H))
    clock = pygame.time.Clock()
    world = phys.PhysicsWorld()

    # ── 地面 ──────────────────────────────────────────────────────
    world.insert(phys.RigidBodyBuilder("fixed", translation=(0.0, -5.0)),
                 phys.ColliderBuilder("cuboid", hx=8.0, hy=0.3))

    # ── 1 弹簧：固定锚点 + 悬挂箱，anchor1/anchor2 都给质心（缺省）──────
    spring_anchor = world.insert(
        phys.RigidBodyBuilder("fixed", translation=(-6.2, 3.6)),
        phys.ColliderBuilder("ball", radius=0.1))[0]
    spring_bob = world.insert(
        phys.RigidBodyBuilder("dynamic", translation=(-6.2, 1.4)),
        phys.ColliderBuilder("cuboid", hx=0.3, hy=0.3, density=1.0))[0]
    spring = world.create_joint("spring", spring_anchor, spring_bob,
                                rest_length=2.2, stiffness=260.0, damping=4.0)

    # ── 2 铰链：门柱 + 门板，绕柱转；限位把门卡在"关上"的姿态 ──────────
    door_post = world.insert(
        phys.RigidBodyBuilder("fixed", translation=(-3.4, 2.6)),
        phys.ColliderBuilder("ball", radius=0.12))[0]
    door_leaf = world.insert(
        phys.RigidBodyBuilder("dynamic", translation=(-2.3, 2.6)),
        phys.ColliderBuilder("cuboid", hx=1.1, hy=0.09, density=0.4))[0]
    # anchor2 = 门板左端（局部系 -1.1, 0），门才绕柱转而不是绕自己中心转
    door = world.create_joint("revolute", door_post, door_leaf,
                              anchor1=(0.0, 0.0), anchor2=(-1.1, 0.0),
                              limits=(-0.04, 0.04))
    door_state = DOOR_CLOSED

    def door_cycle():
        nonlocal door_state
        door_state = (door_state + 1) % 3
        if door_state == DOOR_CLOSED:          # 锁死：限位收回 + 马达停
            world.set_joint_limits(door, "ang_x", -0.04, 0.04)
            world.set_joint_motor(door, "ang_x", 0.0, None, 0.0)
            world.set_joint_enabled(door, True)
        elif door_state == DOOR_MOTOR:         # 电动开：放开限位 + 定速马达
            world.set_joint_limits(door, "ang_x", 0.0, 1.5)
            world.set_joint_motor(door, "ang_x", 2.5, None, 3000.0)
        else:                                  # 断电：关节停用，门自由摆
            world.set_joint_enabled(door, False)
        print(f"[door] 状态 {door_state}  限位={world.joint_limits(door, 'ang_x')}"
              f"  马达={world.joint_motor(door, 'ang_x')}")

    # ── 3 导轨：活塞，导轨轴缺省 (1, 0)；limits 是米制行程 ────────────
    rail_base = world.insert(
        phys.RigidBodyBuilder("fixed", translation=(-0.4, 3.2)),
        phys.ColliderBuilder("cuboid", hx=0.1, hy=0.35))[0]
    rail_head = world.insert(
        phys.RigidBodyBuilder("dynamic", translation=(0.6, 3.2)),
        phys.ColliderBuilder("cuboid", hx=0.35, hy=0.22, density=0.8))[0]
    rail = world.create_joint("prismatic", rail_base, rail_head,
                              limits=(0.0, 1.6),
                              motor_velocity=0.0, motor_max_force=900.0)
    rail_out = True

    # ── 4 绳索：摆球，max_distance 是"绳长上限"，只拉不推 ─────────────
    rope_anchor = world.insert(
        phys.RigidBodyBuilder("fixed", translation=(4.2, 3.8)),
        phys.ColliderBuilder("ball", radius=0.1))[0]
    rope_ball = world.insert(
        phys.RigidBodyBuilder("dynamic", translation=(5.6, 2.2), linvel=(0.0, 0.0)),
        phys.ColliderBuilder("ball", radius=0.3, density=1.0))[0]
    world.create_joint("rope", rope_anchor, rope_ball, max_distance=1.9)

    # ── 5 焊接：两个方块焊成一个"哑铃"，落地不该散开 ─────────────────
    weld_a = world.insert(phys.RigidBodyBuilder("dynamic", translation=(2.5, 4.2)),
                          phys.ColliderBuilder("cuboid", hx=0.3, hy=0.3, density=0.8))[0]
    weld_b = world.insert(phys.RigidBodyBuilder("dynamic", translation=(3.5, 4.2)),
                          phys.ColliderBuilder("cuboid", hx=0.3, hy=0.3, density=0.8))[0]
    world.create_joint("fixed", weld_a, weld_b)

    # ── 调试线：joints=True 才画出关节（弹簧线、铰点、导轨轴）──────────
    draw = phys.DebugDraw(collider_shapes=True, joints=True, contacts=True)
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
                if e.key == pygame.key.K_1:                     # 拽一下弹簧
                    world.apply_impulse(spring_bob, (0.0, 4.0))
                if e.key == pygame.key.K_2:
                    door_cycle()
                if e.key == pygame.key.K_3:                     # 活塞推出/收回
                    rail_out = not rail_out
                    aim = 1.5 if rail_out else 0.1
                    world.set_joint_motor(rail, "lin_x", None, aim, 900.0)
                    print(f"[rail] 目标位置 {aim} 米")
                if e.key == pygame.key.K_4:                     # 摆球加速
                    world.apply_impulse(rope_ball, (2.5, 0.0))
                if e.key == pygame.key.K_5:                     # 哑铃抛起
                    world.apply_impulse(weld_a, (0.0, 6.0))
                if e.key == pygame.key.K_SPACE:
                    world.apply_impulse(spring_bob, (1.5, 3.0))

        world.step_frame(dt)
        phys.collect(world, draw, sink)
        with screen.render() as t:
            t.fill((236, 239, 244))
            t.draw_debug(renderer, sink)
        pygame.display.flip()
        await pygame.tasks.yield_now()
