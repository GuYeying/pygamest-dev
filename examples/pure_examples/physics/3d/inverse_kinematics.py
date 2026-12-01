# 3d/inverse_kinematics.py —— 3D 逆运动学
#
# 三节机械臂放在 z=0 平面上，末端追一颗跟鼠标走的目标球。
# 3D 的 IK 与 2D 同一口（solve_ik），区别只在于：
#   · 目标位置是三分量
#   · 关节 axis 要显式给 (0, 0, 1)（绕 z 轴转动）
#   · 多给一个 angle 参数就会连朝向一起解（这里不给，只解位置，臂更自由）
#
# 坐标契约：米制、y 向上、原点在世界中心
# 鼠标坐标同系（pygame.mouse.get_pos = 逻辑中心系像素、y 向上），要按
# 透视相机反投影到 z=0 平面才是真正的世界点——不能线性除一个"每米像素"
import pygame
import pygame_physics as phys

W, H = 960, 640

N, LINK = 3, 0.95
BASE = (-2.4, 0.4, 0.0)

# 相机三件套（与 DebugLinesRenderer3D 构造同源——反投影必须用同一组）
EYE, LOOK, FOV_Y = (0.0, 1.0, 6.2), (0.4, 0.6, 0.0), 0.95


def _sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _cross(a, b):
    return (a[1] * b[2] - a[2] * b[1],
            a[2] * b[0] - a[0] * b[2],
            a[0] * b[1] - a[1] * b[0])


def _norm(v):
    n = pygame.math.sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2])
    return (v[0] / n, v[1] / n, v[2] / n)


# look-at 基（up 固定 +y，与 rapier debug 相机一致）
FWD = _norm(_sub(LOOK, EYE))
RIGHT = _norm(_cross(FWD, (0.0, 1.0, 0.0)))
UP = _cross(RIGHT, FWD)
# 注意：DebugLinesRenderer3D 的 fov 参数实际按**半角**用
# （lookat_pvp 里 f = 1 / tan(fov_y_radians)），反投影必须同一约定；
# 换成 tan(fov/2) 会让目标球比光标更靠近画面中心（尺度差 2.7 倍）
TAN_FOV = pygame.math.tan(FOV_Y)
ASPECT = W / H


def screen_to_world(mx, my):
    """鼠标（中心原点、y 向上、画布像素）→ z=0 平面世界点（米）"""
    nx, ny = mx / (W / 2.0), my / (H / 2.0)
    d = tuple(
        FWD[i] + RIGHT[i] * nx * TAN_FOV * ASPECT + UP[i] * ny * TAN_FOV
        for i in range(3))
    t = -EYE[2] / d[2]                      # 与 z=0 平面求交
    return (EYE[0] + d[0] * t, EYE[1] + d[1] * t, BASE[2])


async def main():
    screen = pygame.display.set_mode((W, H))
    clock = pygame.time.Clock()
    world = phys.PhysicsWorld3D()

    # ── 底座 ──────────────────────────────────────────────────────
    base = world.insert(phys.RigidBodyBuilder3D("fixed", translation=BASE),
                        phys.ColliderBuilder3D("cuboid", hx=0.2, hy=0.2, hz=0.2,
                                               sensor=True))[0]

    # ── 臂：每节一个盒体，逐节多体 revolute 串起来（axis 绕 z）───────────
    segments, parent, tip, angle = [], base, BASE, 0.0
    for i in range(N):
        angle += 0.12
        c, s = pygame.math.cos(angle), pygame.math.sin(angle)
        seg = world.insert(
            phys.RigidBodyBuilder3D("dynamic",
                                    translation=(tip[0] + c * LINK / 2, tip[1] + s * LINK / 2,
                                                 BASE[2]),
                                    rotation=(0.0, 0.0, angle), can_sleep=False),
            phys.ColliderBuilder3D("cuboid", hx=LINK / 2, hy=0.06, hz=0.06,
                                   sensor=True))[0]
        world.create_multibody_joint(
            "revolute", parent, seg, axis=(0.0, 0.0, 1.0),
            anchor1=(0.0, 0.0, 0.0) if i == 0 else (LINK / 2, 0.0, 0.0),
            anchor2=(-LINK / 2, 0.0, 0.0),
            limits=(-2.6, 2.6))
        segments.append(seg)
        parent = seg
        tip = (tip[0] + c * LINK, tip[1] + s * LINK, BASE[2])

    # ── 目标球：跟着鼠标瞬移（kinematic + sensor）────────────────────
    target = world.insert(phys.RigidBodyBuilder3D("kinematic", translation=tip),
                          phys.ColliderBuilder3D("ball", radius=0.12, sensor=True))[0]

    draw = phys.DebugDraw3D(collider_shapes=True, joints=True)
    sink = phys.LineSink3D()
    renderer = phys.DebugLinesRenderer3D(eye=(0.0, 1.0, 6.2), target=(0.4, 0.6, 0.0),
                                         fov=0.95)

    while True:
        dt = clock.tick(60) / 1000.0
        for e in pygame.event.get():
            if e.type == pygame.event.QUIT:
                return
            if e.type == pygame.event.KEYDOWN and e.key == pygame.key.K_ESCAPE:
                return

        # 鼠标 → z=0 平面世界点（透视反投影；与调试线同一相机）
        mx, my = pygame.mouse.get_pos()
        goal = screen_to_world(mx, my)
        world.set_translation(target, goal)

        world.solve_ik(segments[-1], goal, offset=(LINK / 2, 0.0, 0.0))

        world.step_frame(dt)
        phys.collect3d(world, draw, sink)
        with screen.render() as t:
            t.fill((232, 236, 243))
            t.draw_debug_3d(renderer, sink)
        pygame.display.flip()
        await pygame.tasks.yield_now()

