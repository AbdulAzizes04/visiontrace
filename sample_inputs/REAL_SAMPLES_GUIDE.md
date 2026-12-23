# Real-Person Walking Sample Inputs — Guide

All synthetic cutout videos were replaced with **authentic, real-world public computer-vision walking footage** so every leg stride, arm swing, interaction, occlusion, and face is 100% real:

| Video File | Specs | Best Used For |
|---|---|---|
| `sample_inputs/videos/real_pedestrian_walkway_cctv.mp4` | `768×576`, `10 FPS`, `79.5s` (25 real tracks) | Multi-person **ByteTrack**, **movement paths**, **heatmaps**, **zone dwell time**, **interactions**, **time-window chatbot** (`00:00–00:30`), and **automatic no-photo clustering**. |
| `sample_inputs/videos/real_lobby_walking_cctv.mp4` | `768×432`, `12 FPS`, `49.7s` (3 real tracks) | Indoor **lobby surveillance**, **side-by-side walking / meeting detection**, **anime/cel-cartoon anonymization**. |
| `sample_inputs/videos/real_face_gait_walking.mp4` | `768×432`, `12 FPS`, `61.0s` (3 real tracks) | **Multi-modal fusion** (`real_suspect_probe.jpg` + `real_gait_ref.mp4` → face + body + gait + height) and **face-anonymized anime view**. |
| `sample_inputs/videos/real_outdoor_walking_cctv.mp4` | `768×432`, `12 FPS`, `53.9s` | Outdoor pedestrian detection & tracking. |
| `sample_inputs/videos/cctv_house_robbery_investigation.mp4` | `854×480`, `25 FPS`, `18.8s` | Existing Case 3 (robbery demo + 3 mugshots). |

## Matching Suspect Probe & Gait Reference
- `sample_inputs/suspects/real_suspect_probe.jpg` — Clear real frontal person crop from `real_face_gait_walking.mp4` (test Photo Fusion Search!).
- `sample_inputs/suspects/real_gait_ref.mp4` — 4-second real walking clip trimmed from `real_face_gait_walking.mp4` (test gait cadence/cycle fusion!).

## Sources (Public Research / Dev Sample Repositories)
- OpenCV Official Samples: `opencv/opencv/samples/data/vtest.avi` → converted to H.264 MP4 (`real_pedestrian_walkway_cctv.mp4`).
- Intel IoT DevKit Sample Videos: `intel-iot-devkit/sample-videos` (`people-detection.mp4`, `person-bicycle-car-detection.mp4`, `face-demographics-walking.mp4`).
