import cv2
import os
import time
from backend.app.yolo_detector import YOLOFaceDetector
from backend.app.database import register_employee

BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(__file__)))
DATASET_DIR = os.path.join(BASE_DIR, "dataset")

yolo_detector = YOLOFaceDetector()

# Distance phases shown on-screen during recording
DISTANCE_PHASES = [
    (0,  15, "0.5 m  — Stand VERY CLOSE to camera"),
    (15, 30, "1.0 m  — Step BACK one step"),
    (30, 50, "1.5 m  — Step BACK again + slow head turns"),
    (50, 70, "2.0 m  — Step BACK to door distance"),
    (70, 90, "WALK   — Walk toward & away from camera naturally"),
]


def _pick_camera():
    """Scan camera indices 0-4 and let the user pick the right one."""
    print("\n🔍 Scanning available cameras...")
    available = []
    for idx in range(5):
        cap = cv2.VideoCapture(idx, cv2.CAP_DSHOW)
        if cap.isOpened():
            ret, _ = cap.read()
            if ret:
                w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
                h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
                available.append((idx, w, h))
                print(f"   [{idx}] Camera {idx} — {w}x{h}")
        cap.release()

    if not available:
        raise RuntimeError("No cameras found!")

    if len(available) == 1:
        idx = available[0][0]
        print(f"\n✅ Only one camera found — using Camera {idx}")
        return idx

    print("\n⚠️  IMPORTANT: Choose the SAME camera used in camera.py")
    print("   (the one that will be used as IN or OUT door camera)")
    choice = input("   Enter camera number: ").strip()
    return int(choice)


def capture_video_for_employee(emp_id, emp_name, designation,
                                duration=90, camera_index=None):

    if camera_index is None:
        camera_index = _pick_camera()

    # Build dataset folder
    save_dir = f"emp_{emp_id}_{emp_name.replace(' ', '_')}_{designation.replace(' ', '_')}"
    save_path = os.path.join(DATASET_DIR, save_dir)

    # Guard against duplicate emp_id folders
    for existing in os.listdir(DATASET_DIR):
        parts = existing.split("_")
        existing_id = parts[1] if len(parts) > 1 and parts[0].lower() == "emp" else parts[0]
        if existing_id == str(emp_id) and existing != save_dir:
            print(f"\n❌ ERROR: Employee ID {emp_id} already has a folder: {existing}")
            print("   Delete the old folder first or use a different ID.")
            return

    os.makedirs(save_path, exist_ok=True)
    video_path = os.path.join(save_path, f"emp_{emp_id}_video.mp4")

    cap = cv2.VideoCapture(camera_index, cv2.CAP_DSHOW)
    if not cap.isOpened():
        print(f"❌ Could not open camera {camera_index}")
        return

    # Try to set high resolution on DroidCam / webcams
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, 1280)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)
    cap.set(cv2.CAP_PROP_FPS, 30)

    frame_width  = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    frame_height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    actual_fps   = cap.get(cv2.CAP_PROP_FPS) or 20

    fourcc = cv2.VideoWriter_fourcc(*'mp4v')
    out = cv2.VideoWriter(video_path, fourcc, actual_fps,
                          (frame_width, frame_height))

    print("\n" + "=" * 60)
    print(f"📹 Recording: {emp_name}  |  Camera {camera_index}  |  {frame_width}x{frame_height}")
    print(f"⏱️  Duration : {duration} seconds")
    print("=" * 60)
    print("\n📋 Follow the on-screen distance instructions automatically.")
    print("   Keep your face clearly visible during each phase.")
    print("\n🎬 Starting in 3 seconds — get ready at 0.5 m ...")
    time.sleep(3)

    start_time  = time.time()
    frame_count = 0
    faces_saved = 0

    print("\n🔴 RECORDING...")

    while True:
        ret, frame = cap.read()
        if not ret:
            break

        elapsed   = time.time() - start_time
        remaining = duration - elapsed

        if elapsed >= duration:
            break

        # ── Determine current phase instruction ──────────────────────
        phase_text = ""
        for (p_start, p_end, p_label) in DISTANCE_PHASES:
            if p_start <= elapsed < p_end:
                phase_text = p_label
                break

        # ── YOLO face detection for live feedback ────────────────────
        detections = yolo_detector.detect(frame)
        face_info  = "No face detected ❌"

        if detections:
            bbox, conf, _ = detections[0]
            x, y, w, h   = bbox
            face_px       = min(w, h)
            status_color  = (0, 255, 0) if face_px >= 60 else (0, 165, 255)
            quality_label = "GOOD ✓" if face_px >= 60 else f"TOO SMALL ({face_px}px) — move closer"
            face_info     = f"Face: {face_px}px — {quality_label}"

            cv2.rectangle(frame, (x, y), (x + w, y + h), status_color, 2)
            cv2.putText(frame, f"{face_px}px", (x, y - 8),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.55, status_color, 2)
            faces_saved += 1

        # ── HUD overlay ──────────────────────────────────────────────
        overlay = frame.copy()
        cv2.rectangle(overlay, (0, 0), (frame_width, 90), (0, 0, 0), -1)
        cv2.addWeighted(overlay, 0.55, frame, 0.45, 0, frame)

        cv2.putText(frame, f"REC  {int(remaining):02d}s remaining",
                    (10, 28), cv2.FONT_HERSHEY_SIMPLEX, 0.75, (0, 0, 255), 2)
        cv2.putText(frame, phase_text,
                    (10, 58), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 220, 255), 2)
        cv2.putText(frame, face_info,
                    (10, 84), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (200, 200, 200), 2)

        out.write(frame)
        frame_count += 1

        cv2.imshow(f"Face Capture — {emp_name} (ESC to cancel)", frame)
        if cv2.waitKey(1) & 0xFF == 27:
            print("\n⚠️  Recording cancelled by user")
            break

    cap.release()
    out.release()
    cv2.destroyAllWindows()

    print(f"\n✅ Video saved : {video_path}")
    print(f"📊 Frames      : {frame_count}  |  Frames with face: {faces_saved}")
    if faces_saved < frame_count * 0.5:
        print("⚠️  WARNING: Face was not visible in many frames.")
        print("   Make sure you face the camera throughout recording.\n")

    register_employee(emp_id, emp_name, designation)
    print(f"✅ Employee '{emp_name}' registered in database.")


def register_employee_only(emp_id, emp_name, designation):
    """Create dataset folder only — for manual video placement."""
    save_dir  = f"emp_{emp_id}_{emp_name.replace(' ', '_')}_{designation.replace(' ', '_')}"
    save_path = os.path.join(DATASET_DIR, save_dir)

    for existing in os.listdir(DATASET_DIR):
        parts      = existing.split("_")
        existing_id = parts[1] if len(parts) > 1 and parts[0].lower() == "emp" else parts[0]
        if existing_id == str(emp_id) and existing != save_dir:
            print(f"\n❌ ERROR: Employee ID {emp_id} already has a folder: {existing}")
            print("   Delete the old folder first or use a different ID.")
            return

    os.makedirs(save_path, exist_ok=True)
    register_employee(emp_id, emp_name, designation)

    print("✅ Employee registered successfully")
    print(f"📁 Dataset folder: {save_path}")
    print("📹 Place a face video (90s, multiple distances) inside this folder, then run train_model.py")


if __name__ == "__main__":
    print("=" * 60)
    print("  EMPLOYEE REGISTRATION")
    print("=" * 60)

    emp_id      = int(input("\nEmployee ID   : "))
    emp_name    = input("Employee Name : ")
    designation = input("Designation   : ")

    print("\nOptions:")
    print("  1. Record video now  (90 sec, guided distance steps)")
    print("  2. Create folder only (place video manually)")

    choice = input("\nYour choice (1/2): ").strip()

    if choice == "1":
        raw = input("Duration in seconds (press Enter for 90): ").strip()
        duration = int(raw) if raw else 90
        capture_video_for_employee(emp_id, emp_name, designation, duration)
    else:
        register_employee_only(emp_id, emp_name, designation)
