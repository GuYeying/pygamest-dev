# tray —— 系统托盘图标（桌宠第三件套）
#
# 构建期 feature "tray" 门控（三桌面都实装：Win32 / macOS / Linux ksni）。
#   pygame.display.set_tray(icon, tooltip, menu)   icon = 离屏 Surface
#                                                  menu = [(id, 文字), ...]
#   pygame.display.remove_tray()                   未安装时是空操作
# 交互不会走鼠标坐标，而是**事件系统上浮**成三种事件（type 是字符串）：
#   "trayclick"        左键点图标（带 e.button / e.x / e.y）
#   "traymenu"         点了菜单项（带 e.id = 菜单 id）
#   "traydoubleclick"  双击图标
# 所以监听的就是这三个事件名——本案例把最近一条打在屏幕上。
#
# 按键：R 重装（带菜单） · X 摘掉 · ESC 退出
import pygame

W, H = 800, 600


async def main():
    has = hasattr(pygame.display, "set_tray")
    pygame.display.set_caption("tray —— 系统托盘图标")
    screen = pygame.display.set_mode((W, H))
    screen.set_camera(pygame.render.game_camera_ortho(W, H, W, H))
    font = pygame.font.Font("cjk", 15)
    small = pygame.font.Font("cjk", 13)

    def text(t, s, x, y, color=(210, 220, 235), f=None):
        f = f or small
        w, _ = f.size(s)
        pygame.gfxdraw.draw_surface(t, f.render(s, True, color),
                                    transform=pygame.math.mat4_translation(x + w / 2, y, 0))

    # 托盘图标：64×64 程序化 Surface（绿底 + 红点，托盘里一眼认得）
    icon = pygame.Surface((64, 64))
    with icon.render() as it:
        it.fill((40, 130, 70))
        # 离屏面的坐标也是**中心锚**——(0,0) 才是图标正中
        pygame.gfxdraw.draw_batch(it, pygame.gfxdraw.gen_circle(16),
                                  transform=pygame.math.mat4_translation(0, 0, 0),
                                  color=(235, 80, 80))

    menu = [("show", "显示窗口"), ("about", "关于"), ("quit", "退出")]
    installed = False
    last = "（无）"
    if has:
        pygame.display.set_tray(icon, "pygamest 托盘案例", menu)
        installed = True

    while True:
        for e in pygame.event.get():
            if e.type == pygame.event.QUIT:
                return
            if e.type == "keydown":
                if e.key == pygame.key.K_ESCAPE:
                    return
                elif e.key == pygame.key.K_r and has:
                    pygame.display.set_tray(icon, "pygamest 托盘案例", menu)
                    installed = True
                    last = "set_tray(...) 重装"
                elif e.key == pygame.key.K_x and has:
                    pygame.display.remove_tray()
                    installed = False
                    last = "remove_tray() 摘除"
            if e.type == "trayclick":
                last = f"trayclick button={e.button} pos=({e.x}, {e.y})"
            elif e.type == "traydoubleclick":
                last = f"traydoubleclick button={e.button}"
            elif e.type == "traymenu":
                last = f"traymenu id={e.id}"
                if e.id == "quit":
                    return

        with screen.render() as t:
            t.fill((14, 16, 22))
            text(t, "pygame.display.set_tray —— 托盘图标 + 三种上浮事件", -388, 200,
                 (150, 220, 255), font)

            if not has:
                text(t, "本构建没有这两个 API（feature \"tray\" 未启用）",
                     -388, 164, (240, 170, 140), font)
                text(t, "重建：cargo build --release --features tray", -388, 136,
                     (150, 220, 255))
                text(t, "启用后托盘区会出现图标：左键 = trayclick，右键 = 弹菜单，"
                        "双击 = traydoubleclick", -388, 110, (170, 182, 200))
            else:
                text(t, f"已安装 = {installed}    最近事件：{last}", -388, 164,
                     (170, 235, 190), font)
                text(t, "托盘图标：绿底红点（64×64 程序化 Surface，零图片资产）",
                     -388, 136, (238, 244, 250))
                text(t, "菜单项：show / about / quit —— 点 quit 直接退出本案例",
                     -388, 110, (170, 182, 200))
                text(t, "监听的事件名是字符串：\"trayclick\" / \"traymenu\" / "
                        "\"traydoubleclick\"", -388, 88, (170, 182, 200))
                text(t, "R 重装 · X 摘除 · ESC 退出", -388, 40, (255, 224, 130))

            # 把图标自己画一份在窗口里，方便对照托盘区那个是不是它
            if has:
                pygame.gfxdraw.draw_surface(t, icon, dst_rect=(-24.0, -140.0, 64.0, 64.0))
                text(t, "← 就是这个图标", 60, -108, (150, 160, 176))

        pygame.display.flip()
        await pygame.tasks.yield_now()


