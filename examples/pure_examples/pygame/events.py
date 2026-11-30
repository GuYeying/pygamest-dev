# events —— 事件系统全景（event / key / touch / gamepad）
#
# 一屏看全四层输入：
#   ① pygame.event —— 事件队列本体（get / poll / clear / custom_code /
#      post_user），左栏是最近事件流水，每条都带它的原始字段
#   ② pygame.key  —— 键盘：按下态快照、修饰键、焦点、自动重复、文本输入
#   ③ pygame.touch —— 多指快照（移动端才有；桌面恒 0 指，接口仍照调）
#   ④ pygame.gamepad —— 手柄：连接态、按钮按下/本帧新按下、轴值
#
# 看点在左栏那条流水：移动鼠标、按键、滚动滚轮、打字，都会冒出一条带
# 完整字段的事件；另外每 90 帧会用 custom_code()+post_user() 自己造一条
# 自定义事件，观察它 type=user、key=事件码。
#
# 按键：在窗口里直接打字 → textinput 事件；ESC 清空输入串
#       （若想退出请点窗口关闭按钮）
# 坐标：中心系像素域（原点屏幕中心、y 向上），800×600 逻辑画布。
import pygame

W, H = 800, 600
ROW = 20
K = pygame.key


def describe(e):
    """把一条事件压成一行可读文本（每个事件只列它真正带的字段）。"""
    if e.type in ("keydown", "keyup"):
        return f"{e.type} key={K.name(e.key)} mod={e.mod} repeat={e.repeat}"
    if e.type in ("mousebuttondown", "mousebuttonup"):
        return f"{e.type} button={e.button} pos=({e.x}, {e.y})"
    if e.type == "mousemotion":
        return f"{e.type} pos=({e.x}, {e.y})"
    if e.type == "mousewheel":
        return f"{e.type} dx={e.x} dy={e.y}"
    if e.type == "textinput":
        return f'{e.type} text="{e.text}"'
    if e.type == "resized":
        return f"{e.type} {e.w}x{e.h}"
    if e.type == "user":
        return f"{e.type} 自定义事件 key={e.key}"
    return e.type


async def main():
    pygame.display.set_caption("events —— event / key / touch / gamepad")
    screen = pygame.display.set_mode((W, H))
    screen.set_camera(pygame.render.game_camera_ortho(W, H, W, H))
    font = pygame.font.Font("cjk", 14)

    def text(t, s, x, y, color=(198, 210, 226)):
        w, _ = font.size(s)
        pygame.gfxdraw.draw_surface(t, font.render(s, True, color),
                                    transform=pygame.math.mat4_translation(x + w / 2, y, 0))

    K.start_text_input()          # 开文本输入（会额外收到 textinput 事件）
    K.set_repeat(300, 40)         # 按住 300ms 后每 40ms 自动重复（keydown.repeat=1）

    # 演示协议：自己分配一个事件码，每 90 帧往队列里投一条
    MY_EVENT = pygame.event.custom_code()

    log = []
    typed = ""
    frame = 0
    while True:
        if frame % 150 == 0:
            pygame.event.post_user(MY_EVENT)      # 下一帧就能从 get() 收到

        for e in pygame.event.get():
            if e.type == pygame.event.QUIT:
                return
            if e.type == "keydown" and e.key == K.K_ESCAPE:
                typed = ""
            if e.type == "textinput":
                typed = (typed + e.text)[-32:]
            log.insert(0, describe(e))
            del log[14:]

        pressed = K.get_pressed()                 # 全键快照（Pressed，按 Key 取）
        mods = K.get_mods()                       # KMOD 位集
        mod_names = "".join([
            "S" if mods & K.KMOD_SHIFT else "-",
            "C" if mods & K.KMOD_CTRL else "-",
            "A" if mods & K.KMOD_ALT else "-",
            "M" if mods & K.KMOD_META else "-",
        ])

        with screen.render() as t:
            t.fill((14, 16, 22))
            text(t, "pygame.event —— 最近 14 条事件（含原始字段）", -388, 272, (150, 220, 255))
            y = 248
            for line in log:
                text(t, line, -388, y, (206, 216, 230))
                y -= ROW
            text(t, f"custom_code() = {MY_EVENT} → post_user() 每 150 帧投一条",
                 -388, y - 6, (130, 142, 160))

            # ═══ 右栏：key ═══
            x = 20
            text(t, "pygame.key", x, 272, (150, 220, 255))
            key_rows = [
                ("get_focused()", str(K.get_focused())),
                ("pressed.get(K_a)", str(pressed.get(K.K_a))),
                ("  W A S D", f"{int(pressed.get(K.K_w))}{int(pressed.get(K.K_a))}"
                              f"{int(pressed.get(K.K_s))}{int(pressed.get(K.K_d))}"),
                ("  方向键", f"{int(pressed.get(K.K_UP))}{int(pressed.get(K.K_DOWN))}"
                            f"{int(pressed.get(K.K_LEFT))}{int(pressed.get(K.K_RIGHT))}"),
                ("  空格", str(pressed.get(K.K_SPACE))),
                ("get_mods() 位", f"{mods}   Shift/Ctrl/Alt/Meta = {mod_names}"),
                ("get_repeat()", str(K.get_repeat())),
                ("textinput 累计", f'"{typed}"'),
            ]
            y = 246
            for name, val in key_rows:
                text(t, name, x, y, (170, 182, 200))
                text(t, val, x + 168, y, (240, 244, 250))
                y -= ROW

            # ═══ 右栏：mouse ═══
            y -= 6
            text(t, "pygame.mouse", x, y, (150, 220, 255))
            y -= ROW
            mrows = [
                ("get_pos()", str(pygame.mouse.get_pos())),
                ("get_rel()", str(pygame.mouse.get_rel())),
                ("get_pressed()", str(pygame.mouse.get_pressed())),
                ("get_visible/grab", f"{pygame.mouse.get_visible()} / {pygame.mouse.get_grab()}"),
                ("get_focused()", str(pygame.mouse.get_focused())),
            ]
            for name, val in mrows:
                text(t, name, x, y, (170, 182, 200))
                text(t, val, x + 168, y, (240, 244, 250))
                y -= ROW

            # ═══ 右栏：touch ═══
            y -= 6
            text(t, "pygame.touch（移动端；桌面恒 0 指）", x, y, (150, 220, 255))
            y -= ROW
            text(t, "get_count()", x, y, (170, 182, 200))
            text(t, str(pygame.touch.get_count()), x + 168, y, (240, 244, 250))
            y -= ROW
            text(t, "get_fingers()", x, y, (170, 182, 200))
            text(t, str(pygame.touch.get_fingers()), x + 168, y, (240, 244, 250))
            y -= ROW
            text(t, "get_pos(0)", x, y, (170, 182, 200))
            text(t, str(pygame.touch.get_pos(0)), x + 168, y, (240, 244, 250))
            y -= ROW + 6

            # ═══ 右栏：gamepad ═══
            text(t, "pygame.gamepad", x, y, (150, 220, 255))
            y -= ROW
            pad = pygame.gamepad.primary()          # 第一个手柄；无 = None
            text(t, "count / connected", x, y, (170, 182, 200))
            text(t, f"{pygame.gamepad.get_count()} / {pygame.gamepad.connected()}",
                 x + 168, y, (240, 244, 250))
            y -= ROW
            text(t, "primary()", x, y, (170, 182, 200))
            text(t, "未连接手柄" if pad is None else str(pad), x + 168, y, (240, 244, 250))
            y -= ROW
            if pad is None:                          # 无手柄也照调一次，看默认返回值
                text(t, "get_pressed(0,SOUTH)", x, y, (170, 182, 200))
                text(t, str(pygame.gamepad.get_pressed(0, pygame.gamepad.BTN_SOUTH)),
                     x + 168, y, (240, 244, 250))
                y -= ROW
                text(t, "get_axis(0, LX)", x, y, (170, 182, 200))
                text(t, str(pygame.gamepad.get_axis(0, pygame.gamepad.AXIS_LX)),
                     x + 168, y, (240, 244, 250))
            else:
                text(t, "SOUTH 按下/本帧", x, y, (170, 182, 200))
                text(t, f"{pygame.gamepad.get_pressed(pad, pygame.gamepad.BTN_SOUTH)} / "
                        f"{pygame.gamepad.just_pressed(pad, pygame.gamepad.BTN_SOUTH)}",
                     x + 168, y, (240, 244, 250))
                y -= ROW
                text(t, "AXIS_LX", x, y, (170, 182, 200))
                text(t, f"{pygame.gamepad.get_axis(pad, pygame.gamepad.AXIS_LX):.2f}",
                     x + 168, y, (240, 244, 250))

            text(t, "打字 → textinput 事件；ESC 清空输入；滚轮 → mousewheel",
                 -388, -262, (128, 138, 154))

        pygame.display.flip()
        frame += 1
        await pygame.tasks.yield_now()

