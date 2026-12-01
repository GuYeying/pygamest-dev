# 2d/inverse_kinematics.py —— 逆运动学：机械臂追着鼠标走
#
# 两节机械臂挂在固定底座上（每节一个 revolute 多体关节），每帧解一次 IK，
# 让指尖落到鼠标位置。解的是"离当前姿态最近的那组关节角"，所以臂不会乱翻。
# 关节开了限位：肘部不能反向折；也开了力上限，够不到目标时不会抽搐。
#
# 关键点：
#   · 多体关节（create_multibody_joint）把一串刚体绑成一棵传动树，比弹簧链稳
#   · 节上碰撞体开 sensor=True —— 折叠时相邻节不该互相绊住
#   · 初态摆成微弯弧：完全伸直是奇异位形，首帧会跳到镜像解
#   · solve_ik 的 offset 给"指尖"（节末端）而不是刚体中心
#
# 坐标契约：米制、y 向上、原点在视口中心（画布 800×600，1 米 = 90 px）
# 鼠标坐标同系（pygame.mouse.get_pos 已是"逻辑中心系"：原点屏幕中心、
# y 向上、单位 = 画布像素）——除以 PPM 即米，不要再减 W/2。
import pygame
import pygame_physics as phys

W, H, PPM = 800, 600, 90.0

N, LINK = 3, 0.95               # 节数、每节长度（米）
BASE = (-2.6, -2.2)             # 底座位置（米，左下角起步）


async def main():
    screen = pygame.display.set_mode((W, H))
    clock = pygame.time.Clock()
    world = phys.PhysicsWorld()

    # ── 底座（fixed，碰撞体 sensor：只做视觉锚点，不挡臂）──────────────
    base = world.insert(
        phys.RigidBodyBuilder("fixed", translation=BASE),
        phys.ColliderBuilder("cuboid", hx=0.2, hy=0.2, sensor=True))[0]

    # ── 臂：每节一个 dynamic 矩形，逐节用多体 revolute 关节串起来 ───────
    segments, parent, tip, angle = [], base, BASE, 0.0
    for i in range(N):
        angle += 0.12                                   # 每节多弯一点 → 微弯初态
        c, s = pygame.math.cos(angle), pygame.math.sin(angle)
        seg = world.insert(
            phys.RigidBodyBuilder("dynamic",
                                  translation=(tip[0] + c * LINK / 2,
                                               tip[1] + s * LINK / 2),
                                  rotation=angle, can_sleep=False),
            phys.ColliderBuilder("cuboid", hx=LINK / 2, hy=0.06, sensor=True))[0]
        # 父体锚点：第一节在底座中心，之后都在父节末端（+LINK/2）；
        # 子体锚点恒在自身左端（-LINK/2）——这样链才是"手",不是叠罗汉
        world.create_multibody_joint(
            "revolute", parent, seg,
            anchor1=(0.0, 0.0) if i == 0 else (LINK / 2, 0.0),
            anchor2=(-LINK / 2, 0.0),
            limits=(-2.6, 2.6))                         # 每节 ±150°，不自我对折
        segments.append(seg)
        parent = seg
        tip = (tip[0] + c * LINK, tip[1] + s * LINK)

    # ── 目标球（kinematic + sensor）：跟着鼠标瞬移，只当视觉靶 ──────────
    target = world.insert(
        phys.RigidBodyBuilder("kinematic", translation=tip),
        phys.ColliderBuilder("ball", radius=0.12, sensor=True))[0]

    # ── 调试线：joints=True 画出关节铰点 ────────────────────────────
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

        # 屏幕像素 → 米制（鼠标已在中心原点系，y 向上）
        mx, my = pygame.mouse.get_pos()
        goal = (mx / PPM, my / PPM)
        world.set_translation(target, goal)

        # 每帧解一次：让末节末端（局部 +LINK/2）落到 goal 上
        world.solve_ik(segments[-1], goal, offset=(LINK / 2, 0.0))

        world.step_frame(dt)
        phys.collect(world, draw, sink)
        with screen.render() as t:
            t.fill((236, 239, 244))
            t.draw_debug(renderer, sink)
        pygame.display.flip()
        await pygame.tasks.yield_now()
