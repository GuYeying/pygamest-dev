# net/client.py —— GUI 聊天客户端（引擎跑；配合 net/server.py 使用）
#
# 先开服务端：  python net/server.py
# 再开本文件，可以同时开好几个窗口，互相看到消息。
#
# pygame.net 的用法就四句：
#   conn = pygame.net.TCP("127.0.0.1:9101")   连上（立即返回，后台握手，不阻塞帧）
#   conn.state()                              "connecting" / "connected" / "closed"
#   conn.send(data)                           发一帧（bytes 或 str；str 按 UTF-8）
#   conn.recv() -> bytes | None               收一帧（非阻塞，没帧就是 None）
#
# 4 字节大端长度前缀这一层是 **pygame.net 自己加的**：send 只给正文，
# recv 只还正文——所以上位不用关心粘包，一条 send 对一条 recv。
# 服务端（stdlib socket）反过来要自己拼/拆这个头，那边能看到帧格式长什么样。
#
# 正文用 JSON：既带昵称又带文本，还能加 system 之类的字段。
#
# 按键：直接打字 · 回车发送 · ESC 退出
import pygame

ADDR = "127.0.0.1:9101"
W, H = 800, 600
S = {"input": "", "msgs": []}                 # 输入框文本 / 已收到的消息


async def main():
    pygame.display.set_caption("net —— GUI 聊天客户端")
    screen = pygame.display.set_mode((W, H))
    screen.set_camera(pygame.render.game_camera_ortho(W, H, W, H))
    font = pygame.font.Font("cjk", 15)
    small = pygame.font.Font("cjk", 13)
    pygame.key.start_text_input()              # 打开文本输入，才有 TEXTINPUT 事件

    nick = f"玩家{pygame.random.randint(10, 99)}"
    conn = pygame.net.TCP(ADDR)                # 连不上不抛错，看 state()
    conn.send(pygame.parse.dumps({"name": nick, "text": ""}))   # 第一帧报到：带昵称

    def draw(t, s, x, y, color=(220, 228, 240), f=None):
        f = f or small
        w, _ = f.size(s)
        pygame.gfxdraw.draw_surface(t, f.render(s, True, color),
                                    transform=pygame.math.mat4_translation(x + w / 2, y, 0))

    while True:
        for e in pygame.event.get():
            if e.type == pygame.event.QUIT:
                return
            if e.type == "keydown":
                if e.key == pygame.key.K_ESCAPE:
                    conn.close()
                    return
                elif e.key == pygame.key.K_RETURN and S["input"]:
                    conn.send(pygame.parse.dumps({"name": nick, "text": S["input"]}))
                    S["input"] = ""
                elif e.key == pygame.key.K_BACKSPACE:
                    S["input"] = S["input"][:-1]
            elif e.type == "textinput":
                S["input"] += e.text            # 中文/大写都走 TEXTINPUT

        while True:                             # 每帧把队列里的帧收干净
            data = conn.recv()
            if data is None:
                break
            msg = pygame.parse.loads(data.decode("utf-8"))
            S["msgs"].append((msg["from"], msg["text"], msg.get("system", False)))
            S["msgs"] = S["msgs"][-40:]

        with screen.render() as t:
            t.fill((14, 16, 22))

            draw(t, "pygame.net.TCP —— GUI 聊天（先跑 python net/server.py）", -380, 276,
                 (150, 220, 255), font)
            state = conn.state()
            draw(t, f"state() = {state}   addr = {ADDR}   我是 {nick}", -380, 252,
                 (170, 235, 190) if state == "connected" else (255, 190, 120))

            # ── 消息区 ──
            pygame.gfxdraw.draw_batch(t, pygame.gfxdraw.gen_rect(760, 380),
                                      transform=pygame.math.mat4_translation(0, 40, 0),
                                      color=(22, 25, 32))
            y = 210
            for who, text, system in S["msgs"][-13:]:
                if system:
                    draw(t, f"· {text}", -368, y, (140, 146, 160))
                elif who == nick:
                    draw(t, f"我: {text}", -368, y, (150, 220, 160))
                else:
                    draw(t, f"{who}: {text}", -368, y, (230, 236, 246))
                y -= 30
            if not S["msgs"]:
                draw(t, "还没有消息 —— 在下面输入，回车发出去", -368, 40, (110, 116, 130))

            # ── 输入区 ──
            pygame.gfxdraw.draw_batch(t, pygame.gfxdraw.gen_rect(700, 34),
                                      transform=pygame.math.mat4_translation(-30, -168, 0),
                                      color=(30, 34, 44))
            caret = "|" if pygame.tasks.frame() // 30 % 2 == 0 else " "
            draw(t, f"{S['input']}{caret}", -368, -168, (240, 244, 250), font)
            draw(t, "回车发送", 300, -168, (140, 148, 164))
            draw(t, "同目录再开几个 client.py 就是多人聊天；服务端日志在 server 那个控制台",
                 -380, -206, (120, 128, 142))

        pygame.display.flip()
        await pygame.tasks.yield_now()

