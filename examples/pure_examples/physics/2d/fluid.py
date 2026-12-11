# 2d/fluid.py —— 2D 粒子流体（SPH）+ 刚体容器耦合
#
# salva2d 的 DFSPH 求解器：粒子不是刚体，用密度/压力约束维持体积。
# 这里在 U 形槽里灌一池水，空格从空中注一股水进去，看水花被砸起来、波纹荡开再平息。
#
# ⚠️ 边界定约：salva 没有独立边界斥力，add_boundary_cuboid 在冲击场景会漏。
#    容器一律用 rapier 静物（fixed cuboid）+ step(dt, solid) 耦合来做——
#    DC 投影是硬拦截，任意 collider 形状都能当水槽。
#
# ⚠️ 这个求解器有三个会「炸」的坑，都实测过：
#
#    1) **粒子初始位置绝不能和 fixed 刚体重叠**。DC 投影第一次 step 就把体内
#       粒子硬推出去，位移/dt 直接是 10 m/s 量级 ——整池水当场炸开。实测：
#       一块泡在水里的斜板能让首帧 vmax 冲到 10.58（重力一帧才 0.16）。
#       所以这里的布置是水贴槽底、槽里不放任何插进去的障碍物。
#
#    2) **水柱不能太深**。DFSPH 底部压力压不住自重，密度会慢慢漂，几秒后
#       彻底失控。实测（10.4 米宽水槽，粒子半径 0.09）跑 400 帧的峰值：
#       水深 1.0 m → 2.7、2.4 m → 3.4、2.8 m → 9.4、3.0 m → 4.5、
#       3.2 m → 70.9、3.4 m → 54.4。**临界在 3.2 米**，一旦过线是「晚期爆炸」，
#       前几秒完全正常，突然整池飞出去。所以水位定在 2.4 米，留足余量。
#
#    3) **高速粒子砸 fixed 几何、以及注水本身，都会顶出压力尖峰**。注水块
#       从高空砸水面能到 13~15 m/s，砸在斜板上更糟（水卡在板面上下不来，
#       vmax 会一直饱和在钳制值，永不衰减）。对策是 `clamp_velocity`——
#       引擎自带的数值伪影闸（DFSPH 冲击压力尖峰是已知的求解器行为，
#       不是场景写错）。正常波动 1~2 m/s 完全不受影响，只削尖峰。
#
# ⚠️ 还有一个 2D 侧没做完的口子：**dynamic 刚体不参与流体耦合**。
#    runtime_fluid2d.rs 的 sync_coupling 里 `if dynamic { continue; }`，
#    注释写着「DC 投影对运动边界接触粒子注入失控速度，dynamic ×流体耦合
#    挂账 v2」。所以这个示例**不放动态方块**——放进来它只会像幽灵一样穿过
#    水，水面一动不动。实测对照：原脚本加不加那 6 个方块，流体 vmax 逐帧
#    完全一致（每一位都相同）。水花只能靠注水制造。
#
# 按键：空格 空中注一股水    T 暂停/恢复流体推进（调度器开关）
#
# 坐标契约：米制、y 向上、原点在视口中心（画布 800×600，1 米 = 50 px）
import pygame
import pygame_physics as phys

gfx = pygame.gfxdraw     # 子模块按属性取（嵌入解释器里 pygame 不是包，不能写 import pygame.gfxdraw）

W, H, PPM = 800, 600, 50.0

# 容器：U 形水槽（槽底顶面 -4.4，左右壁内表面 ±5.4）
TANK = [((0.0, -4.6), (5.6, 0.2)),       # 槽底
        ((-5.6, -1.0), (0.2, 3.8)),      # 左壁
        ((5.6, -1.0), (0.2, 3.8))]       # 右壁

# 水位：贴槽底往上铺，留 0.1 间隙让 DC 别第一帧就修正
WATER_Y0 = -4.30
WATER_H = 2.4

# 注水：一股 2.0×1.6 米的水从 y=0.5 落到水面（落差约 2.6 米）
POUR_CORNER = (-4.0, 0.5)
POUR_DIMS = (2.0, 1.6)

# 数值伪影闸：DFSPH 冲击尖峰会被削到这个速度以内
MAX_SPEED = 4.0

# 固定物理步长：DFSPH 对 dt 极其敏感，**必须**与帧率解耦。
# 实测（水 2.4 米、741 粒子、跑 400 帧）：
#   dt=1/60 → peak   3.8、出界 0 粒子    稳
#   dt=1/45 → peak  83.2、出界 1 粒子    炸
#   dt=1/30 → peak 139.6、出界 54 粒子   炸
#   dt=1/20 → peak 198.1、出界 376 粒子  全飞
# 临界在 1/45 附近。渲染 741 个粒子 + 线框时帧率会掉到 30 上下，
# 直接用 frame dt 喂进去必炸——所以只拿它累加，物理永远走 1/60 子步。
FIXED_DT = 1.0 / 60.0
MAX_SUBSTEPS = 4          # 一次卡顿最多补 4 步，再多就地丢弃（宁可变慢不乱跳）


async def main():
    screen = pygame.display.set_mode((W, H))
    clock = pygame.time.Clock()

    # ── 刚体世界：只有容器。别往里插 fixed 障碍物，见文件头的坑 1 ──────────
    solid = phys.PhysicsWorld()
    for pos, half in TANK:
        solid.insert(phys.RigidBodyBuilder("fixed", translation=pos),
                     phys.ColliderBuilder("cuboid", hx=half[0], hy=half[1]))

    # ── 流体世界：粒子半径 0.09 米，核半径 = radius × smoothing × 2 ────
    fluid = phys.FluidWorld2D(particle_radius=0.09, smoothing_factor=2.0)
    # 注水：corner 是左下角、dims 是长宽（米）
    # ⚠️ spacing 别手写：缺省 = 2×粒子半径（这里 0.18）就是对的值。
    #    写 0.19 会把初始密度压低、静置时水柱慢慢往下塌；写 0.15/0.13 会让
    #    初始密度反超静止密度，压力直接爆到几十 m/s。
    water = fluid.add_fluid_cuboid(corner=(-5.2, WATER_Y0), dims=(10.4, WATER_H))

    # ⚠️ fluid_particles 是按 handle 查询的，没有「全部粒子」接口。
    #    注水块是新的 handle，只画 water 的话新水根本看不见——
    #    所以维护一份 handle 列表，渲染时逐个取。
    waters = [water]

    # ── 绘制：粒子用一串圆片，圆片缓冲只建一次 ────────────────────────
    cam = pygame.render.game_camera_ortho(int(W / PPM), int(H / PPM), W, H)   # 逻辑画布 = 米
    dot = gfx.gen_circle(0.105)                                     # 略大于粒子半径，粒间相叠成连续水面

    draw = phys.DebugDraw(collider_shapes=True)                     # 刚体轮廓 = 容器
    sink = phys.LineSink()
    renderer = phys.DebugLinesRenderer()
    renderer.set_mvp(pygame.math.mat4_scale(2.0 * PPM / W, 2.0 * PPM / H, 1.0))

    acc = 0.0
    while True:
        # 帧时间只用来累加，物理按固定 1/60 走——见文件头的 dt 实测表
        acc += clock.tick(60) / 1000.0
        acc = min(acc, FIXED_DT * MAX_SUBSTEPS)
        for e in pygame.event.get():
            if e.type == pygame.event.QUIT:
                return
            if e.type == pygame.event.KEYDOWN:
                if e.key == pygame.key.K_ESCAPE:
                    return
                if e.key == pygame.key.K_SPACE:                     # 空中注水
                    waters.append(fluid.add_fluid_cuboid(corner=POUR_CORNER,
                                                         dims=POUR_DIMS))
                    print(f"[fluid] 注水 {fluid.fluid_particle_count(waters[-1])} 粒子")
                if e.key == pygame.key.K_t:                         # 调度器暂停
                    running = phys.scheduler_status().get("fluid")
                    phys.scheduler_enable("fluid", not running)
                    print(f"[fluid] 推进 → {not running}")

        # 先推进刚体，再带着刚体当前位姿推进流体（耦合边界按位姿重采样）
        while acc >= FIXED_DT:
            solid.step_frame(FIXED_DT)
            fluid.step(FIXED_DT, solid)
            fluid.clamp_velocity(MAX_SPEED)                         # 削冲击尖峰，见文件头的坑 3
            acc -= FIXED_DT

        phys.collect(solid, draw, sink)

        with screen.render() as t:
            t.fill((18, 24, 36))
            # ① 粒子：米制正交相机随每次绘制传入（per-call camera=）
            for h in waters:
                pts, _ = fluid.fluid_particles(h)
                for i in range(0, len(pts), 2):
                    gfx.draw_batch(t, dot,
                                   transform=pygame.math.mat4_translation(
                                       pts[i], pts[i + 1], 0.0),
                                   color=(70, 140, 235, 235), camera=cam)
            # ② 叠加：刚体轮廓（自己的世界→画布矩阵）
            t.draw_debug(renderer, sink)
        pygame.display.flip()
        await pygame.tasks.yield_now()
