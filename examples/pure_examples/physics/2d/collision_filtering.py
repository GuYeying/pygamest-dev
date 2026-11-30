# 2d/collision_filtering.py —— 谁撞谁：分组、单向平台、传感器、移动平台载物
#
# 四个互不干扰的小实验，同一个世界：
#   左  分组：两组小球互相穿过（memberships / filter 位掩码）
#   中  单向平台：从下面能穿上、从上面能站住（运行期改分组）
#   右  传感器：只报事件、不挡路（events=True + drain_events）
#   下  移动平台：kinematic 刚体把箱子和球一起带着走
#
# 分组语义：A 与 B 相撞 ⇔ A.memberships ⊆ B.filter 且 B.memberships ⊆ A.filter
#
# 坐标契约：米制、y 向上、原点在视口中心（画布 800×600，1 米 = 50 px）
import pygame
import pygame_physics as phys

W, H, PPM = 800, 600, 50.0

WORLD, ACTOR, GHOST, ONEWAY = 1, 2, 4, 8      # 四个组位
SOLID = WORLD | ACTOR | GHOST | ONEWAY        # 万物默认：谁都认


async def main():
    screen = pygame.display.set_mode((W, H))
    clock = pygame.time.Clock()
    world = phys.PhysicsWorld()

    # ── 场地 ──────────────────────────────────────────────────────
    world.insert(phys.RigidBodyBuilder("fixed", translation=(0.0, -5.2)),
                 phys.ColliderBuilder("cuboid", hx=8.0, hy=0.3))

    # ── 实验一：分组互斥（同色一组，两组之间互不碰撞）─────────────────
    # 红组 filter 只含 RED 位，蓝组只含 BLUE 位 → 两组各走各的，穿过也不碰
    RED, BLUE = 16, 32
    for i in range(4):
        y = 0.2 + i * 0.7
        # 红球向右、蓝球向左，同一高度迎面而过：filter 里没有对方那一组，
        # 于是两排球直接穿插（重力缩放 0 = 悬空水平漂）
        for pos, vel, group in (((-6.6, y), (1.4, 0.0), RED),
                                ((-1.8, y + 0.35), (-1.4, 0.0), BLUE)):
            body = world.insert(
                phys.RigidBodyBuilder("dynamic", translation=pos, linvel=vel),
                phys.ColliderBuilder("ball", radius=0.22,
                                     groups_memberships=group, groups_filter=group))[0]
            world.set_gravity_scale(body, 0.0)      # 悬空：只水平漂，不被重力拉下去

    # ── 实验二：单向平台（平台属 ONEWAY，只认 ACTOR）──────────────────
    world.insert(phys.RigidBodyBuilder("fixed", translation=(0.6, -2.2)),
                 phys.ColliderBuilder("cuboid", hx=1.6, hy=0.1,
                                      groups_memberships=ONEWAY, groups_filter=ACTOR))
    # 玩家球：上升途中摘掉 ONEWAY 位（穿越），下落时挂回（站住）
    player_body, player_col = world.insert(
        phys.RigidBodyBuilder("dynamic", translation=(0.6, -4.4), linvel=(0.0, 9.0)),
        phys.ColliderBuilder("ball", radius=0.26,
                             groups_memberships=ACTOR,
                             groups_filter=WORLD | ACTOR))

    # ── 实验三：传感器（sensor 只报事件不挡路，events 才进 drain_events）──
    world.insert(phys.RigidBodyBuilder("fixed", translation=(4.6, 0.6)),
                 phys.ColliderBuilder("cuboid", hx=1.2, hy=0.9,
                                      sensor=True, events=True))
    # 一颗 kinematic 球在框内上下穿过（框不挡它，只有 started / stopped 事件）
    probe = world.insert(
        phys.RigidBodyBuilder("kinematic", translation=(4.6, -1.2), linvel=(0.0, 1.2)),
        phys.ColliderBuilder("ball", radius=0.2))[0]

    # ── 实验四：移动平台载物（kinematic 速度直驱，箱子靠摩擦被带走）─────
    platform = world.insert(
        phys.RigidBodyBuilder("kinematic", translation=(4.4, -3.6), linvel=(1.0, 0.0)),
        phys.ColliderBuilder("cuboid", hx=1.3, hy=0.12))[0]
    world.insert(phys.RigidBodyBuilder("dynamic", translation=(4.4, -3.1)),
                 phys.ColliderBuilder("cuboid", hx=0.28, hy=0.28, friction=1.0))

    # ── 调试线：形状 + 接触 + 关节 ─────────────────────────────────
    draw = phys.DebugDraw(collider_shapes=True, contacts=True)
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
                if e.key == pygame.key.K_SPACE:              # 让玩家球重新起跳
                    world.apply_impulse(player_body, (0.0, 6.0))

        # 单向门控：只要还往上飞就摘掉 ONEWAY 位，往下落时挂回
        rising = world.linvel(player_body)[1] > 0.0
        face = WORLD | ACTOR if rising else SOLID
        world.set_collider_groups(player_col, ACTOR, face)

        # 探针球在框内上下往返（kinematic，位移由速度决定）
        if abs(world.translation(probe)[1] - 0.6) > 1.6:
            world.set_linvel(probe, (0.0, -world.linvel(probe)[1]))

        # 平台到边掉头
        if abs(world.translation(platform)[0] - 4.4) > 1.8:
            world.set_linvel(platform, (-world.linvel(platform)[0], 0.0))

        world.step_frame(dt)

        # 传感器进/出（只有 events=True 的碰撞体报）
        for kind, c1, c2 in world.drain_events():
            print(f"[sensor] {kind}  collider {c1} ↔ {c2}")

        phys.collect(world, draw, sink)
        with screen.render() as t:
            t.fill((236, 239, 244))
            t.draw_debug(renderer, sink)
        pygame.display.flip()
        await pygame.tasks.yield_now()

