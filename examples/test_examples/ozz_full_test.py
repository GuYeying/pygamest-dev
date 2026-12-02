# ozz_full_test —— pygame_ozz v0.2 全量断言（句柄类型 + 采样 + 混合 +
# 过渡 + 根运动 + 视觉 smoke 60 帧；nightly 宿主专属）。
#
# 这一份就是绑定层的验收：每个 Python 面入口至少一条断言。
import pygame
import pygame_ozz

ok_count = 0
fail_count = 0


def chk(name, got, want):
    global ok_count, fail_count
    good = got == want
    if good:
        ok_count += 1
    else:
        fail_count += 1
    print(f"[OT] {'OK ' if good else 'FAIL'} {name}: {got}" + ("" if good else f"（期望 {want}）"))


def raises(fn):
    try:
        fn()
        return "无异常"
    except ValueError:
        return "ValueError"


def same_pose(a, b, eps=1e-5):
    la, lb = a.to_locals().tolist(), b.to_locals().tolist()
    return len(la) == len(lb) and max(abs(x - y) for x, y in zip(la, lb)) < eps


async def main():
    # ── Skeleton ──
    skel = pygame_ozz.demo_skeleton()
    n = skel.num_joints()
    chk("Skeleton 关节数 > 0", n > 0, True)
    chk("Skeleton id > 0", skel.id() > 0, True)
    names = skel.joint_names()
    parents = skel.joint_parents()
    chk("joint_names 数一致", len(names), n)
    chk("joint_parents 数一致", len(parents), n)
    chk("根关节父 = -1", parents[0], -1)
    chk("joint_index 反查", skel.joint_index(names[3]), 3)
    chk("joint_index 未知名 -> None", skel.joint_index("no_such_bone"), None)

    # ── Pose ──
    rest = skel.rest_pose()
    chk("rest_pose 关节数", rest.n_joints(), n)
    chk("rest_pose 骨架指纹 = skel.id()", rest.skel_id(), skel.id())
    chk("Skeleton.check(rest) 通过", raises(lambda: skel.check(rest)), "无异常")
    trs = rest.joint(0)
    chk("joint(i) 给 10 个数", len(trs), 10)
    rest.set_joint(2, [1.0, 2.0, 3.0, 0.0, 0.0, 0.0, 1.0, 1.0, 1.0, 1.0])
    chk("set_joint 后读回平移", tuple(round(v, 4) for v in rest.joint(2)[:3]), (1.0, 2.0, 3.0))
    chk("to_locals 长度 = 关节×10", rest.to_locals().len(), n * 10)

    copy = skel.rest_pose()
    copy.copy_from(rest)
    chk("copy_from 整份覆写", same_pose(copy, rest), True)
    chk("to_locals 是 f32 Array", copy.to_locals().dtype, "f32")

    # 骨架不符：两骨的小骨架不能拿大骨架的 pose
    sb2 = pygame_ozz.SkeletonBuilder()
    sb2.add_joint("a", -1, [0.0, 0.0, 0.0], [0.0, 0.0, 0.0, 1.0], [1.0, 1.0, 1.0])
    sb2.add_joint("b", 0, [1.0, 0.0, 0.0], [0.0, 0.0, 0.0, 1.0], [1.0, 1.0, 1.0])
    skel2 = pygame_ozz.Skeleton.from_bytes(sb2.to_bytes())
    chk("异骨架 check 抛 ValueError", raises(lambda: skel2.check(rest)), "ValueError")

    # ── Clip / Sampler ──
    clip = pygame_ozz.demo_clip()
    chk("Clip 时长 > 0", clip.duration() > 0, True)
    chk("Clip num_tracks 覆盖全部关节", clip.num_tracks() >= n, True)
    chk("Clip 默认 loop", clip.is_loop(), True)
    s = clip.sampler()
    chk("Sampler 时长 = Clip 时长", s.duration(), clip.duration())
    p0, p_half = s.pose(0.0), s.pose(0.5)
    chk("不同相位出不同 pose", p0.to_locals().bytes() == p_half.to_locals().bytes(), False)
    chk("同相位采样确定性", s.pose(0.3).to_locals().bytes() == s.pose(0.3).to_locals().bytes(), True)
    chk("loop 相位取模（0.25 vs 1.25）",
        s.pose(0.25).to_locals().bytes() == s.pose(1.25).to_locals().bytes(), True)
    chk("phase_at 反算", round(s.phase_at(clip.duration() * 0.25), 5), 0.25)

    clip.set_loop(False)
    s2 = clip.sampler()
    chk("非 loop 相位钳到末帧",
        s2.pose(3.0).to_locals().bytes() == s2.pose(1.0).to_locals().bytes(), True)
    clip.set_loop(True)

    # ── Mask ──
    mask = skel.mask([names[1], names[2]], 1)
    chk("Mask 关节数", mask.n_joints(), n)
    chk("显式骨权重 = 1", mask.weight(1), 1.0)
    chk("祖先骨不被波及", mask.weight(0), 0.0)
    child = parents.index(2) if 2 in parents else -1   # 2 的直接子骨
    f1 = skel.mask([names[1], names[2]], 1).weight(child)
    f0 = skel.mask([names[1], names[2]], 0).weight(child)
    chk("feather 过渡带（子骨 0.5 / 无过渡 0）", (round(f1, 3), round(f0, 3)), (0.5, 0.0))
    chk("非法骨名抛 ValueError",
        raises(lambda: skel.mask(["no_such_bone"], 1)), "ValueError")

    # ── blend ──
    b_low = pygame_ozz.blend(p0, p_half, 0.0, rest)
    chk("blend w=0 取底", same_pose(b_low, p0), True)
    b_hi = pygame_ozz.blend(p0, p_half, 1.0, rest)
    chk("blend w=1 取本层", same_pose(b_hi, p_half), True)
    chk("blend 参数错抛 ValueError",
        raises(lambda: pygame_ozz.blend(p0, p_half, 0.5, rest, mode="bogus")), "ValueError")

    out = skel.rest_pose()
    ret = pygame_ozz.blend(p0, p_half, 0.5, rest, out=out)
    chk("blend(out=) 返回同一句柄", ret is out, True)
    chk("blend(out=) 原地写入", same_pose(out, pygame_ozz.blend(p0, p_half, 0.5, rest)), True)

    # mask 混合：只改上半身，下半身保持底
    upper = skel.mask([names[2], names[3]], 0)
    bm = pygame_ozz.blend(p0, p_half, 1.0, rest, upper)
    chk("mask 外骨骼保持底", same_pose_joint(bm, p0, 0), True)
    chk("mask 内骨骼取本层", same_pose_joint(bm, p_half, 3), True)

    # ── fold ──
    single = pygame_ozz.fold([pygame_ozz.Layer(p_half, 1.0)], rest)
    chk("fold 单层 w=1 取该层", same_pose(single, p_half), True)
    two = pygame_ozz.fold([pygame_ozz.Layer(p0, 0.5), pygame_ozz.Layer(p_half, 1.0)], rest)
    chk("fold 上层满权重压住下层", same_pose(two, p_half), True)
    lay = pygame_ozz.Layer(p0, 0.25, upper, "override")
    chk("Layer 属性读回", (lay.weight(), lay.mode(), lay.has_mask()), (0.25, "override", True))
    chk("additive 层不进归一化",
        raises(lambda: pygame_ozz.fold([pygame_ozz.Layer(p0, 0.5, None, "additive")], rest)), "无异常")
    chk("空层栈抛 ValueError", raises(lambda: pygame_ozz.fold([], rest)), "ValueError")

    # ── Transition ──
    tr = pygame_ozz.Transition(0.2, "smoothstep")
    chk("Transition 时长", round(tr.duration(), 4), 0.2)
    chk("step(0) = 0", tr.step(0.0), 0.0)
    chk("step(0.1) ≈ 0.5", round(tr.step(0.1), 5), 0.5)
    chk("step(0.2) = 1", tr.step(0.2), 1.0)
    chk("elapsed_for(0.5) ≈ 0.1", round(tr.elapsed_for(0.5), 5), 0.1)
    stt = pygame_ozz.TransitionState()
    w1 = tr.advance(stt, 0.1)
    chk("advance 推进 elapsed", (round(stt.elapsed(), 5), round(w1, 5)), (0.1, 0.5))
    chk("linear 曲线", pygame_ozz.Transition(1.0, "linear").step(0.25), 0.25)
    chk("curve 名错抛 ValueError", raises(lambda: pygame_ozz.Transition(1.0, "bogus")), "ValueError")

    # ── MotionExtractor ──
    mev = pygame_ozz.MotionExtractor(0)
    q1 = skel.rest_pose()
    q1.set_joint(0, [0.0, 0.0, 0.0] + list(q1.joint(0)[3:]))
    q2 = skel.rest_pose()
    q2.set_joint(0, [1.0, 0.0, 0.0] + list(q2.joint(0)[3:]))
    mev.extract(q1, 1.0 / 60.0)
    moved, d = mev.extract(q2, 1.0 / 60.0)
    chk("根运动增量 Δx ≈ 1", round(d.translation()[0], 5), 1.0)
    chk("根运动输出根平移已清零", round(moved.joint(0)[0], 5), 0.0)
    chk("速度 ≈ Δ/dt", round(d.velocity()[0], 2), 60.0)
    mev.reset()
    _, d2 = mev.extract(q2, 1.0 / 60.0)
    chk("reset 后不再出增量", tuple(round(v, 5) for v in d2.translation()), (0.0, 0.0, 0.0))

    # ── 世界矩阵 / 数据口 ──
    mm = skel.model_matrices(p_half)
    chk("model_matrices 长度 = 关节×16", mm.len(), n * 16)
    chk("model_matrices 是 f32 Array", mm.dtype, "f32")
    chk("model_matrices 全有限", all(v == v and abs(v) != float("inf") for v in mm.tolist()), True)
    padded = skel.model_matrices_padded(p_half, n + 8)
    chk("padded 按 max_bones 补齐", padded.len(), (n + 8) * 16)
    jpos = skel.joint_positions_xy(p_half)
    chk("joint_positions_xy 长度 = 关节×2", jpos.len(), n * 2)
    jb = skel.joint_bounds_xy(p_half)
    pj = jpos.tolist()
    chk("bounds 与坐标自洽",
        (round(min(pj[0::2]), 5), round(min(pj[1::2]), 5),
         round(max(pj[0::2]), 5), round(max(pj[1::2]), 5)),
        (round(jb[0], 5), round(jb[1], 5), round(jb[2], 5), round(jb[3], 5)))
    chk("joint_basis_2d 每骨 6 个数", skel.joint_basis_2d(p_half).len(), n * 6)

    # ── 视觉 smoke（60 帧 盒体 + 骨骼线）──
    screen = pygame.display.set_mode((800, 600))
    screen.set_camera(pygame.render.game_camera_ortho(800, 600, 800, 600))
    frame = 0
    while frame < 60:
        for e in pygame.event.get():
            if e.type == pygame.event.QUIT:
                return
        pose = s.pose((frame % 60) / 60.0)
        with screen.render() as t:
            pygame.gfxdraw.draw_batch(t, pygame.gfxdraw.gen_rect(800, 600), color=(24, 26, 34))
            pygame.gfxdraw.draw_ozz_quads(t, skel, pose, scale=60.0, cx=0.0, cy=-60.0, size=10.0)
            pygame.gfxdraw.draw_ozz_bones(t, skel, pose, scale=60.0, cx=0.0, cy=-60.0)
        pygame.display.flip()
        await pygame.tasks.yield_now()
        frame += 1
    chk("视觉 smoke 60 帧（盒体+骨骼线）", True, True)

    total = ok_count + fail_count
    print(f"[OT] 统计: {ok_count}/{total} 通过" + ("" if fail_count == 0 else f"，{fail_count} 失败"))
    print("[OT]", "ALL PASS" if fail_count == 0 else "HAS FAILURES")


def same_pose_joint(a, b, i, eps=1e-5):
    return max(abs(x - y) for x, y in zip(a.joint(i), b.joint(i))) < eps
