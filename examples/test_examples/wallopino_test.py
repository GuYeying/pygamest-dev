# wallopino_test —— 桌面壁纸（wallopino 0.1 适配）实测：
# set_mode → attach() → 窗口 reparent 到 WorkerW 层（桌面图标背后）
# → 渲染动画 → detach() 恢复。
import pygame
import pygame_wallopino as wp
import time


async def main():
    mons = wp.enumerate_monitors()
    vw = max((m.x + m.width) for m in mons) if mons else 800
    vh = max((m.y + m.height) for m in mons) if mons else 600
    print(f"[wp-test] virtual desktop {vw}x{vh}")

    screen = pygame.display.set_mode((vw, vh), pygame.display.NOFRAME)
    print("[wp-test] hwnd(screen) =", hex(wp.hwnd_of(screen)))
    print("[wp-test] hwnd(main)   =", hex(wp.hwnd_of()))

    w = wp.attach(screen=screen)
    print("[wp-test] handles =", w.handles())
    m = w.monitor()
    print("[wp-test] monitor =", (m.width, m.height) if m else None)
    print("[wp-test] pre_24h2 =", w.is_pre_24h2())
    w.start_watcher(100)

    font = pygame.font.Font("cjk", 24)
    frame = 0
    t0 = time.time()
    while time.time() - t0 < 3.0:          # 3 秒窗口期（截图在外部抓）
        for e in pygame.event.get():
            if e.type == pygame.event.QUIT:
                w.detach()
                return
            if e.type == pygame.event.KEYDOWN and e.key == pygame.key.K_ESCAPE:
                w.detach()
                return
        w.update_mouse_state()
        mx, my = w.mouse_pos()
        with screen.render() as t:
            pygame.gfxdraw.draw_batch(t, pygame.gfxdraw.gen_rect(vw - 40, vh - 40),
                                      color=(20, 70, 130, 235))
            line = font.render(
                f"wallopino 壁纸 · frame {frame} · 鼠标 {mx:.0f},{my:.0f}",
                True, (255, 255, 255))
            pygame.gfxdraw.draw_surface(t, line, transform=pygame.math.mat4_translation(0, 0, 0))
        pygame.display.flip()
        await pygame.tasks.yield_now()
        frame += 1

    w.detach()
    print("[wp-test] detach 完成")
