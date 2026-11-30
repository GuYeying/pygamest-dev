# spine —— Spine 2D 骨骼动画（pygame_spine）
#
# 三件套，和 Spine 官方运行时同名同义：
#   SkeletonData    资产共享面（含 atlas 绑定后的 uv 重映射）
#   Skeleton        实例姿态面（setup pose 起步）
#   AnimationState  播放状态机（update → apply → 写进骨架）
#
# 加载：load_with_atlas(json, atlas) —— 路径进、对象出，io 在绑定层闭环，
# 图集页数也从返回值里给。图集**纹理**要自己 load（这里走 pygame.image.load）。
# 渲染：pygame.gfxdraw.draw_spine(t, skeleton, pages, transform) —— spine 的
# 世界坐标 y 向上，与引擎中心系同构，所以只需一个平移/缩放矩阵。
#
# 按键：1 walk · 2 idle · 3 idle 循环切换 · 空格 暂停 · ESC 退出
try:
    import pygame_spine
except ModuleNotFoundError:                  # feature spine 未编译
    pygame_spine = None

import pygame

W, H = 800, 600
ASSETS = "../../assets/spineboy"


async def main():
    pygame.display.set_caption("spine —— 骨架 + atlas 一体加载后画到屏幕上")
    screen = pygame.display.set_mode((W, H))
    screen.set_camera(pygame.render.game_camera_ortho(W, H, W, H))
    font = pygame.font.Font("cjk", 14)

    def text(t, s, x, y, color=(210, 220, 235)):
        w, _ = font.size(s)
        pygame.gfxdraw.draw_surface(t, font.render(s, True, color),
                                    transform=pygame.math.mat4_translation(x + w / 2, y, 0))

    if pygame_spine is None:
        while True:
            for e in pygame.event.get():
                if e.type == pygame.event.QUIT or (e.type == "keydown" and e.key == pygame.key.K_ESCAPE):
                    return
            with screen.render() as t:
                t.fill((14, 16, 22))
                text(t, "当前解释器没有 pygame_spine", -380, 20, (240, 170, 140))
                text(t, "重建时加 --features spine（stable 就够）", -380, -6, (170, 182, 200))
                text(t, "cargo build --release --features spine", -380, -30, (150, 220, 255))
            pygame.display.flip()
            await pygame.tasks.yield_now()

    data, pages = pygame_spine.load_with_atlas(               # 骨架 + atlas 一次进
        f"{ASSETS}/spineboy-ess.json", f"{ASSETS}/spineboy.atlas")
    sk = pygame_spine.Skeleton(data)
    sk.set_skin("default")
    state = pygame_spine.AnimationState()
    page0 = await pygame.image.load(f"{ASSETS}/spineboy.png")  # 图集页纹理（异步）

    anims = ["walk", "idle", "jump"]
    current = "walk"
    state.set_animation(data.find_animation(current), True)
    paused = False

    # 世界坐标 → 屏幕：缩小一半再抬到画面中部
    place = pygame.math.mat4_translation(20, -170, 0).mul_mat4(
        pygame.math.mat4_scale(0.62, 0.62, 0.62))

    while True:
        for e in pygame.event.get():
            if e.type == pygame.event.QUIT:
                return
            if e.type == "keydown":
                if e.key == pygame.key.K_ESCAPE:
                    return
                elif e.key == pygame.key.K_SPACE:
                    paused = not paused
                elif e.key in (pygame.key.K_1, pygame.key.K_2, pygame.key.K_3):
                    current = anims[{pygame.key.K_1: 0, pygame.key.K_2: 1,
                                     pygame.key.K_3: 2}[e.key]]
                    state.set_animation(data.find_animation(current), True)

        if not paused:
            state.update(1.0 / 60.0)          # 推进时间轴
            state.apply(sk)                    # 姿态写进骨架
            sk.update_world_transform()        # 解世界变换（渲染/查询前必调）

        with screen.render() as t:
            t.fill((14, 16, 22))
            pygame.gfxdraw.draw_spine(t, sk, [page0], place)

            text(t, "pygame_spine —— load_with_atlas 之后直接画骨架", -388, 276, (150, 220, 255))
            text(t, "1 walk · 2 idle · 3 jump · 空格 暂停 · ESC 退出", -388, 256,
                 (255, 224, 130))
            rows = [
                ("图集页数", str(pages)),
                ("bone_count()", str(data.bone_count())),
                ("当前动画", current),
                ("track_time()", f"{state.track_time():.2f} s"),
                ("骨骼世界位 [0]", "({:.2f}, {:.2f})".format(*sk.bone_world(0)[:2])),
            ]
            y = -196
            for label, value in rows:
                text(t, label, -388, y, (158, 170, 190))
                text(t, value, -250, y, (238, 244, 250))
                y -= 20

        pygame.display.flip()
        await pygame.tasks.yield_now()



