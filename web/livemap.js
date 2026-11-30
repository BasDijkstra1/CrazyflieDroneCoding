// Live kaart van bovenaf: zones, routes, gemeten muurpunten en de drones zelf.

const themeColor = (name, fallback) => (window.CFTheme && window.CFTheme.color(name)) || fallback;

const SENSOR_ANGLES = { front: 0, left: 90, back: 180, right: -90 };
const MAX_POINTS = 30000;

export class LiveMap {
  constructor(canvas) {
    this.canvas = canvas;
    this.ctx = canvas.getContext('2d');
    this.layer = document.createElement('canvas');   // muurpunten, alleen bijtekenen
    this.lctx = this.layer.getContext('2d');
    this.min = [-1, -2];
    this.max = [6, 4];
    this.drones = {};       // naam -> { color, zone, trail: [], points: [], pose }
    this.maxRange = 2.0;
    new ResizeObserver(() => this._resize()).observe(canvas);
    this._resize();
    const loop = () => { this.draw(); requestAnimationFrame(loop); };
    requestAnimationFrame(loop);
  }

  configure(cfg, colors) {
    this.min = cfg.map.min;
    this.max = cfg.map.max;
    this.maxRange = cfg.max_range;
    this.room = cfg.room || null;
    this.margin = cfg.margin || 0;
    const old = this.drones;
    this.drones = {};
    for (const [name, d] of Object.entries(cfg.drones)) {
      const prev = old[name];
      const r = cfg.border ? cfg.border.range : null;
      this.drones[name] = { color: colors[name], zone: d.zone,
        border: r && d.start ? [d.start[0] - r, d.start[1] - r, d.start[0] + r, d.start[1] + r] : null,
        trail: prev ? prev.trail : [], points: prev ? prev.points : [], pose: null };
    }
    this._resize();
  }

  clear() {
    for (const d of Object.values(this.drones)) { d.trail = []; d.points = []; }
    this.lctx.clearRect(0, 0, this.layer.width, this.layer.height);
  }

  update(name, t) {
    const d = this.drones[name];
    if (!d) return;
    if (t.x === null || !['connected', 'testing', 'flying', 'mission'].includes(t.status)) { d.pose = null; return; }
    d.pose = { x: t.x, y: t.y, yaw: t.yaw };
    const airborne = t.z > 0.08;
    if (!airborne) return;

    const last = d.trail[d.trail.length - 1];
    if (!last || Math.hypot(last[0] - t.x, last[1] - t.y) > 0.01) d.trail.push([t.x, t.y]);
    if (d.trail.length > 8000) d.trail.shift();

    for (const [sensor, off] of Object.entries(SENSOR_ANGLES)) {
      const r = t.ranges[sensor];
      if (r === null || r === undefined || r > this.maxRange) continue;
      const a = (t.yaw + off) * Math.PI / 180;
      const p = [t.x + Math.cos(a) * r, t.y + Math.sin(a) * r];
      if (d.points.length < MAX_POINTS) {
        d.points.push(p);
        this._dot(p);
      }
    }
  }

  // wereld (m) -> pixels
  _px(x, y) {
    return [this.ox + (x - this.min[0]) * this.scale, this.oy + (this.max[1] - y) * this.scale];
  }

  _dot(p) {
    // Muurpunten lichtgrijs, routes in de kleur van de drone
    const [x, y] = this._px(p[0], p[1]);
    this.lctx.fillStyle = themeColor('--trail', '#d0d4da');
    this.lctx.globalAlpha = 0.5;
    this.lctx.fillRect(x * this.dpr - this.dpr, y * this.dpr - this.dpr, 2 * this.dpr, 2 * this.dpr);
  }

  _resize() {
    const r = this.canvas.getBoundingClientRect();
    if (!r.width || !r.height) return;
    this.dpr = Math.min(window.devicePixelRatio || 1, 2);
    this.w = r.width; this.h = r.height;
    for (const c of [this.canvas, this.layer]) {
      c.width = Math.round(r.width * this.dpr);
      c.height = Math.round(r.height * this.dpr);
    }
    const pad = 28;
    const spanX = this.max[0] - this.min[0], spanY = this.max[1] - this.min[1];
    this.scale = Math.min((this.w - pad * 2) / spanX, (this.h - pad * 2) / spanY);
    this.ox = (this.w - spanX * this.scale) / 2;
    this.oy = (this.h - spanY * this.scale) / 2;
    this.lctx.clearRect(0, 0, this.layer.width, this.layer.height);
    for (const d of Object.values(this.drones)) for (const p of d.points) this._dot(p);
  }

  draw() {
    const ctx = this.ctx;
    if (!this.w) return;
    ctx.setTransform(this.dpr, 0, 0, this.dpr, 0, 0);
    ctx.clearRect(0, 0, this.w, this.h);

    // Raster per 0,5 m, labels per meter
    ctx.lineWidth = 1;
    ctx.font = '10px ui-monospace, monospace';
    ctx.fillStyle = themeColor('--faint', '#5c6068');
    for (let x = Math.ceil(this.min[0] * 2) / 2; x <= this.max[0]; x += 0.5) {
      const [px] = this._px(x, 0);
      ctx.strokeStyle = Number.isInteger(x) ? themeColor('--grid-1', 'rgba(255,255,255,0.07)') : themeColor('--grid-2', 'rgba(255,255,255,0.03)');
      ctx.beginPath(); ctx.moveTo(px + 0.5, this.oy); ctx.lineTo(px + 0.5, this.oy + (this.max[1] - this.min[1]) * this.scale); ctx.stroke();
      if (Number.isInteger(x)) ctx.fillText(`${x}`, px + 3, this.h - 8);
    }
    for (let y = Math.ceil(this.min[1] * 2) / 2; y <= this.max[1]; y += 0.5) {
      const [, py] = this._px(0, y);
      ctx.strokeStyle = Number.isInteger(y) ? themeColor('--grid-1', 'rgba(255,255,255,0.07)') : themeColor('--grid-2', 'rgba(255,255,255,0.03)');
      ctx.beginPath(); ctx.moveTo(this.ox, py + 0.5); ctx.lineTo(this.ox + (this.max[0] - this.min[0]) * this.scale, py + 0.5); ctx.stroke();
      if (Number.isInteger(y)) ctx.fillText(`${y}`, 6, py - 3);
    }

    // Zones
    for (const d of Object.values(this.drones)) {
      const y0 = Math.max(d.zone[0], this.min[1]), y1 = Math.min(d.zone[1], this.max[1]);
      const [, pTop] = this._px(0, y1), [, pBot] = this._px(0, y0);
      ctx.fillStyle = d.color + '0d';
      ctx.fillRect(this.ox, pTop, (this.max[0] - this.min[0]) * this.scale, pBot - pTop);
    }
    const bounds = new Set();
    for (const d of Object.values(this.drones)) for (const z of d.zone) if (z > this.min[1] && z < this.max[1]) bounds.add(z);
    ctx.setLineDash([4, 4]);
    ctx.strokeStyle = themeColor('--grid-edge', 'rgba(255,255,255,0.18)');
    for (const z of bounds) {
      const [, py] = this._px(0, z);
      ctx.beginPath(); ctx.moveTo(this.ox, py); ctx.lineTo(this.ox + (this.max[0] - this.min[0]) * this.scale, py); ctx.stroke();
    }
    ctx.setLineDash([]);

    // Kamer (rood gestippeld) en de marge waarbinnen de drones blijven
    if (this.room) {
      const [x0, y0, x1, y1] = this.room;
      const rect = (a, b, c, d) => { const [px0, py1] = this._px(a, d), [px1, py0] = this._px(c, b); return [px0, py1, px1 - px0, py0 - py1]; };
      ctx.setLineDash([6, 4]);
      ctx.strokeStyle = 'rgba(235, 87, 87, 0.7)';
      ctx.strokeRect(...rect(x0, y0, x1, y1));
      ctx.setLineDash([2, 4]);
      ctx.strokeStyle = 'rgba(235, 87, 87, 0.3)';
      const m = this.margin;
      ctx.strokeRect(...rect(x0 + m, y0 + m, x1 - m, y1 - m));
      ctx.setLineDash([]);
    }

    // De border van elke drone: blauwe rand, daarbinnen mag hij vliegen
    for (const d of Object.values(this.drones)) {
      if (!d.border) continue;
      const [bx0, by0, bx1, by1] = d.border;
      const [px0, py1] = this._px(bx0, by0), [px1, py0] = this._px(bx1, by1);
      ctx.save();
      ctx.fillStyle = 'rgba(45, 123, 255, 0.05)';
      ctx.fillRect(px0, py0, px1 - px0, py1 - py0);
      ctx.strokeStyle = '#2d7bff';
      ctx.lineWidth = 2;
      ctx.strokeRect(px0, py0, px1 - px0, py1 - py0);
      ctx.restore();
    }

    // Muurpunten
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    ctx.drawImage(this.layer, 0, 0);
    ctx.setTransform(this.dpr, 0, 0, this.dpr, 0, 0);

    // Routes en drones
    for (const [name, d] of Object.entries(this.drones)) {
      if (d.trail.length > 1) {
        ctx.strokeStyle = d.color;
        ctx.globalAlpha = 0.9;
        ctx.lineWidth = 1.75;
        ctx.beginPath();
        d.trail.forEach(([x, y], i) => { const [px, py] = this._px(x, y); i ? ctx.lineTo(px, py) : ctx.moveTo(px, py); });
        ctx.stroke();
        ctx.globalAlpha = 1;
      }
      if (!d.pose) continue;
      const [px, py] = this._px(d.pose.x, d.pose.y);
      const a = -d.pose.yaw * Math.PI / 180;
      ctx.save();
      ctx.translate(px, py);
      ctx.rotate(a);
      ctx.fillStyle = d.color;
      ctx.beginPath(); ctx.moveTo(11, 0); ctx.lineTo(-7, 7); ctx.lineTo(-3, 0); ctx.lineTo(-7, -7); ctx.closePath(); ctx.fill();
      ctx.restore();
      ctx.fillStyle = themeColor('--text', '#f7f8f8');
      ctx.font = '600 11px Inter, system-ui, sans-serif';
      ctx.fillText(name, px + 10, py - 10);
    }
  }
}
