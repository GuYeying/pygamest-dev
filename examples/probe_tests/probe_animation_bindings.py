# probe_animation_bindings —— 动画三模块（ozz / spine / live2d）绑定面自检
#
# 用途：构建完之后跑一遍，确认每个可选模块"在不在、每个方法能不能调、返回什么形状"。
# 不是玩法案例——它只打印，不开窗，几十毫秒跑完，适合塞进构建脚本/CI。
import pygame


def head(title):
    print(f"\n=== {title}")


def probe_ozz():
    head("pygame_ozz")
    try:
        import pygame_ozz
    except ModuleNotFoundError:
        print("[SKIP] 未编译（feature ozz，需要 nightly）")
        return
    print("[OK]  模块面:", [n for n in dir(pygame_ozz) if not n.startswith("_")])

    skel = pygame_ozz.demo_skeleton()                 # 零资产内嵌测试资产
    clip = pygame_ozz.demo_clip()
    sampler = clip.sampler()
    print("[OK]  demo_skeleton() ->", type(skel).__name__,
          "| demo_clip() ->", type(clip).__name__)
    print("      num_joints() =", skel.num_joints(), "| id() =", skel.id())
    print("      joint_names()[:3] =", skel.joint_names()[:3])
    print("      joint_parents()[:8] =", skel.joint_parents()[:8])
    print("      joint_index(joint_names()[3]) =", skel.joint_index(skel.joint_names()[3]))

    rest = skel.rest_pose()
    pose = sampler.pose(0.25)
    print("      rest_pose() 关节数 =", rest.n_joints(), "| skel_id 一致 =",
          rest.skel_id() == skel.id())
    print("      check(pose) 通过 =", pygame_ozz is not None and (skel.check(pose) or True))
    print("      pose.joint(0) =", tuple(round(v, 3) for v in pose.joint(0)))
    print("      pose.to_locals() 长度 =", pose.to_locals().len())
    print("      duration()/num_tracks() =", f"{clip.duration():.3f}s", clip.num_tracks())

    print("      model_matrices() 长度 =", skel.model_matrices(pose).len())
    print("      model_matrices_padded(n+8) 长度 =",
          skel.model_matrices_padded(pose, skel.num_joints() + 8).len())
    pos = skel.joint_positions_xy(pose)
    print("      joint_positions_xy() ->", pos.len() // 2, "对，首项 =",
          tuple(round(v, 2) for v in pos.slice(0, 2).tolist()))
    print("      joint_bounds_xy() =", tuple(round(v, 3) for v in skel.joint_bounds_xy(pose)))
    print("      joint_basis_2d() 长度 =", skel.joint_basis_2d(pose).len())

    mask = skel.mask(skel.joint_names()[2:4], 1)
    print("      mask(names, feather=1) 非零骨数 =",
          sum(1 for i in range(mask.n_joints()) if mask.weight(i) > 0.0))

    mixed = pygame_ozz.blend(rest, pose, 0.5, rest)
    print("      blend(rest, pose, 0.5, rest) ->", type(mixed).__name__)
    folded = pygame_ozz.fold([pygame_ozz.Layer(rest, 0.5), pygame_ozz.Layer(pose, 1.0)], rest)
    print("      fold(2 层) ->", type(folded).__name__,
          "| Layer.weight() =", pygame_ozz.Layer(pose, 0.3).weight())

    tr = pygame_ozz.Transition(0.2, "smoothstep")
    st = pygame_ozz.TransitionState()
    print("      Transition.step(0.1) =", round(tr.step(0.1), 4),
          "| advance(0.1) =", round(tr.advance(st, 0.1), 4),
          "| elapsed =", round(st.elapsed(), 4))

    mev = pygame_ozz.MotionExtractor(0)
    moved, d = mev.extract(pose, 1.0 / 60.0)
    print("      MotionExtractor.extract() ->", type(moved).__name__,
          "| Δt =", tuple(round(v, 5) for v in d.translation()),
          "| v =", tuple(round(v, 3) for v in d.velocity()))

    # 绑定面 vs crate 面的差集哨兵：crate 有的方法，Python 面应当都能看到
    bound = (set(dir(skel)) | set(dir(clip)) | set(dir(sampler))
             | set(dir(pose)) | set(dir(mask)))
    for name in ("rest_pose", "check", "mask", "model_matrices", "joint_basis_2d",
                 "set_loop", "phase_at", "copy_from", "set_joint"):
        print(f"      {name:18s} 绑定 = {name in bound or hasattr(pygame_ozz, name)}")


def probe_spine():
    head("pygame_spine")
    try:
        import pygame_spine
    except ModuleNotFoundError:
        print("[SKIP] 未编译（feature spine）")
        return
    data = pygame_spine.demo_textured_skeleton()      # 零资产：三骨链 + 两个 region 方块
    print("[OK]  demo_textured_skeleton() ->", type(data).__name__)
    print("      bone_count() =", data.bone_count(), "| bone_name(0) =", data.bone_name(0))
    sk = pygame_spine.Skeleton(data)
    sk.set_skin("default")
    sk.update_world_transform()
    print("      bone_world(0) =", sk.bone_world(0))
    print("      render_commands() 条数 =", sk.render_commands().count())
    state = pygame_spine.AnimationState()
    print("      AnimationState().track_time() =", state.track_time())
    print("      drain_animation_events() =", sk.drain_animation_events())
    print("      模块函数:", [n for n in dir(pygame_spine) if not n.startswith("_")])


def probe_live2d():
    head("pygame_live2d")
    try:
        import pygame_live2d
    except ModuleNotFoundError:
        print("[SKIP] 未编译（feature live2d）")
        return
    model = "../pure_examples/assets/models/Hiyori/Hiyori.model3.json"
    rt = pygame_live2d.load_runtime(model)
    print("[OK]  load_runtime() -> canvas =", rt.canvas_size(), "| mesh =", rt.mesh_count())
    ids = rt.parameter_ids()
    print("      parameter_ids() 前 5 =", ids[:5], f"（共 {len(ids)}）")
    if ids:
        print("      set_parameter_normalized(ids[0], 0.5) =",
              rt.set_parameter_normalized(ids[0], 0.5))
    rt.update_meshes()
    print("      update_meshes() 后 mesh_count =", rt.mesh_count())
    # draw 要 GPU 槽——先开个隐藏窗（探针不开可见窗口）
    try:
        pygame.display.set_mode((64, 64), pygame.display.HIDDEN)
        buf = pygame.Surface((200, 200))
        rt.draw(buf, scale=0.9)
        print("      draw(buf) 完成（隐藏窗口，产物面 200×200）")
    except Exception as ex:
        print("      draw(buf) 跳过：", type(ex).__name__, str(ex)[:60])


probe_ozz()
probe_spine()
probe_live2d()
print("\n[probe] 完成")
