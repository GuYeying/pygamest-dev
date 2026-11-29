# physics3d.py —— pygame_physics 3D 标准 example：复合形状（compound）、
# 斜坡滚球、道闸（revolute 关节，运行时改限位/马达）、钉角布（软体）、
# 范围查询推人，全部走 look-at 透视调试线（必须带深度附件）。
# 坐标契约：米制、y 向上、原点在世界中心；rotation 收欧拉角 (rx, ry, rz)。
import pygame
import pygame_physics as phys

W, H = 900, 640


async def main():
    screen = pygame.display.set_mode((W, H))
    clock = pygame.time.Clock()
    world = phys.PhysicsWorld3D()                   # 缺省 gravity=(0,-9.81,0)、dt=1/60

    # ── 地面 + 后挡墙 ─────────────────────────────────────────────
    world.insert(phys.RigidBodyBuilder3D("fixed", translation=(0, -0.5, 0)),
                 phys.ColliderBuilder3D("cuboid", hx=3.2, hy=0.5, hz=3.2))
    world.insert(phys.RigidBodyBuilder3D("fixed", translation=(0, 0.8, -3.2)),
                 phys.ColliderBuilder3D("cuboid", hx=3.2, hy=0.8, hz=0.2))

    # ── 复合形状：横杆 + 两端配重球（一个碰撞体 = 三个子形状）──────────
    world.insert(
        phys.RigidBodyBuilder3D("dynamic", translation=(-3.0, 3.0, 1.6), rotation=(0, 0, 0.3)),
        phys.ColliderBuilder3D("compound", parts=[
            phys.ColliderBuilder3D("cuboid", hx=0.9, hy=0.06, hz=0.06, density=0.5),
            phys.ColliderBuilder3D("ball", radius=0.22, translation=(0.9, 0, 0), density=2.0),
            phys.ColliderBuilder3D("ball", radius=0.22, translation=(-0.9, 0, 0), density=2.0),
        ]))

    # ── 斜坡（圆角方块转 20°）+ 从坡顶滚下的球 ──────────────────────
    world.insert(phys.RigidBodyBuilder3D("fixed", translation=(-1.4, 0.75, 0.0),
                                         rotation=(0, 0, -0.35)),
                 phys.ColliderBuilder3D("round_cuboid", hx=1.4, hy=0.08, hz=0.8,
                                        border_radius=0.06))
    world.insert(phys.RigidBodyBuilder3D("dynamic", translation=(-2.2, 1.9, 0.0)),
                 phys.ColliderBuilder3D("ball", radius=0.25, friction=0.35))

    # ── 道闸：立柱 + 抬杆，绕 z 轴转；先锁死，按 2 电动抬杆 ────────────
    gate_post = world.insert(phys.RigidBodyBuilder3D("fixed", translation=(2.2, 0.9, 2.6)),
                             phys.ColliderBuilder3D("capsule", half_height=0.8,
                                                    radius=0.09))[0]
    gate_leaf = world.insert(phys.RigidBodyBuilder3D("dynamic", translation=(3.2, 1.79, 2.6)),
                             phys.ColliderBuilder3D("cuboid", hx=1.0, hy=0.06, hz=0.08,
                                                    density=0.4))[0]
    gate_joint = world.create_joint("revolute", gate_post, gate_leaf, axis=(0, 0, 1),
                                    anchor1=(0.0, 0.89, 0.0), anchor2=(-1.0, 0.0, 0.0),
                                    limits=(-0.04, 0.04))
    gate_open = False

    # ── 布：约 2×1.4 米竖挂布，顶边两端钉住 ──────────────────────────
    cloth = world.insert_soft_body(
        phys.SoftBodyBuilder3D("cloth", origin=(0.2, 4.0, -1.8),
                               du=(0.14, 0, 0), dv=(0, -0.14, 0), nu=15, nv=11,
                               pinned_particles=[0, 14], mass=0.6))

    # ── 动作（键位与下面脚本化测试共用同一入口）───────────────────
    def gate_cycle():
        nonlocal gate_open
        gate_open = not gate_open
        if gate_open:                            # 放开限位 + 定速马达抬杆
            world.set_joint_limits(gate_joint, "ang_x", 0.0, 1.5)
            world.set_joint_motor(gate_joint, "ang_x", 2.0, None, 2000.0)
        else:                                    # 限位收回 + 马达停 → 重新锁死
            world.set_joint_limits(gate_joint, "ang_x", -0.04, 0.04)
            world.set_joint_motor(gate_joint, "ang_x", 0.0, None, 0.0)
        print(f"[gate] open={gate_open} 限位={world.joint_limits(gate_joint, 'ang_x')}")

    def blast(cx, cy, cz):
        hits = world.intersect_shape((cx, cy, cz), phys.ColliderBuilder3D("ball", radius=1.4))
        bodies = {world.collider_body(c) for c in hits} - {None}
        for b in bodies:                          # 命中刚体沿径向吃冲量
            bx, by, bz = world.translation(b)
            d = max(0.3, pygame.math.sqrt((bx - cx) ** 2 + (by - cy) ** 2 + (bz - cz) ** 2))
            world.apply_impulse(b, ((bx - cx) / d * 6.0, 4.0 + (by - cy) / d * 4.0,
                                    (bz - cz) / d * 6.0))
        print(f"[blast] 命中 {len(hits)} 个碰撞体 / {len(bodies)} 个刚体")

    # ── 调试线：look-at 透视 + 深度附件（3D 硬契约）─────────────────
    draw = phys.DebugDraw3D(collider_shapes=True, contacts=True, joints=True, soft_bodies=True)
    sink = phys.LineSink3D()
    renderer = phys.DebugLinesRenderer3D(eye=(0.0, 2.4, 5.6), target=(0.0, 0.9, 0.4),
                                         fov=1.0)

    frame = 0
    while True:
        dt = clock.tick(60) / 1000.0
        for e in pygame.event.get():
            if e.type == pygame.event.QUIT:
                return
            if e.type == pygame.event.KEYDOWN and e.key == pygame.key.K_ESCAPE:
                return
            if e.type == pygame.event.KEYDOWN and e.key == pygame.key.K_2:
                gate_cycle()
            if e.type == pygame.event.KEYDOWN and e.key == pygame.key.K_3:
                blast(-3.0, 0.4, 1.6)             # 哑铃处放范围球推一把

        world.step_frame(dt)
        frame += 1
        if frame % 30 == 0:
            print(f"[contact] 接触对 {len(world.contact_pairs())}  "
                  f"刚体 {world.num_bodies()}  碰撞体 {world.num_colliders()}  "
                  f"软体粒子 {world.soft_body_particle_count(cloth)}")
        phys.collect3d(world, draw, sink)

        with screen.render() as t:
            t.fill((232, 236, 243))
            t.draw_debug_3d(renderer, sink)
        pygame.display.flip()
        await pygame.tasks.yield_now()











