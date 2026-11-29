# softbody.py —— pygame_physics 原生软体（rapier 0.36 deformable body）标准
# example：压力 blob（area 保持充气）、果冻板（三角网格）、软盘、软绳，
# 加一个楔形障碍与点击生成。软体自带隐藏根刚体与碰撞面，靠粒子约束维持
# 体积，撞上静物会被压扁再弹回。
# 坐标契约：米制、y 向上、原点在视口中心；调试线相机 = world→画布纯缩放。
import pygame
import pygame_physics as phys

W, H, PPM = 800, 600, 50.0           # 画布 + 像素/米（1 米 = 50 px）


async def main():
    screen = pygame.display.set_mode((W, H))
    clock = pygame.time.Clock()
    world = phys.PhysicsWorld()                     # 缺省 gravity=(0,-9.81)、dt=1/60

    # ── 实验台：地面 + 两侧墙（静物；软体按粒子半径与它们软接触）──────
    for pos, half in (((0.0, -5.0), (8.0, 0.3)), ((-7.7, -1.5), (0.3, 4.0)),
                      ((7.7, -1.5), (0.3, 4.0))):
        world.insert(
            phys.RigidBodyBuilder("fixed", translation=pos),
            phys.ColliderBuilder("cuboid", hx=half[0], hy=half[1]))

    # 楔形障碍：blob 落到坡面会被挤偏
    world.insert(
        phys.RigidBodyBuilder("fixed", translation=(2.6, -3.0)),
        phys.ColliderBuilder("triangle", x1=-1.0, y1=-1.2, x2=1.0, y2=-1.2, x3=-1.0, y3=1.2))

    # ── 软体一：压力 blob（面积保持 + 目标倍率 > 1 = 充气，弹得高）────
    # softness 走全族自然频率（Hz）/ 阻尼比；self_contacts 让它压扁时表面
    # 自己顶住自己，不会折进去。
    blob = world.insert_soft_body(
        phys.SoftBodyBuilder("disk", center=(0.0, 3.0), radius=0.9, particles=24,
                             edge_frequency=25.0, volume_factor=1.15,
                             self_contacts=True, mass=0.4))

    # ── 软体二：果冻板（三角网格，cell 边可见内部结构）──────────────
    jelly = world.insert_soft_body(
        phys.SoftBodyBuilder("grid", center=(-4.0, 3.8), half_extents=(1.0, 0.5),
                             nx=7, ny=4, edge_frequency=30.0, mass=0.3))

    # ── 软体三：软盘（频率低 = 一落地就摊平）+ 软绳 ────────────────
    world.insert_soft_body(
        phys.SoftBodyBuilder("disk", center=(-0.2, 4.6), radius=0.6, particles=16,
                             edge_frequency=12.0, mass=0.5))
    world.insert_soft_body(
        phys.SoftBodyBuilder("rope", start=(6.4, 4.8), end=(6.4, -1.4), particles=14,
                             mass=0.2))

    # ── 软体四：任意多边形（自己给闭合轮廓——圆环/花瓣/不规则块都行）──
    ring = [(pygame.math.cos(i * pygame.math.tau / 12),
             pygame.math.sin(i * pygame.math.tau / 12)) for i in range(12)]
    world.insert_soft_body(
        phys.SoftBodyBuilder("polygon",
                             points=[(5.0 + 0.5 * c, 5.2 + 0.7 * s) for c, s in ring],
                             edge_frequency=16.0))

    # ── 调试线三件套（每帧复用零分配）────────────────────────────
    # soft_stress：软体元素线按载荷着色（松弛 → 受载渐变）
    draw = phys.DebugDraw(collider_shapes=True, soft_bodies=True, soft_stress=True)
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
                if e.key == pygame.key.K_SPACE:       # 打印 blob 包围盒（粒子态查询）
                    pts = world.soft_body_particles(blob)
                    xs = [p[0] for p in pts]
                    ys = [p[1] for p in pts]
                    print(f"[blob] {len(pts)} 粒子，宽 {max(xs) - min(xs):.2f} 米，"
                          f"高 {max(ys) - min(ys):.2f} 米")
            if e.type == pygame.event.MOUSEBUTTONDOWN:   # 点击处丢一颗软 blob
                mx, my = pygame.mouse.get_pos()
                world.insert_soft_body(
                    phys.SoftBodyBuilder("disk",
                                         center=((mx - W / 2) / PPM, (H / 2 - my) / PPM),
                                         radius=0.45, particles=14,
                                         edge_frequency=18.0))

        world.step_frame(dt)
        phys.collect(world, draw, sink)

        with screen.render() as t:
            t.fill((236, 239, 244))
            t.draw_debug(renderer, sink)              # 叠加通道：会话之后、flip 之前
        pygame.display.flip()
        await pygame.tasks.yield_now()
