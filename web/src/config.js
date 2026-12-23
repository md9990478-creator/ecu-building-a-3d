// Tuning values for the web app. Geometry values (wall height, door width, wall
// thickness) come from pipeline/config.py through scene.json.

export const CONFIG = {
  // Floors: data colors (same palette as the assignment map)
  dataColors: {
    Room: '#b7d3f6',
    Hall: '#f7c4a8',
    Facility: '#f3c6da',
    Service: '#e4e2dc',
    Stair: '#f2b0ae',
    Courtyard: '#bfe3bf',
  },
  // Floors: realistic look, by space kind -> procedural texture name
  realisticFloor: {
    classroom: 'wood', meeting: 'wood', lecture_hall: 'wood',
    corridor: 'stone', lobby: 'stone',
    wc: 'tiles',
    courtyard: 'grass',
    stair: 'concrete', external_stair: 'concrete',
    office: 'wood', link: 'stone', rotunda: 'stone',
    elevator: 'vinyl', electrical: 'vinyl', data: 'vinyl',
  },
  floorThickness: 0.05,

  colors: {
    background: '#eef1f4',
    ground: '#dfe3dc',
    slab: '#c9c6bf',
    wall: '#f6f0e4',
    wallTop: '#5d5c58',
    lintel: '#f6f0e4',
    frame: '#7d838a',
    railing: '#8a9096',
    glass: '#a9d3ee',
    hover: '#ffb347',
  },
  glassOpacity: 0.28,

  // Furniture palette (procedural furniture, src/furniture/catalog.js)
  furnitureColors: {
    deskTop: '#e2cfae', frameDark: '#3a4048', doorLeaf: '#a87b52',
    lantern: '#d8261e', gold: '#c9a227', tassel: '#d4a017', muralFrame: '#3b2418', wood: '#b98a5a', woodDark: '#7a5233', frame: '#59606a', metal: '#9aa1a8',
    dark: '#2b2f34', studentSeat: '#3e6fb3', chairSeat: '#2f3a48', officeSeat: '#3a4a5c',
    hallSeat: '#8c2f39', board: '#fbfbf8', screen: '#f2f2ee', screenOn: '#1d2a3a',
    partition: '#b9c8d3', partitionDoor: '#9fb3c2', porcelain: '#f7f7f5', counter: '#d8d5cf',
    cabinetLight: '#e9e7e2', mirror: '#cfe0ea', brushed: '#b8bec5', cabinet: '#8e959c',
    rack: '#1e2227', rackDoor: '#30363d', ledOn: '#35ff6a', ledAmber: '#ffb020', ledOff: '#0f2a16',
    ledWhite: '#e8f1ff', trunk: '#7a5a3a', leaf: '#5f9a4a', leafLight: '#7cb35b', concrete: '#b9b5ad',
    paving: '#cfcac0', pot: '#8a6b55', red: '#d0322b', signBack: '#3a3f45',
    step: '#d6d1c8', nosing: '#8d8a84', stringer: '#c9c4bb', pitWall: '#a8a39a',
  },
  // Sign styles (text signs are drawn into one texture atlas)
  signStyles: {
    room: { bg: '#24303d', fg: '#ffffff' },
    exit: { bg: '#10a04a', fg: '#ffffff' },
    way: { bg: '#1c5cab', fg: '#ffffff' },
    danger: { bg: '#ffcc00', fg: '#111111' },
    floor: { bg: '#0b0b0b', fg: '#ff5a36' },
  },

  // Lighting
  light: {
    hemiSky: '#e8f1ff', hemiGround: '#c2a584', hemiIntensity: 1.0,
    envIntensity: 0.5,
    sunColor: '#ffe6c2', sunIntensity: 2.5,
    sunDir: [-0.55, 1.0, 0.45],   // direction the light comes from (three.js axes)
    shadowMapSize: 2048,
  },

  // Overview camera
  overview: {
    fov: 40,
    minDistance: 8,
    maxDistance: 160,
    maxPolarAngle: Math.PI * 0.47,   // never under the floor
    startDir: [0.55, 0.85, 0.75],     // SE, from above (three.js axes: +x east, -z north)
    startDistance: 95,
  },

  cutawayHeight: 1.0,   // walls drop to this height in Cutaway
  cutawaySeconds: 0.6,

  // Wall finish (heights in meters from the floor)
  wallTrim: {
    skirting: '#4a2a1e', dado: '#d9c3a0', rail: '#c9a227',
    skirtingTop: 0.12, dadoTop: 0.95, railHeight: 0.045,
  },

  pixelRatioMax: 2,
  adaptive: { enabled: true, minFps: 45, upFps: 80 },   // adaptive pixel ratio (see main.js)
};

// Walk mode
CONFIG.walk = {
  eyeHeight: 1.65,
  radius: 0.3,             // collision circle
  walkSpeed: 1.6,          // m/s
  runSpeed: 3.6,
  mouseSpeed: 1.0,         // PointerLockControls.pointerSpeed
  dragSpeed: 0.004,        // rad per pixel (fallback drag look)
  touchLookSpeed: 0.006,
  joystickRadius: 50,      // px
  stepLerp: 9,             // how fast the eye follows tier / stage steps
  fov: 70,
  flySeconds: 1.2,         // overview <-> walk camera flight
  entryInset: 1.0,         // start this far inside a room's door
  spawn: { from: 'EXIT-S1', inset: 1.6 },   // "Walk" button starts at the main entrance
  thirdPerson: true,       // walk as a visible student (V switches to first person)
  followDistance: 3.0,     // third-person camera distance behind the student
  followLift: 0.4,         // ... and height above the eyes
  shoulder: 0.45,          // ... and to the right (over-the-shoulder view)
};

// Wayfinding
CONFIG.route = {
  walkingSpeed: 1.3,       // m/s, for the walking-time estimate
  width: 0.42,
  lift: 0.06,              // height above the floor
  chevronSpacing: 0.7,     // m between chevrons
  flowSpeed: 1.2,          // m/s the chevrons flow toward the destination
  colors: { exit: '#16b45a', to: '#2f7bf6' },
  pinStart: '#1f2328',     // map pin at the start (campus overview)
  startNode: 'EXIT-S1',    // "Take me to ..." starts at the main entrance in overview
};
// Evacuation view: the notebook's §11 blue colormap (near -> far)
CONFIG.evac = {
  colormap: ['#86b6ef', '#3987e5', '#1c5cab', '#0d366b'],
  other: '#e9e7e2',        // spaces without a door of their own (corridors, courtyards)
};

// Evacuation simulation (free flow, no congestion)
CONFIG.sim = {
  occupancy: 0.35,         // share of seats that are occupied
  speed: 1.3,              // m/s, same as the walking-time estimate
  speedJitter: 0.15,       // ± share of the speed
  reaction: 3,             // s: people start moving within this time
  speedup: 3,              // simulation runs this many times faster than real time
  radius: 0.17, height: 1.7,
  colors: ['#e4572e', '#f3a712', '#29335c', '#669bbc', '#a8c686', '#c1121f', '#3a86ff'],
};

// Cinematic intro
CONFIG.intro = { duskBackground: '#17181d', duskGround: '#2a2b30' };

// The campus (Buildings A and B, campus.json). Everything here is look only: the ground, the plaza,
// the bases under the buildings, the trees and the outside steps are decoration, not survey data.
CONFIG.campus = {
  // which part of each plaque photo is shown, [minX, minY, maxX, maxY] in meters (they overlap)
  planParts: {
    A: [[-99, -99, 61, 35.5], [61, -99, 99, 38.4]],
    B: [[-99, 35.5, 61, 99], [61, 38.4, 99, 99]],
  },
  linkColor: '#ffe2a3',
  buildingDir: [0.16, 1.0, 0.72],  // ... and one building
  routeDir: [0.3, 1.15, 0.8],  // camera direction when it frames a route
  // ready-made routes under the search fields
  examples: [['Room A104', 'Room B108'], ['Room A109', 'Room B111'], ['Meeting Room (N)', 'Office (Dr. Essam)']],
  maxDistance: 270,
  pixelRatioMax: 1.5,          // sharp enough on high-DPI screens; adapts down to 1 (see main.js)
  spawnInset: 4.2,             // "Walk" starts this far inside the main entrance
  fitMargin: 0.95,             // share of the screen a framed building may fill
  near: 0.5, far: 1400,        // overview camera (walk mode uses 0.1)
  flySeconds: 1.6,
  buildingLabelDistance: 85,   // building names show from this far away
  shadowMapSize: 2048,
  sky: { top: '#5f9bd6', middle: '#b9d8ee', bottom: '#e3ecee', dusk: '#17181d', duskLow: '#3a2a2c', radius: 900 },
  ground: '#a9bf8c', apron: '#c9ccd2', groundRadius: 420,
  base: { wall: '#d9ccb4', joint: '#b9aa8e', plinth: '#8d8271', band: '#a8192e', panel: 3.0 },
  deck: '#cfc6b6', column: '#efe6d4', gold: '#d9a92b', glow: '#ffd98a',
  paving: '#dccfb6',
  treesOutside: 90, treesPlaza: 14,
  halo: { radius: 6.12, height: 3.75, posts: 8 },     // light ring over the rotunda (decoration)
  steps: { rise: 0.175, going: 0.3, width: 3.2, landing: 1.8 },   // outside steps at A's exits (assumed)
};

// The student you walk with (third person)
CONFIG.avatar = {
  shirt: '#a8192e', trousers: '#2b2f3a', shoes: '#f2f2f2', skin: '#c99a76', hair: '#1d1a18', backpack: '#c9a227',
  sole: '#8a8f96', pocket: '#8f721a', eyes: '#1b1410', lips: '#9a5a4a',
  turnRate: 10,
};
