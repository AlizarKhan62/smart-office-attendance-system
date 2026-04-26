from ultralytics import YOLO

class YOLOFaceDetector:
    def __init__(self):
        self.model = YOLO("models/yolov8n-face-lindevs.pt")

    def detect(self, frame):
        results = self.model(frame, conf=0.5, imgsz=320)[0]

        detections = []
        for box in results.boxes:
            x1, y1, x2, y2 = map(int, box.xyxy[0])
            conf = float(box.conf[0])

            # DeepSORT expects: (x, y, w, h)
            detections.append(
                ([x1, y1, x2 - x1, y2 - y1], conf, "face")
            )

        return detections

