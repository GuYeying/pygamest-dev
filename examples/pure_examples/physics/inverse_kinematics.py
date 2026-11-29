# inverse_kinematics.py —— pygame_physics 逆运动学（rapier 多体链 + 雅可比 IK）
# 标准 example：固定底座 + 多体转动关节串成两节机械臂；鼠标处的目标球每帧
# 被 solve_ik 拽动整条链，指尖像手一样追着光标走（重力与关节约束照常参与，
# 解出的是"最省位移"的那组关节角）。两节没有冗余自由度，肘部姿态唯一，
# 不会出现长链推挤时那种自我对折。
# 坐标契约：米制、y 向上、原点在视口中心；调试线相机 = world→画布纯缩放。
import pygame
import pygame_physics as phys

W, H, PPM = 800, 600, 90.0           # 画布 + 像素/米（1 米 = 90 px）
N, LINK = 2, 1.10                    # 节数 + 节长（米；臂展 = N * LINK）
BASE = (-1.7, -1.8)                  # 底座位置（米）


async def main():
    screen = pygame.display.set_mode((W, H))
    clock = pygame.time.Clock()
    world = phys.PhysicsWorld()                     # 缺省 gravity=(0,-9.81)、dt=1/60

    # ── 机械臂：多体链 = 固定底座 →(revolute)→ 第一节 →(revolute)→ 末节 ──
    # 关节锚点落在各节端头（父体 +LINK/2、子体 -LINK/2），链才连成一条手
    # 臂而不是同心叠罗汉；初态摆成微弯弧——完全伸直是奇异位形，IK 会翻面。
    # 各节碰撞体开 sensor：IK 演示里臂不该被自己绊住（要能自由折）。
    base = world.insert(
        phys.RigidBodyBuilder("fixed", translation=BASE),
        phys.ColliderBuilder("cuboid", hx=0.18, hy=0.18, sensor=True))[0]
    arm, parent, tip, angle = [], base, BASE, 0.0
    for i in range(N):
        angle += 0.10                                        # 每节多弯一点
        c, s = pygame.math.cos(angle), pygame.math.sin(angle)
        seg = world.insert(
            phys.RigidBodyBuilder("dynamic", translation=(tip[0] + c * LINK / 2,
                                                         tip[1] + s * LINK / 2),
                                  rotation=angle, can_sleep=False),
            phys.ColliderBuilder("cuboid", hx=LINK / 2, hy=0.075, sensor=True))[0]
        world.create_multibody_joint(
            "revolute", parent, seg,
            anchor1=(0.0, 0.0) if i == 0 else (LINK / 2, 0.0),
            anchor2=(-LINK / 2, 0.0))
        arm.append(seg)
        parent = seg
        tip = (tip[0] + c * LINK, tip[1] + s * LINK)

    # ── 目标球：kinematic + sensor，鼠标一动就瞬移（指尖追它）──────────
    grip = arm[-1]
    target = world.insert(
        phys.RigidBodyBuilder("kinematic", translation=tip),
        phys.ColliderBuilder("ball", radius=0.13, sensor=True))[0]

    # ── 调试线三件套（每帧复用零分配；joints=True 才看得见链上的铰）──
    draw = phys.DebugDraw(collider_shapes=True, joints=True)
    sink = phys.LineSink()
    renderer = phys.DebugLinesRenderer()
    renderer.set_mvp(pygame.math.mat4_scale(2.0 * PPM / W, 2.0 * PPM / H, 1.0))

    while True:
        dt = clock.tick(60) / 1000.0
        for e in pygame.event.get():
            if e.type == pygame.event.QUIT:
                return
            if e.type == pygame.event.KEYDOWN and e.key == pygame.key.K_ESCAPE:
                return

        # 屏幕像素 → 米制（y 翻转、原点挪到视口中心）
        mx, my = pygame.mouse.get_pos()
        goal = ((mx - W / 2) / PPM, (H / 2 - my) / PPM)
        world.set_translation(target, goal)                   # 目标球跟着光标
        # 让指尖（末节的 +LINK/2 端点）而不是刚体中心落在球上；
        # 缺省 10 次迭代、阻尼 1.0，位移当场生效，等下面 step 继续积分
        world.solve_ik(grip, goal, offset=(LINK / 2, 0.0))

        world.step_frame(dt)
        phys.collect(world, draw, sink)

        with screen.render() as t:
            t.fill((236, 239, 244))
            t.draw_debug(renderer, sink)              # 叠加通道：会话之后、flip 之前
        pygame.display.flip()
        await pygame.tasks.yield_now()
