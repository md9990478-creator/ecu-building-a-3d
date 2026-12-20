"""Digitized vector data of ECU Building A, 1st floor.

Copied verbatim from notebook section 2 ("Grid definition and digitized data")
of 692300119_Mohamed_Dawood_Assignment1.ipynb. Do not edit by hand: this is the
source data of the whole pipeline.
"""

# =============================================================================
# ECU Building A — 1st Floor: digitized vector data (from floorplan_data.py)
# Source: the wall plaque "1st Floor Building A" (ECU, Faculty of Humanities
# Surveying Project — Alpha Geo Team), photographed and perspective-corrected
# to a 1200 x 810 px image.
#
# ALL COORDINATES BELOW ARE IN PIXELS OF THE RECTIFIED IMAGE
# (x to the right, y DOWNWARD). Convert with px_to_m() before building GeoDataFrames.
#
# Scale: the plaque has no scale bar. METERS_PER_PIXEL = 0.06 is an APPROXIMATE
# calibration (main corridor ~65 px wide -> ~3.9 m; door arcs ~15 px -> ~0.9 m).
# Change this one number if a real measurement becomes available.
# =============================================================================

METERS_PER_PIXEL = 0.06

# Local origin (0,0) = south-west corner of the building's bounding box
# (west tip of the external stair, south wall of the building).
ORIGIN_PX = (8, 665)


def px_to_m(x, y):
    """Rectified-image pixel -> local metric grid (Y flipped so north is up)."""
    return (round((x - ORIGIN_PX[0]) * METERS_PER_PIXEL, 2),
            round((ORIGIN_PX[1] - y) * METERS_PER_PIXEL, 2))


# ---------------------------------------------------------------------------
# Building outline (outer walls). Courtyards are INSIDE this outline.
# Circulation (corridors/lobbies) = outline - all unit polygons below.
# ---------------------------------------------------------------------------
BUILDING_OUTLINE = [
    (96, 165), (165, 96), (600, 96),
    (606, 125), (622, 150), (640, 168), (660, 178),       # west courtyard arc
    (660, 262), (760, 262),                               # glazed end of central corridor
    (760, 178), (778, 168), (796, 150), (812, 125), (820, 97),   # east courtyard arc
    (983, 97), (983, 85), (1037, 85), (1037, 30), (1145, 30),
    (1187, 72), (1187, 162), (1135, 205), (1127, 205),
    (1127, 665), (910, 665), (910, 505), (800, 505),
    (800, 658), (612, 658), (612, 505), (500, 505),
    (500, 658), (305, 658), (305, 505), (197, 505),
    (197, 665), (95, 665), (95, 285),
]

# ---------------------------------------------------------------------------
# Layer A — Polygons: name -> (category, [vertices in px])
# Categories restricted to: Room, Hall, Facility, Service, Stair
# ---------------------------------------------------------------------------
UNITS = {
    # ---- North-west ----
    "Lecture Hall A1":    ("Hall",     [(165, 96), (288, 96), (354, 165), (354, 282),
                                        (285, 352), (162, 352), (96, 285), (96, 165)]),
    "External Stair (W)": ("Stair",    [(62, 293), (120, 350), (62, 408), (8, 350)]),
    "Room A104":          ("Room",     [(430, 96), (527, 96), (527, 262), (503, 286),
                                        (430, 286)]),
    "W.C (North-West)":   ("Facility", [(430, 288), (501, 288), (501, 360), (460, 360),
                                        (430, 328)]),
    "Room A103":          ("Room",     [(503, 288), (527, 262), (660, 262), (660, 320),
                                        (680, 340), (660, 360), (503, 360)]),
    "Courtyard (West)":   ("Facility", [(527, 96), (600, 96), (606, 125), (622, 150),
                                        (640, 168), (660, 178), (660, 262), (527, 262)]),
    # ---- North-east ----
    "Courtyard (East)":   ("Facility", [(820, 97), (882, 97), (882, 262), (760, 262),
                                        (760, 178), (778, 168), (796, 150), (812, 125)]),
    "Room A102":          ("Room",     [(760, 262), (885, 262), (912, 290), (912, 360),
                                        (755, 360), (735, 340), (755, 320)]),
    "Room A101":          ("Room",     [(885, 97), (983, 97), (983, 288), (912, 288),
                                        (885, 262)]),
    "W.C (North-East)":   ("Facility", [(912, 290), (983, 290), (983, 325), (952, 360),
                                        (912, 360)]),
    "Meeting Room (N)":   ("Room",     [(1035, 205), (1127, 205), (1127, 380), (1035, 380)]),
    "Meeting Room (S)":   ("Room",     [(1035, 457), (1127, 457), (1127, 665), (1035, 665)]),
    # ---- South row (west -> east) ----
    "Room A105":          ("Room",     [(95, 427), (195, 427), (195, 665), (95, 665)]),
    "Room A106":          ("Room",     [(197, 427), (300, 427), (300, 505), (197, 505)]),
    "Stairwell (W)":      ("Stair",    [(303, 427), (382, 427), (382, 505), (303, 505)]),
    "Room A107":          ("Room",     [(305, 507), (382, 507), (382, 658), (305, 658)]),
    "Elevator (W)":       ("Service",  [(430, 450), (453, 427), (460, 427), (460, 505),
                                        (430, 505)]),
    "Electrical Control": ("Service",  [(462, 427), (497, 427), (497, 505), (462, 505)]),
    "Room A108":          ("Room",     [(430, 507), (500, 507), (500, 658), (430, 658)]),
    "Room A109":          ("Room",     [(500, 427), (600, 427), (600, 505), (500, 505)]),
    "Data Room 1":        ("Service",  [(603, 427), (650, 427), (650, 505), (603, 505)]),
    "Elevator (E)":       ("Service",  [(652, 427), (662, 427), (684, 449), (684, 505),
                                        (652, 505)]),
    "Room A110":          ("Room",     [(612, 507), (680, 507), (680, 658), (612, 658)]),
    "Stairwell (E)":      ("Stair",    [(725, 427), (800, 427), (800, 505), (725, 505)]),
    "Room A111":          ("Room",     [(728, 507), (800, 507), (800, 658), (728, 658)]),
    "Room A112":          ("Room",     [(802, 427), (905, 427), (905, 505), (802, 505)]),
    "W.C (South-East)":   ("Facility", [(908, 427), (950, 427), (982, 457), (982, 505),
                                        (908, 505)]),
    "Room A113":          ("Room",     [(910, 507), (980, 507), (980, 665), (910, 665)]),
    "Stairwell (SE)":     ("Stair",    [(983, 510), (1035, 510), (1035, 665), (983, 665)]),
}

# Circulation spaces (category "Service"): clip (outline - units) with these boxes
CIRCULATION_ZONES = {
    "Main Corridor":         (95, 352, 983, 427),
    "West Corridor":         (354, 96, 430, 352),
    "Central Corridor":      (660, 262, 760, 360),
    "East Corridor":         (983, 85, 1035, 510),
    "North-East Lobby":      (1035, 30, 1187, 205),
    "East Lobby":            (1035, 380, 1127, 457),
    # Added in the notebook: both passages start at the main corridor (y=427, was 505),
    # so the gap between the stairwell and the elevator belongs to the passage.
    "South Exit Passage 1":  (382, 427, 430, 658),
    "South Exit Passage 2":  (680, 427, 728, 658),
}

# ---------------------------------------------------------------------------
# Layer C — Points: name -> (type, (x, y) px, connects_to)
# Doors sit on the wall shared with the corridor; positions follow the door
# arcs drawn on the plaque (approximate).
# ---------------------------------------------------------------------------
DOORS = {
    "D-A1-NE":     ("Door", (321, 130), "Lecture Hall A1"),
    "D-A1-SE":     ("Door", (320, 317), "Lecture Hall A1"),
    "D-A1-SW":     ("Door", (129, 318), "Lecture Hall A1"),
    "D-A104":      ("Door", (430, 125), "Room A104"),
    "D-WC-NW":     ("Door", (430, 305), "W.C (North-West)"),
    "D-A103-W":    ("Door", (520, 360), "Room A103"),
    "D-A103-E":    ("Door", (645, 360), "Room A103"),
    "D-A102-W":    ("Door", (768, 360), "Room A102"),
    "D-A102-E":    ("Door", (900, 360), "Room A102"),
    "D-A101-N":    ("Door", (983, 112), "Room A101"),
    "D-A101-S":    ("Door", (983, 275), "Room A101"),
    "D-WC-NE":     ("Door", (968, 342), "W.C (North-East)"),
    "D-MTG-N":     ("Door", (1060, 380), "Meeting Room (N)"),
    "D-MTG-S":     ("Door", (1065, 457), "Meeting Room (S)"),
    "D-A105":      ("Door", (180, 427), "Room A105"),
    "D-A106":      ("Door", (212, 427), "Room A106"),
    "D-ELEV-W":    ("Door", (445, 435), "Elevator (W)"),
    "D-ELEC":      ("Door", (480, 427), "Electrical Control"),
    "D-A109":      ("Door", (585, 427), "Room A109"),
    "D-DATA1":     ("Door", (625, 427), "Data Room 1"),
    "D-ELEV-E":    ("Door", (670, 435), "Elevator (E)"),
    "D-A112":      ("Door", (890, 427), "Room A112"),
    "D-WC-SE":     ("Door", (925, 427), "W.C (South-East)"),
    "D-A107":      ("Door", (382, 635), "Room A107"),
    "D-A108":      ("Door", (430, 635), "Room A108"),
    "D-A110":      ("Door", (680, 635), "Room A110"),
    "D-A111":      ("Door", (728, 635), "Room A111"),
    "D-A113":      ("Door", (980, 585), "Room A113"),
    "SE-W":        ("Stair Entry", (342, 427), "Stairwell (W)"),
    "SE-E":        ("Stair Entry", (762, 427), "Stairwell (E)"),
    "SE-SE":       ("Stair Entry", (1009, 510), "Stairwell (SE)"),
    "SE-EXT":      ("Stair Entry", (95, 372), "External Stair (W)"),
    "EXIT-S1":     ("Exit", (406, 658), "Outside"),
    "EXIT-S2":     ("Exit", (704, 658), "Outside"),
    "EXIT-NE":     ("Exit", (1187, 115), "Outside"),
}

# Corridor centerlines (px). Junctions = every point where a door-access line,
# branch corridor or stair entry meets one of these lines.
SPINE_Y = 393          # Main Corridor centerline (between y=360 and y=427)
WEST_CORR_X = 392      # West Corridor centerline
CENTRAL_CORR_X = 710   # Central Corridor centerline
EAST_CORR_X = 1009     # East Corridor centerline
PASSAGE1_X = 406       # South Exit Passage 1 centerline
PASSAGE2_X = 704       # South Exit Passage 2 centerline
EAST_LOBBY_Y = 418     # East Lobby centerline

# ---------------------------------------------------------------------------
# Added in the notebook: centerline end points (px) and tolerances
# ---------------------------------------------------------------------------
SPINE_X_START = 100        # spine starts at the external stair (west end)
WEST_CORR_TOP_Y = 110      # West Corridor: spine -> north end
CENTRAL_CORR_TOP_Y = 275   # Central Corridor: spine -> dead end at the glazed wall
EAST_CORR_TOP_Y = 115      # East Corridor: NE Lobby (same y as EXIT-NE) -> SE stair entry

SLIVER_TOL_M = 0.2         # circulation strips thinner than 2 x this (wall gaps) are dropped
OVERLAP_TOL_M2 = 0.01      # polygons may overlap by at most this much (digitizing noise)
TOL = 1e-6                 # "touches" tolerance for topology checks (m)

VALID_CATEGORIES = {"Room", "Hall", "Facility", "Service", "Stair"}
