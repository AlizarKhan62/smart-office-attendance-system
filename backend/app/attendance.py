# backend/app/attendance.py

ENTRY_LINE = 300
last_positions = {}
marked = set()

def handle_direction(track_id, name, cy):
    if not name:
        return None

    prev_y = last_positions.get(track_id)
    last_positions[track_id] = cy

    if prev_y is None:
        return None

    if track_id in marked:
        return None

    if prev_y < ENTRY_LINE and cy > ENTRY_LINE:
        marked.add(track_id)
        return "IN"

    elif prev_y > ENTRY_LINE and cy < ENTRY_LINE:
        marked.add(track_id)
        return "OUT"

    return None
