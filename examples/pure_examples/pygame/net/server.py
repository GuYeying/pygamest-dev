# net/server.py —— 聊天服务端（**用系统 Python 跑，不是引擎脚本**）
#
# 为什么服务端不用引擎写？因为 pygame.net 只提供"客户端连接"：
#   pygame.net.TCP(addr)  连出去       UDP(local_addr)  数据报
# 没有 listen / accept —— 监听端口这件事得自己用 stdlib socket 做。
# 分帧规则必须和引擎侧写死一致（pygame.net 就是这么定的）：
#   4 字节大端长度前缀 + UTF-8 正文，单帧上限 16 MB。
# 正文用 JSON，这样一条消息可以同时带"谁说的"和"说了什么"。
#
# 运行：  python server.py        （监听 127.0.0.1:9101）
# 客户端：python client.py        （引擎跑，可同时开好几个，互相看到消息）
import json
import socket
import struct
import threading

HOST, PORT = "127.0.0.1", 9101
MAX_FRAME = 16 * 1024 * 1024
peers = {}                       # 连接 -> 昵称
lock = threading.Lock()


def recv_exact(conn, n):
    """读满 n 字节；对端断开返回 None。"""
    buf = b""
    while len(buf) < n:
        chunk = conn.recv(n - len(buf))
        if not chunk:
            return None
        buf += chunk
    return buf


def read_frame(conn):
    """读一帧 JSON；断开 / 超长返回 None。"""
    head = recv_exact(conn, 4)
    if head is None:
        return None
    (n,) = struct.unpack(">I", head)
    if n == 0 or n > MAX_FRAME:
        return None
    body = recv_exact(conn, n)
    if body is None:
        return None
    return json.loads(body.decode("utf-8"))


def send_frame(conn, obj):
    body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
    conn.sendall(struct.pack(">I", len(body)) + body)


def broadcast(obj, skip=None):
    with lock:
        targets = [c for c in peers if c is not skip]
    for conn in targets:
        try:
            send_frame(conn, obj)
        except OSError:
            pass                     # 死连接交给它自己的线程收尾


def handle(conn, addr):
    first = read_frame(conn)                        # 第一条帧带昵称
    nick = (first or {}).get("name") or f"{addr[0]}:{addr[1]}"
    with lock:
        peers[conn] = nick
        count = len(peers)
    print(f"[chat] {nick} 加入 {addr[0]}:{addr[1]}（当前 {count} 人）", flush=True)
    broadcast({"from": "系统", "text": f"{nick} 加入聊天，当前 {count} 人", "system": True})
    try:
        while True:
            msg = read_frame(conn)
            if msg is None:
                break
            text = str(msg.get("text", "")).strip()[:500]
            if not text:
                continue                            # 开场那条只带昵称，不广播
            print(f"[chat] {nick}: {text}", flush=True)
            broadcast({"from": nick, "text": text, "system": False})
    except OSError:
        pass
    finally:
        with lock:
            peers.pop(conn, None)
            count = len(peers)
        conn.close()
        print(f"[chat] {nick} 离开（剩 {count} 人）", flush=True)
        broadcast({"from": "系统", "text": f"{nick} 离开聊天，剩 {count} 人", "system": True})


srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
srv.bind((HOST, PORT))
srv.listen(16)
print(f"[chat] 监听 {HOST}:{PORT} —— 客户端跑 python client.py，可开多个", flush=True)

while True:
    conn, addr = srv.accept()                       # 一个连接一个线程
    threading.Thread(target=handle, args=(conn, addr), daemon=True).start()
