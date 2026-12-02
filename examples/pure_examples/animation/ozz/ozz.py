# ozz —— 3D 骨骼动画（pygame_ozz）
#
# 三个句柄，一条链：
#   Skeleton   骨架（骨名 / 父索引 / rest pose / 每骨 mask / 世界矩阵出口）
#   Clip       一段关键帧（时长 / 轨道数 / 要不要 loop）
#   Sampler    播放开关：pose(phase) → Pose（loop 时相位自动取模）
#   Pose       一帧局部 TRS 快照（不带骨架，只带骨数 + 骨架指纹）
#
# 本案例只要"采样 → 画"：
#   skel = pygame_ozz.demo_skeleton()          内嵌测试资产（零文件）
#   clip = pygame_ozz.demo_clip()
#   s = clip.sampler()
#   pose = s.pose(ratio)                        每帧采样一次
#   skel.joint_bounds_xy(pose)                  关节 xy 包围盒（自动适配缩放）
#   pygame.gfxdraw.draw_ozz_bones(t, skel, pose, scale=, cx=, cy=)   骨骼线
#   pygame.gfxdraw.draw_ozz_quads(t, skel, pose, scale=, cx=, cy=, size=) 骨段盒
#
# 要混合/叠 mask 就看 ozz_blend.py（同目录）：那是 fold 的活，这里只演示采样。
#
# 按键：空格 暂停 · B 骨骼线 / 骨段盒 切换 · L 换真实资产 · ESC 退出
try:
    import pygame_ozz
except ModuleNotFoundError:                 # feature ozz 未编译的解释器
    pygame_ozz = None

import pygame

W, H = 800, 600
ASSETS = "../../assets/3dmodels/bin"        # robot_*.ozz（真实资产，验证 from_bytes 路径）


async def main():
    pygame.display.set_caption("ozz —— 3D 骨骼动画采样")
    screen = pygame.display.set_mode((W, H))
    screen.set_camera(pygame.render.game_camera_ortho(W, H, W, H))
    font = pygame.font.Font("cjk", 14)

    def text(t, s, x, y, color=(210, 220, 235)):
        w, _ = font.size(s)
        pygame.gfxdraw.draw_surface(t, font.render(s, True, color),
                                    transform=pygame.math.mat4_translation(x + w / 2, y, 0))

    if pygame_ozz is None:                  # 没这个能力：窗口里说清楚，不抛 traceback
        while True:
            for e in pygame.event.get():
                if e.type == pygame.event.QUIT or (e.type == "keydown" and e.key == pygame.key.K_ESCAPE):
                    return
            with screen.render() as t:
                t.fill((14, 16, 22))
                text(t, "当前解释器没有 pygame_ozz", -380, 20, (240, 170, 140))
                text(t, "重建时加 --features ozz（且必须 nightly：上游用 std::simd）",
                     -380, -6, (170, 182, 200))
                text(t, "cargo +nightly build --release", -380, -30, (150, 220, 255))
            pygame.display.flip()
            await pygame.tasks.yield_now()

    skel = pygame_ozz.demo_skeleton()       # 零资产：内嵌 ozz playback 测试资产
    clip = pygame_ozz.demo_clip()
    sampler = clip.sampler()
    paused = False
    show_quads = False
    ratio = 0.0

    while True:
        for e in pygame.event.get():
            if e.type == pygame.event.QUIT:
                return
            if e.type == "keydown":
                if e.key == pygame.key.K_ESCAPE:
                    return
                elif e.key == pygame.key.K_SPACE:
                    paused = not paused
                elif e.key == pygame.key.K_b:
                    show_quads = not show_quads
                elif e.key == pygame.key.K_l:
                    # 换真实资产：文件 IO 走 pygame.io.read，字节进、句柄出
                    skel = pygame_ozz.Skeleton.from_bytes(
                        pygame.io.read(f"{ASSETS}/robot_skeleton.ozz"))
                    clip = pygame_ozz.Clip.from_bytes(
                        pygame.io.read(f"{ASSETS}/robot_animation.ozz"), skel, True)
                    sampler = clip.sampler()
                    ratio = 0.0

        if not paused and clip.duration() > 0:
            ratio = (ratio + 0.6 / clip.duration() / 60.0) % 1.0
        pose = sampler.pose(ratio)          # 一次采样 = 全部骨的世界变换就绪

        # 只要包围盒 4 个数：每个关节的世界位由 Rust 侧直接给 min/max，
        # 不把 2×关节数 个坐标搬进 Python 再自己扫一遍
        minx, miny, maxx, maxy = skel.joint_bounds_xy(pose)
        span_x = max(1e-3, maxx - minx)
        span_y = max(1e-3, maxy - miny)
        scale = min(380.0 / span_x, 420.0 / span_y)          # 自动适配，模型到哪都装得下
        cx = -(maxx + minx) / 2 * scale + 150                # 平移到窗口右半边（左边留 HUD）
        cy = -(maxy + miny) / 2 * scale

        with screen.render() as t:
            t.fill((14, 16, 22))
            if show_quads:
                pygame.gfxdraw.draw_ozz_quads(t, skel, pose, scale=scale, cx=cx, cy=cy, size=26.0)
            else:
                pygame.gfxdraw.draw_ozz_bones(t, skel, pose, scale=scale, cx=cx, cy=cy)

            text(t, "pygame_ozz —— sampler.pose(ratio) 之后画骨架", -388, 276, (150, 220, 255))
            text(t, "空格 暂停 · B 骨骼线/骨段盒 · L 换真实资产 · ESC 退出",
                 -388, 256, (255, 224, 130))

            names = skel.joint_names()
            bb = tuple(0.0 if abs(v) < 0.05 else round(v, 1)
                       for v in (minx, miny, maxx, maxy))   # 顺手消掉 -0.0
            rows = [
                ("num_joints()", str(skel.num_joints())),
                ("duration()", f"{clip.duration():.3f} s"),
                ("pose(ratio)", f"{ratio:.3f}"),
                ("joint_names()[:2]", ", ".join(names[:2])),
                ("joint_parents()[:6]", str(skel.joint_parents()[:6])),
                ("model_matrices(pose)", f"{skel.model_matrices(pose).len()}（骨数×16）"),
                ("关节包围盒", f"({bb[0]}, {bb[1]}) ~ ({bb[2]}, {bb[3]})"),
                ("自动适配 scale", f"{scale:.1f}"),
            ]
            y = 210
            for label, value in rows:
                text(t, label, -388, y, (158, 170, 190))
                text(t, value, -252, y, (238, 244, 250))
                y -= 22

        pygame.display.flip()
        await pygame.tasks.yield_now()
