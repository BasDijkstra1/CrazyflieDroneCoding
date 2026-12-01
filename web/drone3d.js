// 3D-weergave van een Crazyflie 2.1, met de decks die er echt op zitten.
// Eenheden in de scène: 1 = 1 cm.
// Assen: Crazyflie x (vooruit) = three x, Crazyflie z (omhoog) = three y,
// Crazyflie y (links) = three -z.

import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';

// Staat de neus bij versnellen de verkeerde kant op? Zet dit op -1.
const PITCH_SIGN = 1;
const MAX_RANGE_CM = 200;

const SENSORS = {
  front: { origin: [1.75, 1.45, 0], dir: [1, 0, 0] },
  back:  { origin: [-1.75, 1.45, 0], dir: [-1, 0, 0] },
  left:  { origin: [0, 1.45, -1.75], dir: [0, 0, -1] },
  right: { origin: [0, 1.45, 1.75], dir: [0, 0, 1] },
  up:    { origin: [0, 1.75, 0], dir: [0, 1, 0] },
  down:  { origin: [0, -0.75, 0], dir: [0, -1, 0] },
};

const COLORS = { near: 0xeb5757, mid: 0xf2c94c, far: 0x4cb782, border: 0x2d7bff };

function mat(color, opts = {}) {
  return new THREE.MeshStandardMaterial({ color, roughness: 0.55, metalness: 0.1, ...opts });
}

function box(w, h, d, material, x = 0, y = 0, z = 0) {
  const m = new THREE.Mesh(new THREE.BoxGeometry(w, h, d), material);
  m.position.set(x, y, z);
  return m;
}

function cylinder(r, h, material, x = 0, y = 0, z = 0, segments = 24) {
  const m = new THREE.Mesh(new THREE.CylinderGeometry(r, r, h, segments), material);
  m.position.set(x, y, z);
  return m;
}

function buildProp(color) {
  const g = new THREE.Group();
  const blade = mat(color, { roughness: 0.4 });
  for (const s of [1, -1]) {
    const b = box(2.25, 0.06, 0.42, blade, s * 1.2, 0, 0);
    b.rotation.x = s * 0.25;           // kleine spoed, zodat het op een propeller lijkt
    g.add(b);
  }
  g.add(cylinder(0.28, 0.35, mat(0x222428), 0, 0.05, 0, 16));
  const disc = new THREE.Mesh(
    new THREE.CircleGeometry(2.4, 40),
    new THREE.MeshBasicMaterial({ color, transparent: true, opacity: 0, depthWrite: false, side: THREE.DoubleSide }),
  );
  disc.rotation.x = -Math.PI / 2;
  g.add(disc);
  g.userData.disc = disc;
  return g;
}

// ------------------------------------------------------------ decks
// Vormen naar de foto's en maten op bitcraze.io, vereenvoudigd in dezelfde stijl als de drone.
// Welk deck boven of onder zit: zoals Bitcraze het aanraadt. Het Flow deck en de Z-ranger zitten
// altijd onderaan (ze moeten de vloer zien), de Multi-ranger altijd bovenaan.

const TOP_ORDER = ['bcBuzzer', 'bcUSD', 'bcAI', 'bcLoco', 'bcActiveMarker', 'bcColorLedTop', 'bcLighthouse4', 'bcMultiranger'];
const BOTTOM_ORDER = ['bcLedRing', 'bcColorLedBot', 'bcZRanger', 'bcZRanger2', 'bcFlow', 'bcFlow2'];
const DEFAULT_DECKS = ['bcFlow2', 'bcMultiranger'];   // zolang we niet weten wat erop zit
const STEP = 0.6;                                     // cm tussen twee decks (de pinnen)

function glowMat(color, base = 0.25) {
  const m = new THREE.MeshStandardMaterial({ color: 0x111111, emissive: color, emissiveIntensity: base, roughness: 0.4 });
  m.userData.base = base;
  return m;
}

function lensMat(accent) {
  return new THREE.MeshStandardMaterial({ color: 0x111111, emissive: accent, emissiveIntensity: 0.35 });
}

function tof(black, lens, x, y, z, ry = 0, w = 0.62) {
  // VL53L1x-afstandssensor: zwart blokje met een lensje naar buiten
  const s = box(w, 0.32, 0.36, black, x, y, z);
  s.rotation.y = ry;
  const l = new THREE.Mesh(new THREE.CircleGeometry(0.08, 12), lens);
  l.position.set(w / 2 - 0.125, 0, 0);
  l.rotation.y = Math.PI / 2;
  s.add(l);
  return s;
}

const DECK_BUILDERS = {
  bcMultiranger(m, accent) {
    // Vierkant deck met vijf afstandssensoren: voor, achter, links, rechts en omhoog
    const g = new THREE.Group();
    const lens = lensMat(accent);
    g.add(box(3.1, 0.12, 3.1, m.pcb));
    g.add(tof(m.black, lens, 1.4, 0.1, 0, 0));
    g.add(tof(m.black, lens, -1.4, 0.1, 0, Math.PI));
    g.add(tof(m.black, lens, 0, 0.1, -1.4, Math.PI / 2));
    g.add(tof(m.black, lens, 0, 0.1, 1.4, -Math.PI / 2));
    const top = tof(m.black, lens, 0, 0.22, 0, 0);
    top.rotation.z = Math.PI / 2;
    g.add(top);
    g.userData.ranger = 0.1;
    return g;
  },
  bcFlow2(m, accent) {
    // Klein deck onder de drone: optische sensor (PMW3901) en hoogtemeter (VL53L1x)
    const g = new THREE.Group();
    const lens = lensMat(accent);
    g.add(box(2.1, 0.1, 2.1, m.pcb));
    g.add(box(0.5, 0.22, 0.5, m.black, 0.35, -0.12, 0));
    g.add(cylinder(0.14, 0.15, lens, 0.35, -0.25, 0, 12));
    g.add(box(0.36, 0.2, 0.3, m.black, -0.45, -0.1, 0));
    g.userData.floor = -0.3;
    return g;
  },
  bcZRanger2(m, accent) {
    // Alleen de hoogtemeter
    const g = new THREE.Group();
    g.add(box(2.1, 0.1, 2.1, m.pcb));
    const s = box(0.36, 0.2, 0.3, m.black, 0, -0.1, 0);
    const l = new THREE.Mesh(new THREE.CircleGeometry(0.08, 12), lensMat(accent));
    l.position.set(0, -0.101, 0);
    l.rotation.x = Math.PI / 2;
    s.add(l);
    g.add(s);
    g.userData.floor = -0.2;
    return g;
  },
  bcBuzzer(m) {
    // Klein deck (25 x 27 mm) met een platte ronde piëzo-zoemer
    const g = new THREE.Group();
    g.add(box(2.5, 0.1, 2.7, m.pcb));
    g.add(cylinder(0.62, 0.3, mat(0x1d1f23, { roughness: 0.3 }), 0, 0.2, 0, 32));
    g.add(cylinder(0.12, 0.31, mat(0x0b0c0e), 0, 0.2, 0, 16));     // geluidsgaatje
    return g;
  },
  bcUSD(m) {
    // Micro SD deck: metalen kaarthouder, de kaart steekt er aan de achterkant uit
    const g = new THREE.Group();
    g.add(box(2.3, 0.1, 2.6, m.pcb));
    g.add(box(1.25, 0.16, 1.2, m.metal, -0.3, 0.13, 0));
    g.add(box(1.1, 0.08, 1.0, mat(0x2d4fa3), -0.95, 0.12, 0));
    return g;
  },
  bcAI(m, accent) {
    // AI-deck: lang deck (52 x 30 mm), camera vooraan, GAP8-chip en ESP32-module (zilveren kapje)
    const g = new THREE.Group();
    g.add(box(5.2, 0.12, 3.0, m.pcb));
    const cam = box(0.7, 0.55, 0.7, m.black, 2.2, 0.33, 0);
    const lens = new THREE.Mesh(new THREE.CylinderGeometry(0.2, 0.2, 0.25, 20), lensMat(accent));
    lens.rotation.z = Math.PI / 2;
    lens.position.set(0.45, 0.05, 0);
    cam.add(lens);
    g.add(cam);
    g.add(box(0.75, 0.12, 0.75, m.black, 0.6, 0.12, 0));                    // GAP8
    g.add(box(1.4, 0.22, 1.0, m.metal, -1.3, 0.17, 0.2));                  // ESP32 (NINA)
    const led = glowMat(0x37e36b, 0.5);
    g.add(box(0.12, 0.08, 0.12, led, -0.2, 0.1, -1.1));
    g.add(box(0.12, 0.08, 0.12, led, 0.1, 0.1, -1.1));
    g.userData.glow = [led];
    return g;
  },
  bcLighthouse4(m) {
    // Lighthouse deck: vier lichtsensoren in de hoeken
    const g = new THREE.Group();
    g.add(box(3.1, 0.12, 3.1, m.pcb));
    for (const [x, z] of [[1.15, 1.15], [1.15, -1.15], [-1.15, 1.15], [-1.15, -1.15]]) {
      g.add(box(0.5, 0.2, 0.5, m.black, x, 0.15, z));
      g.add(box(0.3, 0.02, 0.3, mat(0x6f7480, { metalness: 0.4, roughness: 0.2 }), x, 0.26, z));
    }
    return g;
  },
  bcLoco(m) {
    // Loco deck: UWB-module (DWM1000) met de antenne naar voren
    const g = new THREE.Group();
    g.add(box(3.1, 0.12, 3.1, m.pcb));
    g.add(box(1.6, 0.25, 2.2, m.metal, -0.4, 0.18, 0));
    g.add(box(0.8, 0.12, 1.4, m.white, 1.05, 0.12, 0));
    return g;
  },
  bcActiveMarker(m) {
    // Active marker deck: vier infrarood-LED's op pootjes
    const g = new THREE.Group();
    g.add(box(3.1, 0.12, 3.1, m.pcb));
    const ir = glowMat(0x9b2d2d, 0.3);
    for (const [x, z] of [[1.3, 0], [-1.3, 0], [0, 1.3], [0, -1.3]]) {
      g.add(cylinder(0.1, 0.6, m.black, x, 0.35, z, 10));
      const led = new THREE.Mesh(new THREE.SphereGeometry(0.2, 12, 8), ir);
      led.position.set(x, 0.75, z);
      g.add(led);
    }
    g.userData.glow = [ir];
    return g;
  },
  bcLedRing(m, accent) {
    // LED-ring deck: rond, 12 RGB-LED's naar beneden en 2 witte koplampen naar voren
    const g = new THREE.Group();
    g.add(cylinder(1.65, 0.1, m.pcb, 0, 0, 0, 40));
    const rgb = glowMat(accent, 0.15);
    for (let i = 0; i < 12; i++) {
      const a = (i / 12) * Math.PI * 2;
      g.add(box(0.32, 0.14, 0.32, rgb, Math.cos(a) * 1.3, -0.1, Math.sin(a) * 1.3));
    }
    const head = glowMat(0xffffff, 0.1);
    for (const z of [0.35, -0.35]) g.add(box(0.2, 0.3, 0.3, head, 1.55, 0, z));
    g.userData.glow = [rgb, head];
    return g;
  },
  bcColorLedBot(m, accent) {
    // Color LED deck: één felle LED onder een ronde lichtkap
    const g = new THREE.Group();
    g.add(box(3.4, 0.1, 3.4, m.pcb));
    const dome = new THREE.Mesh(new THREE.SphereGeometry(1.1, 28, 14, 0, Math.PI * 2, 0, Math.PI / 2),
      new THREE.MeshStandardMaterial({ color: 0xf2f2f2, emissive: accent, emissiveIntensity: 0.1,
                                       transparent: true, opacity: 0.85, roughness: 0.8 }));
    dome.material.userData.base = 0.1;
    dome.rotation.x = Math.PI;               // kap naar beneden
    g.add(dome);
    g.userData.glow = [dome.material];
    g.userData.depth = 1.15;
    return g;
  },
};
DECK_BUILDERS.bcFlow = DECK_BUILDERS.bcFlow2;
DECK_BUILDERS.bcZRanger = DECK_BUILDERS.bcZRanger2;
DECK_BUILDERS.bcColorLedTop = (m, accent) => {
  const g = DECK_BUILDERS.bcColorLedBot(m, accent);
  g.children[1].rotation.x = 0;              // kap naar boven
  g.userData.depth = 0.1;
  g.userData.height = 1.15;
  return g;
};

function addDecks(drone, decks, accent, m) {
  const ids = decks || DEFAULT_DECKS;
  drone.userData.glow = [];
  drone.userData.sensors = { ranger: null, floor: null };
  let top = 1.38;
  for (const id of TOP_ORDER.filter(d => ids.includes(d))) {
    const g = DECK_BUILDERS[id](m, accent);
    g.position.y = top;
    drone.add(g);
    if (g.userData.ranger !== undefined) drone.userData.sensors.ranger = top + g.userData.ranger;
    drone.userData.glow.push(...(g.userData.glow || []));
    top += Math.max(STEP, (g.userData.height ?? 0) + 0.2);   // de lichtkap van de Color LED is hoog
  }
  // Onbekende decks (servo, GPS, ...): een kaal printje bovenop
  for (const id of ids.filter(d => !TOP_ORDER.includes(d) && !BOTTOM_ORDER.includes(d))) {
    drone.add(box(2.6, 0.1, 2.6, m.pcb, 0, top, 0));
    top += STEP;
  }
  let bottom = -0.55, lowest = -1.1;
  for (const id of BOTTOM_ORDER.filter(d => ids.includes(d))) {
    const g = DECK_BUILDERS[id](m, accent);
    g.position.y = bottom;
    drone.add(g);
    if (g.userData.floor !== undefined) drone.userData.sensors.floor = bottom + g.userData.floor;
    drone.userData.glow.push(...(g.userData.glow || []));
    lowest = Math.min(lowest, bottom - (g.userData.depth ?? 0.3));
    bottom -= Math.max(STEP, (g.userData.depth ?? 0) + 0.2);
  }
  drone.userData.bottom = lowest;
}

function buildCrazyflie(accent, decks) {
  const drone = new THREE.Group();
  const pcb = mat(0x17191d, { roughness: 0.45 });
  const pcbEdge = mat(0x2a2d33);
  const white = mat(0xe9e9e6, { roughness: 0.7 });
  const metal = mat(0xb9bcc2, { metalness: 0.8, roughness: 0.3 });
  const black = mat(0x0b0c0e, { roughness: 0.3 });
  const gold = mat(0xc9a74a, { metalness: 0.9, roughness: 0.35 });

  // Hoofdprintplaat
  drone.add(box(3.3, 0.16, 3.3, pcb));
  drone.add(box(1.0, 0.12, 1.0, black, 0.2, 0.14, 0));  // MCU
  // Pijl naar voren
  const arrow = new THREE.Mesh(new THREE.ConeGeometry(0.35, 0.8, 3),
    new THREE.MeshBasicMaterial({ color: accent }));
  arrow.rotation.z = -Math.PI / 2;
  arrow.position.set(1.3, 0.12, 0);
  arrow.scale.y = 0.6;
  drone.add(arrow);

  // Armen, motoren, propellers. X-opstelling. Volgorde zoals de Crazyflie (voor = +x, rechts = +z):
  // M1 rechtsvoor, M2 rechtsachter, M3 linksachter, M4 linksvoor. Voor zijn dus M4 en M1.
  // De lijst is op volgorde M1..M4, zodat motor i in de 3D-weergave ook motor i van de drone is.
  drone.userData.props = [];
  const R = 4.6;
  [-45, -135, 135, 45].forEach((deg, i) => {
    const a = THREE.MathUtils.degToRad(deg);
    const cx = Math.cos(a), cz = -Math.sin(a);
    const arm = box(R - 1.2, 0.16, 0.55, pcbEdge, cx * (R / 2 + 0.3), 0, cz * (R / 2 + 0.3));
    arm.rotation.y = a;
    drone.add(arm);
    drone.add(cylinder(0.55, 1.15, white, cx * R, -0.25, cz * R));     // motorhouder
    drone.add(cylinder(0.36, 0.95, metal, cx * R, 0.55, cz * R));      // motor
    const front = cx > 0;
    const prop = buildProp(front ? accent : 0x3a3d44);
    prop.position.set(cx * R, 1.12, cz * R);
    prop.userData.dir = i % 2 === 0 ? 1 : -1;
    drone.add(prop);
    drone.userData.props.push(prop);
  });

  // LED's: rood en groen voor, blauw achter
  drone.userData.leds = [];
  [[45, 0xff3b3b], [-45, 0x37e36b], [135, 0x3b8bff], [-135, 0x3b8bff]].forEach(([deg, c]) => {
    const a = THREE.MathUtils.degToRad(deg);
    const led = new THREE.Mesh(new THREE.SphereGeometry(0.17, 12, 8),
      new THREE.MeshStandardMaterial({ color: c, emissive: c, emissiveIntensity: 0.6 }));
    led.position.set(Math.cos(a) * 3.3, 0.14, -Math.sin(a) * 3.3);
    drone.add(led);
    drone.userData.leds.push(led);
  });

  // Accu bovenop
  drone.add(box(2.9, 0.72, 1.65, mat(0x2b3038, { roughness: 0.35, metalness: 0.3 }), 0, 0.52, 0));
  drone.add(box(2.92, 0.08, 1.67, mat(0xcfd3da), 0, 0.88, 0));

  // Deck-headers links en rechts
  for (const s of [1, -1]) {
    drone.add(box(2.7, 1.1, 0.26, black, 0, 0.66, s * 1.42));
    for (let k = -4; k <= 4; k++) drone.add(box(0.07, 0.25, 0.07, gold, k * 0.3, 1.25, s * 1.42));
  }

  // Decks: welke erop zitten bepaalt hoe de drone eruitziet. Bovenop en eronder stapelen ze op elkaar.
  addDecks(drone, decks, accent, { pcb, black, white, metal, gold });

  return drone;
}

export class Drone3D {
  // Vloer, mist en schaduw passend bij licht of donker
  _applyTheme() {
    if (!window.CFTheme) return;
    const get = n => window.CFTheme.color(n);
    const col = n => { const v = get(n); return v ? new THREE.Color(v) : null; };
    const fog = col('--scene-fog');
    if (fog) this.scene.fog.color.copy(fog);
    const mats = Array.isArray(this.grid.material) ? this.grid.material : [this.grid.material];
    const g1 = col('--scene-grid-1'), g2 = col('--scene-grid-2');
    if (g1) mats[0].color.copy(g1);
    if (g2 && mats[1]) mats[1].color.copy(g2);
    const sh = parseFloat(get('--scene-shadow'));
    if (!isNaN(sh)) this.shadowBase = sh;
  }

  constructor(container) {
    this.container = container;
    this.renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
    this.renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    this.renderer.outputColorSpace = THREE.SRGBColorSpace;
    container.appendChild(this.renderer.domElement);

    this.scene = new THREE.Scene();
    this.scene.fog = new THREE.Fog(0x0f1011, 180, 520);
    this.camera = new THREE.PerspectiveCamera(38, 1, 0.5, 2000);
    this.camera.position.set(17, 11, 20);
    this.controls = new OrbitControls(this.camera, this.renderer.domElement);
    this.controls.enableDamping = true;
    this.controls.minDistance = 8;
    this.controls.maxDistance = 400;
    this.camMode = 'orbit';

    this.scene.add(new THREE.HemisphereLight(0xdfe6ff, 0x1a1b22, 1.1));
    const key = new THREE.DirectionalLight(0xffffff, 2.2);
    key.position.set(30, 60, 25);
    this.scene.add(key);
    const rim = new THREE.DirectionalLight(0x7170ff, 1.2);
    rim.position.set(-40, 10, -30);
    this.scene.add(rim);

    // Vloer met raster (beweegt mee met de positie, zo zie je de drone vliegen)
    this.floor = new THREE.Group();
    const grid = new THREE.GridHelper(600, 60, 0x2c2f36, 0x1a1c20);
    this.floor.add(grid);
    this.grid = grid;
    const shadow = new THREE.Mesh(
      new THREE.CircleGeometry(7, 40),
      new THREE.MeshBasicMaterial({ color: 0x000000, transparent: true, opacity: 0.45, depthWrite: false }),
    );
    shadow.rotation.x = -Math.PI / 2;
    shadow.position.y = 0.05;
    this.shadow = shadow;
    this.scene.add(this.floor);
    this.scene.add(shadow);
    this._applyTheme();
    window.addEventListener('themechange', () => this._applyTheme());

    this.accent = 0x4ea7fc;
    this.decks = null;
    this.drone = buildCrazyflie(this.accent, this.decks);
    this.scene.add(this.drone);
    this.drone.rotation.order = 'YZX';
    this._buildRays();

    this.target = { roll: 0, pitch: 0, yaw: 0, x: 0, y: 0, z: 0, motors: [0, 0, 0, 0], ranges: {}, border: {}, led: false };
    this.current = { roll: 0, pitch: 0, yaw: 0, z: 0 };
    this.clock = new THREE.Clock();

    new ResizeObserver(() => this._resize()).observe(container);
    this._resize();
    this.renderer.setAnimationLoop(() => this._frame());
  }

  setAccent(hex) {
    if (hex === this.accent) return;
    this.accent = hex;
    this._rebuild();
  }

  // decks: lijst met deck-namen zoals de firmware ze noemt (bcMultiranger, bcBuzzer, ...), of null als
  // we het nog niet weten. Dan staat er een drone met Flow deck en Multi-ranger.
  setDecks(decks) {
    const key = decks ? [...decks].sort().join(',') : null;
    if (key === (this.decks ? [...this.decks].sort().join(',') : null)) return;
    this.decks = decks ? [...decks] : null;
    this._rebuild();
  }

  _rebuild() {
    const rot = this.drone.rotation.clone();
    this.scene.remove(this.drone);
    const rays = this.rays;
    this.drone = buildCrazyflie(this.accent, this.decks);
    this.drone.rotation.order = 'YZX';
    this.drone.rotation.copy(rot);
    for (const key in rays) this.drone.add(rays[key].group);
    this.scene.add(this.drone);
    this._placeRays();
  }

  // Stralen vanaf de sensoren die er echt zijn: Multi-ranger rondom en omhoog, Flow/Z-ranger omlaag
  _placeRays() {
    const sn = this.drone.userData.sensors;
    for (const [key, ray] of Object.entries(this.rays)) {
      const y = key === 'down' ? sn.floor : sn.ranger;
      ray.present = y !== null;
      if (y !== null) ray.origin.y = key === 'up' ? y + 0.3 : y;
    }
  }

  setCameraMode(mode) {
    this.camMode = mode;
    this.controls.enabled = mode === 'orbit';
    if (mode === 'orbit') {
      this.camera.position.set(17, 11, 20);
      this.controls.target.set(0, 0, 0);
    }
  }

  _buildRays() {
    this.rays = {};
    for (const [key, s] of Object.entries(SENSORS)) {
      const group = new THREE.Group();
      const geom = new THREE.BufferGeometry().setFromPoints([new THREE.Vector3(), new THREE.Vector3()]);
      const line = new THREE.Line(geom, new THREE.LineBasicMaterial({ color: COLORS.far, transparent: true, opacity: 0.9 }));
      const plate = new THREE.Mesh(new THREE.PlaneGeometry(16, 16),
        new THREE.MeshBasicMaterial({ color: COLORS.far, transparent: true, opacity: 0.16, side: THREE.DoubleSide, depthWrite: false }));
      const edge = new THREE.LineSegments(new THREE.EdgesGeometry(plate.geometry),
        new THREE.LineBasicMaterial({ color: COLORS.far, transparent: true, opacity: 0.7 }));
      plate.add(edge);
      group.add(line, plate);
      this.drone.add(group);
      this.rays[key] = { group, line, plate, edge, origin: new THREE.Vector3(...s.origin), dir: new THREE.Vector3(...s.dir) };
    }
    this._placeRays();
  }

  update(t) {
    Object.assign(this.target, t);
  }

  _updateRays() {
    for (const [key, ray] of Object.entries(this.rays)) {
      const d = this.target.ranges[key];
      const valid = d !== null && d !== undefined && this.target.connected;
      const len = valid ? Math.min(d * 100, MAX_RANGE_CM) : MAX_RANGE_CM;
      const atBorder = !!(this.target.border && this.target.border[key]);
      const color = !valid ? 0x5c6068 : atBorder ? COLORS.border : key === 'down' ? 0x7170ff : d < 0.4 ? COLORS.near : d < 1.0 ? COLORS.mid : COLORS.far;
      const end = ray.origin.clone().addScaledVector(ray.dir, len);
      const pos = ray.line.geometry.attributes.position;
      pos.setXYZ(0, ray.origin.x, ray.origin.y, ray.origin.z);
      pos.setXYZ(1, end.x, end.y, end.z);
      pos.needsUpdate = true;
      ray.line.material.color.setHex(color);
      ray.line.material.opacity = valid ? 0.9 : 0.12;
      ray.line.visible = this.target.connected && ray.present;
      ray.plate.visible = ray.present && valid && d * 100 <= MAX_RANGE_CM && key !== 'down';
      ray.plate.position.copy(end);
      ray.plate.lookAt(this.drone.localToWorld(ray.origin.clone()));
      ray.plate.material.color.setHex(color);
      ray.edge.material.color.setHex(color);
    }
  }

  _frame() {
    const dt = Math.min(this.clock.getDelta(), 0.1);
    const t = this.target, c = this.current;
    const k = 1 - Math.exp(-dt * 12);          // soepel naar de nieuwe waarde
    const shortest = (a, b) => ((b - a + 540) % 360) - 180;
    c.roll += (t.roll - c.roll) * k;
    c.pitch += (t.pitch - c.pitch) * k;
    c.yaw += shortest(c.yaw, t.yaw) * k;
    c.z += (t.z - c.z) * k;

    const rad = THREE.MathUtils.degToRad;
    this.drone.rotation.set(rad(c.roll), rad(c.yaw), rad(c.pitch * PITCH_SIGN));

    // Vloer op de juiste hoogte, en meeschuiven met x/y
    const zcm = Math.max(c.z, 0) * 100;
    const feet = Math.min(this.drone.userData.bottom ?? -1.1, -1.1);   // laagste punt: motoren of onderste deck
    this.floor.position.set(-((t.x * 100) % 10), -zcm + feet, ((t.y * 100) % 10));
    this.shadow.position.y = -zcm + feet + 0.1;
    const s = 1 + zcm / 120;
    this.shadow.scale.set(s, s, s);
    this.shadow.material.opacity = (this.shadowBase ?? 0.45) / s;

    // Propellers
    this.drone.userData.props.forEach((p, i) => {
      const m = (t.motors[i] || 0) / 65535;
      p.rotation.y += p.userData.dir * m * dt * 160;
      p.userData.disc.material.opacity = Math.min(m * 0.35, 0.22);
    });
    this.drone.userData.leds.forEach(l => { l.material.emissiveIntensity = t.led ? 3 : 0.6; });
    // LED-ring, Color LED en de LED's van de AI-deck lichten op met de LED-knop
    this.drone.userData.glow.forEach(g => { g.emissiveIntensity = t.led ? 2.5 : g.userData.base ?? 0.25; });

    this._updateRays();

    if (this.camMode === 'chase') {
      const yaw = rad(c.yaw);
      this.camera.position.set(-Math.cos(yaw) * 32, 12, Math.sin(yaw) * 32);
      this.camera.lookAt(Math.cos(yaw) * 20, 0, -Math.sin(yaw) * 20);
    } else if (this.camMode === 'top') {
      this.camera.position.set(0, 70, 0.01);
      this.camera.lookAt(0, 0, 0);
    } else {
      this.controls.update();
    }
    this.renderer.render(this.scene, this.camera);
  }

  _resize() {
    const w = this.container.clientWidth, h = this.container.clientHeight;
    if (!w || !h) return;
    this.renderer.setSize(w, h, false);
    this.camera.aspect = w / h;
    this.camera.updateProjectionMatrix();
  }
}
