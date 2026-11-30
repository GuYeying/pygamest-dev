# probe_feature_gates —— 构建能力位自检（打包后的解释器跑一遍就知道带了什么）
#
# 这个引擎大量接口是**构建期 feature 门控**的：没启用 feature 的构建连属性都不存在。
# 所以验收第一步不是跑玩法，而是问一句"你到底带了什么"：
#   桌宠三件套  click-through / skip-taskbar / tray
#   多窗口      display.create_window
#   可选模块    pygame_spine / pygame_live2d / pygame_ozz / pygame_tilemap / pygame_voxelis …
# 本文件只打印，不开窗；任何一项缺失都打 [--] 而不是抛错。
import pygame

OK = "[OK]"
NO = "[--]"


def row(label, present, extra=""):
    print(f"{OK if present else NO} {label}{('  ' + extra) if extra else ''}")


print("=== 平台 / 版本")
row("get_platform()", True, pygame.get_platform())
row("version", True, f"{pygame.version.get_version()} / {pygame.version.ver}")

print("\n=== display 能力位（feature 门控）")
for name, feat in (
    ("set_click_through", "click-through"),
    ("get_click_through", "click-through"),
    ("set_skip_taskbar", "skip-taskbar"),
    ("get_skip_taskbar", "skip-taskbar"),
    ("set_tray", "tray"),
    ("remove_tray", "tray"),
    ("create_window", "multi-window"),
):
    row(f"display.{name}", hasattr(pygame.display, name), "" if hasattr(pygame.display, name)
        else f"需 feature {feat}")

print("\n=== display 无条件接口")
for name in ("set_mode", "flip", "set_caption", "set_opacity", "set_orientation",
             "map_point", "quit"):
    row(f"display.{name}", hasattr(pygame.display, name))

print("\n=== 托盘事件常量（feature tray）")
for name in ("TRAYCLICK", "TRAYMENU", "TRAYDOUBLECLICK"):
    row(f"event.{name}", hasattr(pygame.event, name))

print("\n=== 可选顶层模块")
for mod in ("pygame_ozz", "pygame_spine", "pygame_live2d", "pygame_tilemap",
            "pygame_voxelis", "pygame_egui", "pygame_physics", "pygame_fluid"):
    try:
        m = __import__(mod)
        row(mod, True, f"{len([n for n in dir(m) if not n.startswith('_')])} 个公开名")
    except ModuleNotFoundError:
        row(mod, False, "未编译")

print("\n=== 必带子模块抽查（pygame 不是 package——只能按属性查）")
for name in ("mixer", "io", "net", "parse", "codec", "ds", "video", "tasks",
             "touch", "gamepad", "event", "key", "mouse", "transform", "font"):
    row(f"pygame.{name}", hasattr(pygame, name))

print("\n[probe] 完成")
