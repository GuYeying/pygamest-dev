# probe_animation_bindings —— 动画三模块（ozz / spine / live2d）绑定面自检
#
# 用途：构建完之后跑一遍，确认每个可选模块"在不在、每个方法能不能调、返回什么形状"。
# 不是玩法案例——它只打印，不开窗，几十毫秒跑完，适合塞进构建脚本/CI。
#
# 特别地，本文件把 **Rust crate 有、Python 没绑** 的接口当哨兵打印出来：
# 例如 pygame_ozz 的 joint_basis_2d()（Rust 侧 Player 有，绑定层没暴露）。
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
    p = pygame_ozz.demo_player()                      # 零资产内嵌测试资产
    print("[OK]  demo_player() ->", type(p).__name__)
    print("      num_joints() =", p.num_joints())
    print("      duration()   =", f"{p.duration():.3f}s")
    p.sample(0.25)
    print("      sample(0.25) 后：model_matrices() 长度 =", p.model_matrices().len())
    pos = p.joint_positions_xy()
    print("      joint_positions_xy()  ->", pos.len() // 2, "对（f32 Array 平铺），首项 =",
          tuple(round(v, 2) for v in pos.slice(0, 2).tolist()))
    print("      joint_bounds_xy()     =", tuple(round(v, 3) for v in p.joint_bounds_xy()))
    print("      joint_parents()[:8]   =", p.joint_parents()[:8])
    print("      joint_names()[:3]     =", p.joint_names()[:3])
    # 绑定面 vs crate 面的差集（crate: pygame_ozz/src/lib.rs 的 Player 方法）
    bound = [n for n in dir(p) if not n.startswith("_")]
    for name in ("joint_basis_2d", "demo_skeleton_bytes", "demo_animation_bytes"):
        print(f"      {name:22s} 绑定 = {name in bound or hasattr(pygame_ozz, name)}")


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
