import os
import cv2
import numpy as np

def draw_person(frame, x, y, scale=1.0, shirt_color=(40, 40, 220), pants_color=(50, 50, 50), stride_phase=0.0):
    """
    Draws an anthropomorphic walking human figure with head, torso/jacket, arms, and swinging legs.
    """
    h_torso = int(45 * scale)
    w_torso = int(24 * scale)
    r_head = int(12 * scale)
    l_leg = int(40 * scale)

    # Head
    head_center = (int(x), int(y - h_torso - r_head))
    cv2.circle(frame, head_center, r_head, (180, 190, 210), -1)
    cv2.circle(frame, head_center, r_head, (20, 20, 30), 1)

    # Torso (Jacket / Shirt)
    pt1 = (int(x - w_torso/2), int(y - h_torso))
    pt2 = (int(x + w_torso/2), int(y))
    cv2.rectangle(frame, pt1, pt2, shirt_color, -1)
    cv2.rectangle(frame, pt1, pt2, (20, 20, 30), 1)

    # Legs with walking oscillation
    leg_offset = int(14 * np.sin(stride_phase) * scale)
    # Left leg
    cv2.line(frame, (int(x - w_torso/4), int(y)), (int(x - w_torso/4 + leg_offset), int(y + l_leg)), pants_color, int(6 * scale))
    # Right leg
    cv2.line(frame, (int(x + w_torso/4), int(y)), (int(x + w_torso/4 - leg_offset), int(y + l_leg)), pants_color, int(6 * scale))

def generate_cctv_video(output_path: str, duration_sec: int = 15, fps: int = 25):
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    width, height = 640, 360
    total_frames = duration_sec * fps

    # Try mp4v or avc1
    fourcc = cv2.VideoWriter_fourcc(*'mp4v')
    out = cv2.VideoWriter(output_path, fourcc, fps, (width, height))

    # Background: CCTV parking / walkway perspective
    bg = np.zeros((height, width, 3), dtype=np.uint8)
    bg[:160, :] = [45, 40, 35]   # Dark wall / sky
    bg[160:, :] = [70, 75, 80]   # Concrete asphalt

    # Perspective road lines
    cv2.line(bg, (0, 320), (width, 320), (90, 95, 100), 2)
    cv2.line(bg, (180, 160), (120, 360), (120, 120, 120), 1)
    cv2.line(bg, (460, 160), (520, 360), (120, 120, 120), 1)

    # Walkway pillar
    cv2.rectangle(bg, (50, 120), (80, 360), (60, 60, 65), -1)
    cv2.rectangle(bg, (560, 120), (590, 360), (60, 60, 65), -1)

    for f_idx in range(total_frames):
        frame = bg.copy()
        t = f_idx / fps

        # Person 1 (Suspect in Red Jacket): walks left to right
        x1 = 90 + (f_idx / total_frames) * 440
        y1 = 260
        draw_person(frame, x1, y1, scale=1.1, shirt_color=(30, 30, 210), pants_color=(30, 30, 30), stride_phase=t * 7.0)

        # Person 2 (Pedestrian in Dark Blue): walks right to left
        x2 = 530 - (f_idx / total_frames) * 380
        y2 = 270
        draw_person(frame, x2, y2, scale=1.05, shirt_color=(190, 70, 40), pants_color=(60, 60, 60), stride_phase=t * 6.5)

        # CCTV timestamp and camera watermark
        sec_str = f"{int(t // 60):02d}:{int(t % 60):02d}:{int((t % 1)*100):02d}"
        cv2.putText(frame, f"CAM_01 [GATE_NORTH]  2026-10-26 14:15:{sec_str}  REC [●]", (16, 24), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (0, 255, 0), 1, cv2.LINE_AA)
        cv2.putText(frame, "VISIONTRACE CCTV SURVEILLANCE FEED", (16, height - 12), cv2.FONT_HERSHEY_SIMPLEX, 0.38, (180, 180, 180), 1, cv2.LINE_AA)

        out.write(frame)

    out.release()
    print(f"Sample CCTV video generated successfully: {output_path} ({total_frames} frames, {duration_sec}s)")

if __name__ == "__main__":
    generate_cctv_video("storage/videos/sample_cctv_demo.mp4", duration_sec=12, fps=25)
