// Kleine lijngrafieken voor gyro en versnelling (x, y, z).

export const AXIS_COLORS = ['#eb5757', '#4cb782', '#4ea7fc'];
const LENGTH = 150;

export class Spark {
  constructor(canvas, minSpan) {
    this.canvas = canvas;
    this.ctx = canvas.getContext('2d');
    this.minSpan = minSpan;   // kleinste schaal, zodat ruis niet enorm lijkt
    this.data = [[], [], []];
    new ResizeObserver(() => this._resize()).observe(canvas);
    this._resize();
  }

  reset() { this.data = [[], [], []]; this.draw(); }

  push(values) {
    values.forEach((v, i) => {
      this.data[i].push(v);
      if (this.data[i].length > LENGTH) this.data[i].shift();
    });
    this.draw();
  }

  _resize() {
    const r = this.canvas.getBoundingClientRect();
    this.dpr = Math.min(window.devicePixelRatio || 1, 2);
    this.canvas.width = Math.round(r.width * this.dpr);
    this.canvas.height = Math.round(r.height * this.dpr);
    this.w = r.width; this.h = r.height;
    this.draw();
  }

  draw() {
    const { ctx, w, h } = this;
    if (!w) return;
    ctx.setTransform(this.dpr, 0, 0, this.dpr, 0, 0);
    ctx.clearRect(0, 0, w, h);
    let peak = this.minSpan;
    for (const s of this.data) for (const v of s) peak = Math.max(peak, Math.abs(v));
    const mid = h / 2, k = (h / 2 - 6) / peak;

    ctx.strokeStyle = window.CFTheme.color('--chart-line');
    ctx.beginPath(); ctx.moveTo(0, mid + 0.5); ctx.lineTo(w, mid + 0.5); ctx.stroke();
    ctx.fillStyle = window.CFTheme.color('--faint');
    ctx.font = '9.5px ui-monospace, monospace';
    ctx.fillText(`±${peak < 10 ? peak.toFixed(1) : peak.toFixed(0)}`, 5, 11);

    this.data.forEach((s, i) => {
      if (s.length < 2) return;
      ctx.strokeStyle = AXIS_COLORS[i];
      ctx.lineWidth = 1.25;
      ctx.beginPath();
      s.forEach((v, j) => {
        const x = w - (s.length - 1 - j) * (w / (LENGTH - 1));
        const y = mid - v * k;
        j ? ctx.lineTo(x, y) : ctx.moveTo(x, y);
      });
      ctx.stroke();
    });
  }
}
