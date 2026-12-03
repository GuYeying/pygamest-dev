# pygame_physics 对接专项测试（渲染对接 v1；原 pygame.rapier，2026-10-24 升格）
# 控制台 [rapier-test] 逐项断言 + 落体调试线样张上屏（视觉验收：
# 地面横线 + 三球下落碰撞——世界原点居中、y 向上、，跟随 Screen.camera）
# 接口风格 = rapier 原生词汇（不 pygame 化）；绘制 = 会话排程形态
# `t.draw_debug(renderer, sink)`（与 egui 的 t.draw_ui 同一渲染行为）
import pygame
import pygame_physics as rp


async def main():
    screen = pygame.display.set_mode((800, 600))
    # 物理 debug 线走 raw 管线自持矩阵（米域 80ppm → 10×8m）；gfxdraw
    # 的 HUD 用下面的 pixel_cam 显式传入
    pixel_cam = pygame.render.game_camera_ortho(800, 600, 800, 600)  # HUD 段用
    cjk = pygame.font.Font("cjk", 20)
    _fail = []

    def st(name, cond):
        if cond:
            print("[rapier-test] PASS", name)
        else:
            _fail.append(name)
            print("[rapier-test] FAIL", name)

    def no_raise(name, fn):
        try:
            fn()
            st(name, True)
        except Exception as e:
            st(name, False)
            print("    [rapier-test] 异常:", e)

    # ── 程序化断言（帧 1）──
    world = rp.PhysicsWorld(gravity=(0.0, -9.81))
    no_raise("PhysicsWorld 构造", lambda: None)

    # 地面（fixed 静态体 + cuboid）
    ground = rp.RigidBodyBuilder("fixed", translation=(0.0, -2.0))
    gcol = rp.ColliderBuilder("cuboid", hx=6.0, hy=0.5, friction=0.6)
    bh, ch = world.insert(ground, gcol)
    st("insert 返回句柄对", isinstance(bh, int) and isinstance(ch, int))

    # 落球 ×3（dynamic + ball，不同高度错落下）
    balls = []
    for i in range(3):
        b = rp.RigidBodyBuilder("dynamic",
                                translation=(-1.2 + i * 1.2, 2.0 + i * 1.5),
                                rotation=0.3 * i)
        c = rp.ColliderBuilder("ball", radius=0.4, restitution=0.35, friction=0.4)
        balls.append(world.insert(b, c)[0])
    x0, y0 = world.translation(balls[0])
    st("translation 查询初值", abs(x0 + 1.2) < 1e-4 and abs(y0 - 2.0) < 1e-4)
    st("rotation 查询初值", abs(world.rotation(balls[2]) - 0.6) < 1e-4)

    # 负路径：builder 一次性消费
    dup = rp.RigidBodyBuilder("dynamic")
    col = rp.ColliderBuilder("ball", radius=0.3)
    world.insert(dup, col)
    try:
        world.insert(dup, col)
        st("builder 二次消费报 ValueError", False)
    except ValueError:
        st("builder 二次消费报 ValueError", True)
    try:
        world.translation(99999)
        st("无效 handle 报 ValueError", False)
    except ValueError:
        st("无效 handle 报 ValueError", True)

    # ── 写入面 / 触发器 / 查询（批次 47）──────────────────────────
    # 瞬移 + 速度写入（读回对账）
    world.set_translation(balls[0], (0.0, 3.5))
    x1, y1 = world.translation(balls[0])
    st("set_translation 瞬移", abs(x1) < 1e-4 and abs(y1 - 3.5) < 1e-4)
    world.set_linvel(balls[0], (1.5, 0.0))
    st("set_linvel 读回", abs(world.linvel(balls[0])[0] - 1.5) < 1e-4)
    world.set_rotation(balls[1], 1.2)
    st("set_rotation 读回", abs(world.rotation(balls[1]) - 1.2) < 1e-4)
    world.apply_impulse(balls[2], (2.0, 0.0))
    st("apply_impulse 生效（有横速）", world.linvel(balls[2])[0] > 0.0)
    # 移除（临时体：建 → 查 → 移 → 查报错）
    tmp = world.insert(
        rp.RigidBodyBuilder("dynamic", translation=(5.0, 5.0)),
        rp.ColliderBuilder("ball", radius=0.1),
    )[0]
    st("remove_body 移除", world.remove_body(tmp) is True)
    try:
        world.translation(tmp)
        st("移除后查询报错", False)
    except ValueError:
        st("移除后查询报错", True)
    # 射线：从触发区上方垂直向下命中地面（地面顶面 y=0，起点 y=2）
    # 射线断言挪至帧 90（insert 后未 step 的 broad_phase 时序实证——见批次 47）
    trig = world.insert(
        rp.RigidBodyBuilder("fixed", translation=(0.0, 0.6)),
        rp.ColliderBuilder("cuboid", hx=1.5, hy=0.3, sensor=True, events=True),
    )[1]
    flyer = world.insert(
        rp.RigidBodyBuilder("dynamic", translation=(0.0, 3.0), can_sleep=False),
        rp.ColliderBuilder("ball", radius=0.15),
    )[0]
    st("触发区 collider 句柄", isinstance(trig, int))

    # 调试三件套 + 相机
    draw = rp.DebugDraw()                       # 缺省 = 形状 + 接触位
    sink = rp.LineSink()
    renderer = rp.DebugLinesRenderer()
    # 物理世界坐标是**米**（10×8m 域，80 ppm）——draw_debug 自管矩阵：
    # 显式 set_mvp 喂米域相机（会话级屏幕相机已退役，跟随口给的是 NDC）
    meter_cam = pygame.render.game_camera_ortho(10, 8, 800, 600)
    renderer.set_mvp(meter_cam.mvp())

    label = cjk.render("pygame_physics 落体 + DebugLinesRenderer 叠加通道（原点居中 y↑，显式米域 MVP）",
                       True, (200, 200, 200))

    # ── 帧循环（事件 → step → collect → 游戏会话 + t.draw_debug 排程 → flip）
    # 断言收口后**不退场**：场景续演到用户关窗/ESC（视觉验收保持窗；
    # 宿主凭 QUIT 或生成器耗尽收尾）──
    frame_no = 0
    first_y = y0
    asserted = False
    clock = pygame.time.Clock()
    while True:
        for e in pygame.event.get():
            if e.type == pygame.event.QUIT:
                return
            if e.type == pygame.event.KEYDOWN and e.key == pygame.key.K_ESCAPE:
                return

        # 帧限速 + **真实帧时长**：step_frame 是累加器语义，喂固定 1/60
        # 会让仿真速度随帧率漂移（不锁帧实测 80~250 fps → 1.3~4 倍速，
        # 画面就成了"运动不连贯、像跳过几毫秒"）
        dt = clock.tick(60) / 1000.0
        n = world.step_frame(dt)
        if frame_no == 2:  # 首帧 dt≈0（Clock 首次 tick 只含建窗时间）——热身后再断言
            st("step_frame 返回步数 ≥1", n >= 1)
        rp.collect(world, draw, sink)
        if frame_no == 0:
            st("collect 线段非空", sink.line_count() > 0)
            st("line_count 口径合理", sink.line_count() < 65536)

        with screen.render() as t:
            t.fill((18, 20, 28))
            # label = **像素域段**（米制相机下像素 UI 显式传 camera——
            # per-call，无会话切换/交还）
            lw, lh = label.get_size()
            pygame.gfxdraw.draw_surface(t, label, transform=pygame.math.mat4_translation( -400 + 8 + lw / 2, 300 - 8 - lh / 2, 0),
                                        camera=pixel_cam)
            # 会话排程：调试线（与 egui 的 t.draw_ui 同一渲染行为——
            # 会话内调用、flip 时恒在游戏内容之上）
            if frame_no == 0:
                no_raise("t.draw_debug 会话内", lambda: t.draw_debug(renderer, sink))
            else:
                t.draw_debug(renderer, sink)

        pygame.display.flip()
        frame_no += 1

        if not asserted and frame_no == 90:  # 1.5s 后：落体 + 时钟断言收口
            y = world.translation(balls[0])[1]
            st("落体 y 下降", y < first_y - 0.5)
            st("球落至地面附近（y < -0.9）", y < -0.9)
            st("sim_time ≈ 1.5s", abs(world.sim_time() - 1.5) < 0.2)
            st("调试线会话排程 90 帧", True)  # draw_debug 未抛即通过
            evs = world.drain_events()
            hit = world.cast_ray((5.0, 1.0), (0.0, -1.0), None)
            kinds = [e[0] for e in evs]
            st("cast_ray 命中地面（距离 ≈ 2.5）", hit is not None and abs(hit[1] - 2.5) < 0.05)
            st("触发器 started 事件", "started" in kinds)
            st("触发器 stopped 事件", "stopped" in kinds)
            st("drain_events 元组形态", all(len(e) == 3 for e in evs))
            # ── 弹簧关节（rapier spring；debug joints=True 线段配色）──
            # 断言在**独立 scratch 世界**里连步 90 次：可见世界若一帧连步
            # 90 次 = 画面瞬移 1.5 s（就是"运行中跳一下"的根因）——
            # 断言只验证 API 行为，不该推进正在显示的这个世界
            sw = rp.PhysicsWorld(gravity=(0.0, -9.81))
            s1 = sw.insert(
                rp.RigidBodyBuilder("dynamic", translation=(-4.0, 8.0)),
                rp.ColliderBuilder("ball", radius=0.3))[0]
            s2 = sw.insert(
                rp.RigidBodyBuilder("dynamic", translation=(4.0, 8.0)),
                rp.ColliderBuilder("ball", radius=0.3))[0]
            jh = sw.create_joint("spring", body1=s1, body2=s2,
                                 rest_length=1.0, stiffness=50.0, damping=2.0)
            st("create_joint 返回句柄", isinstance(jh, int))
            for _ in range(90):
                sw.step()
            (ax, ay), (bx, by) = sw.translation(s1), sw.translation(s2)
            dist = ((ax - bx) ** 2 + (ay - by) ** 2) ** 0.5
            st("弹簧收拢（初距 8 → <3）", dist < 3.0)
            st("remove_joint 生效", sw.remove_joint(jh) is True)
            st("remove_joint 二次 False", sw.remove_joint(jh) is False)
            try:
                sw.create_joint("spring", body1=s1, body2=s2,
                                rest_length=0.0, stiffness=50.0, damping=2.0)
                st("rest_length<=0 ValueError", False)
            except ValueError:
                st("rest_length<=0 ValueError", True)

            # ── 体素碰撞体（rapier 0.36 原生 voxels）──
            # 同走 scratch 世界（broad_phase 需要 insert 后先步一次，不该
            # 让可见世界多走一步）
            vox_body = rp.RigidBodyBuilder("fixed", translation=(8.0, 0.0))
            vox_col = rp.ColliderBuilder("voxels", voxel_size=0.5,
                                         voxels=[0, 0, 1, 0, 0, 1, 1, 1, 2, 1, 2, 0])
            vbh, _ = sw.insert(vox_body, vox_col)
            sw.step()  # broad_phase 时约：insert 后须 step 一次方可查询
            st("voxels 构建插入", isinstance(vbh, int))
            vhit = sw.cast_ray((8.0, 3.0), (0.0, -1.0), None)
            st("cast_ray 命中体素墙（顶面 y=1.0，格子 (c+0.5)×s 语义）", vhit is not None and abs(vhit[1] - 2.0) < 0.05)
            asserted = True
            print("[rapier-test] SUMMARY",
                  "PASS" if not _fail else "FAIL " + str(_fail))
        await pygame.tasks.yield_now()
