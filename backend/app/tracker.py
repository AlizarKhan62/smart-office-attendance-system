from deep_sort_realtime.deepsort_tracker import DeepSort

tracker = DeepSort(
    max_age=30,              # Keep lost tracks alive for 30 frames (~2.5s at 12fps)
                             # Prevents ID loss when face briefly obscured
    n_init=2,                # Require 2 detections before confirming a track
                             # Prevents ghost tracks from single noisy detections
    max_iou_distance=0.8,    # Handle fast movement through door
    embedder="mobilenet",
    half=True,
    bgr=True,
)