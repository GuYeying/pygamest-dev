# click_through —— 鼠标穿透（桌宠形态的基座）
#
# 能力位是**构建期 feature** 门控的：feature "click-through" 没启用，这两个
# 函数压根不存在（attr 都查不到），所以案例第一件事是 hasattr 问一句。
# 用法就两句：
#   pygame.display.set_click_through(True)      开了之后鼠标事件落到**下层窗口**
#   pygame.display.get_click_through() -> bool  读回 OS 侧真实状态
# 注意：穿透之后本窗口收不到任何鼠标事件——想恢复只能靠键盘（本案例用 C）
# 或外部通道。这也是桌宠的常态：看得见、不挡你干活。
#
# 窗口用 NOFRAME + TRANSPARENT 建（无边框、alpha 0 处透出桌面），就是桌宠的样子。
#
# 按键：C 切换穿透 · ESC 退出
import pygame

W, H = 800, 600


async def main():
    has = hasattr(pygame.display, "set_click_through")
    pygame.display.set_caption("click_through —— 鼠标穿透")
    screen = pygame.display.set_mode(
        (W, H), pygame.display.NOFRAME | pygame.display.TRANSPARENT if has else 0)
    screen.set_camera(pygame.render.game_camera_ortho(W, H, W, H))
    font = pygame.font.Font("cjk", 15)
    small = pygame.font.Font("cjk", 13)

    def text(t, s, x, y, color=(210, 220, 235), f=None):
        f = f or small
        w, _ = f.size(s)
        pygame.gfxdraw.draw_surface(t, f.render(s, True, color),
                                    transform=pygame.math.mat4_translation(x + w / 2, y, 0))

    through = False
    clicks = 0                                    # 收到几次鼠标按下（穿透时应为 0）
    if has:
        pygame.display.set_click_through(False)    # 先关，保证能收到本案例的点击

    while True:
        for e in pygame.event.get():
            if e.type == pygame.event.QUIT:
                return
            if e.type == "keydown":
                if e.key == pygame.key.K_ESCAPE:
                    return
                elif e.key == pygame.key.K_c and has:
                    through = not through
                    pygame.display.set_click_through(through)
            if e.type == "mousebuttondown":
                clicks += 1

        with screen.render() as t:
            # 半透明面板：透明窗里 alpha 0 = 完全透出桌面
            pygame.gfxdraw.draw_batch(t, pygame.gfxdraw.gen_rect(560, 220),
                                      transform=pygame.math.mat4_translation(-60, 0, 0),
                                      color=(24, 30, 44, 225))
            text(t, "pygame.display.set_click_through —— 鼠标穿透", -320, 88,
                 (150, 220, 255), font)

            if not has:
                text(t, "本构建没有这两个 API（feature \"click-through\" 未启用）",
                     -320, 52, (240, 170, 140), font)
                text(t, "重建：cargo build --release --features click-through", -320, 24,
                     (150, 220, 255))
                text(t, "启用后：C 键切穿透，状态行会显示 OS 读回值", -320, -2, (170, 182, 200))
            else:
                readback = pygame.display.get_click_through()
                text(t, f"set_click_through({through})    get_click_through() = {readback}",
                     -320, 52, (170, 235, 190) if readback == through else (240, 140, 140), font)
                text(t, "穿透 ON：点击落到下层窗口，本窗口收不到鼠标事件", -320, 22,
                     (170, 182, 200))
                text(t, "覆盖上面这句话的地方点几下，看下面计数涨不涨：", -320, 0, (170, 182, 200))
                text(t, f"mousebuttondown 累计 = {clicks}", -320, -26, (238, 244, 250), font)
                text(t, "C 切换穿透 · ESC 退出", -320, -58, (255, 224, 130))

        pygame.display.flip()
        await pygame.tasks.yield_now()
