# live2d —— Live2D/Cubism 模型（pygame_live2d）
#
# 两种形态，一次说清：
#   Live2DModel     只读数据面（canvas/mesh/texture 查询）
#   Live2DRuntime   参数驱动 + 渲染面（本案例用的就是这个）
#
# 渲染是"sprite 工作流"——绑定不碰屏幕，它把人物整段管线（蒙版、masked、
# 整体）画进**你自己给的 Surface**，你再当普通图片贴上去：
#   buf = pygame.Surface((800, 600))                产物面（尺寸=清晰度预算）
#   rt  = pygame_live2d.load_runtime(model3.json)
#   rt.set_parameter_normalized(id, 0..1)           写参数（0..1 归一）
#   rt.update_meshes()                              参数 → 网格（每帧一次）
#   rt.draw(buf, x=0.0, y=0.0, scale=0.9)            x/y/scale 全是 0..1 相对值
#   pygame.gfxdraw.draw_surface(t, buf)             上屏
#
# 动作层：motion_player(load_motion(.motion3.json)) → tick(dt) → apply(rt)
#
# 按键：M 播放/暂停动作 · R 回零 · 1/2/3 挑一个参数用正弦摆动 · ESC 退出
try:
    import pygame_live2d
except ModuleNotFoundError:                  # feature live2d 未编译
    pygame_live2d = None

import pygame

W, H = 800, 600
MODEL = "../../assets/models/Hiyori"
MOTION = f"{MODEL}/motions/Hiyori_m01.motion3.json"


async def main():
    pygame.display.set_caption("live2d —— 参数驱动 + Surface 产物上屏")
    screen = pygame.display.set_mode((W, H))
    screen.set_camera(pygame.render.game_camera_ortho(W, H, W, H))
    font = pygame.font.Font("cjk", 14)

    def text(t, s, x, y, color=(210, 220, 235)):
        w, _ = font.size(s)
        pygame.gfxdraw.draw_surface(t, font.render(s, True, color),
                                    transform=pygame.math.mat4_translation(x + w / 2, y, 0))

    if pygame_live2d is None:
        while True:
            for e in pygame.event.get():
                if e.type == pygame.event.QUIT or (e.type == "keydown" and e.key == pygame.key.K_ESCAPE):
                    return
            with screen.render() as t:
                t.fill((14, 16, 22))
                text(t, "当前解释器没有 pygame_live2d", -380, 20, (240, 170, 140))
                text(t, "重建时加 --features live2d（stable 就够）", -380, -6, (170, 182, 200))
                text(t, "cargo build --release --features live2d", -380, -30, (150, 220, 255))
            pygame.display.flip()
            await pygame.tasks.yield_now()

    # 仓里不带 Hiyori：Live2D Free Material License Agreement 4.1.1
    # 禁止再配布素材本体，所以 assets/models/ 整目录 gitignore。
    # 本地自测：去官网样例页同意条款后下载，放到 assets/models/Hiyori/。
    try:
        rt = pygame_live2d.load_runtime(f"{MODEL}/Hiyori.model3.json")
    except Exception:
        while True:
            for e in pygame.event.get():
                if e.type == pygame.event.QUIT or (e.type == "keydown" and e.key == pygame.key.K_ESCAPE):
                    return
            with screen.render() as t:
                t.fill((14, 16, 22))
                text(t, "没找到 Live2D 样例模型（仓内不分发，许可原因）", -380, 44, (240, 170, 140))
                text(t, "把 Hiyori 放到 assets/models/Hiyori/（4.1.1 禁止再配布）", -380, 16, (170, 182, 200))
                text(t, "下载：live2d.com/en/learn/sample/ 同意条款后取", -380, -10, (150, 220, 255))
                text(t, "This content uses sample data owned and copyrighted by Live2D Inc.", -380, -40, (140, 150, 168))
            pygame.display.flip()
            await pygame.tasks.yield_now()

    motion = pygame_live2d.load_motion(MOTION)
    player = pygame_live2d.motion_player(motion)
    params = rt.parameter_ids()                          # 可驱动参数 id 表
    buf = pygame.Surface((W, H))                         # 产物面：管线画这里

    playing = True
    swing = params[0] if params else None
    t_sec = 0.0

    while True:
        for e in pygame.event.get():
            if e.type == pygame.event.QUIT:
                return
            if e.type == "keydown":
                if e.key == pygame.key.K_ESCAPE:
                    return
                elif e.key == pygame.key.K_m:
                    playing = not playing
                elif e.key == pygame.key.K_r:
                    player.restart()
                elif e.key in (pygame.key.K_1, pygame.key.K_2, pygame.key.K_3):
                    idx = {pygame.key.K_1: 0, pygame.key.K_2: 1, pygame.key.K_3: 2}[e.key]
                    swing = params[idx] if idx < len(params) else swing

        dt = 1.0 / 60.0
        if playing:
            player.tick(dt)                              # 时间轴推进
            player.apply(rt)                             # 动作写进参数
        if swing:                                        # 手工再叠一摆动，看参数确实直通
            t_sec += dt
            rt.set_parameter_normalized(swing, 0.5 + 0.35 * pygame.math.sin(t_sec * 2.0))
        rt.update_meshes()                               # 参数 → 网格
        rt.draw(buf, scale=0.9)                           # 全管线画进产物面

        with screen.render() as t:
            t.fill((14, 16, 22))
            pygame.gfxdraw.draw_surface(t, buf)
            text(t, "pygame_live2d —— rt.draw(buf) 之后当图片贴", -388, 276, (150, 220, 255))
            text(t, "M 播放/暂停 · R 回零 · 1/2/3 摆动参数 · ESC 退出", -388, 256,
                 (255, 224, 130))
            rows = [
                ("canvas_size()", str(rt.canvas_size())),
                ("mesh_count()", str(rt.mesh_count())),
                ("parameter_ids() 数", str(len(params))),
                ("摆动参数", str(swing)),
                ("motion.duration()", f"{motion.duration():.2f} s"),
                ("player.time()", f"{player.time():.2f} s"),
                ("player.is_finished()", str(player.is_finished())),
            ]
            y = -170
            for label, value in rows:
                text(t, label, -388, y, (158, 170, 190))
                text(t, value, -200, y, (238, 244, 250))
                y -= 20

        pygame.display.flip()
        await pygame.tasks.yield_now()


