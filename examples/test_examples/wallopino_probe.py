# wallopino_probe —— 桌面壁纸能力探测（不 attach，只验证 import /
# 显示器枚举 / HWND 出口）。
import pygame
import pygame_wallopino as wp


async def main():
    print("[probe] module:", wp)
    print("[probe] supports_dynamic_wallpaper =", wp.supports_dynamic_wallpaper())
    print("[probe] supports_multi_monitor =", wp.supports_multi_monitor())

    mons = wp.enumerate_monitors()
    print(f"[probe] monitors: {len(mons)}")
    for i, m in enumerate(mons):
        print(f"  [{i}] {m.width}x{m.height} at ({m.x},{m.y}) "
              f"work {m.work_width}x{m.work_height}+{m.work_x},{m.work_y}")

    vw = max((m.x + m.width) for m in mons) if mons else 800
    vh = max((m.y + m.height) for m in mons) if mons else 600
    print(f"[probe] virtual desktop: {vw}x{vh}")

    screen = pygame.display.set_mode((vw, vh), pygame.display.NOFRAME)
    print("[probe] hwnd(screen) =", hex(wp.hwnd_of(screen)))
    print("[probe] hwnd(main)   =", hex(wp.hwnd_of()))
    print("[probe] OK")
