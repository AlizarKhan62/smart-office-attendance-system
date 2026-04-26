import cv2
import time
import numpy as np
from backend.app.yolo_detector import YOLOFaceDetector
from backend.app.tracker import tracker
from deep_sort_realtime.deepsort_tracker import DeepSort
from backend.app.face_recognition import recognize_face_once, clear_lost_tracks, track_memory
from backend.app.database import get_employee_by_id, log_attendance

IN_CAMERA_SOURCE  = 0   # USB camera for IN door
OUT_CAMERA_SOURCE = 1   # USB camera for OUT door

track_id_to_emp_id_in = {}
track_label_cache_in = {}
marked_recently_in = {}

# OUT camera state
track_id_to_emp_id_out = {}
track_label_cache_out = {}
marked_recently_out = {}

# Shared employee cache
emp_id_to_info = {}


ATTENDANCE_COOLDOWN = 60
RECOGNITION_INTERVAL = 2   # ArcFace every 2nd frame — balances speed vs catching fast walkers
MIN_FACE_SIZE = 60         # Was 90 — allows recognition at 1.5-2m from camera
BLUR_THRESHOLD = 50        # Was 80 — allows slightly motion-blurred walking faces
FRAME_INTERVAL = 0.12      # ~8 fps (was 0.20/5fps) — more frames per door-crossing

detector = YOLOFaceDetector()

# Separate tracker for OUT camera
tracker_out = DeepSort(
    max_age=30,
    n_init=2,
    max_iou_distance=0.8,
    embedder="mobilenet",
    half=True,
    bgr=True,
)


def calculate_blur_score(face):
    gray = cv2.cvtColor(face, cv2.COLOR_BGR2GRAY)
    return cv2.Laplacian(gray, cv2.CV_64F).var()


def is_good_quality_face(face):
    if face is None or face.size == 0:
        return False
    h, w = face.shape[:2]
    if h < MIN_FACE_SIZE or w < MIN_FACE_SIZE:
        return False
    if calculate_blur_score(face) < BLUR_THRESHOLD:
        return False
    return True


def get_emp_info_cached(emp_id):
    if emp_id not in emp_id_to_info:
        row = get_employee_by_id(emp_id)
        emp_id_to_info[emp_id] = row
    return emp_id_to_info[emp_id]


def maybe_mark_attendance(emp_id, camera_id, status, marked_recently):
    """Mark attendance with per-camera cooldown."""
    now = time.time()
    cooldown_key = f"{emp_id}_{status}"
    
    if now - marked_recently.get(cooldown_key, 0) > ATTENDANCE_COOLDOWN:
        marked_recently[cooldown_key] = now
        log_attendance(emp_id, camera_id=camera_id, status=status)
        emp = get_emp_info_cached(emp_id)
        name = emp['name'] if emp else emp_id
        print("=" * 60)
        print(f"✅ {status} MARKED: {name} (ID: {emp_id}) | Camera {camera_id}")
        print("=" * 60)


def process_frame(frame, tracker_obj, track_id_to_emp_id, track_label_cache, 
                  marked_recently, camera_id, status, border_color, 
                  global_frame_count):
    
    
    detections = detector.detect(frame)
    tracks = tracker_obj.update_tracks(detections, frame=frame)
    
    active_ids = set()
    
    for track in tracks:
        if not track.is_confirmed() or track.time_since_update > 1:
            continue
        
        track_id = int(track.track_id)
        active_ids.add(track_id)
        
        l, t, r, b = map(int, track.to_ltrb())
        h_frame, w_frame = frame.shape[:2]
        
        pad = 20
        l = max(0, l - pad)
        t = max(0, t - pad)
        r = min(w_frame, r + pad)
        b = min(h_frame, b + pad)
        
        face = frame[t:b, l:r]
        
        if global_frame_count % RECOGNITION_INTERVAL == 0 and is_good_quality_face(face):
            new_emp_id = recognize_face_once(face, track_id, camera_id=camera_id)
            
            if new_emp_id is not None:
                prev_emp_id = track_id_to_emp_id.get(track_id)
                track_id_to_emp_id[track_id] = new_emp_id
                
                emp = get_emp_info_cached(new_emp_id)
                
                if emp:
                    mem_key = f"{camera_id}_{track_id}"  # must match namespaced key
                    score = track_memory.get(mem_key, {}).get("ema_score", 0)
                    track_label_cache[track_id] = {
                        "label": emp['name'],
                        "confidence": int(score * 100),
                        "color": border_color,
                    }
                    
                    if prev_emp_id != new_emp_id:
                        maybe_mark_attendance(new_emp_id, camera_id, status, marked_recently)
        
        # Display label
        if track_id in track_label_cache:
            info = track_label_cache[track_id]
            label = f"{info['label']} ({info['confidence']}%)"
            color = info['color']
        else:
            label = "Unknown"
            color = (0, 0, 255)
        
        # Draw bounding box
        cv2.rectangle(frame, (l, t), (r, b), color, 2)
        
        label_size, _ = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, 0.6, 2)
        cv2.rectangle(frame, (l, t - 30), (l + label_size[0] + 10, t), color, -1)
        cv2.putText(frame, label, (l + 5, t - 10),
                   cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2)
    
    # Cleanup lost tracks
    clear_lost_tracks(active_ids, camera_id=camera_id)
    for tid in list(track_id_to_emp_id.keys()):
        if tid not in active_ids:
            track_id_to_emp_id.pop(tid, None)
            track_label_cache.pop(tid, None)
    
    # HUD
    cv2.putText(frame, f"{status} Camera | Tracks: {len(active_ids)}", (10, 30),
               cv2.FONT_HERSHEY_SIMPLEX, 0.65, (255, 255, 255), 2)
    
    return frame


def run_camera(camera_id=0):
    """Run both cameras in a single split-screen window."""
    
    cap_in = cv2.VideoCapture(IN_CAMERA_SOURCE)
    cap_out = cv2.VideoCapture(OUT_CAMERA_SOURCE)
    
    cap_in.set(cv2.CAP_PROP_BUFFERSIZE, 1)
    cap_out.set(cv2.CAP_PROP_BUFFERSIZE, 1)
    
    last_frame_time = 0
    global_frame_count = 0
    
    cv2.namedWindow("Attendance System - IN (Left) | OUT (Right)", cv2.WINDOW_NORMAL)
    
    print("=" * 60)
    print("  DUAL CAMERA ATTENDANCE SYSTEM")
    print("  IN camera (left, green)  : Camera", IN_CAMERA_SOURCE)
    print("  OUT camera (right, orange): Camera", OUT_CAMERA_SOURCE)
    print("=" * 60)
    
    while True:
        # Frame-rate cap
        now = time.time()
        if now - last_frame_time < FRAME_INTERVAL:
            continue
        last_frame_time = now
        global_frame_count += 1
        
        ret_in, frame_in = cap_in.read()
        ret_out, frame_out = cap_out.read()
        
        if not ret_in or not ret_out:
            print("⚠️ Failed to read from one or both cameras")
            time.sleep(0.1)
            continue
        
        # Process IN camera (green borders)
        frame_in = process_frame(
            frame_in, tracker, track_id_to_emp_id_in, track_label_cache_in,
            marked_recently_in, camera_id=1, status='IN', 
            border_color=(0, 255, 0), global_frame_count=global_frame_count
        )
        
        # Process OUT camera (orange borders)
        frame_out = process_frame(
            frame_out, tracker_out, track_id_to_emp_id_out, track_label_cache_out,
            marked_recently_out, camera_id=2, status='OUT',
            border_color=(0, 165, 255), global_frame_count=global_frame_count
        )
        
        # Resize frames to same height
        h_in, w_in = frame_in.shape[:2]
        h_out, w_out = frame_out.shape[:2]
        target_height = min(h_in, h_out)
        
        frame_in = cv2.resize(frame_in, (int(w_in * target_height / h_in), target_height))
        frame_out = cv2.resize(frame_out, (int(w_out * target_height / h_out), target_height))
        
        # Combine side-by-side
        combined = np.hstack((frame_in, frame_out))
        
        cv2.imshow("Attendance System - IN (Left) | OUT (Right)", combined)
        
        if cv2.waitKey(1) & 0xFF == 27:
            break
    
    cap_in.release()
    cap_out.release()
    cv2.destroyAllWindows()


if __name__ == "__main__":
    run_camera()