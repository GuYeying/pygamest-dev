# skip_taskbar —— 隐藏任务栏 / Dock 图标（桌宠第二件套）
#
# 同样是构建期 feature 门控：feature "skip-taskbar" 没启用就查不到这两个函数。
#   pygame.display.set_skip_taskbar(True)      隐藏任务栏按钮（macOS = Dock 图标）
#   pygame.display.get_skip_taskbar() -> bool  读回 OS 侧状态
# Windows 上的实现是"工具窗"位（WS_EX_TOOLWINDOW）——副作用有两层：
#   1) **Alt+Tab 列表里也一起消失**（桌宠正合预期，普通应用别乱开）
#   2) 窗口边框变成工具窗样式：细边 + 小标题栏 + 只剩一个关闭按钮
#      （最小化/最大化被 Windows 自己摘掉了，这是工具窗语义，不是 bug）
# 连那个关闭按钮也不想要 = 再加 NOFRAME（去装饰）：整条标题栏消失，
# 桌宠就应该长这样。运行时切 NOFRAME 就是再调一次 set_mode（幂等）。
#
# 圆角：set_corner_radius(px) / get_corner_radius() —— 跨平台口子，不支持的
# 平台是空实现（调用不报错、读回 0）。开着 skip_taskbar 时**默认方角**（工具
# 窗再叠圆角观感乱），要圆角自己再调。Windows 实现 = 关 DWM 默认圆角 + 用
# SetWindowRgn 裁剪，硬边无抗锯齿（尺寸变化引擎自动重建区域）。
#
# 验收靠眼睛：按 S 之后看任务栏按钮（以及 Alt+Tab 列表）、看边框变样；
# 按 B 看整条标题栏（含关闭按钮）消失；按 R 看四个角变圆/变方。
#
# 按键：S 切换隐藏 · B 切换无边框 · R 切换圆角 · ESC 退出
import pygame

W, H = 800, 600
RADII = (0, 8, 16, 32)


async def main():
    has = hasattr(pygame.display, "set_skip_taskbar")
    has_radius = hasattr(pygame.display, "set_corner_radius")
    pygame.display.set_caption("skip_taskbar —— 隐藏任务栏按钮")
    screen = pygame.display.set_mode((W, H))
    screen.set_camera(pygame.render.game_camera_ortho(W, H, W, H))
    font = pygame.font.Font("cjk", 15)
    small = pygame.font.Font("cjk", 13)

    def text(t, s, x, y, color=(210, 220, 235), f=None):
        f = f or small
        w, _ = f.size(s)
        pygame.gfxdraw.draw_surface(t, f.render(s, True, color),
                                    transform=pygame.math.mat4_translation(x + w / 2, y, 0))

    hidden = False
    borderless = False
    radius_idx = 0

    def apply_frame():
        # 幂等重入：窗口已存在时 set_mode 只做"窗口请求"（旗标即时生效，
        # 不重建窗口、不重建交换链）——NOFRAME = 去装饰 = 无标题栏无按钮
        pygame.display.set_mode((W, H), pygame.display.NOFRAME if borderless else 0)

    def apply_radius():
        # set_skip_taskbar 会把圆角清零（工具窗默认方角），所以 S/B 之后要按
        # 当前档位重设；尺寸变化引擎自己重建区域，这里不用管
        if has_radius:
            pygame.display.set_corner_radius(RADII[radius_idx])

    while True:
        for e in pygame.event.get():
            if e.type == pygame.event.QUIT:
                return
            if e.type == "keydown":
                if e.key == pygame.key.K_ESCAPE:
                    return
                elif e.key == pygame.key.K_s and has:
                    hidden = not hidden
                    pygame.display.set_skip_taskbar(hidden)
                    apply_radius()
                    if hidden:
                        # 藏了任务栏按钮后，窗口只能靠画面自己证明还活着
                        pygame.display.set_caption("（任务栏里已经找不到这个窗口了）")
                elif e.key == pygame.key.K_b and has:
                    borderless = not borderless
                    apply_frame()
                    apply_radius()
                elif e.key == pygame.key.K_r and has_radius:
                    radius_idx = (radius_idx + 1) % len(RADII)
                    apply_radius()

        with screen.render() as t:
            t.fill((14, 16, 22))
            text(t, "pygame.display.set_skip_taskbar —— 隐藏任务栏按钮", -388, 200,
                 (150, 220, 255), font)

            if not has:
                text(t, "本构建没有这两个 API（feature \"skip-taskbar\" 未启用）",
                     -388, 164, (240, 170, 140), font)
                text(t, "重建：cargo build --release --features skip-taskbar", -388, 136,
                     (150, 220, 255))
                text(t, "启用后按 S 切换，然后看任务栏按钮 / Alt+Tab 列表", -388, 110,
                     (170, 182, 200))
            else:
                readback = pygame.display.get_skip_taskbar()
                text(t, f"set_skip_taskbar({hidden})    get_skip_taskbar() = {readback}",
                     -388, 164, (170, 235, 190) if readback == hidden else (240, 140, 140), font)
                text(t, "当前状态：任务栏按钮" + ("已隐藏（Alt+Tab 里也不在）" if readback
                                                  else "可见"), -388, 136, (238, 244, 250), font)
                text(t, "边框：NOFRAME" if borderless else "边框：系统标题栏",
                     -388, 108, (238, 244, 250))
                text(t, "Windows 工具窗 = 细边 + 只剩关闭按钮（最小/最大化被系统摘掉）",
                     -388, 80, (170, 182, 200))
                text(t, "B 加 NOFRAME 后，那个关闭按钮也一起没有——桌宠的标准形态",
                     -388, 58, (170, 182, 200))
                if has_radius:
                    want = RADII[radius_idx]
                    got = pygame.display.get_corner_radius()
                    text(t, f"圆角：想要 {want}px    get_corner_radius() = {got}px",
                         -388, 30, (170, 235, 190) if got == want else (240, 140, 140))
                    text(t, "R 换圆角（0/8/16/32）· 不支持圆角的平台恒 0", -388, 6,
                         (170, 182, 200))
                text(t, "S 切换隐藏 · B 切换无边框 · R 切换圆角 · ESC 退出", -388, -24,
                     (255, 224, 130))

        pygame.display.flip()
        await pygame.tasks.yield_now()
