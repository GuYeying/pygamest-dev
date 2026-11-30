# 2d/soft_body.py —— 2D 软体（原生可变形体，不是刚体拼弹簧）
#
# 四种形态一次看全：
#   圆盘 disk   —— 边界粒子围成闭合面，volume_factor > 1 就是"充气压力 blob"
#   网格 grid   —— 三角网格板，edge_frequency 越低越软（落地就摊平）
#   软绳 rope   —— 两端自由的一串粒子，会自己垂下来、缠在障碍上
#   多边形 polygon —— 自己给闭合轮廓（这里给个星形）
#
# 按键：空格 打印第一个 blob 的包围盒（粒子态查询）
#      鼠标左键 在光标处生成一颗小 blob
# 调试线 soft_stress=True：软体元素按载荷着色，松弛的是浅色、受载变亮
#
# 坐标契约：米制、y 向上、原点在视口中心（画布 800×600，1 米 = 50 px）
import pygame
import pygame_physics as phys

W, H, PPM = 800, 600, 50.0


async def main():
    screen = pygame.display.set_mode((W, H))
    clock = pygame.time.Clock()
    world = phys.PhysicsWorld()

    # ── 实验台 ────────────────────────────────────────────────────
    for pos, half in (((0.0, -5.0), (8.0, 0.3)), ((-7.7, -1.5), (0.3, 4.0)),
                      ((7.7, -1.5), (0.3, 4.0))):
        world.insert(phys.RigidBodyBuilder("fixed", translation=pos),
                     phys.ColliderBuilder("cuboid", hx=half[0], hy=half[1]))
    # 楔形障碍：让软绳能挂住、blob 能被挤到一边
    world.insert(phys.RigidBodyBuilder("fixed", translation=(2.4, -3.0)),
                 phys.ColliderBuilder("triangle", x1=-1.0, y1=-1.2,
                                      x2=1.0, y2=-1.2, x3=-1.0, y3=1.2))

    # ── 圆盘 + 压力：volume_factor 1.2 = 目标面积放大 20%（像打满气）────
    blob = world.insert_soft_body(
        phys.SoftBodyBuilder("disk", center=(-3.6, 3.4), radius=0.9, particles=24,
                             edge_frequency=25.0, volume_factor=1.2,
                             self_contacts=True, mass=0.4))

    # ── 网格板：frequency 12 很软（落地摊平），30 就硬得多 ──────────────
    world.insert_soft_body(
        phys.SoftBodyBuilder("grid", center=(-0.4, 3.8), half_extents=(0.9, 0.5),
                             nx=7, ny=4, edge_frequency=12.0, mass=0.3))

    # ── 软绳：12 个粒子，从高处垂到障碍上 ─────────────────────────────
    world.insert_soft_body(
        phys.SoftBodyBuilder("rope", start=(2.2, 4.6), end=(3.4, -1.4),
                             particles=12, mass=0.2))

    # ── 多边形：星形轮廓（逆时针给点），自己闭合 ─────────────────────
    star = []
    for i in range(10):
        r = 0.7 if i % 2 == 0 else 0.32
        a = i * 6.2831853 / 10.0
        star.append((5.4 + r * pygame.math.cos(a), 4.0 + r * pygame.math.sin(a)))
    world.insert_soft_body(phys.SoftBodyBuilder("polygon", points=star,
                                               edge_frequency=18.0, mass=0.3))

    # ── 调试线：软体元素线框 + 载荷着色 + 碰撞轮廓 ─────────────────────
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
                if e.key == pygame.key.K_SPACE:
                    report_blob(world, blob)
            if e.type == pygame.event.MOUSEBUTTONDOWN:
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
            t.draw_debug(renderer, sink)
        pygame.display.flip()
        await pygame.tasks.yield_now()


def report_blob(world, blob):
    """粒子态查询：读回全部粒子坐标，算包围盒与当前面积。"""
    pts = world.soft_body_particles(blob)
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    print(f"[blob] {len(pts)} 粒子  宽 {max(xs) - min(xs):.2f} 米  "
          f"高 {max(ys) - min(ys):.2f} 米  面积 {world.soft_body_volume(blob):.3f} ㎡")
