# 2d/fluid.py —— 2D 粒子流体（SPH）+ 刚体耦合
#
# salva2d 的 DFSPH 求解器：粒子不是刚体，用密度/压力约束维持体积。
# 这里灌一池水、往里丢刚体方块，看水花被挤出、方块沉底又被水托住。
#
# ⚠️ 边界定约：salva 没有独立边界斥力，add_boundary_cuboid 在冲击场景会漏。
#    容器一律用 rapier 静物（fixed cuboid）+ step(dt, solid) 耦合来做——
#    DC 投影是硬拦截，任意 collider 形状都能当水槽。
#
# 按键：空格 在关口上方再注一股水    T 暂停/恢复流体推进（调度器开关）
#
# 坐标契约：米制、y 向上、原点在视口中心（画布 800×600，1 米 = 50 px）
import pygame
import pygame_physics as phys

gfx = pygame.gfxdraw     # 子模块按属性取（嵌入解释器里 pygame 不是包，不能写 import pygame.gfxdraw）

W, H, PPM = 800, 600, 50.0

# 容器：U 形水槽 + 中间一块拦水的斜板
TANK = [((0.0, -4.6), (5.6, 0.2)),       # 槽底（居中，跨 -5.6 ~ +5.6）
        ((-5.6, -1.0), (0.2, 3.8)),      # 左壁
        ((5.6, -1.0), (0.2, 3.8))]       # 右壁


async def main():
    screen = pygame.display.set_mode((W, H))
    clock = pygame.time.Clock()

    # ── 刚体世界：容器 + 斜板 + 掉进去的方块 ────────────────────────
    solid = phys.PhysicsWorld()
    for pos, half in TANK:
        solid.insert(phys.RigidBodyBuilder("fixed", translation=pos),
                     phys.ColliderBuilder("cuboid", hx=half[0], hy=half[1]))
    solid.insert(phys.RigidBodyBuilder("fixed", translation=(-1.2, -2.2), rotation=0.42),
                 phys.ColliderBuilder("cuboid", hx=1.4, hy=0.14))

    # ── 流体世界：粒子半径 0.09 米，核半径 = radius × smoothing × 2 ────
    fluid = phys.FluidWorld2D(particle_radius=0.09, smoothing_factor=2.0)
    # 注水：corner 是左下角、dims 是长宽（米），spacing 缺省 = 2×粒子半径
    water = fluid.add_fluid_cuboid(corner=(-4.6, -3.0), dims=(9.0, 3.4), spacing=0.19)

    # ── 刚体方块（动态，会被水推 + 把水挤开）──────────────────────────
    boxes = []
    for i in range(6):
        boxes.append(solid.insert(
            phys.RigidBodyBuilder("dynamic", translation=(-3.6 + i * 1.5, 2.6)),
            phys.ColliderBuilder("cuboid", hx=0.22, hy=0.22, density=0.9))[0])

    # ── 绘制：粒子用一串圆片，圆片缓冲只建一次 ────────────────────────
    cam = pygame.render.game_camera_ortho(int(W / PPM), int(H / PPM), W, H)   # 逻辑画布 = 米
    dot = gfx.gen_circle(0.105)                                     # 略大于粒子半径，粒间相叠成连续水面

    draw = phys.DebugDraw(collider_shapes=True)                     # 刚体轮廓 = 容器与方块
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
                if e.key == pygame.key.K_SPACE:                     # 再注一股
                    water2 = fluid.add_fluid_cuboid(corner=(-0.6, 3.4),
                                                    dims=(1.2, 0.9), spacing=0.19)
                    print(f"[fluid] 注水 {fluid.fluid_particle_count(water2)} 粒子")
                if e.key == pygame.key.K_t:                         # 调度器暂停
                    running = phys.scheduler_status().get("fluid")
                    phys.scheduler_enable("fluid", not running)
                    print(f"[fluid] 推进 → {not running}")

        # 先推进刚体，再带着刚体当前位姿推进流体（耦合边界按位姿重采样）
        solid.step_frame(dt)
        fluid.step(dt, solid)

        positions, _velocities = fluid.fluid_particles(water)
        phys.collect(solid, draw, sink)

        with screen.render() as t:
            t.fill((18, 24, 36))
            # ① 粒子：切到米制正交相机，逐颗画圆片
            gfx.set_camera(t, cam)
            for i in range(0, len(positions), 2):
                gfx.draw_batch(t, dot,
                               transform=pygame.math.mat4_translation(
                                   positions[i], positions[i + 1], 0.0),
                               color=(70, 140, 235, 235))
            gfx.clear_camera(t)
            # ② 叠加：刚体轮廓（自己的世界→画布矩阵）
            t.draw_debug(renderer, sink)
        pygame.display.flip()
        await pygame.tasks.yield_now()

