import os
import cv2
import numpy as np

def draw_person_figure(frame, x, y, scale=1.0, shirt_color=(40, 40, 220), pants_color=(50, 50, 50), stride_phase=0.0):
    """
    Renders an anthropomorphic human figure with realistic CCTV scale,
    head with hair, torso with jacket/shirt, and sinusoidal leg movement for gait cadence.
    """
    h_torso = int(46 * scale)
    w_torso = int(24 * scale)
    r_head = int(12 * scale)
    l_leg = int(42 * scale)

    # Head & face tone
    head_center = (int(x), int(y - h_torso - r_head))
    cv2.circle(frame, head_center, r_head, (185, 195, 215), -1)
    # Hair / cap
    cv2.ellipse(frame, head_center, (r_head, int(r_head * 0.7)), 0, 180, 360, (30, 30, 40), -1)
    cv2.circle(frame, head_center, r_head, (20, 20, 30), 1)

    # Torso (Jacket / Shirt)
    pt1 = (int(x - w_torso / 2), int(y - h_torso))
    pt2 = (int(x + w_torso / 2), int(y))
    cv2.rectangle(frame, pt1, pt2, shirt_color, -1)
    cv2.rectangle(frame, pt1, pt2, (20, 20, 30), 1)

    # Collar / Zipper line
    cv2.line(frame, (int(x), int(y - h_torso)), (int(x), int(y)), (20, 20, 30), 1)

    # Arms
    arm_swing = int(12 * np.sin(stride_phase) * scale)
    cv2.line(frame, (int(x - w_torso / 2), int(y - h_torso + 6)), (int(x - w_torso / 2 - arm_swing), int(y - 10)), shirt_color, int(4 * scale))
    cv2.line(frame, (int(x + w_torso / 2), int(y - h_torso + 6)), (int(x + w_torso / 2 + arm_swing), int(y - 10)), shirt_color, int(4 * scale))

    # Legs with walking oscillation
    leg_offset = int(14 * np.sin(stride_phase) * scale)
    # Left leg
    cv2.line(frame, (int(x - w_torso / 4), int(y)), (int(x - w_torso / 4 + leg_offset), int(y + l_leg)), pants_color, int(6 * scale))
    # Right leg
    cv2.line(frame, (int(x + w_torso / 4), int(y)), (int(x + w_torso / 4 - leg_offset), int(y + l_leg)), pants_color, int(6 * scale))

def generate_daylight_cctv(output_path: str, duration_sec: int = 12, fps: int = 25):
    """Generates standard daylight CCTV surveillance footage with 2 crossing subjects."""
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    width, height = 640, 360
    total_frames = duration_sec * fps
    fourcc = cv2.VideoWriter_fourcc(*'mp4v')
    out = cv2.VideoWriter(output_path, fourcc, fps, (width, height))

    bg = np.zeros((height, width, 3), dtype=np.uint8)
    bg[:150, :] = [60, 55, 50]    # Wall / sky
    bg[150:, :] = [80, 85, 90]    # Asphalt concrete ground

    # Pavement and security gate markers
    cv2.line(bg, (0, 310), (width, 310), (105, 110, 115), 2)
    cv2.line(bg, (180, 150), (120, 360), (130, 130, 130), 1)
    cv2.line(bg, (460, 150), (520, 360), (130, 130, 130), 1)
    # Security gate posts
    cv2.rectangle(bg, (60, 110), (85, 360), (70, 70, 75), -1)
    cv2.rectangle(bg, (550, 110), (575, 360), (70, 70, 75), -1)

    for f_idx in range(total_frames):
        frame = bg.copy()
        t = f_idx / fps

        # Person 1 (Suspect in Red Jacket): walks left to right
        x1 = 90 + (f_idx / total_frames) * 440
        y1 = 260
        draw_person_figure(frame, x1, y1, scale=1.1, shirt_color=(30, 30, 210), pants_color=(30, 30, 30), stride_phase=t * 7.0)

        # Person 2 (Pedestrian in Dark Blue): walks right to left
        x2 = 530 - (f_idx / total_frames) * 390
        y2 = 270
        draw_person_figure(frame, x2, y2, scale=1.05, shirt_color=(190, 70, 40), pants_color=(60, 60, 60), stride_phase=t * 6.5)

        # CCTV timestamp and camera watermark
        sec_str = f"{int(t // 60):02d}:{int(t % 60):02d}:{int((t % 1)*100):02d}"
        cv2.putText(frame, f"CAM_01 [GATE_NORTH]  2026-10-26 14:15:{sec_str}  REC [●]", (16, 24), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (0, 255, 0), 1, cv2.LINE_AA)
        cv2.putText(frame, "VISIONTRACE FORENSIC CCTV FEED #1", (16, height - 12), cv2.FONT_HERSHEY_SIMPLEX, 0.38, (180, 180, 180), 1, cv2.LINE_AA)

        out.write(frame)

    out.release()
    print(f"Generated daylight CCTV video: {output_path}")

def generate_night_cctv(output_path: str, duration_sec: int = 10, fps: int = 25):
    """Generates low-light night CCTV footage designed to demonstrate CLAHE enhancement."""
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    width, height = 640, 360
    total_frames = duration_sec * fps
    fourcc = cv2.VideoWriter_fourcc(*'mp4v')
    out = cv2.VideoWriter(output_path, fourcc, fps, (width, height))

    # Base low-light night frame (low intensity)
    base_night = np.full((height, width, 3), 18, dtype=np.uint8)
    base_night[:160, :] = 12

    # Street lamp cone of dim illumination in the center
    center_x = 320
    for radius in range(160, 0, -20):
        intensity = int(15 + (160 - radius) * 0.25)
        cv2.circle(base_night, (center_x, 260), radius, (intensity, intensity + 3, intensity + 5), -1)

    for f_idx in range(total_frames):
        frame = base_night.copy()
        t = f_idx / fps

        # Subject in light grey jacket walking past the lamp
        x = 100 + (f_idx / total_frames) * 440
        y = 265
        # Modulate brightness based on proximity to lamp
        dist = abs(x - center_x)
        illum_boost = max(0, int(40 - dist * 0.15))
        shirt_val = min(220, 120 + illum_boost)
        draw_person_figure(
            frame, x, y, scale=1.05,
            shirt_color=(shirt_val, shirt_val, shirt_val),
            pants_color=(shirt_val // 2, shirt_val // 2, shirt_val // 2),
            stride_phase=t * 6.8
        )

        # Subtle CCTV sensor noise
        noise = np.random.randint(-4, 5, (height, width, 3), dtype=np.int16)
        noisy_frame = np.clip(frame.astype(np.int16) + noise, 0, 255).astype(np.uint8)

        # Night CCTV OSD
        sec_str = f"{int(t // 60):02d}:{int(t % 60):02d}:{int((t % 1)*100):02d}"
        cv2.putText(noisy_frame, f"CAM_04 [NIGHT_PERIMETER]  2026-10-26 23:42:{sec_str}  LOW_LUX [●]", (16, 24), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (0, 230, 255), 1, cv2.LINE_AA)
        cv2.putText(noisy_frame, "VISIONTRACE NIGHT SURVEILLANCE FEED", (16, height - 12), cv2.FONT_HERSHEY_SIMPLEX, 0.38, (120, 120, 120), 1, cv2.LINE_AA)

        out.write(noisy_frame)

    out.release()
    print(f"Generated night CCTV video: {output_path}")

def generate_running_cctv(output_path: str, duration_sec: int = 8, fps: int = 25):
    """Generates rapid movement/running subject footage triggering high velocity activity events."""
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    width, height = 640, 360
    total_frames = duration_sec * fps
    fourcc = cv2.VideoWriter_fourcc(*'mp4v')
    out = cv2.VideoWriter(output_path, fourcc, fps, (width, height))

    bg = np.zeros((height, width, 3), dtype=np.uint8)
    bg[:140, :] = [50, 48, 45]
    bg[140:, :] = [75, 80, 85]
    cv2.line(bg, (0, 300), (width, 300), (95, 100, 105), 2)

    for f_idx in range(total_frames):
        frame = bg.copy()
        t = f_idx / fps

        # Subject sprinting across (rapid displacement & fast stride frequency)
        x = 60 + (f_idx / total_frames) * 520
        y = 250
        draw_person_figure(
            frame, x, y, scale=1.1,
            shirt_color=(40, 40, 220), # red jacket
            pants_color=(25, 25, 25), # dark trousers
            stride_phase=t * 14.0 # High cadence (~170 spm)
        )

        sec_str = f"{int(t // 60):02d}:{int(t % 60):02d}:{int((t % 1)*100):02d}"
        cv2.putText(frame, f"CAM_02 [EMERGENCY_CORRIDOR]  2026-10-26 15:30:{sec_str}  REC [●]", (16, 24), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (0, 255, 0), 1, cv2.LINE_AA)
        cv2.putText(frame, "VISIONTRACE RAPID TRANSIT SURVEILLANCE", (16, height - 12), cv2.FONT_HERSHEY_SIMPLEX, 0.38, (180, 180, 180), 1, cv2.LINE_AA)

        out.write(frame)

    out.release()
    print(f"Generated running CCTV video: {output_path}")

def generate_suspect_photos(output_dir: str):
    """Generates standard reference probe photographs for suspect search."""
    os.makedirs(output_dir, exist_ok=True)

    # 1. Suspect in Red Jacket (Matches Person 1 in daylight & running video)
    img_red = np.full((280, 180, 3), 235, dtype=np.uint8)
    # Background subtle studio gradient
    for r in range(280):
        img_red[r, :] = [230 - r // 8, 235 - r // 8, 240 - r // 8]
    draw_person_figure(img_red, 90, 210, scale=1.9, shirt_color=(30, 30, 210), pants_color=(30, 30, 30), stride_phase=0.0)
    p1_path = os.path.join(output_dir, "suspect_red_jacket_frontal.jpg")
    cv2.imwrite(p1_path, img_red, [int(cv2.IMWRITE_JPEG_QUALITY), 95])

    # 2. Suspect in Blue Jacket (Matches Person 2 in daylight video)
    img_blue = np.full((280, 180, 3), 235, dtype=np.uint8)
    for r in range(280):
        img_blue[r, :] = [235 - r // 8, 235 - r // 8, 235 - r // 8]
    draw_person_figure(img_blue, 90, 210, scale=1.9, shirt_color=(190, 70, 40), pants_color=(60, 60, 60), stride_phase=0.0)
    p2_path = os.path.join(output_dir, "suspect_blue_jacket_frontal.jpg")
    cv2.imwrite(p2_path, img_blue, [int(cv2.IMWRITE_JPEG_QUALITY), 95])

    # 3. Innocent Bystander (Green windbreaker, beige pants - negative control)
    img_green = np.full((280, 180, 3), 235, dtype=np.uint8)
    for r in range(280):
        img_green[r, :] = [240 - r // 8, 235 - r // 8, 230 - r // 8]
    draw_person_figure(img_green, 90, 210, scale=1.9, shirt_color=(40, 160, 40), pants_color=(120, 160, 180), stride_phase=0.0)
    p3_path = os.path.join(output_dir, "innocent_bystander_green_attire.jpg")
    cv2.imwrite(p3_path, img_green, [int(cv2.IMWRITE_JPEG_QUALITY), 95])

    print(f"Generated suspect probe photos in: {output_dir}")

if __name__ == "__main__":
    videos_dir = "sample_inputs/videos"
    photos_dir = "sample_inputs/suspect_photos"

    generate_daylight_cctv(os.path.join(videos_dir, "cctv_perimeter_daylight.mp4"), duration_sec=12, fps=25)
    generate_night_cctv(os.path.join(videos_dir, "cctv_night_lowlight.mp4"), duration_sec=10, fps=25)
    generate_running_cctv(os.path.join(videos_dir, "cctv_rapid_movement.mp4"), duration_sec=8, fps=25)
    generate_suspect_photos(photos_dir)
    print("All workspace sample inputs generated successfully.")
