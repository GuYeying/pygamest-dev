# 2d/character_controller.py —— 角色控制器：斜坡、台阶、贴墙滑、下坡吸附
#
# 自己写射线解算很麻烦，rapier 的 KinematicCharacterController 直接给答案：
# 你只提交"想走多远"，它返回"实际走了多远 + 是否着地"。
#
# 关卡从左到右：平地 → 30° 缓坡 → 三级台阶 → 陡坡（爬不上，会滑）→ 墙。
# 控制：A / D 左右走（或 ← / →），空格 跳
#
# 坐标契约：米制、y 向上、原点在视口中心（画布 900×600，1 米 = 55 px）
import pygame
import pygame_physics as phys

W, H, PPM = 900, 600, 55.0

SPEED = 3.4          # 水平速度（米/秒）
JUMP = 7.0           # 起跳速度（米/秒）
GRAVITY = 20.0       # 角色自带重力（比世界默认大，手感更"游戏"）


async def main():
    screen = pygame.display.set_mode((W, H))
    clock = pygame.time.Clock()
    world = phys.PhysicsWorld()

    # ── 关卡：一片地面 + 缓坡 + 三级台阶 + 陡坡 + 墙 ──────────────────
    world.insert(phys.RigidBodyBuilder("fixed", translation=(0.0, -4.6)),
                 phys.ColliderBuilder("cuboid", hx=8.4, hy=0.3))       # 地面
    world.insert(phys.RigidBodyBuilder("fixed", translation=(-3.2, -3.4), rotation=0.52),
                 phys.ColliderBuilder("cuboid", hx=1.9, hy=0.2))       # 30° 缓坡
    for i in range(3):                                                  # 台阶
        world.insert(phys.RigidBodyBuilder("fixed",
                                          translation=(-0.6 + i * 0.62, -4.3 + i * 0.34)),
                     phys.ColliderBuilder("cuboid", hx=0.31, hy=0.17 + i * 0.17))
    world.insert(phys.RigidBodyBuilder("fixed", translation=(3.2, -2.9), rotation=1.15),
                 phys.ColliderBuilder("cuboid", hx=1.7, hy=0.2))       # 66° 陡坡
    world.insert(phys.RigidBodyBuilder("fixed", translation=(6.6, -2.4)),
                 phys.ColliderBuilder("cuboid", hx=0.25, hy=2.6))      # 墙

    # ── 角色：kinematic 胶囊（自己的位移由控制器算，所以不是 dynamic）──
    hero, hero_col = world.insert(
        phys.RigidBodyBuilder("kinematic", translation=(-6.8, -3.4), lock_rotations=True),
        phys.ColliderBuilder("capsule", half_height=0.45, radius=0.28))

    # autostep = (能迈上的最大高度, 需要的最小踏面宽度)；
    # snap_to_ground = 下坡吸附距离，不设下坡会一路"腾空蹦跳"
    cc = phys.CharacterController(offset=0.02, autostep=(0.42, 0.05),
                                  snap_to_ground=0.4, slide=True)

    # ── 调试线 ────────────────────────────────────────────────────
    draw = phys.DebugDraw(collider_shapes=True)
    sink = phys.LineSink()
    renderer = phys.DebugLinesRenderer()
    renderer.set_mvp(pygame.math.mat4_scale(2.0 * PPM / W, 2.0 * PPM / H, 1.0))

    vx, vy, grounded = 0.0, 0.0, False
    while True:
        dt = clock.tick(60) / 1000.0
        keys = pygame.key.get_pressed()
        for e in pygame.event.get():
            if e.type == pygame.event.QUIT:
                return
            if e.type == pygame.event.KEYDOWN and e.key == pygame.key.K_ESCAPE:
                return

        # ── 输入 → 期望速度 ──────────────────────────────────────
        vx = 0.0
        if keys.get(pygame.key.K_a) or keys.get(pygame.key.K_LEFT):
            vx -= SPEED
        if keys.get(pygame.key.K_d) or keys.get(pygame.key.K_RIGHT):
            vx += SPEED
        if grounded and keys.get(pygame.key.K_SPACE):
            vy = JUMP
            grounded = False
        vy -= GRAVITY * dt

        # ── 交给控制器：想走 (vx·dt, vy·dt)，拿回实际位移与着地标志 ──
        dx, dy, grounded = cc.move_and_slide(world, hero_col, (vx * dt, vy * dt))
        if grounded and vy < 0.0:
            vy = 0.0                                  # 落地归零，免得重力累加

        # kinematic 刚体的位移用"下一帧目标"写入（step 时生效）
        x, y = world.translation(hero)
        world.set_next_kinematic_translation(hero, (x + dx, y + dy))

        world.step_frame(dt)
        phys.collect(world, draw, sink)
        with screen.render() as t:
            t.fill((236, 239, 244))
            t.draw_debug(renderer, sink)
        pygame.display.flip()
        await pygame.tasks.yield_now()
