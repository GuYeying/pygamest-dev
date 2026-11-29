# gui_input_test —— egui 已绑定接口全覆盖 + 输入链自检（桌面 / 手机同一份）：
# 分页结构（selectable 顶部标签，每页内容都短，不依赖滚动区高度）：
#   输入链 / 文本 / 输入 / 选择 / 数值 / 颜色日期 / 布局 / 主题缩放 / 清单
# 覆盖：31 个 ui.* 方法全量 + 模块级 set_theme / style_override / style_reset /
#       set_font_scale / set_scale / scale() / wants_pointer / wants_keyboard
# 输入链页：靶条连点（按下数应 = 命中数）/ 打字后点按钮第一下生效 /
#           点框外失焦（手机键盘当场收）/ 按下坐标与画布坐标对照
# 退出：ESC / 关窗。
import pygame
import pygame_gui as egui

W, H = 900, 620
TARGETS = ("①", "②", "③", "④", "⑤")
PAGES = ("输入链", "文本", "输入", "选择", "数值", "颜色日期", "布局", "主题缩放", "清单")


class Hud(egui.UiBase):
    def __init__(self):
        super().__init__()
        self.page = 0
        # 输入链
        self.left = "左框：点我聚焦"
        self.right = "右框：点我聚焦"
        self.hits = [0] * len(TARGETS)
        self.presses = 0
        self.a = 0
        self.b = 0
        self.down = None
        # 其余页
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
        ui.heading("egui 接口覆盖 + 输入链自检")
        with ui.horizontal():
            for i, name in enumerate(PAGES):
                if ui.selectable(name, self.page == i):
                    self.page = i
                    print(f"[gui-input] page -> {name}")
        ui.separator()
        (self.page_link, self.page_text, self.page_input, self.page_select,
         self.page_num, self.page_color, self.page_layout, self.page_theme,
         self.page_list)[self.page](ui)

    # ── 页 0：输入链自检 ──
    def page_link(self, ui):
        with ui.horizontal():
            self.left = ui.text_edit(self.left)
            self.right = ui.text_edit(self.right)
        ui.label(f"键盘请求 = {egui.wants_keyboard()} / 指针请求 = {egui.wants_pointer()}")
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

    # ── 页 1：文本族 ──
    def page_text(self, ui):
        ui.heading("heading 标题")
        ui.small_heading("small_heading 小标题")
        ui.strong("strong 加粗")
        ui.label("label 普通文本")
        ui.monospace("monospace 0O l1I")
        ui.colored("colored 彩色文本", 255, 180, 90)
        ui.hyperlink("hyperlink 超链接", "https://example.com")
        ui.separator()
        ui.label("以上 7 个：heading / small_heading / strong / label /"
                 " monospace / colored / hyperlink")

    # ── 页 2：输入族 ──
    def page_input(self, ui):
        self.name = ui.text_edit(self.name)
        ui.label(f"text_edit 单行 = {self.name}")
        self.password = ui.password(self.password)
        ui.label(f"password 长度 = {len(self.password)}")
        self.mline = ui.text_edit_multiline(self.mline)
        ui.label(f"text_edit_multiline 行数 = {len(self.mline.splitlines())}")

    # ── 页 3：选择族 ──
    def page_select(self, ui):
        self.checked = ui.checkbox("checkbox 复选", self.checked)
        if ui.selectable("selectable 可选行", self.sel):
            self.sel = not self.sel
        ui.label(f"checkbox = {self.checked} / selectable = {self.sel}")
        self.mode = ui.radio_group(("简单", "普通", "困难"), self.mode)
        ui.label(f"radio_group 选中 = {self.mode}")
        self.combo = ui.combo_box("combo_box 下拉", ("方案 A", "方案 B", "方案 C"),
                                  self.combo)
        ui.label(f"combo_box 选中 = {self.combo}")

    # ── 页 4：数值族 ──
    def page_num(self, ui):
        self.gravity = ui.slider_f32("slider_f32 重力", self.gravity, 0.0, 20.0)
        self.n = ui.slider_int("slider_int 数量", self.n, 0, 100)
        lo, hi = self.range
        self.range = ui.range_slider_f32("range_slider 区间", lo, hi, 0.0, 20.0)
        self.speed = ui.drag_f32("drag_f32 速度", self.speed, 0.05, 0.0, 5.0)
        self.n = ui.drag_int("drag_int 整数", self.n, 1, 0, 100)
        self.frac = self.frac + 0.005 if self.frac < 1.0 else 0.0
        ui.progress_bar(self.frac)
        with ui.horizontal():
            ui.spinner(16)
            ui.label("spinner 转圈")
        ui.separator()
        ui.label(f"重力 = {self.gravity:.2f} / 区间 = [{self.range[0]:.1f}, "
                 f"{self.range[1]:.1f}] / 速度 = {self.speed:.2f} / 整数 = {self.n}")

    # ── 页 5：颜色 / 日期 ──
    def page_color(self, ui):
        r, g, b, a = self.color
        self.color = ui.color_edit(r, g, b, a)
        ui.colored("color_edit 联动色样（非预乘）", r, g, b, a)
        ui.label(f"颜色 = {self.color}")
        ui.separator()
        self.date = ui.date_picker(*self.date)
        ui.label(f"日期 = {self.date[0]}-{self.date[1]:02d}-{self.date[2]:02d}（点击弹框）")

    # ── 页 6：布局族 ──
    def page_layout(self, ui):
        ui.label("horizontal 横排：")
        with ui.horizontal():
            ui.label("甲")
            ui.button("乙")
            ui.label("丙")
        ui.add_space(8)
        ui.label("vertical 竖排：")
        with ui.vertical():
            ui.label("上")
            ui.label("下")
        ui.separator()
        ui.group(lambda inner: inner.label("group 边框组"))
        ui.separator()
        ui.collapsing("collapsing 折叠头", False,
                      lambda inner: inner.label("展开后的内容"))
        ui.separator()
        ui.label("scroll_area 滚动区（10 行，能滚到底即正常）")
        ui.scroll_area(lambda inner: [inner.label(f"滚动行 {i}") for i in range(10)])

    # ── 页 7：主题 / 缩放 ──
    def page_theme(self, ui):
        ui.label(f"当前主题 = {self.theme} / 字阶 = {self.font_scale:.2f}")
        with ui.horizontal():
            if ui.button("set_theme 切换"):
                self.theme = "light" if self.theme == "dark" else "dark"
                egui.set_theme(self.theme)
            if ui.button("style_override 定制"):
                egui.style_override(accent=(90, 160, 255, 255), bg=(24, 22, 44, 255),
                                    rounding=10.0, font_size=15.0)
            if ui.button("style_reset 归零"):
                egui.style_reset()
        ui.separator()
        self.font_scale = ui.slider_f32("set_font_scale 字阶", self.font_scale, 1.0, 2.0)
        egui.set_font_scale(self.font_scale)
        ui.separator()
        ui.label(f"ppp = {egui.scale():.2f}（光栅化密度，只改清晰度不改尺寸；"
                 f"要变大用上面的字阶）")
        with ui.horizontal():
            if ui.button("set_scale 0.8"):
                egui.set_scale(0.8)
            if ui.button("set_scale 1.0"):
                egui.set_scale(1.0)
            if ui.button("set_scale 1.2"):
                egui.set_scale(1.2)

    # ── 页 8：覆盖清单（纯文本，肉眼核对完整性）──
    def page_list(self, ui):
        ui.strong("ui.* 31 个（全页可点）")
        ui.label("文本：heading / small_heading / strong / label / monospace /"
                 " colored / hyperlink / separator")
        ui.label("输入：text_edit / password / text_edit_multiline")
        ui.label("选择：checkbox / selectable / radio_group / combo_box")
        ui.label("数值：slider_f32 / slider_int / range_slider_f32 / drag_f32 /"
                 " drag_int / progress_bar / spinner")
        ui.label("颜色日期：color_edit / date_picker")
        ui.label("布局：horizontal / vertical / add_space / group / collapsing /"
                 " scroll_area / button")
        ui.separator()
        ui.strong("模块级")
        ui.label("set_theme / style_override / style_reset / set_font_scale /"
                 " set_scale / scale() / wants_pointer / wants_keyboard / event")
        ui.label("init 由 set_mode(gui=True) 隐式；shutdown 靠进程退出")
        ui.separator()
        ui.label("未绑定（本案例测不到）：Response / Window / Modal / Grid /"
                 " Image / Plot / Painter / interact")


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
