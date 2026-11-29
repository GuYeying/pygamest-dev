# gui_input_test —— egui 已绑定接口全覆盖 + 输入链自检（桌面 / 手机同一份）：
# 上半段 = 输入链自检（点击坐标命中 / 第一下不丢 / 点外失焦 / 软键盘时机）
# 下半段 = 滚动区里逐个走完全部 31 个 ui.* 方法，外加上一批新接的模块级
#          range_slider/date_picker 之外那六个：set_theme / style_override /
#          style_reset / set_font_scale / set_scale / scale() 回显
# 用法：① 靶条里快速连点，按下数应等于命中数；② 打字后直接点按钮，第一下生效；
#       ③ 点框外焦点头手、手机键盘当场收；④ 滚动区把每个控件都碰一遍看回显。
# 退出：ESC / 关窗。
import pygame
import pygame_gui as egui

W, H = 900, 620
TARGETS = ("①", "②", "③", "④", "⑤")


class Hud(egui.UiBase):
    def __init__(self):
        super().__init__()
        # 输入链
        self.left = "左框：点我聚焦"
        self.right = "右框：点我聚焦"
        self.hits = [0] * len(TARGETS)
        self.presses = 0
        self.a = 0
        self.b = 0
        self.down = None
        # 接口覆盖
        self.theme = "dark"
        self.font_scale = 1.0
        self.checked = True
        self.sel = False
        self.name = "玩家名"
        self.password = "secret"
        self.mline = "多行文本\n第二行"
        self.mode = 1
        self.combo = 1
        self.gravity = 9.8
        self.speed = 1.0
        self.n = 5
        self.frac = 0.0
        self.color = (120, 160, 220, 255)
        self.range = (4.0, 16.0)
        self.date = (2026, 11, 29)

    def draw(self, ui):
        ui.heading("egui 接口覆盖 + 输入链")

        # ═══ 输入链自检（固定不动，方便连点）═══
        with ui.horizontal():
            self.left = ui.text_edit(self.left)
            self.right = ui.text_edit(self.right)
        ui.label(f"键盘请求 = {egui.wants_keyboard()} / 指针请求 = {egui.wants_pointer()}")

        ui.label("靶条：只在这里连点，按下数应等于命中数")
        with ui.horizontal():
            for i, mark in enumerate(TARGETS):
                if ui.button(f"{mark} {self.hits[i]:02d}"):
                    self.hits[i] += 1
                    print(f"[gui-input] hit {mark} -> {self.hits[i]}")
        ui.label(f"按下 {self.presses} 次 / 命中 {sum(self.hits)} 次")

        with ui.horizontal():
            if ui.button(f"按钮 A {self.a:02d}"):
                self.a += 1
                print(f"[gui-input] click A -> {self.a}")
            if ui.button(f"按钮 B {self.b:02d}"):
                self.b += 1
                print(f"[gui-input] click B -> {self.b}")
            if self.down is None:
                ui.label("最近按下 = 无")
            else:
                x, y, button = self.down
                ui.label(f"最近按下 ({x}, {y}) b={button} → 画布 "
                         f"({x + W // 2}, {H // 2 - y})")

        ui.separator()

        # ═══ 全接口覆盖（滚动区，逐个碰一遍看回显）═══
        ui.scroll_area(self.cover)

    def cover(self, ui):
        # ── 文本族 ──
        ui.small_heading("文本：heading / small_heading / strong / label /"
                         " monospace / colored / hyperlink")
        ui.heading("heading 标题")
        ui.strong("strong 加粗")
        ui.label("label 普通文本")
        ui.monospace("monospace 0O l1I")
        ui.colored("colored 彩色文本", 255, 180, 90)
        ui.hyperlink("hyperlink 超链接", "https://example.com")
        ui.separator()

        # ── 输入族 ──
        ui.small_heading("输入：text_edit / password / text_edit_multiline")
        self.name = ui.text_edit(self.name)
        ui.label(f"单行 = {self.name}")
        self.password = ui.password(self.password)
        ui.label(f"密码长度 = {len(self.password)}")
        self.mline = ui.text_edit_multiline(self.mline)
        ui.label(f"多行行数 = {len(self.mline.splitlines())}")
        ui.separator()

        # ── 选择族 ──
        ui.small_heading("选择：checkbox / selectable / radio_group / combo_box")
        self.checked = ui.checkbox("checkbox 复选", self.checked)
        if ui.selectable("selectable 可选行", self.sel):
            self.sel = not self.sel
        ui.label(f"checkbox = {self.checked} / selectable = {self.sel}")
        self.mode = ui.radio_group(("简单", "普通", "困难"), self.mode)
        self.combo = ui.combo_box("combo_box 下拉", ("方案 A", "方案 B", "方案 C"), self.combo)
        ui.label(f"radio = {self.mode} / combo = {self.combo}")
        ui.separator()

        # ── 数值族 ──
        ui.small_heading("数值：slider / range_slider / drag / progress_bar / spinner")
        self.gravity = ui.slider_f32("slider_f32 重力", self.gravity, 0.0, 20.0)
        self.n = ui.slider_int("slider_int 数量", self.n, 0, 100)
        lo, hi = self.range
        self.range = ui.range_slider_f32("range_slider 区间", lo, hi, 0.0, 20.0)
        self.speed = ui.drag_f32("drag_f32 速度", self.speed, 0.05, 0.0, 5.0)
        self.n = ui.drag_int("drag_int 整数", self.n, 1, 0, 100)
        self.frac = self.frac + 0.005 if self.frac < 1.0 else 0.0
        ui.progress_bar(self.frac)
        ui.label(f"重力 = {self.gravity:.2f} / 区间 = [{self.range[0]:.1f}, "
                 f"{self.range[1]:.1f}] / 速度 = {self.speed:.2f} / 整数 = {self.n}")
        with ui.horizontal():
            ui.spinner(16)
            ui.label("spinner 转圈")
        ui.separator()

        # ── 颜色与日期 ──
        ui.small_heading("颜色 / 日期：color_edit / date_picker")
        r, g, b, a = self.color
        self.color = ui.color_edit(r, g, b, a)
        ui.colored("color_edit 联动色样", r, g, b, a)
        self.date = ui.date_picker(*self.date)
        ui.label(f"颜色 = {self.color} / 日期 = {self.date[0]}-"
                 f"{self.date[1]:02d}-{self.date[2]:02d}")
        ui.separator()

        # ── 布局族 ──
        ui.small_heading("布局：horizontal / vertical / group / collapsing / add_space")
        with ui.horizontal():
            ui.label("横排 甲")
            ui.label("乙")
            ui.label("丙")
        with ui.vertical():
            ui.label("竖排 上")
            ui.label("下")
        ui.add_space(6)
        ui.group(lambda inner: inner.label("group 边框组"))
        ui.collapsing("collapsing 折叠头", False, lambda inner: inner.label("折叠内容"))
        ui.separator()

        # ── 主题族（模块级）──
        ui.small_heading("主题：set_theme / style_override / style_reset / set_font_scale / set_scale")
        ui.label(f"当前主题 = {self.theme} / 字阶 = {self.font_scale:.2f}")
        with ui.horizontal():
            if ui.button("切换 dark / light"):
                self.theme = "light" if self.theme == "dark" else "dark"
                egui.set_theme(self.theme)
            if ui.button("style_override 定制"):
                egui.style_override(accent=(90, 160, 255, 255), bg=(24, 22, 44, 255),
                                    rounding=10.0, font_size=15.0)
            if ui.button("style_reset 归零"):
                egui.style_reset()
        self.font_scale = ui.slider_f32("set_font_scale 字阶", self.font_scale, 1.0, 2.0)
        egui.set_font_scale(self.font_scale)
        ui.add_space(6)
        ui.label(f"ppp = {egui.scale():.2f}（set_scale 档位，与字阶互不替代）")
        with ui.horizontal():
            if ui.button("set_scale 0.8"):
                egui.set_scale(0.8)
            if ui.button("set_scale 1.0"):
                egui.set_scale(1.0)
            if ui.button("set_scale 1.2"):
                egui.set_scale(1.2)


async def main():
    pygame.display.set_caption("gui_input_test —— 接口覆盖 + 输入链")
    screen = pygame.display.set_mode((W, H), gui=True)
    screen.set_camera(pygame.render.game_camera_ortho(W, H, W, H))
    egui.set_theme("dark")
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
