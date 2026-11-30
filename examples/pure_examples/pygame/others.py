# others —— 杂项 API 一屏摊开：version / display 能力位 / codec / parse / ds /
#           transform / mouse / permission / modload
#
# 这一篇没有"一个主玩法"，它就是把散落在顶层的小模块挨个调一次、把返回值印在屏幕上，
# 让开发者一眼看到：这个接口在本机构建里到底有没有、返回什么。
# 特别地，桌宠三件套（鼠标穿透 / 隐藏任务栏 / 系统托盘）是**构建期 feature 门控**的：
# 没启用 feature 的构建连属性都不存在——所以这里用 hasattr 报"有/无"，
# 而不是无脑调用崩掉。本机这个 dev 构建就没有（见屏幕下方三行）。
#
# 按键：/ 与 ' 调 set_opacity · C 换标题 · T 装/卸托盘（有 API 时）· ESC 退出
import pygame

W, H = 800, 600
S = {"opacity": 1.0, "caps": 0, "tray": False}


async def main():
    screen = pygame.display.set_mode((W, H))
    screen.set_camera(pygame.render.game_camera_ortho(W, H, W, H))
    font = pygame.font.Font("cjk", 13)

    def draw(t, s, x, y, color=(210, 220, 235)):
        w, _ = font.size(s)
        pygame.gfxdraw.draw_surface(t, font.render(s, True, color),
                                    transform=pygame.math.mat4_translation(x + w / 2, y, 0))

    # 拿来做 transform 演示的源图：一块带标记的方块（能看出翻转/旋转的方向）
    src = pygame.Surface((64, 64))
    with src.render() as t:
        t.fill((38, 42, 54))
        pygame.gfxdraw.draw_batch(t, pygame.gfxdraw.gen_rect(56, 8),
                                  transform=pygame.math.mat4_translation(0, 22, 0),
                                  color=(90, 150, 240))          # 顶条
        pygame.gfxdraw.draw_batch(t, pygame.gfxdraw.gen_rect(8, 44),
                                  transform=pygame.math.mat4_translation(-20, -2, 0),
                                  color=(230, 120, 90))          # 左条

    # 每帧不变的量：开局算一次，循环里只负责显示
    b64 = pygame.codec.b64_encode(b"hi")
    sha = pygame.codec.sha256_hex(b"hi")
    zlen = len(pygame.codec.zlib_compress(b"x" * 1000))
    js = pygame.parse.dumps({"lv": 7, "items": ["剑", "盾"]})
    js_back = str(pygame.parse.loads(js)["items"])
    toml = pygame.parse.dumps_toml({"h": 600, "w": 800})
    toml_back = str(pygame.parse.loads_toml(toml)["w"])
    heap = pygame.ds.Heap()                    # 小顶堆：push(优先级, 值)
    for pr, name in ((2.5, "a"), (1.0, "b"), (0.5, "c")):
        heap.push(pr, name)
    order = []
    for _ in range(3):
        pr, name = heap.pop()
        order.append(f"{name}{pr}")
    sl = pygame.ds.SortedList()                # 有序表：insert(键, 值)
    for key, name in ((1.5, "A"), (0.3, "B"), (2.7, "C")):
        sl.insert(key, name)
    uf = pygame.ds.UnionFind(10)               # 并查集：10 个元素
    uf.union(0, 1)
    uf.union(1, 2)
    uf_out = f"分量 {uf.components()} / 0-2 连通 {uf.connected(0, 2)}"
    perm_out = f"INTERNET 授予 {pygame.permission.ensure(pygame.permission.INTERNET)}"

    # modload = 内存模块表 + 热更口：register 更新表并剔 sys.modules，
    # 下一次 import 就重跑新源码——不用重启进程
    pygame.modload.register("hot", "VALUE = 1\n", "0")     # (名字, 源码, 是否包)
    import hot
    before = hot.VALUE
    pygame.modload.register("hot", "VALUE = 2\n", "0")     # 覆盖表项 = 热更
    import hot                                             # 重新 import 走新源码
    mod_out = f"热更前 {before} → 热更后 {hot.VALUE}"
    mod_src = pygame.modload.read_module_source("hot")[1].strip()

    angle = 0.0
    while True:
        for e in pygame.event.get():
            if e.type == pygame.event.QUIT:
                return
            if e.type == "keydown":
                if e.key == pygame.key.K_ESCAPE:
                    return
                elif e.key == pygame.key.K_SLASH:
                    S["opacity"] = max(0.3, round(S["opacity"] - 0.1, 2))
                    pygame.display.set_opacity(S["opacity"])
                elif e.key == pygame.key.K_QUOTE:
                    S["opacity"] = min(1.0, round(S["opacity"] + 0.1, 2))
                    pygame.display.set_opacity(S["opacity"])
                elif e.key == pygame.key.K_c:
                    S["caps"] += 1
                    pygame.display.set_caption(f"others —— 标题已换 {S['caps']} 次")
                elif e.key == pygame.key.K_t and hasattr(pygame.display, "set_tray"):
                    if S["tray"]:
                        pygame.display.remove_tray()
                    else:
                        icon = pygame.Surface((32, 32))
                        with icon.render() as it:
                            it.fill((60, 160, 100))
                        pygame.display.set_tray(icon, "others", [("quit", "退出")])
                    S["tray"] = not S["tray"]

        pos = pygame.mouse.get_pos()
        rel = pygame.mouse.get_rel()
        with screen.render() as t:
            t.fill((12, 13, 18))
            draw(t, "pygame 杂项 —— version / display / codec / parse / ds / transform / mouse",
                 -392, 278, (150, 220, 255))
            draw(t, "/ ' 调窗口不透明度 · C 换标题 · T 托盘（有 API 时）· ESC 退出",
                 -392, 258, (255, 224, 130))

            # ── 左列：平台 / display / mouse / permission / modload ──
            left = [
                ("get_platform()", pygame.get_platform()),
                ("version.get_version()", str(pygame.version.get_version())),
                ("version.ver", pygame.version.ver),
                ("display.set_caption()", f"已调用 {S['caps']} 次"),
                ("display.set_opacity()", f"{S['opacity']:.2f}"),
                ("display.set_orientation()", "桌面 = 空操作"),
                ("display.map_point(960, 540)", str(pygame.display.map_point(960.0, 540.0))),
                ("mouse.get_pos()", str(pos)),
                ("mouse.get_rel()", str(rel)),
                ("mouse.get_pressed()", str(pygame.mouse.get_pressed())),
                ("get_visible / get_grab", f"{pygame.mouse.get_visible()} / {pygame.mouse.get_grab()}"),
                ("mouse.get_focused()", str(pygame.mouse.get_focused())),
                ("INTERNET / MICROPHONE", f"{pygame.permission.INTERNET} / {pygame.permission.MICROPHONE}"),
                ("permission.ensure(INTERNET)", perm_out),
                ("modload 热更 hot.VALUE", mod_out),
                ("modload.read_module_source()", f"'{mod_src}'"),
            ]
            y = 236
            for label, value in left:
                draw(t, label, -392, y, (158, 170, 190))
                draw(t, value, -170, y, (238, 244, 250))
                y -= 20

            # ── 右列：codec / parse / ds ──
            right = [
                ("codec.b64_encode(b'hi')", str(b64)),
                ("codec.b64_decode(b'aGk=')", str(bytes(pygame.codec.b64_decode(b64)))),
                ("codec.sha256_hex(b'hi')", sha[:14] + "…"),
                ("codec.zlib 1000B → ", f"{zlen} B"),
                ("parse.dumps", js[:24] + "…"),
                ("parse.loads()[…items]", js_back),
                ("parse.dumps_toml", toml.replace("\n", " ")[:20] + "…"),
                ("parse.loads_toml()['w']", toml_back),
                ("ds.Heap 出堆顺序", " ".join(order)),
                ("ds.UnionFind(10) union 0-1-2", uf_out),
                ("ds.SortedList first()/range", f"{sl.first()[1]} / {len(sl.range(0.0, 2.0))} 项"),
            ]
            y = 232
            for label, value in right:
                draw(t, label, 10, y, (158, 170, 190))
                draw(t, value, 205, y, (238, 244, 250))
                y -= 21

            # ── 桌宠三件套：feature 门控，先问 hasattr 再决定调不调 ──
            y = -86
            for name, feat in (("set_click_through", "click-through"),
                               ("set_skip_taskbar", "skip-taskbar"),
                               ("set_tray", "tray")):
                has = hasattr(pygame.display, name)
                draw(t, "display." + name, -392, y, (158, 170, 190))
                draw(t, ("有 —— 可调用" if has else f"无 —— 需构建期 feature \"{feat}\""),
                     10, y, (170, 235, 190) if has else (200, 150, 150))
                y -= 21
            draw(t, "TRANSPARENT / ALWAYS_ON_TOP 是 set_mode 的建窗旗标，开窗那一刻就定死"
                    "（本案例没开，只说明）", -392, y - 6, (146, 156, 172))

            # ── transform：源图 + 五种变换摆一起，方向/尺寸差异肉眼可辨 ──
            angle = (angle + 0.8) % 360
            tiles = [
                ("源 Surface", src),
                ("flip_x", pygame.transform.flip_x(src)),
                ("flip_y", pygame.transform.flip_y(src)),
                ("rotate(angle)", pygame.transform.rotate(src, angle)),
                ("rotozoom(-a, 0.7)", pygame.transform.rotozoom(src, -angle, 0.7)),
                ("scale(40, 40)", pygame.transform.scale(src, (40, 40))),
            ]
            for i, (name, surface) in enumerate(tiles):
                cx = -344 + i * 122
                pygame.gfxdraw.draw_surface(t, surface,
                                            dst_rect=(cx - 32.0, -232.0, 64.0, 64.0))
                draw(t, name, cx - 46, -252, (158, 170, 190))

        pygame.display.flip()
        await pygame.tasks.yield_now()




