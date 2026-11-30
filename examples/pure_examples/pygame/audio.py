# audio —— pygame.mixer 全接口一览（音效 / 通道 / 特效 / 背景音乐）
#
# 这一篇不讲玩法，只做一件事：把 mixer 的每个接口都调一遍，并把返回值
# 实时打在屏幕上——照着屏幕就知道每个接口现在是什么状态。
#
# 三个层次（互相独立）：
#   ① Sound  —— 短音效对象，play() 交给"自动分配"的通道播放
#   ② Channel(idx) —— 定点通道，pause/resume/fade/特效都挂在这里
#   ③ music  —— 流式背景音乐，与音效通道完全分开
#
# 两个"零资产"演示口：load_from_bytes() 与 Sound(bytes) 吃的是本文件现
# 拼的程序化 WAV（正弦波），所以没有音频文件也能听出效果。
#
# 按键：1 提示音 / 2 音效 / 3 通道淡入 / 4 通道淡出 / 5 音乐播放暂停
#       6 音乐跳到 1.5s / 7 回声特效开关 / M 主音量 0.2↔1.0 / ESC 退出
# 坐标：中心系像素域（原点屏幕中心、y 向上），800×600 逻辑画布。
import pygame

W, H = 800, 600
ROW = 21


def tone_wav(freq=880.0, seconds=0.4, rate=22050, vol=0.3):
    """程序化 16-bit 单声道 WAV 字节——给 load_from_bytes / Sound(bytes) 用。"""
    n = int(rate * seconds)
    pcm = b"".join(int(vol * 32767.0 * pygame.math.sin(
        2.0 * 3.1415926 * freq * i / rate)).to_bytes(2, "little", signed=True)
        for i in range(n))
    return (b"RIFF" + (36 + len(pcm)).to_bytes(4, "little") + b"WAVE" + b"fmt "
            + (16).to_bytes(4, "little")          # fmt 块长
            + (1).to_bytes(2, "little")           # PCM
            + (1).to_bytes(2, "little")           # 单声道
            + rate.to_bytes(4, "little")          # 采样率
            + (rate * 2).to_bytes(4, "little")    # 字节率
            + (2).to_bytes(2, "little")           # 块对齐
            + (16).to_bytes(2, "little")          # 位深
            + b"data" + len(pcm).to_bytes(4, "little") + pcm)


async def main():
    pygame.display.set_caption("audio —— mixer 全接口")
    screen = pygame.display.set_mode((W, H))
    screen.set_camera(pygame.render.game_camera_ortho(W, H, W, H))
    font = pygame.font.Font("cjk", 14)

    def text(t, s, x, y, color=(198, 210, 226)):
        """左对齐画一行字（文字面是中心锚，所以要补半个宽度）。"""
        w, _ = font.size(s)
        pygame.gfxdraw.draw_surface(t, font.render(s, True, color),
                                    transform=pygame.math.mat4_translation(x + w / 2, y, 0))

    def bar(t, x, y, w, h, frac, color):
        """左端固定的进度条（中心锚 → 补回半宽）。"""
        frac = max(0.0, min(1.0, frac))
        width = max(1.0, w * frac)
        pygame.gfxdraw.draw_batch(t, pygame.gfxdraw.gen_rect(width, h),
                                  transform=pygame.math.mat4_translation(x + width / 2, y, 0),
                                  color=color)

    # ── 设备 ────────────────────────────────────────────────
    pygame.mixer.init()                       # 不调也行，首次播放会自动建
    pygame.mixer.set_reserved(2)              # 0/1 号通道留给定点播放
    master = 0.8
    pygame.mixer.set_master_volume(master)

    # ── 三种造 Sound 的方式 ──────────────────────────────────
    sfx_file = await pygame.mixer.load("../assets/audio/sample-3s.wav")   # 异步路径加载
    sfx_mem = pygame.mixer.load_from_bytes(tone_wav(880.0))               # 从字节解码
    sfx_new = pygame.mixer.Sound(tone_wav(523.25, seconds=0.5))           # 构造器直吃字节

    # ── 定点通道 + 特效 ─────────────────────────────────────
    ch0 = pygame.mixer.Channel(0)              # 0 号通道（set_reserved 保住了）
    echo = pygame.mixer.Effect("echo")
    echo.set("delay_ms", 140.0)
    echo.set("feedback", 0.30)
    echo_on = False

    # ── 背景音乐 ────────────────────────────────────────────
    pygame.mixer.music.load("../assets/audio/sample-3s.wav")
    pygame.mixer.music.set_volume(0.35)
    music_playing = False

    msg = "按 1~7 / M 试各个接口"
    while True:
        for e in pygame.event.get():
            if e.type == pygame.event.QUIT:
                return
            if e.type == pygame.event.KEYDOWN:
                if e.key == pygame.key.K_ESCAPE:
                    return
                elif e.key == pygame.key.K_1:
                    pygame.mixer.beep().play()               # beep() 返回内嵌提示音
                    msg = "mixer.beep().play()"
                elif e.key == pygame.key.K_2:
                    sfx_mem.play(0)                          # 自动分配通道
                    msg = "Sound.play(0) —— 自动分配通道"
                elif e.key == pygame.key.K_3:
                    ch0.fade_in(sfx_file, 600, 0)             # fade_in(sound, ms, loops)
                    msg = "Channel(0).fade_in(sfx, 600ms)"
                elif e.key == pygame.key.K_4:
                    ch0.fade_out(600)
                    msg = "Channel(0).fade_out(600ms)"
                elif e.key == pygame.key.K_5:
                    if music_playing:
                        pygame.mixer.music.pause()
                    else:
                        pygame.mixer.music.play(0)            # 0 = 一次；-1 = 循环
                    music_playing = not music_playing
                    msg = "music.play / pause"
                elif e.key == pygame.key.K_6:
                    pygame.mixer.music.set_pos(1.5)           # 秒；rewind() = set_pos(0)
                    msg = "music.set_pos(1.5)"
                elif e.key == pygame.key.K_7:
                    echo_on = not echo_on
                    if echo_on:
                        ch0.add_effect(echo)                  # 特效挂到通道数据通路
                    else:
                        echo.set("feedback", 0.0)             # 等效摘除：反馈清零
                    msg = "Effect(echo).add_effect 开/关"
                elif e.key == pygame.key.K_m:
                    master = 1.0 if master < 0.5 else 0.2
                    pygame.mixer.set_master_volume(master)
                    msg = f"set_master_volume({master})"

        with screen.render() as t:
            t.fill((14, 16, 22))
            text(t, "pygame.mixer —— 音效 / 通道 / 特效 / 背景音乐", -388, 272, (150, 220, 255))
            text(t, msg, -388, 250, (255, 224, 130))

            # ═══ 左列：设备 + Sound ═══
            lines = [
                ("mixer.init / get_init()", str(pygame.mixer.get_init())),
                ("num_channels()", str(pygame.mixer.num_channels())),
                ("output_sample_rate()", f"{pygame.mixer.output_sample_rate()} Hz"),
                ("get_busy()", str(pygame.mixer.get_busy())),
                ("master volume", f"{master:.2f}"),
                ("", ""),
                ("load(path) 长度", f"{sfx_file.get_length():.2f}s file"),
                ("load_from_bytes 长度", f"{sfx_mem.get_length():.2f}s mem"),
                ("Sound(bytes) 长度", f"{sfx_new.get_length():.2f}s ctor"),
                ("", ""),
                ("Channel(0).get_busy()", str(ch0.get_busy())),
                ("Channel(0).get_sound()", "有音效" if ch0.get_sound() else "空"),
                ("Effect echo feedback", f"{0.30 if echo_on else 0.0:.2f}"),
            ]
            y = 214
            for name, val in lines:
                if name:
                    text(t, name, -388, y, (170, 182, 200))
                    text(t, val, -150, y, (240, 244, 250))
                y -= ROW

            # ═══ 右列：通道灯 + 音乐 ═══
            text(t, "通道占用（Channel(i).get_busy()）", 120, 214, (170, 182, 200))
            for i in range(pygame.mixer.num_channels()):
                busy = pygame.mixer.Channel(i).get_busy()
                text(t, f"{i}", 120, 190 - i * 22, (150, 160, 176))
                bar(t, 142, 190 - i * 22, 60, 12, 1.0 if busy else 0.0,
                    (90, 200, 130) if busy else (46, 52, 64))

            text(t, "music.get_length()", 120, 0, (170, 182, 200))
            text(t, f"{pygame.mixer.music.get_length():.2f}s", 300, 0, (240, 244, 250))
            text(t, "music.get_pos()", 120, -ROW, (170, 182, 200))
            text(t, f"{pygame.mixer.music.get_pos():.2f}s", 300, -ROW, (240, 244, 250))
            text(t, "music.get_volume()", 120, -ROW * 2, (170, 182, 200))
            text(t, f"{pygame.mixer.music.get_volume():.2f}", 300, -ROW * 2, (240, 244, 250))
            text(t, "music.get_busy()", 120, -ROW * 3, (170, 182, 200))
            text(t, str(pygame.mixer.music.get_busy()), 300, -ROW * 3, (240, 244, 250))
            length = pygame.mixer.music.get_length() or 1.0
            bar(t, 120, -ROW * 5, 240, 14, pygame.mixer.music.get_pos() / length,
                (80, 150, 240))
            text(t, "music 进度（set_pos / rewind 可跳）", 120, -ROW * 6, (140, 152, 170))

            text(t, "三种来源的 Sound 都能 play()", 120, -ROW * 8,
                 (140, 152, 170))
            text(t, "提示：1 提示音 · 2 音效 · 3 淡入 · 4 淡出 · 5 音乐 · 6 跳位 · 7 回声 · M 音量",
                 -388, -262, (128, 138, 154))

        pygame.display.flip()
        await pygame.tasks.yield_now()

