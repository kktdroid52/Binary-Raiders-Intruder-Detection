"""Zone geometry. Points are stored as 0..1 fractions so any resolution works."""
import json

import cv2
import numpy as np

NAMES = ("restricted", "monitoring")


def load_zones(path) -> dict:
    """Return {name: [polygon, ...]}. Old single-polygon files still load."""
    try:
        data = json.loads(path.read_text())
        zones = {}
        for name in NAMES:
            polygons = data[name]
            if polygons and isinstance(polygons[0][0], (int, float)):
                polygons = [polygons]
            zones[name] = [[(float(x), float(y)) for x, y in p] for p in polygons]
    except (OSError, KeyError, IndexError, ValueError, TypeError) as error:
        raise RuntimeError(f"Bad or missing {path.name}: {error}")
    if any(len(p) < 3 for polygons in zones.values() for p in polygons):
        raise RuntimeError("Every zone needs at least 3 points.")
    return zones


def zone_name(kind, index, names=None):
    """Return a saved zone name or its positional default."""
    if names and kind in names and index < len(names[kind]) and names[kind][index]:
        return names[kind][index]
    return f"{kind.capitalize()} Zone {index + 1}"


def load_zone_names(path, zones):
    try:
        data = json.loads(path.read_text())
    except (OSError, ValueError, TypeError) as error:
        raise RuntimeError(f"Bad or missing {path.name}: {error}")
    stored = data.get("names", {}) if isinstance(data, dict) else {}
    return {
        kind: [
            str(stored.get(kind, [])[index]).strip()[:48]
            if isinstance(stored, dict) and isinstance(stored.get(kind), list)
            and index < len(stored[kind]) and str(stored[kind][index]).strip()
            else zone_name(kind, index)
            for index in range(len(zones[kind]))
        ]
        for kind in NAMES
    }


def save_zones(path, zones, names=None):
    data = {kind: zones[kind] for kind in NAMES}
    if names is not None:
        data["names"] = names
    path.write_text(json.dumps(data, indent=2))


def to_pixels(points, width, height):
    return np.array([(int(x * width), int(y * height)) for x, y in points], np.int32)


def foot_point(box):
    """Bottom centre of the box: roughly where the person touches the ground."""
    x1, _, x2, y2 = box
    return (int((x1 + x2) / 2), int(y2))


def signed_distance(polygon, point) -> float:
    """Positive inside, negative outside, in pixels."""
    return cv2.pointPolygonTest(polygon, (float(point[0]), float(point[1])), True)
