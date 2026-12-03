"""Read and project the original Belgian Monday delivery instance."""
import math
import numpy as np


def locations(path):
    text = path.read_text(encoding="utf-8-sig")
    if text.split()[0] != "BE_MO_1_F":
        raise ValueError("The figure uses BE_MO_1_F")
    section = text.split("[Nodes/requests]")[1].splitlines()[1:]
    records = [line.split() for line in section if line.strip()]
    depot = next(r for r in records if r[0] == "0" and r[4] == "-1")
    deliveries = [r for r in records if r[4] == "1" and r[1] == "0"
                  and int(r[8]) == 0 and int(r[9]) == 86400][:100]
    if len(deliveries) != 100:
        raise ValueError("Expected 100 admitted deliveries")
    focus = max(range(1, 101), key=lambda i: int(deliveries[i-1][6]))
    lat0, lon0 = map(math.radians, map(float, depot[2:4]))
    coordinates = []
    for rec in [depot, *deliveries]:
        lat, lon = map(math.radians, map(float, rec[2:4]))
        east = math.cos(lat)*math.sin(lon-lon0)
        north = math.cos(lat0)*math.sin(lat)-math.sin(lat0)*math.cos(lat)*math.cos(lon-lon0)
        dot = math.sin(lat0)*math.sin(lat)+math.cos(lat0)*math.cos(lat)*math.cos(lon-lon0)
        radius = 6371.0*math.atan2(math.hypot(east,north),dot)
        theta = math.atan2(east,north)
        coordinates.append([radius*math.sin(theta),radius*math.cos(theta)])
    return np.array(coordinates), focus

