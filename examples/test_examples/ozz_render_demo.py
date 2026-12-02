# ozz_render_demo —— ozz-animation-rs 采样链集成验证：playback demo
# 资产（内嵌）sampler.pose(phase) → Pose → gfxdraw.draw_ozz_bones(skel, pose)
# 骨骼线上屏（父子连线，y 同构零翻转）。ratio 呼吸摆动。300 帧自动退出。
import pygame
import pygame_ozz

async def main():
    screen = pygame.display.set_mode((800, 600))
    screen.set_camera(pygame.render.game_camera_ortho(800, 600, 800, 600))
    skel = pygame_ozz.demo_skeleton()
    clip = pygame_ozz.demo_clip()
    sampler = clip.sampler()
    print("[ozz_demo] 关节数 =", skel.num_joints())
    print("[ozz_demo] 动画时长 =", clip.duration())

    font = pygame.font.Font(None, 22)
    frame = 0
    while frame < 300:
        for e in pygame.event.get():
            if e.type == pygame.event.QUIT:
                return
        with screen.render() as t:
            pygame.gfxdraw.draw_batch(t, pygame.gfxdraw.gen_rect(800, 600), color=(24, 26, 34))
            ratio = abs((frame % 120) - 60) / 60.0
            pose = sampler.pose(ratio)
            pygame.gfxdraw.draw_ozz_bones(t, skel, pose, scale=150.0, cx=0.0, cy=-60.0)
            pygame.gfxdraw.draw_ozz_quads(t, skel, pose, scale=150.0, cx=0.0, cy=-60.0, size=26.0)
        label = font.render(f"ozz demo frame={frame} ratio={ratio:.2f}", True, (220, 220, 230))
        with screen.render() as t:
            pygame.gfxdraw.draw_surface(t, label, transform=pygame.math.mat4_translation(-380, 270, 0))
        pygame.display.flip()
        await pygame.tasks.yield_now()
        frame += 1

    print("[ozz_demo] DONE 300 帧")
