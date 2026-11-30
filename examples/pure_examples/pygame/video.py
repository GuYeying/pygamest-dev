# video —— 视频播放（解码一路到 Surface，再当普通画面贴上去）
#
# 视频在这套引擎里没有"播放器控件"这种黑盒：它只给你两件事——
#   update(dt)  每帧推进解码（传距上次的秒数）
#   frame()     取当前帧 Surface，然后像任何图片一样 draw_surface 贴上去
# 所以"播视频"= 每帧 update 一次 + 把 frame() 画出来，位置/缩放/裁剪全部
# 由你自己决定（这里做了等比 letterbox，不拉伸）。
#
# 打开方式两种：
#   await pygame.video.open(path)       —— 异步，三平台通用（本案例用这个）
#   pygame.video.VideoSystem().open()   —— 同步，桌面/移动可用，Web 会抛错
#
# 按键：空格 暂停/继续 · M 静音 · V 视频轨开关（关掉只剩声音）
#       R 从头重播 · ESC 退出
# 坐标：中心系像素域（原点屏幕中心、y 向上），800×600 逻辑画布。
import pygame

W, H = 800, 600
MP4 = "../assets/video/sample-5s-360p.mp4"


async def main():
    pygame.display.set_caption("video —— 解码到 Surface 再贴屏")
    screen = pygame.display.set_mode((W, H))
    screen.set_camera(pygame.render.game_camera_ortho(W, H, W, H))
    font = pygame.font.Font("cjk", 14)

    def text(t, s, x, y, color=(210, 220, 235)):
        w, _ = font.size(s)
        pygame.gfxdraw.draw_surface(t, font.render(s, True, color),
                                    transform=pygame.math.mat4_translation(x + w / 2, y, 0))

    video = await pygame.video.open(MP4)     # 读文件 + 解复用 + 建解码器，全在后台
    video.set_audio_volume(0.8)              # 音轨音量（默认 1.0；声部直通 mixer）
    paused = False
    muted = False
    msg = "空格 暂停 · M 静音 · V 视频轨 · R 重播"

    while True:
        for e in pygame.event.get():
            if e.type == pygame.event.QUIT:
                return
            if e.type == "keydown":
                if e.key == pygame.key.K_ESCAPE:
                    return
                elif e.key == pygame.key.K_SPACE:
                    paused = not paused
                    msg = "已暂停（不调 update 就是不推进解码）" if paused else "继续播放"
                elif e.key == pygame.key.K_m:
                    muted = not muted
                    video.set_muted(muted)               # 不影响音量值，只是静音开关
                    msg = f"set_muted({muted})"
                elif e.key == pygame.key.K_v:
                    on = not video.video_enabled()
                    video.set_video_enabled(on)           # False = 只播声音，frame() 停更
                    msg = f"set_video_enabled({on})"
                elif e.key == pygame.key.K_r:
                    video = await pygame.video.open(MP4)  # 重开 = 从头播
                    video.set_audio_volume(0.8)
                    muted = False
                    paused = False
                    msg = "重新 open() —— 回到片头"

        if not paused:
            video.update(1.0 / 60.0)             # 推进解码（暂停时干脆不调）
        if video.ended():                        # 播到末尾：本案例自动重开，做循环
            video = await pygame.video.open(MP4)
            video.set_audio_volume(0.8)

        frame = video.frame()                    # 首帧解码出之前是 None
        vw, vh = video.size()
        with screen.render() as t:
            t.fill((8, 9, 12))
            if frame is not None and vw and vh:
                # 等比 letterbox：画面装进 760×460 的框里，居中不拉伸
                scale = min(760.0 / vw, 370.0 / vh)
                dw, dh = vw * scale, vh * scale
                pygame.gfxdraw.draw_surface(t, frame, dst_rect=(-dw / 2, -dh / 2 + 40, dw, dh))
            else:
                text(t, "frame() = None —— 解码器还没吐出首帧，其余内容照常绘制", -380, 40, (200, 180, 140))

            # ── HUD：把 Video 的查询口都摊开 ──
            text(t, "pygame.video —— Video.update() / frame() / 查询口", -388, 276,
                 (150, 220, 255))
            text(t, msg, -388, 256, (255, 224, 130))

            text(t, "size()", -388, -212, (170, 182, 200))
            text(t, f"{vw} × {vh}", -300, -212, (238, 244, 250))
            text(t, "position()", -388, -232, (170, 182, 200))
            text(t, f"{video.position():.2f} s", -300, -232, (238, 244, 250))
            text(t, "ended()", -388, -252, (170, 182, 200))
            text(t, str(video.ended()), -300, -252, (238, 244, 250))

            text(t, "has_audio()", -120, -192, (170, 182, 200))
            text(t, str(video.has_audio()), 40, -192, (238, 244, 250))
            text(t, "video_enabled()", -120, -212, (170, 182, 200))
            text(t, str(video.video_enabled()), 40, -212, (238, 244, 250))
            text(t, "音轨声部（音量 0.8）", -120, -232, (170, 182, 200))
            text(t, "静音" if muted else "有声", 40, -232, (238, 244, 250))
            # 诊断：声部累计接受帧数——持续涨 = 混音回调在消费（真往设备送）
            text(t, "audio_pushed_frames()", -120, -252, (170, 182, 200))
            text(t, str(video.audio_pushed_frames()), 40, -252, (238, 244, 250))

            # 进度条：接口还没暴露总时长，这里按本片实测 5.73s 画（position 当分子）
            frac = max(0.0, min(1.0, video.position() / 5.73))
            pygame.gfxdraw.draw_batch(
                t, pygame.gfxdraw.gen_rect(300, 8),
                transform=pygame.math.mat4_translation(0, -166, 0), color=(34, 38, 46))
            pygame.gfxdraw.draw_batch(
                t, pygame.gfxdraw.gen_rect(max(1.0, 300 * frac), 8),
                transform=pygame.math.mat4_translation(-150 + 150 * frac, -166, 0),
                color=(90, 150, 240))
            text(t, "position / 5.73s（播完自动重开）", 190, -166, (146, 156, 172))

        pygame.display.flip()
        await pygame.tasks.yield_now()


