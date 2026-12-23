"""Plan the Dover Level 1 walkthrough camera path.

Writes frames.csv (one row per frame Revit must render) and segments.json
(the order of stills and move clips, used by assemble.py).
Coordinates are model mm (Revit internal origin), eye height above L1 (0).
"""
import csv, json, math, pathlib

HERE = pathlib.Path(__file__).parent
EYE_Z = 1550.0
SPEED = 1300.0     # mm/s walking speed during moves
FPS = 10           # rendered move frames per second (interpolated to 30 later)
ACCEL_T = 0.9      # s to ease in/out at each end of a move
LOOKAHEAD = 1400.0 # mm ahead along the path the camera looks while walking
END_BLEND = 1800.0 # mm before a stop where the view turns toward the stop's view
START_BLEND = 1200.0
CORNER_R = 450.0   # corner rounding radius, mm

# Stops: name, eye (x,y), look-at (x,y). Voiceover plays while holding here.
STOPS = {
    "01_entry":           ((750, -8050),   (-1200, -6500)),
    "02_great_room":      ((-2700, -7100), (-5600, -10700)),
    "03_kitchen":         ((-2600, -5100), (-5900, -1600)),
    "04_dining":          ((1000, -5000),  (-1600, -1000)),
    "05_bedroom_1":       ((2700, -4250),  (4700, -6300)),
    "06_laundry":         ((-3500, 1000),  (-6300, 100)),
    "07_courtyard":       ((-800, 7000),   (3400, 2300)),
    "08_bedroom_2":       ((-3900, 4300),  (-5700, 2300)),
    "09_bedroom_3":       ((-3900, 7000),  (-5700, 9000)),
    "10_primary_bath":    ((-3800, 14300), (-5600, 11900)),
    "11_primary_bedroom": ((-500, 13500),  (3300, 11300)),
}
ORDER = list(STOPS)

# Intermediate waypoints between consecutive stops (doorways / openings).
VIA = {
    ("01_entry", "02_great_room"): [(-900, -7450), (-1650, -7450), (-2200, -7150)],
    ("02_great_room", "03_kitchen"): [(-4100, -6050), (-4100, -5300)],
    ("03_kitchen", "04_dining"): [],
    ("04_dining", "05_bedroom_1"): [(1000, -2000), (1657, -1250), (2950, -1250),
                                    (2994, -1921), (2950, -2800), (2950, -3780)],
    ("05_bedroom_1", "06_laundry"): [(2950, -3780), (2950, -2800), (2994, -1921),
                                     (2950, -1250), (1657, -1250), (1000, -1700),
                                     (-1200, -1700), (-2400, -1100), (-2400, -642),
                                     (-2400, 946), (-3175, 946)],
    ("06_laundry", "07_courtyard"): [(-3175, 946), (-2400, 946), (-2400, 5642),
                                     (-1643, 5642), (-1000, 5800)],
    ("07_courtyard", "08_bedroom_2"): [(-1000, 5642), (-1643, 5642), (-2400, 5642),
                                       (-3820, 5642), (-3820, 4911)],
    ("08_bedroom_2", "09_bedroom_3"): [(-3820, 4911), (-3820, 5642), (-3820, 6372)],
    ("09_bedroom_3", "10_primary_bath"): [(-3820, 6372), (-3820, 5642), (-2400, 5642),
                                          (-2400, 10388), (-1156, 10388), (-300, 10800),
                                          (-700, 12300), (-700, 14000), (-1216, 14000),
                                          (-2300, 14000), (-3512, 13995)],
    ("10_primary_bath", "11_primary_bedroom"): [(-3512, 13995), (-2300, 14000),
                                                (-1216, 14000), (-700, 13800)],
}
# Doors the camera walks through: hidden in the walkthrough view only.
HIDE_DOORS = [1803769, 1708652, 1377320, 2014657, 2033726, 1706352, 1706265,
              1708814, 1885470]

# Voiceover word counts -> estimated hold seconds (retimed to real audio later)
VO = HERE / "voiceover"


def yaw_of(dx, dy):
    return math.atan2(dy, dx)


def round_corners(pts, r):
    """Replace each interior corner with a short quadratic arc."""
    out = [pts[0]]
    for i in range(1, len(pts) - 1):
        p0, p1, p2 = pts[i - 1], pts[i], pts[i + 1]
        d0 = math.dist(p0, p1); d2 = math.dist(p1, p2)
        if d0 < 1 or d2 < 1:
            continue
        rr = min(r, d0 / 2.2, d2 / 2.2)
        a = (p1[0] + (p0[0] - p1[0]) * rr / d0, p1[1] + (p0[1] - p1[1]) * rr / d0)
        b = (p1[0] + (p2[0] - p1[0]) * rr / d2, p1[1] + (p2[1] - p1[1]) * rr / d2)
        out.append(a)
        for k in range(1, 6):
            t = k / 6
            out.append(((1-t)**2*a[0] + 2*(1-t)*t*p1[0] + t*t*b[0],
                        (1-t)**2*a[1] + 2*(1-t)*t*p1[1] + t*t*b[1]))
        out.append(b)
    out.append(pts[-1])
    # drop duplicate points
    clean = [out[0]]
    for p in out[1:]:
        if math.dist(p, clean[-1]) > 1:
            clean.append(p)
    return clean


def point_at(poly, cum, s):
    s = max(0.0, min(cum[-1], s))
    for i in range(1, len(cum)):
        if cum[i] >= s:
            seg = cum[i] - cum[i - 1]
            t = 0 if seg == 0 else (s - cum[i - 1]) / seg
            return (poly[i-1][0] + (poly[i][0] - poly[i-1][0]) * t,
                    poly[i-1][1] + (poly[i][1] - poly[i-1][1]) * t)
    return poly[-1]


def lerp_angle(a, b, t):
    d = (b - a + math.pi) % (2 * math.pi) - math.pi
    return a + d * t


def smooth(t):
    return t * t * (3 - 2 * t)


def main():
    rows, segments = [], []
    for name in ORDER:
        pass
    frame_no = 0
    total_len = 0
    for i, name in enumerate(ORDER):
        eye, look = STOPS[name]
        yaw = yaw_of(look[0] - eye[0], look[1] - eye[1])
        words = len((VO / f"{name}.txt").read_text().split())
        hold = round(words / 2.5 + 2.5, 1)
        rows.append(dict(file=f"still_{name}.png", kind="still", x=eye[0], y=eye[1],
                         z=EYE_Z, yaw=yaw, px=2560))
        segments.append(dict(kind="still", name=name, file=f"still_{name}.png",
                             est_seconds=hold, words=words))
        if i == len(ORDER) - 1:
            break
        nxt = ORDER[i + 1]
        neye, nlook = STOPS[nxt]
        nyaw = yaw_of(nlook[0] - neye[0], nlook[1] - neye[1])
        pts = [eye] + VIA.get((name, nxt), []) + [neye]
        poly = round_corners(pts, CORNER_R)
        cum = [0.0]
        for a, b in zip(poly, poly[1:]):
            cum.append(cum[-1] + math.dist(a, b))
        L = cum[-1]
        total_len += L
        # trapezoid speed profile
        T = L / SPEED + ACCEL_T
        n = max(2, round(T * FPS))
        move_files = []
        for k in range(1, n):  # skip k=0 (equals the still) and k=n (next still)
            t = k / n * T
            if t < ACCEL_T:
                s = 0.5 * SPEED / ACCEL_T * t * t
            elif t > T - ACCEL_T:
                tr = T - t
                s = L - 0.5 * SPEED / ACCEL_T * tr * tr
            else:
                s = 0.5 * SPEED * ACCEL_T + SPEED * (t - ACCEL_T)
            p = point_at(poly, cum, s)
            q = point_at(poly, cum, s + LOOKAHEAD)
            if math.dist(p, q) > 50:
                walk_yaw = yaw_of(q[0] - p[0], q[1] - p[1])
            else:
                walk_yaw = nyaw
            y = walk_yaw
            if s < START_BLEND:
                y = lerp_angle(yaw, walk_yaw, smooth(s / START_BLEND))
            if L - s < END_BLEND:
                y = lerp_angle(y, nyaw, smooth(1 - (L - s) / END_BLEND))
            frame_no += 1
            f = f"move_{frame_no:04d}.png"
            move_files.append(f)
            rows.append(dict(file=f, kind="move", x=round(p[0], 1), y=round(p[1], 1),
                             z=EYE_Z, yaw=y, px=1280))
        segments.append(dict(kind="move", name=f"{name}__{nxt}", files=move_files,
                             seconds=round(T, 2)))

    # yaw smoothing for move frames (unwrap + 3-tap average within each move)
    with open(HERE / "frames.csv", "w", newline="") as fh:
        w = csv.writer(fh)
        for r in rows:
            w.writerow([r["file"], r["kind"], r["x"], r["y"], r["z"],
                        round(math.cos(r["yaw"]), 6), round(math.sin(r["yaw"]), 6), r["px"]])
    (HERE / "segments.json").write_text(json.dumps(
        dict(fps_render=FPS, hide_doors=HIDE_DOORS, segments=segments), indent=1))
    n_moves = sum(1 for r in rows if r["kind"] == "move")
    est_hold = sum(s["est_seconds"] for s in segments if s["kind"] == "still")
    est_move = sum(s["seconds"] for s in segments if s["kind"] == "move")
    print(f"path {total_len/1000:.1f} m, move frames {n_moves}, stills {len(ORDER)}")
    print(f"video ~{est_hold + est_move:.0f}s (holds {est_hold:.0f}s, moves {est_move:.0f}s)")


if __name__ == "__main__":
    main()
