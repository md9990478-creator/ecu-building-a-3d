"""Digitized vector data of ECU Building B, 1st floor.

Source: the wall plaque "1st Floor Building B" (ECU, Faculty of Humanities Surveying
Project, Mapping Legends Team), photographed and perspective-corrected to 1800 x 1215 px by
rectify_plaque_b.py (source/building_b_plaque_rectified.jpg).

ALL COORDINATES ARE PIXELS OF THE RECTIFIED IMAGE (x to the right, y DOWNWARD), on the centre
line of the dark wall tops. The structure mirrors building_data.py (Building A). Check any change
with pipeline/tools/overlay_b.py, which draws this data on the rectified photo.

Placement: B stands north of A, not rotated. px_to_m() returns metres in Building A's frame.
The plaque has no scale bar, so the scale is ESTIMATED from Building A (see METERS_PER_PIXEL).
"""
import building_data as A
import config as C

RECTIFIED_SIZE_PX = (1800, 1215)

# One uniform scale: B's width (B1 west edge -> east outer wall) equals the same span in A
# (A1 west edge -> meeting rooms' outer wall).
WIDTH_SPAN_PX = (178, 1711)
A_WIDTH_SPAN_PX = (95, 1127)
METERS_PER_PIXEL = ((A_WIDTH_SPAN_PX[1] - A_WIDTH_SPAN_PX[0]) * A.METERS_PER_PIXEL
                    / (WIDTH_SPAN_PX[1] - WIDTH_SPAN_PX[0]))

# Anchor: B1's west edge above A1's west edge; B104's south facade LINK_GAP_M north of A's facade.
SOUTH_FACADE_Y = 824          # B104 bottom
A_NORTH_FACADE_Y = 96         # A104 / A1 top
_X0 = A.px_to_m(A_WIDTH_SPAN_PX[0], 0)[0]
_Y0 = A.px_to_m(0, A_NORTH_FACADE_Y)[1] + C.LINK_GAP_M


def px_to_m(x, y):
    """Rectified-image pixel of plaque B -> metres in Building A's frame (north up)."""
    return (round(_X0 + (x - WIDTH_SPAN_PX[0]) * METERS_PER_PIXEL, 2),
            round(_Y0 + (SOUTH_FACADE_Y - y) * METERS_PER_PIXEL, 2))


# ---------------------------------------------------------------------------
# Building outline (outer walls), clockwise from the north-west corner.
# The two outside stairs are not part of it. The narrow corridor at the bottom (the start of the
# west link) is drawn on the plaque down to y = 1041, where the title block hides the rest.
# ---------------------------------------------------------------------------
BUILDING_OUTLINE = [
    (173, 73), (815, 73), (815, 224), (975, 224), (975, 73), (1218, 73), (1218, 268),
    (1390, 268), (1390, 70), (1494, 70), (1494, 17), (1711, 17), (1711, 816), (1575, 816),
    (1495, 855), (1495, 858), (1351, 858), (1351, 639), (1134, 639), (1134, 627),
    (1076, 627), (1076, 608), (1070, 608), (1070, 588), (815, 588), (815, 824), (697, 824),
    (692, 830), (692, 1041), (641, 1041), (641, 889), (641, 830), # narrow corridor (west link)
    (600, 850), (600, 889), (562, 912), (527, 912),       # pocket beside the hall; the black void is outside
    (527, 817), (486, 858), (304, 861), (178, 745), (178, 570), (196, 527),   # hall B1
    (189, 495), (243, 463), (180, 380), (175, 374),       # against the external stair
]

# ---------------------------------------------------------------------------
# Layer A — Polygons: name -> (category, [vertices in px])
# ---------------------------------------------------------------------------
UNITS = {
    # ---- West ----
    "Lecture Hall B1":      ("Hall",     [(304, 448), (482, 448), (609, 564), (610, 735), (527, 817),
                                          (486, 858), (304, 861), (178, 745), (178, 570), (196, 527)]),
    "External Stair (W) B": ("Stair",    [(81, 441), (180, 380), (243, 463), (189, 495), (140, 522)]),
    "Room B105":            ("Room",     [(173, 73), (352, 73), (352, 387), (207, 387), (175, 374)]),
    "Room B106":            ("Room",     [(352, 73), (520, 73), (520, 387), (352, 387)]),
    "Room B107":            ("Room",     [(520, 73), (630, 73), (630, 278), (520, 278)]),
    "Stairwell (W) B":      ("Stair",    [(520, 278), (630, 278), (630, 352), (630, 366), (598, 388),
                                          (520, 388)]),
    "Room B108":            ("Room",     [(685, 73), (815, 73), (815, 279), (685, 279)]),
    "Elevator (W) B":       ("Service",  [(694, 279), (733, 279), (733, 381), (685, 353), (685, 346), (694, 346),
                                          (694, 321), (685, 321), (685, 311), (694, 311)]),
    "Electrical Control (W) B": ("Service", [(733, 279), (815, 279), (815, 382), (735, 382), (733, 381)]),
    "W.C B (South-West)":   ("Facility", [(744, 481), (815, 481), (815, 588), (697, 588), (697, 521)]),
    "Room B104":            ("Room",     [(697, 588), (815, 588), (815, 824), (697, 824)]),
    # ---- Centre ----
    "Room B109":            ("Room",     [(815, 224), (975, 224), (975, 382), (815, 382)]),
    "Room B103":            ("Room",     [(815, 481), (1046, 481), (1070, 533), (1070, 588), (815, 588)]),
    "Room B110":            ("Room",     [(975, 73), (1070, 73), (1070, 268), (975, 268)]),
    "Electrical Control (E) B": ("Service", [(975, 268), (1017, 268), (1017, 379), (1012, 381), (975, 382)]),
    "Elevator (E) B":       ("Service",  [(1017, 268), (1070, 268), (1070, 282), (1055, 282), (1055, 303),
                                          (1067, 303), (1067, 318), (1055, 318), (1055, 341), (1066, 341),
                                          (1066, 351), (1017, 379)]),
    "Room B111":            ("Room",     [(1126, 73), (1218, 73), (1218, 268), (1126, 268)]),
    "Stairwell (E) B":      ("Stair",    [(1126, 268), (1234, 268), (1234, 382), (1166, 382), (1126, 357),
                                          (1126, 347)]),
    "Room B102":            ("Room",     [(1170, 481), (1409, 481), (1409, 603), (1374, 603), (1355, 639),
                                          (1134, 639), (1134, 533)]),
    # ---- East ----
    "Room B112":            ("Room",     [(1234, 268), (1390, 268), (1390, 382), (1234, 382)]),
    "Room B113":            ("Room",     [(1390, 70), (1494, 70), (1494, 204), (1390, 204)]),
    "Room B113 (annex)":    ("Room",     [(1390, 204), (1494, 204), (1494, 283), (1390, 283)]),
    "W.C B (North-East)":   ("Facility", [(1390, 283), (1494, 283), (1494, 345), (1463, 382), (1390, 382)]),
    "W.C B (South-East)":   ("Facility", [(1409, 481), (1464, 481), (1495, 525), (1495, 603), (1409, 603)]),
    "Room B101":            ("Room",     [(1374, 603), (1495, 603), (1495, 858), (1351, 858), (1351, 639),
                                          (1355, 639)]),
    "Stairwell (NE) B":     ("Stair",    [(1494, 17), (1577, 17), (1577, 106), (1494, 106)]),
    "Office (Dr. Rasha)":   ("Room",     [(1577, 17), (1711, 17), (1711, 380), (1577, 380)]),
    "Office (Dr. Essam)":   ("Room",     [(1575, 504), (1711, 504), (1711, 816), (1575, 816)]),
    # ---- Beside the narrow corridor: a landing and two small flights down ----
    "Link Stairs (W) B":    ("Stair",    [(641, 944), (602, 919), (578, 948), (612, 967), (566, 996),
                                          (592, 1020), (641, 990)]),
}

# Circulation spaces (category "Service"): clip (outline - units) with these boxes
CIRCULATION_ZONES = {
    "West Link":          (641, 830, 692, 1041),
    "Main Corridor B":    (173, 382, 1494, 481),
    "West Corridor B":    (527, 481, 697, 912),
    "Central Corridor B": (1070, 481, 1170, 627),
    "East Corridor B":    (1463, 106, 1576, 858),
    "East Lobby B":       (1576, 380, 1711, 504),
    "North Passage 1":    (630, 73, 694, 382),
    "North Passage 2":    (1055, 73, 1126, 382),
}

# ---------------------------------------------------------------------------
# Layer C — Points: name -> (type, (x, y) px, connects_to)
# Doors follow the door arcs on the plaque. Exceptions, not drawn as arcs:
#  * D-B1-NE: a closed dark leaf in the wall, at the place of Building A's third hall door;
#  * elevator doors: in the recess nearest the main corridor.
# ---------------------------------------------------------------------------
DOORS = {
    "D-B1-NW":     ("Door", (215, 514), "Lecture Hall B1"),
    "D-B1-NE":     ("Door", (552, 512), "Lecture Hall B1"),
    "D-B1-SE":     ("Door", (539, 805), "Lecture Hall B1"),
    "D-B105-W":    ("Door", (232, 387), "Room B105"),
    "D-B105-E":    ("Door", (335, 387), "Room B105"),
    "D-B106-W":    ("Door", (375, 387), "Room B106"),
    "D-B106-E":    ("Door", (500, 387), "Room B106"),
    "D-B107-N":    ("Door", (630, 90), "Room B107"),
    "D-B107-S":    ("Door", (630, 244), "Room B107"),
    "D-B108-N":    ("Door", (685, 90), "Room B108"),
    "D-B108-S":    ("Door", (685, 244), "Room B108"),
    "D-ELEV-W-B":  ("Door", (694, 333.5), "Elevator (W) B"),
    "D-ELEC-W-B":  ("Door", (763, 382), "Electrical Control (W) B"),
    "D-B109-W":    ("Door", (831, 382), "Room B109"),
    "D-B109-E":    ("Door", (953, 382), "Room B109"),
    "D-ELEC-E-B":  ("Door", (988, 382), "Electrical Control (E) B"),
    "D-ELEV-E-B":  ("Door", (1055, 329.5), "Elevator (E) B"),
    "D-B110-N":    ("Door", (1070, 90), "Room B110"),
    "D-B110-S":    ("Door", (1070, 251), "Room B110"),
    "D-B111-N":    ("Door", (1126, 90), "Room B111"),
    "D-B111-S":    ("Door", (1126, 251), "Room B111"),
    "D-B112-W":    ("Door", (1250, 382), "Room B112"),
    "D-B112-E":    ("Door", (1375, 382), "Room B112"),
    "D-WC-NE-B":   ("Door", (1416, 382), "W.C B (North-East)"),
    "D-B113":      ("Door", (1494, 189), "Room B113"),
    "D-B113-X":    ("Door", (1494, 237), "Room B113 (annex)"),
    "D-WC-SW-B":   ("Door", (697, 570), "W.C B (South-West)"),
    "D-B104-N":    ("Door", (697, 608), "Room B104"),
    "D-B104-S":    ("Door", (697, 807), "Room B104"),
    "D-B103-W":    ("Door", (836, 481), "Room B103"),
    "D-B103-E":    ("Door", (1019, 481), "Room B103"),
    "D-B102-W":    ("Door", (1198, 481), "Room B102"),
    "D-B102-E":    ("Door", (1382, 481), "Room B102"),
    "D-WC-SE-B":   ("Door", (1495, 579), "W.C B (South-East)"),
    "D-B101-N":    ("Door", (1495, 617), "Room B101"),
    "D-B101-S":    ("Door", (1495, 787), "Room B101"),
    "D-RASHA":     ("Door", (1577, 194), "Office (Dr. Rasha)"),
    "D-RASHA-S":   ("Door", (1638, 380), "Office (Dr. Rasha)"),
    "D-ELOBBY-B":  ("Door", (1576, 438), "East Lobby B"),
    "D-ESSAM":     ("Door", (1636, 504), "Office (Dr. Essam)"),
    "SE-EXT-B":    ("Stair Entry", (234.5, 451.8), "External Stair (W) B"),
    "SE-W-B":      ("Stair Entry", (613, 377), "Stairwell (W) B"),
    "SE-E-B":      ("Stair Entry", (1146, 369.5), "Stairwell (E) B"),
    "SE-NE-B":     ("Stair Entry", (1535, 106), "Stairwell (NE) B"),
    "SE-LINK-B":   ("Stair Entry", (641, 966), "Link Stairs (W) B"),
}

# Openings drawn with a clearly different width (m); every other door uses config.DOOR_WIDTH
DOOR_WIDTH_M = {
    "D-B1-NW": 1.3, "D-B1-NE": 1.3, "D-B1-SE": 1.3,
    "D-ELEV-W-B": 0.9, "D-ELEV-E-B": 0.9, "D-ELEC-W-B": 0.8, "D-ELEC-E-B": 0.8,
}

# Room edges that have no wall on the plaque (open stairs, open end of the narrow corridor)
OPEN_EDGES = [
    ((630, 352), (630, 366)), ((630, 366), (598, 388)),            # Stairwell (W) B
    ((1126, 347), (1126, 357)), ((1126, 357), (1166, 382)),        # Stairwell (E) B
    ((1494, 106), (1577, 106)),                                    # Stairwell (NE) B
    ((692, 1041), (641, 1041)),                                    # west link, toward Building A
]

# Walls that are not the edge of a room
STUB_WALLS = [
    ((636, 263), (636, 278)), ((630, 278), (636, 278)),            # neck of North Passage 1
    ((680, 263), (680, 280)), ((680, 280), (694, 280)),
    ((1070, 268), (1082, 268)), ((1111, 268), (1126, 268)),        # neck of North Passage 2
    ((1463, 382), (1463, 399)), ((1464, 461), (1464, 481)),        # main corridor / east corridor
    ((1577, 380), (1575, 504)),                                    # East Lobby B / east corridor
    ((600, 889), (641, 889)),                                      # south side of the black void
]

# Glazed walls. The plaque draws ordinary walls here; glazing the link is a design choice (estimated).
GLAZED_EDGES = [((692, 830), (692, 1041)), ((641, 1041), (641, 889))]

# Windows: the yellow bars on the plaque. (space, end, end)
WINDOWS = [
    ("Room B105", (196, 73), (254, 73)), ("Room B105", (273, 73), (331, 73)),
    ("Room B106", (374, 73), (432, 73)), ("Room B106", (443, 73), (500, 73)),
    ("Room B107", (520, 105), (520, 137)), ("Room B107", (520, 140), (520, 172)),
    ("Room B107", (520, 188), (520, 220)), ("Room B107", (520, 222), (520, 253)),
    ("North Passage 1", (632, 73), (681, 73)),
    ("Room B108", (815, 89), (815, 120)), ("Room B108", (815, 138), (815, 169)), ("Room B108", (815, 171), (815, 202)),
    ("Room B109", (860, 224), (920, 224)),
    ("Room B110", (975, 96), (975, 127)), ("Room B110", (975, 143), (975, 175)), ("Room B110", (975, 177), (975, 209)),
    ("North Passage 2", (1074, 73), (1122, 73)),
    ("Room B111", (1218, 89), (1218, 119)), ("Room B111", (1218, 122), (1218, 153)),
    ("Room B111", (1218, 168), (1218, 199)), ("Room B111", (1218, 202), (1218, 233)),
    ("Room B112", (1274, 268), (1326, 268)), ("Room B112", (1332, 268), (1384, 268)),
    ("Room B113", (1390, 90), (1390, 121)), ("Room B113", (1390, 140), (1390, 170)),
    ("Room B113 (annex)", (1390, 232), (1390, 262)),
    ("Office (Dr. Rasha)", (1711, 209), (1711, 241)), ("Office (Dr. Rasha)", (1711, 307), (1711, 339)),
    ("East Lobby B", (1711, 425), (1711, 455)),
    ("Office (Dr. Essam)", (1711, 531), (1711, 563)), ("Office (Dr. Essam)", (1711, 637), (1711, 668)),
    ("Office (Dr. Essam)", (1711, 745), (1711, 777)),
    ("Room B104", (815, 622), (815, 653)), ("Room B104", (815, 668), (815, 700)),
    ("Room B104", (815, 740), (815, 772)), ("Room B104", (815, 784), (815, 815)),
    ("Room B103", (860, 588), (917, 588)), ("Room B103", (983, 588), (1040, 588)),
    ("Room B102", (1157, 639), (1216, 639)), ("Room B102", (1256, 639), (1304, 639)),
    ("Room B101", (1351, 692), (1351, 722)), ("Room B101", (1351, 800), (1351, 832)),
]

# Stair flights as drawn: (direction, landing-side end, far end, width) in px.
# Which flight goes up and which goes down is ASSUMED (the plaque does not say).
STAIR_FLIGHTS = {
    "Stairwell (W) B":      [("up", (547.5, 365), (547.5, 300), 49), ("down", (602, 365), (602, 300), 47)],
    "Stairwell (E) B":      [("up", (1209, 357), (1209, 291), 45), ("down", (1153, 357), (1153, 291), 46)],
    "Stairwell (NE) B":     [("up", (1516.5, 103), (1516.5, 38), 39), ("down", (1557, 103), (1557, 38), 34)],
    "External Stair (W) B": [("up", (176, 411), (115, 447), 37), ("down", (203, 454), (144, 489), 37)],
    "Link Stairs (W) B":    [("down", (615, 948.5), (591, 934), 32), ("down", (618, 986), (581, 1006.5), 27)],
}

# ---------------------------------------------------------------------------
# Centrelines (px)
# ---------------------------------------------------------------------------
SPINE_Y = 424              # Main Corridor B
SPINE_X_START = 240        # just inside the external stair's entry
WEST_CORR_X = 666          # West Corridor B, on the axis of the narrow corridor
WEST_CORR_END_Y = 1041     # where the plaque's narrow corridor ends
CENTRAL_CORR_X = 1102      # Central Corridor B
CENTRAL_CORR_END_Y = 612
EAST_CORR_X = 1535         # East Corridor B
EAST_CORR_END_Y = 822
PASSAGE1_X, PASSAGE2_X = 658, 1097        # North Passages (no exit at their ends, only a window)
PASSAGE_TOP_Y = 90
EAST_LOBBY_Y, EAST_LOBBY_END_X = 438, 1638
# Hall door NW opens into a wedge between the hall and the external stair. The thin line drawn across
# its mouth is read as a threshold, not a wall (otherwise the door would lead nowhere).
VESTIBULE_PATH = [(215, 514), (214, 498), (256, 470), (270, 424)]
# Doors that do not join their nearest centreline
ACCESS_TO = {"SE-EXT-B": "Main Corridor Spine B"}
