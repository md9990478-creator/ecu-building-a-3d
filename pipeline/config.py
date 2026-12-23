"""Tuning values for the 3D export. Change them here, then re-run export_scene.py.

All lengths in meters. Heights are ASSUMED (nothing was measured on site).
"""

# --- Heights ---------------------------------------------------------------
WALL_HEIGHT = 3.2             # ordinary walls
HALL_WALL_HEIGHT = 4.5        # Lecture Hall A1 walls
DOOR_HEIGHT = 2.2             # top of every door opening (lintel starts here)
RAILING_HEIGHT = 1.0          # External Stair (W) railing
GLASS_HEIGHT = 3.2            # glazed walls

# --- Thicknesses -----------------------------------------------------------
WALL_T = 0.20                 # wall thickness (must be > the widest digitized gap between rooms, 0.18 m)
GLASS_T = 0.06                # glass pane thickness
RAILING_T = 0.08              # railing thickness
MULLION_SIZE = 0.08           # square mullion posts in glazed walls
MULLION_SPACING = 1.5         # ~ distance between mullions
GLASS_RAIL_H = 0.08           # top and bottom frame rails of glazed walls

# --- Door widths -----------------------------------------------------------
DOOR_WIDTH = {
    "default": 1.0,           # single room door
    "hall": 1.6,              # Lecture Hall A1 (double)
    "exit": 1.8,              # building exits
    "stair": 1.2,             # stair entries (assumed, not in the spec table)
}
DOOR_CUT_DEPTH = 0.8          # thickness of the box that cuts a door gap (> any wall)

# --- Export ----------------------------------------------------------------
ROUND = 3                     # decimals in scene.json

# --- Interiors (furniture.py) ----------------------------------------------
FREE_INSET = 0.3              # free-standing items stay inside space.buffer(-FREE_INSET)
WALL_FACE = WALL_T / 2        # wall-attached / wall-mounted items sit on the wall face
DOOR_CLEAR_DEPTH = 1.2        # clear zone in front of (and behind) every door
DOOR_CLEAR_EXTRA = 0.1        # clear zone is door width + 2 x this along the wall
CORRIDOR_PATH = 0.75          # corridor items keep this far from the network centerlines

# classrooms
DESK_W, DESK_ROW_PITCH = 0.6, 0.9
DESK_COL_PITCH = 0.62         # 0.6 desk + small gap
CLASS_AISLE = 1.0
BOARD_CLEAR = 1.5             # clear floor in front of the whiteboard
CLASS_FIRST_ROW = 2.8         # distance from board wall to the front edge of the first desk row

# Lecture Hall A1
HALL_ROW_R0 = 3.5             # first curved row radius from the board midpoint
HALL_ROW_PITCH = 1.0
HALL_ROW_RMAX = 12.5          # last row; behind it is the back cross-aisle
HALL_SEAT_PITCH = 0.6         # along each arc
HALL_SEAT_INSET = 0.9         # seats inside hall.buffer(-0.9): >= spec's 0.5 and leaves side aisles
HALL_AISLE_ANGLES = (-0.42, 0.42)   # two radial aisles (radians from the board axis)
HALL_AISLE_W = 1.0
TIER_STEP = 0.15
TIER_MAX = 1.2
STAGE_DEPTH, STAGE_HALF_W, STAGE_Z = 2.5, 2.8, 0.2
DOOR_STEP_TREAD = 0.3         # steps from the door landings up the tiers

# stairs
STAIR_RUN_MAX = 3.4
STAIR_TREAD, STAIR_RISE = 0.3, 0.17
STAIR_LANDING = 1.5

# --- Windows (walls.py) -------------------------------------------------------
WINDOW_KINDS = ("classroom", "meeting", "lecture_hall", "lobby")   # rooms that get windows on outer walls
WINDOW_W = 1.6                # width of one window
WINDOW_PITCH = 3.0            # centre-to-centre spacing
WINDOW_MARGIN = 0.8           # keep this far from wall ends
WINDOW_SILL = 0.9             # sill height
WINDOW_TOP = 2.3              # top of the glass
DOOR_LEAF_ANGLE = 80          # degrees: how far door leaves stand open (into the room)

# --- Decor (furniture.py) -----------------------------------------------------
LANTERN_SPACING = 6.0         # red lanterns along the main corridor
LANTERN_Z = 2.4               # bottom of a hanging lantern
MURAL_W, MURAL_H, MURAL_Z = 6.0, 1.7, 0.8   # ink-wash mural on the lecture hall's corridor wall

# =============================================================================
# Campus (Building A + Building B + links). Everything below is ESTIMATED: no plaque shows how
# the two buildings stand to each other, nor the links between them.
# =============================================================================
LINK_GAP_M = 10.0             # clear distance between A's northern and B's southern facade (B104)
HALL_ROW_RMAX_B = 13.5        # Lecture Hall B1 is about 2 m deeper than A1: one more seat row

# --- Links between the buildings (campus.py) ------------------------------------
ROTUNDA_R = 6.0               # round meeting point halfway between the central corridors
BRIDGE_W = 2.2                # straight bridges between the rotunda and the central corridors
BRIDGE_OPENING = 1.8          # opening at both ends of the central bridges
WEST_OPENING = 1.8            # opening of the west link in A's northern facade
WEST_LINK_INSET = 0.2         # the west link meets A's West Corridor this far inside its east wall
EAST_LINK_W, EAST_OPENING = 2.6, 2.2
EAST_LINK_A_X = 63.6          # where the east link meets the north wall of A's North-East Lobby (m)
BALUSTRADE_H = 1.05           # glass balustrade + handrail on the open bridges and the rotunda
BALUSTRADE_CURB = 0.10
HANDRAIL_T = 0.06
POST_SPACING = 1.5
LINK_LANTERN_SPACING = 4.0

# --- Decorative surroundings under the links (no surveyed content) --------------
GROUND_LEVEL = -4.2           # assumed ground level: the modelled floor is the 1st floor
DECK_T = 0.30                 # assumed thickness of the link decks
COLUMN_R = 0.22
PLAZA_MEDALLION_R = 7.5       # round paving under the rotunda
