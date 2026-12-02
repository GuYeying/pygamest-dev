# ozz_wasm_test —— wasm 平台 ozz 运行测试（任务7）：demo 骨架 + demo Clip
# （内嵌资产——零 fetch）sampler.pose(phase) 240 帧骨骼渲染上屏 + 状态行。
# PASS 判据：状态行 ALL PASS 且画面见盒体+骨骼线摆动。
import pygame
import pygame_ozz

ok = []
fail = []


def st(name, cond):
    (ok if cond else fail).append(name)
    print("[wasm-ozz]", "PASS" if cond else "FAIL", name)


async def main():
    screen = pygame.display.set_mode((800, 600))
    screen.set_camera(pygame.render.game_camera_ortho(800, 600, 800, 600))
    skel = pygame_ozz.demo_skeleton()
    clip = pygame_ozz.demo_clip()
    sampler = clip.sampler()
    st("demo_skeleton 构造", skel is not None)
    st("关节数 > 0", skel.num_joints() > 0)
    st("动画时长 > 0", clip.duration() > 0)
    pose = sampler.pose(0.5)
    pos = skel.joint_positions_xy(pose)
    st("pose 出关节位", pos.len() > 0)
    st("joint_bounds_xy 有值", skel.joint_bounds_xy(pose) is not None)

    font = pygame.font.Font(None, 16)
    frame = 0
    while frame < 240:
        for e in pygame.event.get():
            if e.type == pygame.event.QUIT:
                return
        ratio = abs((frame % 120) - 60) / 60.0
        pose = sampler.pose(ratio)
        with screen.render() as t:
            pygame.gfxdraw.draw_batch(t, pygame.gfxdraw.gen_rect(800, 600), color=(24, 26, 34))
            pygame.gfxdraw.draw_ozz_bones(t, skel, pose, scale=150.0, cx=0.0, cy=-60.0)
            pygame.gfxdraw.draw_ozz_quads(t, skel, pose, scale=150.0, cx=0.0, cy=-60.0, size=26.0)
            status = f"wasm ozz: PASS {len(ok)} FAIL {len(fail)}"
            color = (120, 255, 120) if not fail else (255, 120, 120)
            line = font.render(status, True, color)
            pygame.gfxdraw.draw_surface(t, line, transform=pygame.math.mat4_translation(-380, 280, 0))
        pygame.display.flip()
        await pygame.tasks.yield_now()
        frame += 1
    print("[wasm-ozz] 汇总:", "ALL PASS" if not fail else f"FAIL {fail}")
