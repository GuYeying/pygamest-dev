# physics_controls.py —— pygame_physics 运行时操控标准 example：
# 碰撞体换形状（保留句柄）、关节运行时改限位/马达/开关、软体运行时钉点抓放、
# 全量接触统计、范围查询（intersect_shape）推人。
# 坐标契约：米制、y 向上、原点在视口中心；调试线相机 = world→画布纯缩放。
import pygame
import pygame_physics as phys

W, H, PPM = 800, 600, 50.0           # 画布 + 像素/米（1 米 = 50 px）

GATE_LOCKED, GATE_MOTOR, GATE_FREE = 0, 1, 2     # 闸门三态


async def main():
    screen = pygame.display.set_mode((W, H))
    clock = pygame.time.Clock()
    world = phys.PhysicsWorld()                     # 缺省 gravity=(0,-9.81)、dt=1/60

    # ── 实验台：地面 + 两侧墙 ──────────────────────────────────────
    for pos, half in (((0.0, -4.6), (8.0, 0.3)), ((-7.8, -1.0), (0.2, 3.6)),
                      ((7.8, -1.0), (0.2, 3.6))):
        world.insert(
            phys.RigidBodyBuilder("fixed", translation=pos),
            phys.ColliderBuilder("cuboid", hx=half[0], hy=half[1]))

    # ── 左：变形体（按 1 在 方块 / 球 / 胶囊 之间换形状）──────────────
    morph_body, morph_col = world.insert(
        phys.RigidBodyBuilder("dynamic", translation=(-5.6, 2.4)),
        phys.ColliderBuilder("cuboid", hx=0.5, hy=0.5, density=1.0))
    morph_shapes = [
        ("cuboid", phys.ColliderBuilder("cuboid", hx=0.5, hy=0.5)),
        ("ball", phys.ColliderBuilder("ball", radius=0.55)),
        ("capsule", phys.ColliderBuilder("capsule", half_height=0.5, radius=0.3)),
    ]
    morph_index = 0

    # ── 中：闸门（柱 + 门板，revolute 关节；限位/马达/开关都运行时改）──
    gate_post = world.insert(
        phys.RigidBodyBuilder("fixed", translation=(-1.6, 1.0)),
        phys.ColliderBuilder("ball", radius=0.12))[0]
    gate_leaf = world.insert(
        phys.RigidBodyBuilder("dynamic", translation=(-0.5, 1.0)),
        phys.ColliderBuilder("cuboid", hx=1.1, hy=0.09, density=0.5))[0]
    gate_joint = world.create_joint("revolute", gate_post, gate_leaf,
                                    anchor1=(0.0, 0.0), anchor2=(-1.1, 0.0),
                                    limits=(-0.04, 0.04))
    gate_state = GATE_LOCKED

    # ── 右：软体板（运行时钉住顶边两点挂着，按 3 松手 / 按 4 拉回）────
    jelly = world.insert_soft_body(
        phys.SoftBodyBuilder("grid", center=(5.4, 3.4), half_extents=(0.9, 0.5),
                             nx=7, ny=4, edge_frequency=22.0, mass=0.3))
    pts = world.soft_body_particles(jelly)
    top = max(p[1] for p in pts)
    row = [i for i, p in enumerate(pts) if p[1] > top - 1e-4]          # 顶边一排
    hangers = [min(row, key=lambda i: pts[i][0]),                     # 左上、右上两角
               max(row, key=lambda i: pts[i][0])]
    for i in hangers:
        world.set_particle_pinned(jelly, i, True)

    # ── 靶堆：三个箱子摞成金字塔（空格范围查询的冲击目标）────────────
    for x, y in ((2.55, -3.85), (3.45, -3.85), (3.0, -3.05)):
        world.insert(
            phys.RigidBodyBuilder("dynamic", translation=(x, y)),
            phys.ColliderBuilder("cuboid", hx=0.42, hy=0.42, density=0.6))

    # ── 动作（键位与下面脚本化测试共用同一入口）───────────────────
    def morph_next():
        nonlocal morph_index
        morph_index = (morph_index + 1) % len(morph_shapes)
        name, builder = morph_shapes[morph_index]
        world.set_collider_shape(morph_col, builder)      # 句柄不变，质量属性刷新
        m = world.mass(morph_body)
        cx, cy = world.center_of_mass(morph_body)
        print(f"[morph] {name}  mass={m:.2f}  质心=({cx:.2f}, {cy:.2f})")

    def gate_cycle():
        nonlocal gate_state
        gate_state = (gate_state + 1) % 3
        if gate_state == GATE_LOCKED:                     # 锁死：限位收回 + 马达停
            world.set_joint_limits(gate_joint, "ang_x", -0.04, 0.04)
            world.set_joint_motor(gate_joint, "ang_x", 0.0, None, 0.0)
            world.set_joint_enabled(gate_joint, True)
        elif gate_state == GATE_MOTOR:                    # 电动开：放开限位 + 定速抬杆
            world.set_joint_limits(gate_joint, "ang_x", 0.0, 1.5)
            world.set_joint_motor(gate_joint, "ang_x", 3.0, None, 3000.0)
        else:                                             # 断电：关节停用，门板自由摆
            world.set_joint_enabled(gate_joint, False)
        print(f"[gate] 0=锁死 1=电动 2=断电 → {gate_state}，"
              f"限位={world.joint_limits(gate_joint, 'ang_x')}，"
              f"马达={world.joint_motor(gate_joint, 'ang_x')}")

    def soft_toggle():
        holding = world.particle_is_pinned(jelly, hangers[0])
        for i in hangers:
            world.set_particle_pinned(jelly, i, not holding)
            if not holding:                               # 重新钉住时给回原位置
                world.set_particle_kinematic_target(jelly, i, pts[i])
        print("[soft] " + ("松开掉落" if holding else "钉回原位"))

    def blast(cx, cy):
        hits = world.intersect_shape((cx, cy), phys.ColliderBuilder("ball", radius=0.8))
        bodies = {world.collider_body(c) for c in hits} - {None}
        for b in bodies:                                  # 命中刚体沿径向吃冲量
            bx, by = world.translation(b)
            d = max(0.2, pygame.math.sqrt((bx - cx) ** 2 + (by - cy) ** 2))
            world.apply_impulse(b, ((bx - cx) / d * 6.0, (by - cy) / d * 4.0))
        print(f"[blast] ({cx:.1f}, {cy:.1f}) 命中 {len(hits)} 个碰撞体 / {len(bodies)} 个刚体")

    # ── 调试线三件套（每帧复用零分配）────────────────────────────
    draw = phys.DebugDraw(collider_shapes=True, contacts=True, joints=True, soft_bodies=True)
    sink = phys.LineSink()
    renderer = phys.DebugLinesRenderer()
    renderer.set_mvp(pygame.math.mat4_scale(2.0 * PPM / W, 2.0 * PPM / H, 1.0))

    frame = 0
    while True:
        dt = clock.tick(60) / 1000.0
        for e in pygame.event.get():
            if e.type == pygame.event.QUIT:
                return
            if e.type == pygame.event.KEYDOWN and e.key == pygame.key.K_ESCAPE:
                return
            if e.type == pygame.event.KEYDOWN and e.key == pygame.key.K_1:
                morph_next()
            if e.type == pygame.event.KEYDOWN and e.key == pygame.key.K_2:
                gate_cycle()
            if e.type == pygame.event.KEYDOWN and e.key == pygame.key.K_3:
                soft_toggle()
            if e.type == pygame.event.KEYDOWN and e.key == pygame.key.K_SPACE:
                mx, my = pygame.mouse.get_pos()           # 屏幕 → 米制
                blast((mx - W / 2) / PPM, (H / 2 - my) / PPM)

        world.step_frame(dt)
        frame += 1
        if frame % 30 == 0:                       # 全量接触统计（每半秒一次）
            print(f"[contact] 接触对 {len(world.contact_pairs())}  "
                  f"变形体参与 {len(world.contact_pairs_with(morph_col))}")
        phys.collect(world, draw, sink)

        with screen.render() as t:
            t.fill((236, 239, 244))
            t.draw_debug(renderer, sink)
        pygame.display.flip()
        await pygame.tasks.yield_now()
