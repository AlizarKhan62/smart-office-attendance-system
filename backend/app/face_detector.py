import cv2
import mediapipe as mp

mp_face = mp.solutions.face_detection

face_detector = mp_face.FaceDetection(
    model_selection=0,      # 0 = short range (office cameras)
    min_detection_confidence=0.6
)

def detect_face(frame):
    """
    Returns (x, y, w, h) of the largest face or None
    """
    if frame is None or frame.size == 0:
        return None

    h, w, _ = frame.shape
    rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)

    result = face_detector.process(rgb)
    if not result.detections:
        return None

    # pick largest face
    best = None
    best_area = 0

    for det in result.detections:
        box = det.location_data.relative_bounding_box
        x = int(box.xmin * w)
        y = int(box.ymin * h)
        bw = int(box.width * w)
        bh = int(box.height * h)

        area = bw * bh
        if area > best_area:
            best_area = area
            best = (x, y, bw, bh)

    return best
