# gui_input_test —— egui 输入链专项案例（桌面 / 手机同一份，肉眼验收）：
# ① 点击坐标：一排窄按钮，点哪个只有哪个涨——落在隔壁 = 坐标偏移
# ② 第一下不丢：先在输入框打字，再直接点按钮，第一下就该生效
# ③ 点外失焦：点输入框外的按钮 / 另一个框 / 空白，焦点立刻换手
# ④ 软键盘：手机上聚焦输入框键盘当场弹、点外当场收（wants_keyboard 同步显示）
# ⑤ 事件坐标对照：最近一次 MOUSEBUTTONDOWN 的 e.x / e.y（中心原点 y 向上）
#    与换算后的画布坐标（左上原点 y 向下）——两者对不上 = 换算层问题
# 用法：只在这排靶按钮里用最快速度连点，按下数应等于命中数；
#       打字→点按钮、点空白→再点输入框，各一次即可看出首点是否被吃。
# 退出：ESC / 关窗。
import pygame
import pygame_gui as egui

W, H = 900, 620
TARGETS = ("①", "②", "③", "④", "⑤")


class Hud(egui.UiBase):
    def __init__(self):
        super().__init__()
        self.left = "左框：点我聚焦"
        self.right = "右框：点我聚焦"
        self.hits = [0] * len(TARGETS)
        self.presses = 0
        self.a = 0
        self.b = 0
        self.down = None   # 最近一次按下的 (e.x, e.y, button)

    def draw(self, ui):
        ui.heading("egui 输入链：坐标 / 首点 / 失焦 / 键盘")

        with ui.horizontal():
            self.left = ui.text_edit(self.left)
            self.right = ui.text_edit(self.right)
        ui.label(f"键盘请求 = {egui.wants_keyboard()}（聚焦任一输入框应为 True）")

        ui.separator()
        ui.label("靶条：只在这里连点，按下数应等于命中数")
        with ui.horizontal():
            for i, mark in enumerate(TARGETS):
                if ui.button(f"{mark} {self.hits[i]:02d}"):
                    self.hits[i] += 1
                    print(f"[gui-input] hit {mark} -> {self.hits[i]}")
        ui.label(f"按下 {self.presses} 次 / 命中 {sum(self.hits)} 次")

        ui.separator()
        ui.label("聚焦态下点按钮（第一下应生效）")
        with ui.horizontal():
            if ui.button(f"按钮 A {self.a:02d}"):
                self.a += 1
                print(f"[gui-input] click A -> {self.a}")
            if ui.button(f"按钮 B {self.b:02d}"):
                self.b += 1
                print(f"[gui-input] click B -> {self.b}")

        ui.separator()
        if self.down is None:
            ui.label("最近按下 = 无")
        else:
            x, y, button = self.down
            ui.label(f"最近按下 e.x/e.y = ({x}, {y}) button={button}")
            ui.label(f"换算画布坐标 = ({x + W // 2}, {H // 2 - y})")


async def main():
    pygame.display.set_caption("gui_input_test —— 输入链专项")
    screen = pygame.display.set_mode((W, H), gui=True)
    screen.set_camera(pygame.render.game_camera_ortho(W, H, W, H))
    hud = Hud()

    while True:
        for e in pygame.event.get():
            if e.type == pygame.event.QUIT:
                return
            if e.type == pygame.event.KEYDOWN and e.key == pygame.key.K_ESCAPE:
                return
            if e.type == pygame.event.MOUSEBUTTONDOWN:
                hud.presses += 1
                hud.down = (e.x, e.y, e.button)
            egui.event(e)

        with screen.render() as r:
            r.fill((24, 26, 34))
            r.draw_ui(hud)

        pygame.display.flip()
        await pygame.tasks.yield_now()
