import os
import cv2
import numpy as np

from backend.app.yolo_detector import YOLOFaceDetector
from backend.app.face_embedder import get_face_embedding

BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DATASET_DIR = os.path.join(BASE_DIR, "dataset")
EMBEDDINGS_DIR = os.path.join(BASE_DIR, "embeddings")
EMBEDDINGS_PATH = os.path.join(EMBEDDINGS_DIR, "known_faces.npy")

os.makedirs(EMBEDDINGS_DIR, exist_ok=True)

known_embeddings = {}

print("🔁 Generating face embeddings (BALANCED MODE - Quality Validated)...")

yolo_detector = YOLOFaceDetector()

MIN_FACE_SIZE = 60        # Must match camera.py — accepts faces at 1-2m distance
BLUR_THRESHOLD = 50       # Must match camera.py — accepts slightly motion-blurred faces
MIN_EMBEDDINGS_PER_PERSON = 30  # Warn if fewer than this


def calculate_blur_score(face):
    """Calculate blur score using Laplacian variance"""
    gray = cv2.cvtColor(face, cv2.COLOR_BGR2GRAY)
    laplacian_var = cv2.Laplacian(gray, cv2.CV_64F).var()
    return laplacian_var


def is_high_quality_frame(face):
    """Validate frame quality before generating embedding"""
    if face.size == 0:
        return False
    
    h, w = face.shape[:2]
    if h < MIN_FACE_SIZE or w < MIN_FACE_SIZE:
        return False
    
    # Check blur (balanced)
    blur_score = calculate_blur_score(face)
    if blur_score < BLUR_THRESHOLD:
        return False
    
    return True


def process_video(video_path):
    
    cap = cv2.VideoCapture(video_path)
    frames = []
    idx = 0

    while True:
        ret, frame = cap.read()
        if not ret:
            break

        if idx % 3 == 0:   # every 3rd frame (was 5th — catches more variation in short clips)
            frames.append(frame)
        idx += 1

    cap.release()
    return frames


for folder in os.listdir(DATASET_DIR):
    person_dir = os.path.join(DATASET_DIR, folder)
    if not os.path.isdir(person_dir):
        continue

    try:
        emp_id = int(folder.split("_")[1])
    except Exception:
        print(f"⚠️ Invalid folder name: {folder}")
        continue

    print(f"\n📂 Processing emp_id={emp_id}")
    embeddings = []
    total_frames = 0
    rejected_blur = 0
    rejected_size = 0

    for file in os.listdir(person_dir):
        path = os.path.join(person_dir, file)

        if file.lower().endswith((".mp4", ".avi", ".mov")):
            frames = process_video(path)
            print(f"   📹 Video: {file} → {len(frames)} frames extracted")
        else:
            img = cv2.imread(path)
            frames = [img] if img is not None else []
            if frames:
                print(f"   🖼️ Image: {file}")

        for frame in frames:
            total_frames += 1
           
            detections = yolo_detector.detect(frame)
            
            if not detections:
                continue

            
            bbox, conf, _ = detections[0]
            x, y, w, h = bbox
            
            
            h_frame, w_frame, _ = frame.shape
            pad = 20
            x = max(0, x - pad)
            y = max(0, y - pad)
            x2 = min(w_frame, x + w + pad)
            y2 = min(h_frame, y + h + pad)
            
            face = frame[y:y2, x:x2]

            if face.size == 0:
                continue
                
            face_h, face_w = face.shape[:2]
            if face_h < MIN_FACE_SIZE or face_w < MIN_FACE_SIZE:
                rejected_size += 1
                continue
            
            # Check blur (balanced)
            blur_score = calculate_blur_score(face)
            if blur_score < BLUR_THRESHOLD:
                rejected_blur += 1
                continue

            try:
                emb = get_face_embedding(face)
                embeddings.append(emb)
            except Exception as e:
                continue

    if embeddings:
        known_embeddings[emp_id] = embeddings
        print(f"   ✅ Generated {len(embeddings)} high-quality embeddings")
        print(f"   📊 Quality stats: {total_frames} frames → {rejected_blur} blurry, {rejected_size} too small")
        
        if len(embeddings) < MIN_EMBEDDINGS_PER_PERSON:
            print(f"   ⚠️ WARNING: Only {len(embeddings)} embeddings (recommended: {MIN_EMBEDDINGS_PER_PERSON}+)")
            print(f"   💡 Consider recording a longer/better quality video")
    else:
        print(f"   ❌ No valid embeddings generated")
        print(f"   💡 Check video quality: ensure good lighting, focus, and face visibility")

if not known_embeddings:
    raise RuntimeError("❌ No embeddings generated")

np.save(EMBEDDINGS_PATH, known_embeddings)
print(f"\n{'=' * 60}")
print(f"🎉 Saved embeddings → {EMBEDDINGS_PATH}")
print(f"📊 Total employees: {len(known_embeddings)}")
print(f"{'=' * 60}")

print("\n📋 EMBEDDING SUMMARY:")
for emp_id, embs in known_embeddings.items():
    status = "✅" if len(embs) >= MIN_EMBEDDINGS_PER_PERSON else "⚠️"
    print(f"   {status} Employee ID {emp_id}: {len(embs)} embeddings")

print("\n💡 RECOMMENDATIONS:")
for emp_id, embs in known_embeddings.items():
    if len(embs) < MIN_EMBEDDINGS_PER_PERSON:
        print(f"   • Employee ID {emp_id}: Record longer video with better lighting")
