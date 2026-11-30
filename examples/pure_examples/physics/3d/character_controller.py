# 3d/character_controller.py —— 3D 角色控制器
#
# 与 2D 同一个类（CharacterController3D），只是位移变成三分量。
# 关卡：平地 → 缓坡 → 三级台阶 → 陡坡 → 墙。
#
# 控制：A / D 或 ← / → 左右走（z 不变），空格 跳
#
# 坐标契约：米制、y 向上、原点在世界中心
import pygame
import pygame_physics as phys

W, H = 960, 640

SPEED = 3.4
JUMP = 7.0
GRAVITY = 20.0


async def main():
    screen = pygame.display.set_mode((W, H))
    clock = pygame.time.Clock()
    world = phys.PhysicsWorld3D()

    # ── 关卡（全部沿 x 排开、z 居中，方便一个镜头看完）─────────────────
    world.insert(phys.RigidBodyBuilder3D("fixed", translation=(0.0, -0.5, 0.0)),
                 phys.ColliderBuilder3D("cuboid", hx=6.0, hy=0.5, hz=2.4))     # 地面
    world.insert(phys.RigidBodyBuilder3D("fixed", translation=(-3.2, 0.6, 0.0),
                                         rotation=(0.0, 0.0, 0.52)),
                 phys.ColliderBuilder3D("cuboid", hx=1.9, hy=0.2, hz=2.0))     # 缓坡
    for i in range(3):                                                          # 台阶
        world.insert(phys.RigidBodyBuilder3D("fixed",
                                            translation=(-0.4 + i * 0.62, -0.3 + i * 0.34, 0.0)),
                     phys.ColliderBuilder3D("cuboid", hx=0.31, hy=0.17 + i * 0.17, hz=2.0))
    world.insert(phys.RigidBodyBuilder3D("fixed", translation=(3.0, 1.1, 0.0),
                                         rotation=(0.0, 0.0, 1.15)),
                 phys.ColliderBuilder3D("round_cuboid", hx=1.7, hy=0.2, hz=2.0,
                                        border_radius=0.05))                   # 陡坡
    world.insert(phys.RigidBodyBuilder3D("fixed", translation=(5.4, 1.6, 0.0)),
                 phys.ColliderBuilder3D("cuboid", hx=0.25, hy=2.6, hz=2.0))     # 墙

    # ── 角色：kinematic 胶囊（capsule 纵轴是 y，站立方向天然对）────────
    hero, hero_col = world.insert(
        phys.RigidBodyBuilder3D("kinematic", translation=(-5.2, 0.6, 0.0),
                                lock_rotations=True),
        phys.ColliderBuilder3D("capsule", half_height=0.45, radius=0.28))

    # autostep 自动上台阶；snap_to_ground 下坡吸附，不然下坡会一路蹦
    cc = phys.CharacterController3D(offset=0.02, autostep=(0.42, 0.05),
                                    snap_to_ground=0.4, slide=True)

    draw = phys.DebugDraw3D(collider_shapes=True)
    sink = phys.LineSink3D()
    renderer = phys.DebugLinesRenderer3D(eye=(0.0, 2.6, 6.2), target=(0.0, 0.8, 0.0),
                                         fov=1.0)

    vx, vy, grounded = 0.0, 0.0, False
    while True:
        dt = clock.tick(60) / 1000.0
        keys = pygame.key.get_pressed()
        for e in pygame.event.get():
            if e.type == pygame.event.QUIT:
                return
            if e.type == pygame.event.KEYDOWN and e.key == pygame.key.K_ESCAPE:
                return

        # 输入 → 期望位移（3D 但只走 x 轴，z 固定 0）
        vx = 0.0
        if keys.get(pygame.key.K_a) or keys.get(pygame.key.K_LEFT):
            vx -= SPEED
        if keys.get(pygame.key.K_d) or keys.get(pygame.key.K_RIGHT):
            vx += SPEED
        if grounded and keys.get(pygame.key.K_SPACE):
            vy = JUMP
            grounded = False
        vy -= GRAVITY * dt

        # 返回实际位移 + 是否着地；三分量位移
        dx, dy, dz, grounded = cc.move_and_slide(world, hero_col, (vx * dt, vy * dt, 0.0))
        if grounded and vy < 0.0:
            vy = 0.0

        x, y, z = world.translation(hero)
        world.set_next_kinematic_translation(hero, (x + dx, y + dy, z + dz))

        world.step_frame(dt)
        phys.collect3d(world, draw, sink)
        with screen.render() as t:
            t.fill((232, 236, 243))
            t.draw_debug_3d(renderer, sink)
        pygame.display.flip()
        await pygame.tasks.yield_now()

