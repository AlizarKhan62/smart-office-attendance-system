import numpy as np
from backend.app.face_embedder import get_face_embedding

DATA = np.load("embeddings/known_faces.npy", allow_pickle=True).item()

COSINE_THRESHOLD = 0.45      # Minimum score to start considering a match
MAINTAIN_THRESHOLD = 0.38    # Lower threshold to KEEP a recognized ID (anti-flicker)
CONFIDENCE_GAP = 0.10        # Gap between best & 2nd-best (raised from 0.06 to stop wrong-name flicker)
STABLE_FRAMES = 2            # Frames before first confirmation (was 3 — too slow for door walkers)
EMA_ALPHA = 0.4              # Smoothing: lower = more stable (less reactive)


LOCK_IN_FAIL_TOLERANCE = 5   # Release stale lock after 5 bad frames (was 8 — faster cleanup)


track_memory = {}


def cosine_similarity(a, b):
    
    a = a / (np.linalg.norm(a) + 1e-10)
    b = b / (np.linalg.norm(b) + 1e-10)
    return float(np.dot(a, b))


def recognize_face_once(face_bgr, track_id, camera_id=""):
    
    mem_key = f"{camera_id}_{track_id}"
    mem = track_memory.get(mem_key)

    if face_bgr is None or face_bgr.size == 0:
        return _handle_fail(mem_key, mem)

    h, w = face_bgr.shape[:2]
    if h < 90 or w < 90:
        return _handle_fail(mem_key, mem)

    try:
        emb = get_face_embedding(face_bgr)
    except Exception:
        return _handle_fail(mem_key, mem)

    scores = []
    for emp_id, emb_list in DATA.items():
        for known_emb in emb_list:
            score = cosine_similarity(emb, known_emb)
            scores.append((score, emp_id))

    if not scores:
        return _handle_fail(mem_key, mem)

    scores.sort(reverse=True, key=lambda x: x[0])
    best_score, best_id = scores[0]
    second_best_score = scores[1][0] if len(scores) > 1 else 0.0
    confidence_gap = best_score - second_best_score

    if mem is not None:
        alpha = EMA_ALPHA if not mem.get("confirmed", False) else 0.25
        old_score = mem.get("ema_score", best_score)
        ema_score = alpha * best_score + (1 - alpha) * old_score
    else:
        ema_score = best_score

    print(f"[CAM {camera_id} TRACK {track_id}] Raw={best_score:.3f} | EMA={ema_score:.3f} | "
          f"Gap={confidence_gap:.3f} | ID={best_id}")

    if mem is not None and mem.get("confirmed") and mem.get("id") == best_id:
        threshold = MAINTAIN_THRESHOLD
    else:
        threshold = COSINE_THRESHOLD

    frame_is_good = (ema_score >= threshold) and (
        confidence_gap >= CONFIDENCE_GAP or ema_score >= 0.55
    )

    if frame_is_good:
        if mem is None or mem.get("id") != best_id:
            # New ID or first time seen
            track_memory[mem_key] = {
                "id": best_id,
                "count": 1,
                "ema_score": ema_score,
                "confirmed": False,
                "fail_count": 0,
            }
            return None

        mem["count"] += 1
        mem["ema_score"] = ema_score
        mem["fail_count"] = 0

        if not mem["confirmed"] and mem["count"] >= STABLE_FRAMES:
            mem["confirmed"] = True
            print(f"[CAM {camera_id} TRACK {track_id}] ✅ CONFIRMED: {best_id} "
                  f"(score={ema_score:.3f}, gap={confidence_gap:.3f})")

        return best_id if mem["confirmed"] else None

    else:
        return _handle_fail(mem_key, mem, ema_score=ema_score)


def _handle_fail(mem_key, mem, ema_score=None):
    """Handle a frame where recognition failed or quality was too low."""
    if mem is None:
        return None

    if mem.get("confirmed"):
        mem["fail_count"] = mem.get("fail_count", 0) + 1
        if ema_score is not None:
            # Keep EMA ticking down slowly even on bad frames
            mem["ema_score"] = 0.3 * ema_score + 0.7 * mem["ema_score"] \
                if ema_score else mem["ema_score"] * 0.97

        if mem["fail_count"] <= LOCK_IN_FAIL_TOLERANCE:
            print(f"[KEY {mem_key}] ⏳ HOLDING lock on {mem['id']} "
                  f"(fail {mem['fail_count']}/{LOCK_IN_FAIL_TOLERANCE})")
            return mem["id"]  # ← Return last confirmed ID instead of None!
        else:
            print(f"[KEY {mem_key}] 🔓 Lock released after "
                  f"{mem['fail_count']} consecutive failures")
            track_memory.pop(mem_key, None)
            return None
    else:
        track_memory.pop(mem_key, None)
        return None


def clear_lost_tracks(active_ids, camera_id=""):
    
    active_keys = {f"{camera_id}_{tid}" for tid in active_ids}
    for key in list(track_memory.keys()):
        # Only touch keys that belong to this camera
        if key.startswith(f"{camera_id}_") and key not in active_keys:
            del track_memory[key]