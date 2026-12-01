# ozz —— 3D 骨骼动画（pygame_ozz）
#
# 这个绑定其实只做一件事：把 .ozz 动画采样成"每根骨的世界变换"，再交给你画。
#   OzzPlayer(skeleton.ozz 路径, animation.ozz 路径)   或 demo_player() 用内嵌测试资产
#   p.sample(0..1)            归一化时间——每帧画之前调一次
#   p.joint_positions_xy()    每根骨的世界位置（f32 Array 平铺 x,y；上一次 sample 的结果）
#   p.joint_bounds_xy()       关节 xy 包围盒 (minx, miny, maxx, maxy)——自动适配缩放用
#   p.joint_parents()         每根骨的父索引（根 = -1）——连线拓扑就是它
#   p.model_matrices()        每骨 16 个 f32（列主 4×4，f32 Array）——蒙皮/自定义投影取这个
#   p.joint_names()           骨名表（骨序，和上面三个一一对应）
#   pygame.gfxdraw.draw_ozz_bones(t, p, scale=, cx=, cy=)   直接画骨架线
#   pygame.gfxdraw.draw_ozz_quads(t, p, scale=, cx=, cy=, size=)  画骨段方盒
# ozz 的 y 向上与引擎中心系同构，零翻转——所以只乘一个缩放就上台。
#
# 本案例不用手写缩放：每帧按 joint_bounds_xy() 的包围盒自动适配到窗口。
#
# 按键：空格 暂停 · B 骨骼线 / 骨段盒 切换 · L 换真实资产 · ESC 退出
try:
    import pygame_ozz
except ModuleNotFoundError:                 # feature ozz 未编译的解释器
    pygame_ozz = None

import pygame

W, H = 800, 600
ASSETS = "../../assets/3dmodels/bin"        # robot_*.ozz（真实资产，验证 Player 路径）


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

    player = pygame_ozz.demo_player()       # 零资产：内嵌 ozz playback 测试资产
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
                    # 换真实资产：路径进、对象出（io 在绑定层闭环，Python 零搬运）
                    player = pygame_ozz.OzzPlayer(f"{ASSETS}/robot_skeleton.ozz",
                                                  f"{ASSETS}/robot_animation.ozz")
                    ratio = 0.0

        if not paused and player.duration() > 0:
            ratio = (ratio + 0.6 / player.duration() / 60.0) % 1.0
        player.sample(ratio)                # 一次采样 = 全部骨的世界变换就绪

        # 只要包围盒 4 个数：每个关节的世界位由 Rust 侧直接给 min/max，
        # 不把 2×关节数 个坐标搬进 Python 再自己扫一遍
        minx, miny, maxx, maxy = player.joint_bounds_xy()
        span_x = max(1e-3, maxx - minx)
        span_y = max(1e-3, maxy - miny)
        scale = min(380.0 / span_x, 420.0 / span_y)          # 自动适配，模型到哪都装得下
        cx = -(maxx + minx) / 2 * scale + 150                # 平移到窗口右半边（左边留 HUD）
        cy = -(maxy + miny) / 2 * scale

        with screen.render() as t:
            t.fill((14, 16, 22))
            if show_quads:
                pygame.gfxdraw.draw_ozz_quads(t, player, scale=scale, cx=cx, cy=cy, size=26.0)
            else:
                pygame.gfxdraw.draw_ozz_bones(t, player, scale=scale, cx=cx, cy=cy)

            text(t, "pygame_ozz —— sample(ratio) 之后画骨架", -388, 276, (150, 220, 255))
            text(t, "空格 暂停 · B 骨骼线/骨段盒 · L 换真实资产 · ESC 退出",
                 -388, 256, (255, 224, 130))

            names = player.joint_names()
            bb = tuple(0.0 if abs(v) < 0.05 else round(v, 1)
                       for v in (minx, miny, maxx, maxy))   # 顺手消掉 -0.0
            rows = [
                ("num_joints()", str(player.num_joints())),
                ("duration()", f"{player.duration():.3f} s"),
                ("sample(ratio)", f"{ratio:.3f}"),
                ("joint_names()[:2]", ", ".join(names[:2])),
                ("joint_parents()[:6]", str(player.joint_parents()[:6])),
                ("model_matrices()", f"{player.model_matrices().len()}（骨数×16）"),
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


