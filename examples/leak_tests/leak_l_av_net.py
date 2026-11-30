# leak_l —— 音频 / 视频 / 网络三条新链路的句柄循环（新案例配套泄漏面）
#
# 前面的 leak_a..k2 铺的是 纹理/渲染/计算/宿主写 这些老路径；本文件补
# pure_examples/pygame/ 那批新案例用到的三条：
#   mixer.Sound  —— 每轮从字节造一个 Sound（含 GPU/CPU 侧音频缓冲），播一下再丢
#   video.Video  —— 每轮 open 一个 mp4、推两帧、再放开（解码器/纹理归 Drop）
#   net.TCP      —— 每轮连一个没人监听的端口（握手必失败），再 close
#
# 判据：PYGAMEST_MEMTRACE=1 起解释器，live_alloc / live_bytes 应停在区间内
# 不呈线性上涨。窗口里只显示轮次和计数，方便边跑边看。
import pygame

W, H = 400, 300
ROUND = 60                                    # 每 60 帧做一轮"造了又丢"
MP4 = "../pure_examples/assets/video/bbb_10s.mp4"


def tone_wav(freq=880.0, seconds=0.05, rate=22050, vol=0.2):
    """程序化 16-bit 单声道 WAV 字节（不落盘，纯字节循环用）。"""
    n = int(rate * seconds)
    pcm = b"".join(int(vol * 32767.0 * pygame.math.sin(
        2.0 * 3.1415926 * freq * i / rate)).to_bytes(2, "little", signed=True)
        for i in range(n))
    return (b"RIFF" + (36 + len(pcm)).to_bytes(4, "little") + b"WAVE" + b"fmt "
            + (16).to_bytes(4, "little") + (1).to_bytes(2, "little")
            + (1).to_bytes(2, "little") + rate.to_bytes(4, "little")
            + (rate * 2).to_bytes(4, "little") + (2).to_bytes(2, "little")
            + (16).to_bytes(2, "little")
            + b"data" + len(pcm).to_bytes(4, "little") + pcm)


async def main():
    screen = pygame.display.set_mode((W, H))
    screen.set_camera(pygame.render.game_camera_ortho(W, H, W, H))
    font = pygame.font.Font("cjk", 14)
    wav = tone_wav()
    rounds = 0
    frame = 0

    while frame < 6000:
        for e in pygame.event.get():
            if e.type == pygame.event.QUIT:
                return
            if e.type == "keydown" and e.key == pygame.key.K_ESCAPE:
                return

        if frame % ROUND == 0:
            snd = pygame.mixer.Sound(wav)          # 每轮新对象：Sound 的 Drop 链
            snd.play()
            snd.stop()
            video = await pygame.video.open(MP4)   # 每轮新解码器：Video 的 Drop 链
            video.update(1.0 / 60.0)
            video.frame()
            conn = pygame.net.TCP("127.0.0.1:9")   # 没人监听：立刻走 closed 分支
            conn.recv()
            conn.close()
            rounds += 1

        with screen.render() as t:
            t.fill((16, 18, 26))
            line = font.render(f"leak_l 轮次 {rounds} / frame {frame}", True, (200, 210, 225))
            pygame.gfxdraw.draw_surface(t, line,
                                        transform=pygame.math.mat4_translation(0, 20, 0))
            hint = font.render("MEMTRACE 下看 live_alloc 是否平稳", True, (140, 150, 168))
            pygame.gfxdraw.draw_surface(t, hint,
                                        transform=pygame.math.mat4_translation(0, -10, 0))

        pygame.display.flip()
        await pygame.tasks.yield_now()
        frame += 1
