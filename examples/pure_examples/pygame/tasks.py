# tasks —— 协作式调度：异步任务 / 同步阻塞 / 两种进度条对照
#
# 这套引擎里没有线程池，只有**帧泵驱动**的协程调度器：
#   spawn(coro) 把协程登记进任务表，之后每帧自动推进一格
#   await yield_now() / sleep_frames(n) / sleep(s) 是"交出控制权"的唯一方式
# 所以写任务时心里只有一条：**不 await 就一直在跑**，帧泵没机会回来。
# 本案例把两种写法摆在一起，用进度条和帧耗时柱状图直接看出来：
#   上面那条 = 异步任务（每 3 帧 +1，进度平滑，帧率不掉）
#   下面那条 = 同帧内 for 循环跑几十万次（进度一次跳一大截，那一帧直接卡住）
#
# 按键：T 立刻手动来一次同步循环 · Q 往队列塞一条 · ESC 退出
import pygame

W, H = 800, 600
S = {"async": 0, "sync": 0, "queue": 0, "last": None, "block_ms": 0}


# ── 异步任务：每 3 帧把进度 +1 然后挂起 ─────────────────────────
async def worker_async():
    while True:                                # while 体内 yield 恰好 1 个
        S["async"] = (S["async"] + 1) % 101
        await pygame.tasks.sleep_frames(3)     # 挂起 3 帧，帧泵照常画别的


# ── 生产者 / 消费者：Queue 是协程之间唯一的通信渠 ──────────────
async def producer(q):
    n = 0
    while True:
        n += 1
        q.put(n)                               # put 即时入队，不阻塞
        await pygame.tasks.sleep_frames(30)


async def consumer(q):
    while True:
        S["last"] = await q.get()              # 空队挂起，入队那一帧恢复
        S["queue"] += 1


async def never_done():
    while True:
        await pygame.tasks.yield_now()         # 永不返回，用来演示 wait_for 超时


async def short_job(n):
    await pygame.tasks.sleep_frames(n)
    return n


async def main():
    pygame.display.set_caption("tasks —— 异步任务 vs 同步阻塞")
    screen = pygame.display.set_mode((W, H))
    screen.set_camera(pygame.render.game_camera_ortho(W, H, W, H))
    font = pygame.font.Font("cjk", 14)

    def draw(t, s, x, y, color=(210, 220, 235)):
        w, _ = font.size(s)
        pygame.gfxdraw.draw_surface(t, font.render(s, True, color),
                                    transform=pygame.math.mat4_translation(x + w / 2, y, 0))

    def bar(t, y, value, color):
        pygame.gfxdraw.draw_batch(t, pygame.gfxdraw.gen_rect(640, 12),
                                  transform=pygame.math.mat4_translation(-68, y, 0),
                                  color=(30, 34, 42))
        pygame.gfxdraw.draw_batch(t, pygame.gfxdraw.gen_rect(max(1.0, 640 * value), 12),
                                  transform=pygame.math.mat4_translation(-388 + 320 * value, y, 0),
                                  color=color)

    # 开局先把三个"一次性"接口的结果算出来，后面只负责显示
    queue = pygame.tasks.Queue()
    task = pygame.tasks.spawn(worker_async(), name="worker_async")   # 返回 Task
    pygame.tasks.spawn(producer(queue), name="producer")
    pygame.tasks.spawn(consumer(queue), name="consumer")
    gather_out = await pygame.tasks.gather(short_job(5), short_job(10))   # 全完成才返回
    try:
        await pygame.tasks.wait_for(never_done(), 0.15)                  # 0.15s 必超时
        timeout_out = "没超时？（不应该）"
    except TimeoutError:
        timeout_out = "TimeoutError（任务已被 cancel）"

    frame_ms = [0.0] * 80                      # 最近 80 帧的耗时
    ticks = pygame.time.get_ticks()
    while True:
        for e in pygame.event.get():
            if e.type == pygame.event.QUIT:
                return
            if e.type == "keydown":
                if e.key == pygame.key.K_ESCAPE:
                    return
                elif e.key == pygame.key.K_t:
                    t0 = pygame.time.get_ticks()
                    for _ in range(600_000):   # ← 同步循环：不 await，帧泵停在原地
                        S["sync"] = (S["sync"] + 1) % 101
                    S["block_ms"] = pygame.time.get_ticks() - t0
                elif e.key == pygame.key.K_q:
                    queue.put(1000 + S["queue"])           # 手动塞一条（get 会取走）

        # 每 150 帧自动跑一次同步循环，让两条进度条自己"各自循环"
        if pygame.tasks.frame() % 150 == 0:
            t0 = pygame.time.get_ticks()
            for _ in range(250_000):
                S["sync"] = (S["sync"] + 1) % 101
            S["block_ms"] = pygame.time.get_ticks() - t0

        with screen.render() as t:
            t.fill((12, 13, 18))

            draw(t, "pygame.tasks —— 帧泵调度：不 await 就一直在跑", -388, 276, (150, 220, 255))
            draw(t, "T 手动同步循环 · Q 入队一条 · ESC 退出", -388, 254, (255, 224, 130))

            draw(t, "worker_async() 每 3 帧 +1 —— await sleep_frames(3)，别的照画", -388, 208,
                 (170, 235, 190))
            bar(t, 190, S["async"] / 100.0, (70, 180, 120))
            draw(t, str(S["async"]) + "%", 272, 190, (170, 235, 190))

            draw(t, f"同帧 for 循环 —— 阻塞 {S['block_ms']} ms，这一帧整帧卡住", -388, 150,
                 (240, 170, 170))
            bar(t, 132, S["sync"] / 100.0, (200, 90, 90))
            draw(t, str(S["sync"]) + "%", 272, 132, (240, 170, 170))

            # ── 取证口：任务表 / 队列 / 一次性 API 的结果 ──
            rows = [
                ("frame()   当前帧计数", str(pygame.tasks.frame())),
                ("spawn(...)  返回 Task", type(task).__name__),
                ("task.done  已结束？", str(task.done)),
                ("task.failed()  失败？", str(task.failed())),
                ("task.exception()", str(task.exception())),
                ("gather(short_job(5), short_job(10))", str(gather_out)),
                ("wait_for(never_done(), 0.15)", timeout_out),
                ("Queue 收到 / 最近一条", f"{S['queue']} / {S['last']}"),
            ]
            y = 88
            for label, value in rows:
                draw(t, label, -388, y, (158, 170, 190))
                draw(t, value, 80, y, (238, 244, 250))
                y -= 22

            # ── 帧耗时柱状图：同步循环那一下会冒尖峰 ──
            draw(t, "最近 80 帧耗时（柱高 = ms）—— 尖峰那一帧被同步循环占住了", -388, -100,
                 (146, 156, 172))
            for i, ms in enumerate(frame_ms):
                hgt = min(140.0, ms * 3.0)                  # 1 ms 画 3 px
                pygame.gfxdraw.draw_batch(
                    t, pygame.gfxdraw.gen_rect(6, max(1.0, hgt)),
                    transform=pygame.math.mat4_translation(-380 + i * 9 + 3, -280 + hgt / 2, 0),
                    color=(230, 120, 90) if ms > 20 else (78, 120, 180))
            draw(t, f"{frame_ms[-1]:.1f} ms", 330, -270, (200, 210, 225))

        pygame.display.flip()
        now = pygame.time.get_ticks()
        frame_ms.append(now - ticks)
        frame_ms.pop(0)
        ticks = now
        await pygame.tasks.yield_now()                  # 帧泵保活

