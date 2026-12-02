# ozz_blend —— 一套骨架，三层混合：走 ↔ 跑按速度滑，上半身叠持枪
#
# 这份案例只用两个入口，覆盖全部混合：
#   fold([...], rest)       N 层一次出最终 pose（本案例：走路 / 跑步 / 持枪）
#   blend(a, b, w, rest)    两层，等价于 fold 只有两层（附录里演示）
#
# 三件事，各占一段：
#   1. 资产：三份 mixamo glb 的骨序/骨名完全一致，但根骨名不同
#      （Armature / .001 / .002）——所以**只建一个 Skeleton**（用 walking.glb），
#      另外两份的 bake() 也按这个骨架建 Clip（骨索引对齐，名字不参与采样）。
#   2. 归一化：① 每帧把根骨平移清零（running 的根骨平移是 (2.8,0,0)，
#      不清零会整体偏出去）② 相位各按自己的 duration 取模（clip 设了 loop=True，
#      sampler.pose() 内部 rem_euclid，不会停在末帧）。
#   3. 每帧组装：walk 与 run 按速度 w 加权（override），持枪按上半身 mask 叠上去，
#      权重 a 由 Transition(0.2s, smoothstep) 给——淡入淡出不突变。
#
# 按键：↑/↓ 速度 · 空格 举枪/收枪 · B 骨骼线/骨段盒 · ESC 退出
try:
    import pygame_modelparse
    import pygame_ozz
except ModuleNotFoundError:                 # feature modelparse/ozz 未编译的解释器
    pygame_modelparse = None
    pygame_ozz = None

import pygame

W, H = 960, 640
BASE = "../../assets/3dmodels/gltf/mixamo"

# 上半身：从 Spine 往上，外加两条手臂。feather=2 让过渡带沿子骨往下渗两节，
# 免得肩胛/脖子在 mask 边界上出现硬折角。
UPPER = [
    "mixamorig:Spine", "mixamorig:Spine1", "mixamorig:Spine2", "mixamorig:Neck",
    "mixamorig:Head",
    "mixamorig:LeftShoulder", "mixamorig:LeftArm", "mixamorig:LeftForeArm",
    "mixamorig:LeftHand",
    "mixamorig:RightShoulder", "mixamorig:RightArm", "mixamorig:RightForeArm",
    "mixamorig:RightHand",
]


async def main():
    pygame.display.set_caption("ozz_blend —— 速度混合 + 上半身 mask")
    screen = pygame.display.set_mode((W, H))
    screen.set_camera(pygame.render.game_camera_ortho(W, H, W, H))
    font = pygame.font.Font("cjk", 14)

    def text(t, s, x, y, color=(210, 220, 235)):
        w, _ = font.size(s)
        pygame.gfxdraw.draw_surface(t, font.render(s, True, color),
                                    transform=pygame.math.mat4_translation(x + w / 2, y, 0))

    if pygame_ozz is None or pygame_modelparse is None:
        while True:
            for e in pygame.event.get():
                if e.type == pygame.event.QUIT or (e.type == "keydown" and e.key == pygame.key.K_ESCAPE):
                    return
            with screen.render() as t:
                t.fill((14, 16, 22))
                text(t, "当前解释器没有 pygame_ozz / pygame_modelparse", -400, 20, (240, 170, 140))
                text(t, "重建时加 --features ozz,modelparse（必须 nightly：上游用 std::simd）",
                     -400, -6, (170, 182, 200))
            pygame.display.flip()
            await pygame.tasks.yield_now()

    # ---- 1. 一份骨架，三段 Clip ----
    walk_doc = pygame_modelparse.load(f"{BASE}/walking.glb")
    bones = walk_doc.mesh()["bones"]
    skel = pygame_ozz.Skeleton.from_bones(bones)
    rest = skel.rest_pose()
    upper = skel.mask(UPPER, 2)              # 上半身 mask（feather=2 过渡带）

    def clip_of(doc, anim, name, fps=30.0):
        return pygame_ozz.Clip.from_baked(skel, doc.bake(anim, fps), True, name)

    c_walk = clip_of(walk_doc, 1, "walk")
    c_run = clip_of(pygame_modelparse.load(f"{BASE}/running.glb"), 2, "run")
    c_gun = clip_of(pygame_modelparse.load(f"{BASE}/rifle_idle.glb"), 0, "guard")

    s_walk, s_run, s_gun = c_walk.sampler(), c_run.sampler(), c_gun.sampler()

    # 根骨平移清零：三份资产的根骨 t 不一样（running 是 (2.8,0,0)），
    # 混合后会被加权成"半截偏移"，所以进 blend 之前统一按 rest 归零。
    def zero_root(p):
        trs = p.joint(0)
        p.set_joint(0, [0.0, 0.0, 0.0] + list(trs[3:]))
        return p

    # ---- 2. 状态 ----
    speed = 0.0            # 0 = 走，1 = 跑（↑/↓ 调）
    aiming = False         # 目标：举枪 / 收枪
    aim = 0.0              # 当前持枪权重（由 Transition 推进）
    fade = pygame_ozz.Transition(0.2, "smoothstep")
    fade_state = pygame_ozz.TransitionState()
    paused = False
    show_quads = False
    clock = 0.0

    while True:
        dt = 1.0 / 60.0
        for e in pygame.event.get():
            if e.type == pygame.event.QUIT:
                return
            if e.type == "keydown":
                if e.key == pygame.key.K_ESCAPE:
                    return
                elif e.key == pygame.key.K_SPACE:
                    aiming = not aiming
                    # 从当前权重接续（而不是从 0 重来）——反向过渡也不跳
                    fade_state.set_elapsed(fade.elapsed_for(aim))
                elif e.key == pygame.key.K_b:
                    show_quads = not show_quads
                elif e.key == pygame.key.K_UP:
                    speed = min(1.0, speed + 0.05)
                elif e.key == pygame.key.K_DOWN:
                    speed = max(0.0, speed - 0.05)

        if not paused:
            clock += dt
            aim = fade.advance(fade_state, dt) if aiming else 1.0 - fade.advance(fade_state, dt)

        # ---- 3. 采样：每段各按自己的 duration 取模（loop=True 已在 Rust 侧做） ----
        p_walk = zero_root(s_walk.pose(s_walk.phase_at(clock)))
        p_run = zero_root(s_run.pose(s_run.phase_at(clock)))
        p_gun = zero_root(s_gun.pose(s_gun.phase_at(clock)))

        # ---- 4. 一层 fold：走路 + 跑步 + 上半身持枪 ----
        layers = [
            pygame_ozz.Layer(p_walk, 1.0 - speed),
            pygame_ozz.Layer(p_run, speed),
        ]
        if aim > 0.0:
            layers.append(pygame_ozz.Layer(p_gun, aim, upper))
        pose = pygame_ozz.fold(layers, rest)
        # 等价的两层写法（速度这一档）：
        #   base = pygame_ozz.blend(p_walk, p_run, speed, rest)
        #   pose = pygame_ozz.blend(base, p_gun, aim, rest, mask=upper)

        # ---- 5. 画 ----
        minx, miny, maxx, maxy = skel.joint_bounds_xy(pose)
        span_x = max(1e-3, maxx - minx)
        span_y = max(1e-3, maxy - miny)
        scale = min(420.0 / span_x, 470.0 / span_y)
        cx = -(maxx + minx) / 2 * scale + 130
        cy = -(maxy + miny) / 2 * scale

        with screen.render() as t:
            t.fill((14, 16, 22))
            if show_quads:
                pygame.gfxdraw.draw_ozz_quads(t, skel, pose, scale=scale, cx=cx, cy=cy, size=18.0)
            else:
                pygame.gfxdraw.draw_ozz_bones(t, skel, pose, scale=scale, cx=cx, cy=cy)

            text(t, "fold：走路 ↔ 跑步（速度）+ 持枪（上半身 mask）", -450, 286, (150, 220, 255))
            text(t, "↑/↓ 速度 · 空格 举枪 · B 骨骼线/骨段盒 · ESC 退出", -450, 266, (255, 224, 130))

            rows = [
                ("speed（走→跑）", f"{speed:.2f}"),
                ("aim（持枪权重）", f"{aim:.3f}"),
                ("num_joints", str(skel.num_joints())),
                ("walk / run / guard", f"{c_walk.duration():.2f}s / {c_run.duration():.2f}s / {c_gun.duration():.2f}s"),
                ("mask 非零骨数", f"{sum(1 for i in range(upper.n_joints()) if upper.weight(i) > 0.0)}"),
                ("fold 层数", str(len(layers))),
                ("clock", f"{clock:.2f}s"),
            ]
            y = 210
            for label, value in rows:
                text(t, label, -450, y, (158, 170, 190))
                text(t, value, -300, y, (238, 244, 250))
                y -= 22

        pygame.display.flip()
        await pygame.tasks.yield_now()
