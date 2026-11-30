# io —— 资源读写全景（同步 / 分块流式 / 异步两拍 / JSON·TOML 转换）
#
# 一条数据在"存档 / 资源"之间有四条路，这一屏把四条全走一遍并打出结果：
#   ① io.write_text / io.read_text —— 同步写读文本（存档最常用）
#   ② io.read / io.exists / io_size —— 同步全量读（会阻塞当前帧，所以大
#      文件别每帧都调；本案例只在按 S 时读一次并量耗时）
#   ③ io_read_chunk(path, offset, n) —— 分块流式读：每帧读一块，进度条
#      一点点走、帧率不掉——大资源加载的标准姿势
#   ④ await io.fetch(path) → io_take(path) —— 异步两拍。注意 fetch 只是
#      "触发器"（等 IO 完成，本身返回 None），字节要走 io_take 取
#
# 结构化的那一半交给 pygame.parse：值树 ↔ 文本（JSON / TOML 双格式），
# 所以"读文件 → loads → 改 → dumps → 写文件"就是一套存档流程。
#
# 按键：S 重新同步读一遍（看耗时）/ R 重新分块读 / W 重写存档 / ESC 退出
# 说明：会在本目录生成 io_demo.json（演示写盘，已在 .gitignore 忽略）
# 坐标：中心系像素域（原点屏幕中心、y 向上），800×600 逻辑画布。
import pygame

W, H = 800, 600
ROW = 20
BIG = "../assets/audio/sample-3s.wav"   # 563 KB 的二进制资源
SAVE = "io_demo.json"                   # 本案例写出来的存档


async def main():
    pygame.display.set_caption("io —— 读写 / 分块 / 异步 / JSON")
    screen = pygame.display.set_mode((W, H))
    screen.set_camera(pygame.render.game_camera_ortho(W, H, W, H))
    font = pygame.font.Font("cjk", 13)

    def text(t, s, x, y, color=(198, 210, 226)):
        w, _ = font.size(s)
        pygame.gfxdraw.draw_surface(t, font.render(s, True, color),
                                    transform=pygame.math.mat4_translation(x + w / 2, y, 0))

    def bar(t, x, y, w, h, frac, color):
        frac = max(0.0, min(1.0, frac))
        width = max(1.0, w * frac)
        pygame.gfxdraw.draw_batch(t, pygame.gfxdraw.gen_rect(width, h),
                                  transform=pygame.math.mat4_translation(x + width / 2, y, 0),
                                  color=color)

    # ── ① 写存档：值树 → JSON 文本 → 落盘 ─────────────────────
    save = {"player": "豆包", "lv": 7, "items": ["剑", "盾"], "pos": {"x": 1.5, "y": 0.0}}

    def save_game():
        pygame.io.write_text(SAVE, pygame.parse.dump_pretty(save))   # 缩进美化版

    save_game()

    # ── ② 读回：文本 → 值树（这就是"存档读档"闭环）─────────────
    loaded = pygame.parse.loads(pygame.io.read_text(SAVE))
    compact = pygame.parse.dumps(loaded)                 # 紧凑版（存档 / 网络载荷）
    pretty_lines = pygame.parse.dump_pretty(loaded).split("\n")[:6]

    # ── TOML 同构（配置文件形态）────────────────────────────
    toml_text = pygame.parse.dumps_toml({"window": {"w": 800, "h": 600}})
    toml_back = pygame.parse.loads_toml(toml_text)

    # ── ③ 同步全量读（会阻塞本帧）──────────────────────────
    def sync_read():
        t0 = pygame.time.get_ticks()
        data = pygame.io.read(BIG)
        return len(data), pygame.time.get_ticks() - t0

    sync_len, sync_ms = sync_read()
    size = pygame.io.io_size(BIG)
    exists = pygame.io.exists(BIG)
    text_head = pygame.io.read_text(SAVE)[:14].replace("\n", " ")

    # ── ④ 异步两拍：fetch 只等完成，字节走 io_take ───────────
    await pygame.io.fetch(BIG)
    async_len = len(pygame.io.io_take(BIG))

    # ── 分块流式读的状态（每帧读一块）───────────────────────
    chunk = {"off": 0, "buf": 0}

    def chunk_reset():
        chunk["off"] = 0
        chunk["buf"] = 0

    while True:
        for e in pygame.event.get():
            if e.type == pygame.event.QUIT:
                return
            if e.type == "keydown":
                if e.key == pygame.key.K_ESCAPE:
                    return
                elif e.key == pygame.key.K_s:
                    sync_len, sync_ms = sync_read()
                elif e.key == pygame.key.K_r:
                    chunk_reset()
                elif e.key == pygame.key.K_w:
                    save["lv"] += 1
                    save_game()

        # 每帧只读 64 KB——块小、帧不卡，进度条一点点涨
        if chunk["off"] < size:
            piece = pygame.io.io_read_chunk(BIG, chunk["off"], 65536)
            chunk["off"] += len(piece)
            chunk["buf"] += len(piece)
            if not piece:
                chunk["off"] = size

        with screen.render() as t:
            t.fill((14, 16, 22))
            text(t, "pygame.io —— 同步 / 分块 / 异步 / 结构化转换", -388, 274, (150, 220, 255))
            text(t, "read() 是阻塞读：本案例只在按 S 时读一次并计时", -388, 254, (150, 158, 172))

            # ═══ 左栏：同步族 + 存档 + parse ═══
            rows = [
                ("exists(BIG)", str(exists)),
                ("io_size(BIG)", f"{size} B"),
                ("read(BIG)", f"{sync_len} B / {sync_ms} ms"),
                ("read_text(SAVE) 首段", f'"{text_head}…"'),
                ("", ""),
                ("parse.loads(read_text)", f'{loaded["player"]} lv={loaded["lv"]}'),
                ("parse.dumps 紧凑", compact[:16] + "…"),
                ("parse.dumps_toml", toml_text.replace("\n", " ")[:22] + "…"),
                ("parse.loads_toml", str(toml_back["window"])),
            ]
            y = 228
            for name, val in rows:
                if name:
                    text(t, name, -388, y, (170, 182, 200))
                    text(t, val, -170, y, (238, 244, 250))
                y -= ROW

            text(t, "dump_pretty(loaded) —— 写出来的存档长这样：", -388, y - 4,
                 (150, 220, 255))
            y -= ROW + 4
            for line in pretty_lines:
                text(t, line, -370, y, (170, 200, 176))
                y -= ROW - 1

            # ═══ 右栏：分块 + 异步 ═══
            x = 50
            text(t, "io_read_chunk —— 每帧 64KB 的流式读", x, 274, (150, 220, 255))
            bar(t, x, 248, 300, 14, chunk["off"] / size, (80, 150, 240))
            text(t, f"{chunk['off']} / {size} B", x, 226, (238, 244, 250))
            text(t, f"已拼 {chunk['buf']} B（{chunk['buf'] / size * 100:.0f}%）", x, 206,
                 (170, 182, 200))

            text(t, "await io.fetch  →  io_take —— 异步两拍", x, 170, (150, 220, 255))
            text(t, "fetch 返回 None：它只是触发器，不是数据", x, 148, (170, 182, 200))
            text(t, f"io_take(BIG) = {async_len} B", x, 128, (238, 244, 250))
            text(t, "等待期间帧照常绘制 = 不阻塞", x, 108, (140, 152, 170))

            text(t, "io.payload_list()", x, 72, (150, 220, 255))
            text(t, str(pygame.io.payload_list())[:34], x, 52, (238, 244, 250))

            text(t, "io_pending_append / io_ready / io_take", x, 12, (150, 220, 255))
            text(t, "两拍背后的三件套：压队 → 判就绪 → 取数", x, -8, (140, 152, 170))
            text(t, "普通脚本用 fetch / load 就够，不必直接碰它们", x, -28,
                 (140, 152, 170))

            # ═══ 底下：同一份文件的三种读法，各自适合什么 ═══
            y = -150
            for line, color in (
                ("同一条路三种走法，按文件大小和卡不卡帧来挑：", (150, 220, 255)),
                ("read() / read_text()  一次全读进内存 —— 几 MB 以内的存档最省事", (210, 220, 235)),
                ("io_read_chunk()       按块搬，不占内存，能画进度（右上那条就是）", (210, 220, 235)),
                ("await io.fetch()      后台线程读、本帧不卡，字节还要 io_take 取", (210, 220, 235)),
            ):
                text(t, line, -388, y, color)
                y -= 24

            text(t, "S 重读（看耗时）· R 重新分块读 · W 改存档并写回 · ESC 退出",
                 -388, -262, (128, 138, 154))
        pygame.display.flip()
        await pygame.tasks.yield_now()


