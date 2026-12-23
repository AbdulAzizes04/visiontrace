"""
Soft-Clay (Claymation) Bank Lobby Surveillance Video Generator — Cast of 5
Realistic articulated 3D matte polymer-clay characters with:
  - 5 distinct characters: Suspect (red hoodie + backpack), Visitor (teal cardigan),
    Customer 2 (mustard sweater), Bank Guard/Staff (navy uniform), Customer 3 (plum jacket, sits on bench!)
  - Smooth ease-in / ease-out acceleration & corner turning (no abrupt snaps!)
  - Planted stance foot, subtle natural knee bend, heel-to-toe ankle roll, opposite arm swing + shoulder twist
  - Breathing & idle head-scan when stopped at ATMs / teller / bench
  - Backpack, clay eyebrows, hood/collar trim, subtle matte polymer-clay texture
  - 3D depth-sorted limbs and characters + soft floor contact shadows
"""
import os
import math
import cv2
import numpy as np
from typing import List, Tuple, Dict, Any

BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
ARTIFACT_DIR = r"C:\Users\shaik\.gemini\antigravity\brain\ce0f63ee-b4ef-44f5-b151-3f3af4f6a40a"
BG_CLAY_BANK = os.path.join(ARTIFACT_DIR, "clay_bank_lobby_diorama_1797850783479.jpg")

VIDEOS_DIR = os.path.join(BASE_DIR, "sample_inputs", "videos")
SUSPECTS_DIR = os.path.join(BASE_DIR, "sample_inputs", "suspects")
os.makedirs(VIDEOS_DIR, exist_ok=True)
os.makedirs(SUSPECTS_DIR, exist_ok=True)

# Reusable subtle tactile polymer-clay micro-texture tile
_RNG = np.random.default_rng(7)
_CLAY_GRAIN = cv2.GaussianBlur(_RNG.normal(0.0, 3.2, (540, 960)).astype(np.float32), (3, 3), 0.7)


# ---------------------------------------------------------------------------
# Soft-Clay 3D Primitives (Wrap Lambertian Matte Polymer-Clay Shading)
# ---------------------------------------------------------------------------
def _blend_circle_shaded(
    canvas: np.ndarray,
    cx: float,
    cy: float,
    radius: float,
    base_rgb: Tuple[int, int, int],
    light_dir: Tuple[float, float] = (-0.55, -0.60),
):
    r = max(1.8, radius)
    h, w = canvas.shape[:2]
    x1 = max(0, int(math.floor(cx - r - 2)))
    y1 = max(0, int(math.floor(cy - r - 2)))
    x2 = min(w, int(math.ceil(cx + r + 2)))
    y2 = min(h, int(math.ceil(cy + r + 2)))
    if x2 <= x1 or y2 <= y1:
        return

    yy, xx = np.mgrid[y1:y2, x1:x2]
    nx = (xx - cx) / r
    ny = (yy - cy) / r
    d2 = nx * nx + ny * ny
    if not np.any(d2 <= 1.0):
        return

    nz = np.sqrt(np.clip(1.0 - d2, 0.0, 1.0))
    lx, ly = light_dir
    lz = math.sqrt(max(0.05, 1.0 - lx * lx - ly * ly))

    ndotl = nx * lx + ny * ly + nz * lz
    wrap = np.clip((ndotl + 0.58) / 1.58, 0.0, 1.0)
    shade = 0.44 + 0.64 * wrap
    rim = (np.clip(1.0 - nz, 0.0, 1.0) ** 3.2) * 0.14
    spec = (np.clip(ndotl, 0.0, 1.0) ** 11.0) * 0.09

    alpha = np.clip((1.0 - np.sqrt(np.clip(d2, 0.0, 4.0))) * r * 1.45, 0.0, 1.0)
    col = np.array(base_rgb[::-1], dtype=np.float32)
    shaded = col[None, None, :] * shade[:, :, None] + (255.0 * (rim + spec))[:, :, None]
    if y2 <= _CLAY_GRAIN.shape[0] and x2 <= _CLAY_GRAIN.shape[1]:
        shaded = shaded + _CLAY_GRAIN[y1:y2, x1:x2, None]
    shaded = np.clip(shaded, 0, 255)

    roi = canvas[y1:y2, x1:x2].astype(np.float32)
    canvas[y1:y2, x1:x2] = np.clip(shaded * alpha[:, :, None] + roi * (1.0 - alpha[:, :, None]), 0, 255).astype(np.uint8)


def _blend_capsule_shaded(
    canvas: np.ndarray,
    p1: Tuple[float, float],
    p2: Tuple[float, float],
    r1: float,
    r2: float,
    base_rgb: Tuple[int, int, int],
    light_dir: Tuple[float, float] = (-0.55, -0.60),
):
    x1f, y1f = p1
    x2f, y2f = p2
    rmax = max(r1, r2, 1.8)
    h, w = canvas.shape[:2]
    bx1 = max(0, int(math.floor(min(x1f, x2f) - rmax - 2)))
    by1 = max(0, int(math.floor(min(y1f, y2f) - rmax - 2)))
    bx2 = min(w, int(math.ceil(max(x1f, x2f) + rmax + 2)))
    by2 = min(h, int(math.ceil(max(y1f, y2f) + rmax + 2)))
    if bx2 <= bx1 or by2 <= by1:
        return

    yy, xx = np.mgrid[by1:by2, bx1:bx2].astype(np.float32)
    vx, vy = x2f - x1f, y2f - y1f
    seg_len2 = vx * vx + vy * vy
    if seg_len2 < 1e-4:
        _blend_circle_shaded(canvas, x1f, y1f, rmax, base_rgb, light_dir)
        return

    t = np.clip(((xx - x1f) * vx + (yy - y1f) * vy) / seg_len2, 0.0, 1.0)
    qx = x1f + t * vx
    qy = y1f + t * vy
    rad = r1 + (r2 - r1) * t
    dx = xx - qx
    dy = yy - qy
    dist = np.sqrt(dx * dx + dy * dy)
    alpha = np.clip((rad - dist) * 1.45 + 0.5, 0.0, 1.0)
    if not np.any(alpha > 0.01):
        return

    nx = np.clip(dx / np.maximum(rad, 1.0), -1.0, 1.0)
    ny = np.clip(dy / np.maximum(rad, 1.0), -1.0, 1.0)
    nz = np.sqrt(np.clip(1.0 - nx * nx - ny * ny, 0.0, 1.0))

    lx, ly = light_dir
    lz = math.sqrt(max(0.05, 1.0 - lx * lx - ly * ly))
    ndotl = nx * lx + ny * ly + nz * lz
    wrap = np.clip((ndotl + 0.58) / 1.58, 0.0, 1.0)
    shade = 0.44 + 0.64 * wrap
    rim = (np.clip(1.0 - nz, 0.0, 1.0) ** 3.2) * 0.11
    spec = (np.clip(ndotl, 0.0, 1.0) ** 12.0) * 0.07

    col = np.array(base_rgb[::-1], dtype=np.float32)
    shaded = col[None, None, :] * shade[:, :, None] + (255.0 * (rim + spec))[:, :, None]
    if by2 <= _CLAY_GRAIN.shape[0] and bx2 <= _CLAY_GRAIN.shape[1]:
        shaded = shaded + _CLAY_GRAIN[by1:by2, bx1:bx2, None]
    shaded = np.clip(shaded, 0, 255)
    roi = canvas[by1:by2, bx1:bx2].astype(np.float32)
    canvas[by1:by2, bx1:bx2] = np.clip(shaded * alpha[:, :, None] + roi * (1.0 - alpha[:, :, None]), 0, 255).astype(np.uint8)


# ---------------------------------------------------------------------------
# Articulated 3D Soft-Clay Character Renderer
# ---------------------------------------------------------------------------
def _rot_y(pt: Tuple[float, float, float], yaw: float) -> Tuple[float, float, float]:
    x, y, z = pt
    cy, sy = math.cos(yaw), math.sin(yaw)
    return (x * cy + z * sy, y, -x * sy + z * cy)


def _project_iso(pt_world: Tuple[float, float, float], origin_xy: Tuple[float, float], px_scale: float, cam_pitch_deg: float = 24.0):
    wx, wy, wz = pt_world
    cp = math.cos(math.radians(cam_pitch_deg))
    sp = math.sin(math.radians(cam_pitch_deg))
    sx = origin_xy[0] + wx * px_scale
    sy = origin_xy[1] - (wy * cp - wz * sp) * px_scale
    depth = wz * cp + wy * sp
    return (sx, sy), depth


def draw_clay_character(
    canvas: np.ndarray,
    foot_xy: Tuple[float, float],
    scale_px: float,
    yaw_rad: float,
    walk_phase: float,
    walk_amp: float,
    time_s: float,
    palette: Dict[str, Tuple[int, int, int]],
    head_turn_rad: float = 0.0,
    is_sitting: bool = False,
    has_backpack: bool = False,
    has_cap: bool = False,
    cam_pitch_deg: float = 24.0,
    height_mult: float = 1.0,
):
    amp = 0.0 if is_sitting else max(0.0, min(1.0, walk_amp))
    ph = walk_phase
    # Subtle continuous breathing chest rise even when standing still
    breath = math.sin(time_s * 2.2) * 0.011
    idle_sway = math.sin(time_s * 1.1) * 0.008 * (1.0 - amp)

    hip_y = (0.87 - (0.026 * (0.5 - 0.5 * math.cos(2.0 * ph)) * amp) - (0.28 if is_sitting else 0.0)) * height_mult
    torso_lean = 0.06 * amp
    torso_sway = 0.018 * math.sin(ph) * amp + idle_sway
    shoulder_twist = 0.14 * math.sin(ph) * amp

    def leg_joints(side: float, phase_offset: float):
        p = ph + phase_offset
        if is_sitting:
            hip = (side * 0.10, hip_y, 0.0)
            knee = (side * 0.115, hip_y - 0.03, 0.35 * height_mult)
            ankle = (side * 0.115, 0.08, 0.39 * height_mult)
            toe = (side * 0.115, 0.055, 0.54 * height_mult)
            return hip, knee, ankle, toe

        hip_x = side * 0.10
        hip = (hip_x, hip_y, 0.0)
        swing = math.sin(p) * amp
        lift = max(0.0, math.cos(p)) * amp
        foot_z = swing * 0.27 * height_mult
        foot_y = 0.06 + (lift ** 1.35) * 0.080 * height_mult

        thigh, shin = 0.43 * height_mult, 0.42 * height_mult
        dz = foot_z - hip[2]
        dy = foot_y - hip[1]
        d = max(0.28 * height_mult, min(thigh + shin - 0.008, math.sqrt(dz * dz + dy * dy)))
        base_ang = math.atan2(dz, -dy)
        cos_a = max(-1.0, min(1.0, (thigh * thigh + d * d - shin * shin) / (2 * thigh * d)))
        thigh_ang = base_ang + math.acos(cos_a)
        knee = (hip_x * 1.02, hip[1] - math.cos(thigh_ang) * thigh, hip[2] + math.sin(thigh_ang) * thigh)
        ankle = (hip_x, foot_y, foot_z)
        # Heel-strike (toe up) on front swing, toe-off (heel up) on back push
        toe_pitch = -0.18 * math.sin(p) * amp
        toe = (hip_x, max(0.042, foot_y + math.sin(toe_pitch) * 0.14), foot_z + math.cos(toe_pitch) * 0.14)
        return hip, knee, ankle, toe

    def arm_joints(side: float, phase_offset: float):
        p = ph + phase_offset
        sh_x = side * 0.205
        sh_z = -side * math.sin(shoulder_twist) * 0.085 + torso_lean * 0.5
        sh_y = hip_y + (0.44 + breath) * height_mult
        shoulder = (sh_x + torso_sway, sh_y, sh_z)

        if is_sitting:
            elbow = (sh_x * 1.12, sh_y - 0.22 * height_mult, 0.13)
            hand = (sh_x * 0.88, sh_y - 0.24 * height_mult, 0.33)
            return shoulder, elbow, hand

        swing = math.sin(p) * amp
        upper_ang = swing * 0.52
        elbow_bend = 0.22 + max(0.0, swing) * 0.35 + (1.0 - amp) * 0.08 * math.sin(time_s * 1.6 + side)
        u_len, l_len = 0.28 * height_mult, 0.26 * height_mult
        elbow = (sh_x * 1.08 + torso_sway, sh_y - math.cos(upper_ang) * u_len, sh_z + math.sin(upper_ang) * u_len)
        fore_ang = upper_ang + elbow_bend
        hand = (sh_x * 1.06 + torso_sway, elbow[1] - math.cos(fore_ang) * l_len, elbow[2] + math.sin(fore_ang) * l_len)
        return shoulder, elbow, hand

    l_hip, l_knee, l_ankle, l_toe = leg_joints(-1.0, 0.0)
    r_hip, r_knee, r_ankle, r_toe = leg_joints(+1.0, math.pi)
    l_sh, l_el, l_hd = arm_joints(-1.0, math.pi)
    r_sh, r_el, r_hd = arm_joints(+1.0, 0.0)

    pelvis = (0.0, hip_y, 0.0)
    chest = (torso_sway, hip_y + (0.42 + breath) * height_mult, torso_lean)
    neck = (torso_sway, hip_y + (0.55 + breath) * height_mult, torso_lean * 0.6)
    head_c = (torso_sway, hip_y + (0.71 + breath) * height_mult, torso_lean * 0.45)

    def to_screen(local_pt):
        return _project_iso(_rot_y(local_pt, yaw_rad), foot_xy, scale_px, cam_pitch_deg=cam_pitch_deg)

    # Soft grounded contact shadows directly beneath BOTH actual feet
    sh_mask = np.zeros(canvas.shape[:2], dtype=np.float32)
    for ank_pt in (l_ankle, r_ankle):
        sp, _ = _project_iso(_rot_y((ank_pt[0], 0.0, ank_pt[2]), yaw_rad), foot_xy, scale_px, cam_pitch_deg=cam_pitch_deg)
        lift_fade = max(0.38, 1.0 - max(0.0, ank_pt[1] - 0.06) * 4.5)
        tmp = np.zeros(canvas.shape[:2], dtype=np.float32)
        cv2.ellipse(tmp, (int(sp[0]), int(sp[1])), (max(6, int(0.16 * scale_px)), max(3, int(0.06 * scale_px))), 0, 0, 360, 0.30 * lift_fade, -1, cv2.LINE_AA)
        sh_mask = np.maximum(sh_mask, tmp)
    # Soft directional warm-room cast shadow toward lower-right
    ao_tmp = np.zeros(canvas.shape[:2], dtype=np.float32)
    cv2.ellipse(ao_tmp, (int(foot_xy[0] + 0.09 * scale_px), int(foot_xy[1] + 0.02 * scale_px)), (max(10, int(0.28 * scale_px)), max(4, int(0.10 * scale_px))), 0, 0, 360, 0.14, -1, cv2.LINE_AA)
    sh_mask = np.maximum(sh_mask, ao_tmp)
    sh_mask = cv2.GaussianBlur(sh_mask, (11, 7), 2.5)
    canvas[:] = np.clip(canvas.astype(np.float32) * (1.0 - sh_mask[:, :, None]), 0, 255).astype(np.uint8)

    prims: List[Tuple[float, Any]] = []

    def add_cap(pa, pb, ra, rb, col, bias=0.0):
        sa, da = to_screen(pa)
        sb, db = to_screen(pb)
        prims.append(((da + db) * 0.5 + bias, ("cap", sa, sb, ra * scale_px, rb * scale_px, col)))

    def add_sph(pa, r, col, bias=0.0):
        sa, da = to_screen(pa)
        prims.append((da + bias, ("sph", sa, r * scale_px, col)))

    hoodie = palette["hoodie"]
    pants = palette["pants"]
    shoes = palette["shoes"]
    skin = palette["skin"]
    hair = palette["hair"]
    accent = palette.get("accent", hoodie)

    # Legs & Sneakers (stay behind hoodie hem cleanly)
    for (hp, kn, ak, to) in ((l_hip, l_knee, l_ankle, l_toe), (r_hip, r_knee, r_ankle, r_toe)):
        add_cap(hp, kn, 0.094, 0.078, pants, bias=0.06)
        add_cap(kn, ak, 0.076, 0.063, pants, bias=0.05)
        add_cap(ak, to, 0.062, 0.056, shoes, bias=0.03)

    # Torso (hoodie + collar trim + optional backpack!)
    add_cap(pelvis, chest, 0.172, 0.194, hoodie, bias=-0.02)
    add_sph((0.0, hip_y - 0.02, 0.0), 0.156, pants, bias=0.07)
    add_sph((torso_sway, hip_y + (0.48 + breath) * height_mult, torso_lean - 0.05), 0.112, accent, bias=0.03)

    if has_backpack:
        bp_col = palette.get("bag", (54, 48, 44))
        add_cap(
            (torso_sway, hip_y + 0.13 * height_mult, torso_lean - 0.175),
            (torso_sway, hip_y + 0.39 * height_mult, torso_lean - 0.165),
            0.135, 0.125, bp_col, bias=0.02
        )

    # Arms & Hands
    for (sh, el, hd) in ((l_sh, l_el, l_hd), (r_sh, r_el, r_hd)):
        add_cap(sh, el, 0.066, 0.057, hoodie)
        add_cap(el, hd, 0.055, 0.047, hoodie)
        add_sph(hd, 0.048, skin)

    # Neck & Head (collar sits cleanly in front of neck base!)
    add_cap(chest, neck, 0.064, 0.058, skin, bias=0.01)
    add_sph(head_c, 0.154, skin, bias=-0.04)

    head_yaw = yaw_rad + head_turn_rad

    def head_pt(offset):
        ox, oy, oz = offset
        cy, sy = math.cos(head_turn_rad), math.sin(head_turn_rad)
        return (head_c[0] + ox * cy + oz * sy, head_c[1] + oy, head_c[2] - ox * sy + oz * cy)

    # Hair dome or Guard cap
    if has_cap:
        cap_col = (36, 46, 70)
        add_sph(head_pt((0.0, 0.072, -0.01)), 0.156, cap_col, bias=0.0)
        add_cap(head_pt((-0.07, 0.05, 0.12)), head_pt((0.07, 0.05, 0.12)), 0.042, 0.042, (24, 30, 48), bias=-0.05)
    else:
        add_sph(head_pt((0.0, 0.062, -0.025)), 0.152, hair, bias=0.01)
        add_sph(head_pt((0.0, 0.005, -0.070)), 0.132, hair, bias=0.05)

    # Clay facial features when facing camera-side
    fwd_w = _rot_y((0.0, 0.0, 1.0), head_yaw)
    if fwd_w[2] < 0.35:
        eye_col = (36, 32, 32)
        add_sph(head_pt((-0.052, 0.015, 0.136)), 0.019, eye_col, bias=-0.05)
        add_sph(head_pt((+0.052, 0.015, 0.136)), 0.019, eye_col, bias=-0.05)
        add_cap(head_pt((-0.072, 0.052, 0.132)), head_pt((-0.032, 0.055, 0.138)), 0.010, 0.010, hair, bias=-0.05)
        add_cap(head_pt((+0.032, 0.055, 0.138)), head_pt((+0.072, 0.052, 0.132)), 0.010, 0.010, hair, bias=-0.05)
        add_sph(head_pt((0.0, -0.018, 0.152)), 0.023, skin, bias=-0.05)

    prims.sort(key=lambda item: item[0], reverse=True)
    for _, cmd in prims:
        if cmd[0] == "cap":
            _, sa, sb, ra, rb, col = cmd
            _blend_capsule_shaded(canvas, sa, sb, ra, rb, col)
        else:
            _, sa, r, col = cmd
            _blend_circle_shaded(canvas, sa[0], sa[1], r, col)


def _lerp_angle(a: float, b: float, t: float) -> float:
    diff = (b - a + math.pi) % (2.0 * math.pi) - math.pi
    return a + diff * t


def _ease_in_out(u: float) -> float:
    return u * u * (3.0 - 2.0 * u)


def _sample_route(waypoints: List[Dict[str, Any]], t: float):
    if t <= waypoints[0]["t"]:
        w = waypoints[0]
        return w["x"], w["y"], 0.0, w.get("yaw", math.pi * 0.5), w.get("head", 0.0), bool(w.get("sit", False))
    if t >= waypoints[-1]["t"]:
        w = waypoints[-1]
        return w["x"], w["y"], 0.0, w.get("yaw", math.pi * 0.5), w.get("head", 0.0), bool(w.get("sit", False))

    for i in range(len(waypoints) - 1):
        a, b = waypoints[i], waypoints[i + 1]
        if a["t"] <= t <= b["t"]:
            dt = max(1e-5, b["t"] - a["t"])
            raw_u = (t - a["t"]) / dt
            dx = b["x"] - a["x"]
            dy = b["y"] - a["y"]
            dist = math.sqrt(dx * dx + dy * dy)
            is_move = dist > 0.015
            # Smooth ease-in/out when starting or stopping next to a pause
            prev_paused = (i == 0) or (math.hypot(a["x"] - waypoints[i - 1]["x"], a["y"] - waypoints[i - 1]["y"]) <= 0.015)
            next_paused = (i + 2 >= len(waypoints)) or (math.hypot(waypoints[i + 2]["x"] - b["x"], waypoints[i + 2]["y"] - b["y"]) <= 0.015)
            if is_move and (prev_paused or next_paused):
                u = _ease_in_out(raw_u)
                deriv = 6.0 * raw_u * (1.0 - raw_u)
                speed = (dist / dt) * deriv
            else:
                u = raw_u
                speed = dist / dt
            x = a["x"] + dx * u
            y = a["y"] + dy * u
            yaw = math.atan2(dx, -dy) if is_move else a.get("yaw", b.get("yaw", math.pi))
            head = a.get("head", 0.0) + (b.get("head", 0.0) - a.get("head", 0.0)) * _ease_in_out(raw_u)
            return x, y, speed, yaw, head, bool(a.get("sit", False) and b.get("sit", False))
    w = waypoints[-1]
    return w["x"], w["y"], 0.0, w.get("yaw", math.pi * 0.5), 0.0, False


def _add_clay_hud(frame: np.ndarray, t: float):
    h, w = frame.shape[:2]
    cv2.rectangle(frame, (0, 0), (w, 30), (24, 20, 18), -1)
    cv2.circle(frame, (16, 15), 5, (60, 60, 235) if (int(t * 2) % 2 == 0) else (45, 40, 110), -1)
    cv2.putText(frame, "REC  CAM-BANK-CLAY-01 [LOBBY OVERVIEW]", (28, 20), cv2.FONT_HERSHEY_SIMPLEX, 0.49, (245, 240, 232), 1, cv2.LINE_AA)
    mm, ss = int(t // 60), int(t % 60)
    cv2.putText(frame, f"2026-12-21  14:{mm:02d}:{ss:02d}", (w - 205, 20), cv2.FONT_HERSHEY_SIMPLEX, 0.49, (34, 211, 238), 1, cv2.LINE_AA)


def main():
    W, H, FPS = 960, 540, 20
    DURATION = 30.0
    bg = cv2.resize(cv2.imread(BG_CLAY_BANK), (W, H), interpolation=cv2.INTER_AREA)

    # 5 Distinct Soft-Clay Characters
    cast = [
        {
            "name": "Suspect",
            "t_in": 0.2, "t_out": 29.6,
            "palette": {
                "hoodie": (198, 70, 56), "accent": (172, 54, 42), "bag": (58, 52, 46),
                "pants": (58, 76, 108), "shoes": (232, 224, 212),
                "skin": (232, 188, 158), "hair": (58, 44, 36),
            },
            "has_backpack": True, "has_cap": False, "height_mult": 1.03,
            "route": [
                {"t": 0.0,  "x": 0.14, "y": 0.67, "yaw": math.pi * 0.55},
                {"t": 3.8,  "x": 0.35, "y": 0.57, "yaw": 0.05},
                {"t": 5.5,  "x": 0.35, "y": 0.57, "yaw": -0.15, "head": -0.35},
                {"t": 6.8,  "x": 0.44, "y": 0.54, "yaw": 0.0},
                {"t": 8.0,  "x": 0.44, "y": 0.54, "yaw": 0.12, "head": 0.28},
                {"t": 11.4, "x": 0.55, "y": 0.56, "yaw": math.pi * 0.25},
                {"t": 13.8, "x": 0.70, "y": 0.61, "yaw": 0.0},
                {"t": 15.5, "x": 0.70, "y": 0.61, "yaw": -0.15, "head": -0.25},
                {"t": 19.0, "x": 0.38, "y": 0.74, "yaw": math.pi * 1.15},
                {"t": 22.0, "x": 0.56, "y": 0.77, "yaw": math.pi * 0.50},
                {"t": 23.8, "x": 0.56, "y": 0.77, "yaw": math.pi * 0.65, "head": 0.32},
                {"t": 26.5, "x": 0.58, "y": 0.62, "yaw": math.pi * 0.20},   # Walks around bench on open tiles!
                {"t": 29.8, "x": 0.90, "y": 0.57, "yaw": math.pi * 0.45},   # Straight to green EXIT door!
            ],
        },
        {
            "name": "Visitor",
            "t_in": 0.5, "t_out": 29.6,
            "palette": {
                "hoodie": (74, 148, 134), "accent": (58, 126, 114),
                "pants": (86, 78, 72), "shoes": (222, 214, 200),
                "skin": (224, 178, 148), "hair": (46, 36, 32),
            },
            "has_backpack": False, "has_cap": False, "height_mult": 0.96,
            "route": [
                {"t": 0.0,  "x": 0.89, "y": 0.60, "yaw": -math.pi * 0.55},
                {"t": 5.2,  "x": 0.60, "y": 0.60, "yaw": -math.pi * 0.40},
                {"t": 11.0, "x": 0.60, "y": 0.60, "yaw": 0.0, "head": -0.25},
                {"t": 16.5, "x": 0.62, "y": 0.73, "yaw": math.pi * 0.85},
                {"t": 24.5, "x": 0.62, "y": 0.73, "yaw": math.pi * 1.25, "head": -0.30},
                {"t": 29.8, "x": 0.16, "y": 0.67, "yaw": -math.pi * 0.50},
            ],
        },
        {
            "name": "Customer_Mustard",
            "t_in": 3.0, "t_out": 25.5,
            "palette": {
                "hoodie": (212, 166, 62), "accent": (184, 138, 46),
                "pants": (66, 64, 66), "shoes": (218, 214, 208),
                "skin": (210, 162, 128), "hair": (38, 30, 26),
            },
            "has_backpack": False, "has_cap": False, "height_mult": 0.99,
            "route": [
                {"t": 2.8,  "x": 0.13, "y": 0.70, "yaw": math.pi * 0.50},
                {"t": 8.0,  "x": 0.44, "y": 0.59, "yaw": 0.0},
                {"t": 13.5, "x": 0.44, "y": 0.59, "yaw": -0.10, "head": -0.25},
                {"t": 19.0, "x": 0.30, "y": 0.83, "yaw": math.pi * 0.90},
                {"t": 25.5, "x": 0.78, "y": 0.87, "yaw": math.pi * 0.45},
            ],
        },
        {
            "name": "Bank_Guard",
            "t_in": 0.0, "t_out": 30.0,
            "palette": {
                "hoodie": (48, 66, 98), "accent": (38, 52, 78),
                "pants": (36, 40, 48), "shoes": (42, 40, 40),
                "skin": (228, 184, 152), "hair": (68, 54, 44),
            },
            "has_backpack": False, "has_cap": True, "height_mult": 1.06,
            "route": [
                {"t": 0.0,  "x": 0.84, "y": 0.56, "yaw": math.pi * 1.15},   # Clear of bench & teller!
                {"t": 6.5,  "x": 0.84, "y": 0.56, "yaw": math.pi * 1.05, "head": -0.45},
                {"t": 12.0, "x": 0.49, "y": 0.60, "yaw": -math.pi * 0.55},
                {"t": 17.0, "x": 0.49, "y": 0.60, "yaw": math.pi * 0.85, "head": 0.40},
                {"t": 24.0, "x": 0.84, "y": 0.56, "yaw": math.pi * 0.55},
                {"t": 30.0, "x": 0.84, "y": 0.56, "yaw": math.pi * 1.15, "head": -0.35},
            ],
        },
        {
            "name": "Customer_Plum",
            "t_in": 12.0, "t_out": 30.0,
            "palette": {
                "hoodie": (128, 86, 138), "accent": (104, 68, 114),
                "pants": (58, 64, 80), "shoes": (226, 218, 210),
                "skin": (236, 194, 166), "hair": (76, 48, 36),
            },
            "has_backpack": False, "has_cap": False, "height_mult": 0.94,
            "route": [
                {"t": 11.8, "x": 0.14, "y": 0.69, "yaw": math.pi * 0.52},
                {"t": 17.5, "x": 0.66, "y": 0.82, "yaw": math.pi * 0.45},
                {"t": 19.0, "x": 0.72, "y": 0.81, "yaw": math.pi * 0.75, "sit": True},
                {"t": 24.5, "x": 0.72, "y": 0.81, "yaw": math.pi * 0.75, "sit": True, "head": -0.25},
                {"t": 26.2, "x": 0.59, "y": 0.75, "yaw": -math.pi * 0.45},  # Steps off bench cleanly to open floor!
                {"t": 27.6, "x": 0.59, "y": 0.63, "yaw": math.pi * 0.10},
                {"t": 29.8, "x": 0.90, "y": 0.58, "yaw": math.pi * 0.48},
            ],
        },
    ]

    # Per-character animation state
    states = [{"phase": 0.0, "yaw": c["route"][0].get("yaw", math.pi * 0.5), "amp": 0.0} for c in cast]

    out_video = os.path.join(VIDEOS_DIR, "clay_bank_suspect_walk.mp4")
    wr = None
    used_codec = ""
    for codec in ("avc1", "mp4v"):
        cand = cv2.VideoWriter(out_video, cv2.VideoWriter_fourcc(*codec), FPS, (W, H))
        if cand.isOpened():
            wr = cand
            used_codec = codec
            break
        cand.release()
    if wr is None:
        raise RuntimeError("Could not open VideoWriter")

    total_frames = int(DURATION * FPS)
    dt = 1.0 / FPS
    strip_frames = []

    for fi in range(total_frames):
        t = fi / float(FPS)
        frame = bg.copy()
        draw_list = []

        for ci, c in enumerate(cast):
            st = states[ci]
            x, y, spd, tyaw, head, sit = _sample_route(c["route"], t)
            moving = (spd > 0.007) and not sit
            st["amp"] += ((1.0 if moving else 0.0) - st["amp"]) * 0.20
            if moving:
                st["phase"] += (spd * 62.0) * dt
            st["yaw"] = _lerp_angle(st["yaw"], tyaw, 0.14)

            if c["t_in"] <= t <= c["t_out"]:
                depth_scale = (74.0 + (y - 0.45) * 96.0)
                draw_list.append((y, x * W, y * H, depth_scale, st["yaw"], st["phase"], st["amp"], c, head, sit))

        # Back-to-front depth sorting across all 5 characters
        draw_list.sort(key=lambda item: item[0])
        for (_, fx, fy, sc, yw, ph, am, c, hd, sit) in draw_list:
            draw_clay_character(
                frame, (fx, fy), sc, yw, ph, am, t,
                c["palette"], head_turn_rad=hd, is_sitting=sit,
                has_backpack=c["has_backpack"], has_cap=c["has_cap"],
                height_mult=c["height_mult"],
            )

        _add_clay_hud(frame, t)
        wr.write(frame)

        if fi == int(21.0 * FPS):
            cv2.imwrite(os.path.join(VIDEOS_DIR, "preview_clay_bank_suspect_walk.mp4.jpg"), frame)
        if fi in (int(4.0 * FPS), int(12.0 * FPS), int(21.0 * FPS), int(27.5 * FPS)):
            strip_frames.append(cv2.resize(frame, (480, 270)))

    wr.release()

    if len(strip_frames) == 4:
        sheet = np.vstack([np.hstack([strip_frames[0], strip_frames[1]]), np.hstack([strip_frames[2], strip_frames[3]])])
        cv2.imwrite(os.path.join(VIDEOS_DIR, "_verify_clay_walk_strip.jpg"), sheet)

    # Clean straight-on soft-clay suspect portrait (head well below title, clean collar!)
    portrait = np.full((380, 300, 3), (232, 224, 212), dtype=np.uint8)
    draw_clay_character(
        portrait, (150, 465), 225.0, math.pi, 0.0, 0.0, 0.0,
        cast[0]["palette"], head_turn_rad=0.0, is_sitting=False,
        has_backpack=False, has_cap=False, cam_pitch_deg=0.0, height_mult=1.0
    )
    cv2.putText(portrait, "CLAY SUSPECT REF", (66, 26), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (72, 60, 52), 1, cv2.LINE_AA)
    cv2.imwrite(os.path.join(SUSPECTS_DIR, "clay_bank_suspect_probe.jpg"), portrait)

    print(f"Created 5-character {out_video} ({used_codec}, {os.path.getsize(out_video)/1024/1024:.2f} MB)")


if __name__ == "__main__":
    main()
