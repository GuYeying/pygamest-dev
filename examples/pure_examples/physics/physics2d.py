# physics2d.py —— pygame_physics 2D 标准 example（全要素）：
# 碰撞体五型（cuboid / ball / capsule / segment / triangle）、碰撞分组、
# 单向平台（升时穿过 / 落后站住，靠运行期改分组）、移动平台（kinematic
# 载物）、弹簧关节、冲量与射线查询。
# 坐标契约：米制、y 向上、原点在视口中心；调试线相机 = world→画布纯缩放。
import pygame
import pygame_physics as phys

W, H, PPM = 800, 600, 50.0           # 画布 + 像素/米（1 米 = 50 px）

# 碰撞分组位（位掩码语义：A 与 B 碰撞 ⇔ A.memberships 含于 B.filter，反之亦然）
WORLD, ACTOR, ONEWAY = 1, 2, 4       # 世界静物 / 玩法物体 / 单向平台
SOLID = WORLD | ACTOR | ONEWAY       # 物体缺省：撞静物、撞彼此、也认单向平台
FREE = WORLD | ACTOR                 # 穿越态：暂时不认单向平台


async def main():
    screen = pygame.display.set_mode((W, H))
    clock = pygame.time.Clock()
    world = phys.PhysicsWorld()                     # 缺省 gravity=(0,-9.81)、dt=1/60

    # ── 世界静物：地面 + 两侧墙（只跟 ACTOR 组碰）────────────────────
    for pos, half in (((0.0, -4.0), (8.0, 0.3)), ((-7.8, -0.5), (0.2, 3.5)),
                      ((7.8, -0.5), (0.2, 3.5))):
        world.insert(
            phys.RigidBodyBuilder("fixed", translation=pos),
            phys.ColliderBuilder("cuboid", hx=half[0], hy=half[1],
                                 groups_memberships=WORLD, groups_filter=ACTOR))

    # ── 碰撞体五型 ────────────────────────────────────────────────
    # capsule：直立角色（lock_rotations 锁姿态，落地不倒）
    world.insert(
        phys.RigidBodyBuilder("dynamic", translation=(-6.0, 3.2), lock_rotations=True),
        phys.ColliderBuilder("capsule", half_height=0.5, radius=0.3,
                             groups_memberships=ACTOR, groups_filter=SOLID))

    # segment：斜面横杆（zero 厚度线段，倾斜靠刚体 rotation）+ 挡墙，
    # 小球滑下来撞墙、停在斜面上
    world.insert(
        phys.RigidBodyBuilder("fixed", translation=(-3.4, 2.3), rotation=0.18),
        phys.ColliderBuilder("segment", ax=-1.0, ay=0.0, bx=1.0, by=0.0,
                             groups_memberships=WORLD, groups_filter=ACTOR))
    world.insert(
        phys.RigidBodyBuilder("fixed", translation=(-4.6, 2.3)),
        phys.ColliderBuilder("cuboid", hx=0.06, hy=0.7,
                             groups_memberships=WORLD, groups_filter=ACTOR))
    world.insert(
        phys.RigidBodyBuilder("dynamic", translation=(-2.6, 3.4)),
        phys.ColliderBuilder("ball", radius=0.28, friction=0.4,
                             groups_memberships=ACTOR, groups_filter=SOLID))

    # triangle：斜坡三角（三顶点给相对坐标），球从坡顶滚下
    world.insert(
        phys.RigidBodyBuilder("fixed", translation=(-1.6, -1.4)),
        phys.ColliderBuilder("triangle", x1=-1.6, y1=-1.2, x2=1.6, y2=-1.2,
                             x3=-1.6, y3=1.2,
                             groups_memberships=WORLD, groups_filter=ACTOR))
    world.insert(
        phys.RigidBodyBuilder("dynamic", translation=(-2.6, 0.4)),
        phys.ColliderBuilder("ball", radius=0.3,
                             groups_memberships=ACTOR, groups_filter=SOLID))

    # cuboid：三块堆叠（filter 含 ACTOR 才会彼此支撑，否则会互相穿过）
    for i in range(3):
        world.insert(
            phys.RigidBodyBuilder("dynamic", translation=(1.6, -3.6 + i * 0.7)),
            phys.ColliderBuilder("cuboid", hx=0.35, hy=0.35, friction=0.7,
                                 groups_memberships=ACTOR, groups_filter=SOLID))

    # ── 单向平台：升时穿过、落后站住 ───────────────────────────────
    # 平台属 ONEWAY 组、只认 ACTOR；小球升途中 filter 摘掉 ONEWAY 位即穿越，
    # 落回时再挂上 → 同一平台"从下面能穿、从上面能站"。
    world.insert(
        phys.RigidBodyBuilder("fixed", translation=(3.2, 0.0)),
        phys.ColliderBuilder("cuboid", hx=1.8, hy=0.1,
                             groups_memberships=ONEWAY, groups_filter=ACTOR))
    launcher_body, launcher_collider = world.insert(
        phys.RigidBodyBuilder("dynamic", translation=(3.2, -3.2), linvel=(0.0, 11.0)),
        phys.ColliderBuilder("ball", radius=0.3,
                             groups_memberships=ACTOR, groups_filter=FREE))

    # ── 传感器：只报事件、不挡路（events=True 才进 drain_events）────────
    world.insert(
        phys.RigidBodyBuilder("fixed", translation=(3.2, 2.4)),
        phys.ColliderBuilder("cuboid", hx=0.6, hy=0.06, sensor=True, events=True,
                             groups_memberships=WORLD, groups_filter=ACTOR))

    # ── 移动平台：kinematic 刚体靠速度往返，把上面的箱子一起带走 ─────────
    plat_body = world.insert(
        phys.RigidBodyBuilder("kinematic", translation=(5.6, -2.4), linvel=(1.0, 0.0)),
        phys.ColliderBuilder("cuboid", hx=1.0, hy=0.12,
                             groups_memberships=WORLD, groups_filter=ACTOR))[0]
    world.insert(
        phys.RigidBodyBuilder("dynamic", translation=(5.6, -1.95)),
        phys.ColliderBuilder("cuboid", hx=0.3, hy=0.15, friction=1.0,
                             groups_memberships=ACTOR, groups_filter=SOLID))

    # ── 弹簧关节：固定锚点 + 悬挂小球 ──────────────────────────────
    anchor_body = world.insert(
        phys.RigidBodyBuilder("fixed", translation=(-0.8, 5.2)),
        phys.ColliderBuilder("cuboid", hx=0.05, hy=0.05, sensor=True))[0]
    bob_body = world.insert(
        phys.RigidBodyBuilder("dynamic", translation=(0.0, 4.4)),
        phys.ColliderBuilder("ball", radius=0.25))[0]
    world.create_joint("spring", anchor_body, bob_body,
                       rest_length=1.2, stiffness=800.0, damping=12.0)

    # ── 调试线三件套（每帧复用零分配）────────────────────────────
    draw = phys.DebugDraw()                          # 缺省 = 形状 + 接触点
    draw.set_mode(joints=True)                       # 再加关节线（弹簧可见）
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
            if e.type == pygame.event.MOUSEBUTTONDOWN:
                world.apply_impulse(launcher_body, (0.0, 8.5))      # 重新起跳
                mx, my = pygame.mouse.get_pos()                    # 射线：屏幕 → 米制
                hit = world.cast_ray(((mx - W / 2) / PPM, (H / 2 - my) / PPM), (0.0, -1.0))
                print("[ray]", None if hit is None else f"撞到 collider {hit[0]}，{hit[1]:.2f} 米")

        # 单向门控：上升 → 摘掉 ONEWAY 位（穿过平台）；上升结束 → 挂回
        rising = world.linvel(launcher_body)[1] > 0.0
        world.set_collider_groups(launcher_collider, ACTOR, FREE if rising else SOLID)
        # 移动平台往返：越界即反转线速度（kinematic 速度直驱）
        if abs(world.translation(plat_body)[0] - 5.6) > 1.5:
            world.set_linvel(plat_body, (-world.linvel(plat_body)[0], 0.0))

        world.step_frame(dt)
        for kind, c1, c2 in world.drain_events():          # 传感器进/出报事件
            print("[event]", kind, c1, c2)
        phys.collect(world, draw, sink)

        with screen.render() as t:
            t.fill((236, 239, 244))
            t.draw_debug(renderer, sink)              # 叠加通道：会话之后、flip 之前
        pygame.display.flip()
        await pygame.tasks.yield_now()
