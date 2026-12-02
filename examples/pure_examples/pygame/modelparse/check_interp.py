"""骨骼动画插值自检：ozz 采样 vs polysmelt 真值，逐时间点比对。

为什么需要它：`bake()` 出来的关键帧数据"看起来对"（在关键帧上逐位吻合）
不等于插值对。ozz 的采样走的是 `nlerp` + timepoints 二分查找，错一处就是
整段动画在关键帧之间漂移——而关键帧本身完全吻合，肉眼只看单帧发现不了。

真值怎么来：同一动画按 600fps 密集烘焙一遍，取所需时刻两侧的相邻帧做线性
插值。1/600 秒的粒度带来的误差远小于 f16 量化误差，可以当真值用。

比对什么：对每个采样比例，把 ozz 给出的骨世界矩阵，和自己用真值局部 TRS
逐级乘出来的世界矩阵比——位置差（米）和旋转差（度，按 3 个基向量的夹角
取最大）。两者都只剩量化噪声就说明插值链路是对的。

判定经验值（f16 键 + 24fps 采样）：
  位置 < 0.005、旋转 < 1°   正常
  旋转几十度甚至上百        插值有问题，先查 timepoints 归一化和四元数反号
"""

import pygame, pygame_modelparse, pygame_ozz

M = pygame.math

MODELS = [
    ("cesium_man", "../../assets/3dmodels/gltf/khronos/cesium_man.gltf"),
    ("rigged_simple", "../../assets/3dmodels/gltf/khronos/rigged_simple.gltf"),
]
COARSE_FPS = 24.0   # 关键帧采样率（和实际案例一致）
FINE_FPS = 600.0    # 真值采样率


# ---------------------------------------------------------------- 三角/sqrt
# rustpython 没有 math 模块，这里自带几个够用的实现（Maclaurin + 牛顿迭代）
def _sin(x):
    t = x
    s = x
    for i in range(1, 14):
        t *= -x * x / ((2 * i) * (2 * i + 1))
        s += t
    return s


def _cos(x):
    t = 1.0
    s = 1.0
    for i in range(1, 14):
        t *= -x * x / ((2 * i - 1) * (2 * i))
        s += t
    return s


def _acos(x):
    if x >= 1.0:
        return 0.0
    if x <= -1.0:
        return 3.14159265358979
    y = 1.5707963 - x - 0.2121139 * x * x * x
    for _ in range(40):
        y -= (_cos(y) - x) / (-_sin(y))
    return y


# ---------------------------------------------------------------- 世界矩阵
def worlds_from(locals_, nb, bones):
    """把「每骨局部 TRS」逐级乘成世界矩阵（父在前）。"""
    out = []
    for j in range(nb):
        k = j * 10
        loc = M.mat4_translation(locals_[k], locals_[k + 1], locals_[k + 2])
        loc = loc.mul_mat4(M.mat4_from_quat(
            M.Quaternion(locals_[k + 3], locals_[k + 4], locals_[k + 5], locals_[k + 6])))
        loc = loc.mul_mat4(M.mat4_scale(locals_[k + 7], locals_[k + 8], locals_[k + 9]))
        if bones[j]["parent"] >= 0:
            loc = out[bones[j]["parent"]].mul_mat4(loc)
        out.append(loc)
    return out


def truth_worlds(fine, tau, nb, bones):
    """真值：在密集采样里找 tau 两侧的帧，局部 TRS 线性插值后乘出世界矩阵。"""
    ft, fl = fine["times"].tolist(), fine["locals"].tolist()
    i = 0
    while i + 1 < len(ft) and ft[i + 1] <= tau:
        i += 1
    j = min(i + 1, len(ft) - 1)
    span = ft[j] - ft[i]
    u = 0.0 if span <= 1e-9 else (tau - ft[i]) / span
    loc = []
    for b in range(nb):
        a0 = i * nb * 10 + b * 10
        a1 = j * nb * 10 + b * 10
        loc += [fl[a0 + k] * (1 - u) + fl[a1 + k] * u for k in range(10)]
    return worlds_from(loc, nb, bones)


# ---------------------------------------------------------------- 建骨架 / 采样器
def make_player(m, baked):
    bones = m.mesh()["bones"]
    nb = baked["bones"]
    sb = pygame_ozz.SkeletonBuilder()
    for b in bones:
        sb.add_joint(b["name"], b["parent"], b["t"], b["r"], b["s"])
    ab = pygame_ozz.AnimationBuilder("check")
    bt, bl = baked["times"].tolist(), baked["locals"].tolist()
    for i, t in enumerate(bt):
        ab.add_frame(t, bl[i * nb * 10:(i + 1) * nb * 10])
    skel = pygame_ozz.Skeleton.from_bytes(sb.to_bytes())
    # loop=False：这里要比对 ratio=1.0 这一端，不能被取模绕回 0
    clip = pygame_ozz.Clip.from_bytes(ab.to_bytes(), skel, False)
    return skel, clip.sampler(), bones


def count_flips(baked):
    """关键帧里同骨相邻帧四元数反号的处数（烘焙侧的正常现象，供参考）。"""
    nb, frames, loc = baked["bones"], baked["frames"], baked["locals"].tolist()
    flips = 0
    worst = 1.0
    for j in range(nb):
        for f in range(1, frames):
            a = (f - 1) * nb * 10 + j * 10 + 3
            b = f * nb * 10 + j * 10 + 3
            dot = sum(loc[a + i] * loc[b + i] for i in range(4))
            if dot < 0.0:
                flips += 1
            if dot < worst:
                worst = dot
    return flips, worst


for name, path in MODELS:
    print(f"[{name}]")
    m = pygame_modelparse.load(path)
    coarse = m.bake(0, COARSE_FPS)
    fine = m.bake(0, FINE_FPS)
    nb, dur = coarse["bones"], coarse["duration"]
    flips, worst = count_flips(coarse)
    print(f"  关键帧：骨={nb} 帧={coarse['frames']} 时长={dur:.4f}s "
          f"反号键={flips} 最小 dot={worst:.4f}")

    skel, sampler, bones = make_player(m, coarse)
    worst_pos = worst_rot = 0.0
    at_pos = at_rot = 0.0
    for n in range(0, 21):
        r = n / 20.0
        pose = sampler.pose(r)
        bm = skel.model_matrices(pose).tolist()   # 要按骨切片，取一次 list
        truth = truth_worlds(fine, r * dur, nb, bones)
        for b in range(nb):
            got = bm[b * 16:(b + 1) * 16]
            tv = truth[b].to_cols_array()
            dp = max(abs(got[12 + k] - tv[12 + k]) for k in range(3))
            rot = 0.0
            for c in range(3):
                dot = 0.0
                for k in range(3):
                    dot += got[c * 4 + k] * tv[c * 4 + k]
                ang = _acos(max(-1.0, min(1.0, dot))) * 57.29578
                if ang > rot:
                    rot = ang
            if dp > worst_pos:
                worst_pos, at_pos = dp, r
            if rot > worst_rot:
                worst_rot, at_rot = rot, r

    print(f"  插值误差：位置 {worst_pos:.5f}（ratio={at_pos:.2f}）"
          f"  旋转 {worst_rot:.2f}°（ratio={at_rot:.2f}）")
    ok = worst_pos < 0.005 and worst_rot < 1.0
    print(f"  结论：{'通过' if ok else '不合格——插值链路有问题'}")
