<template>
  <div class="leice-chart" :style="{ width: width + 'px' }">
    <canvas ref="cv" :width="width" :height="height"></canvas>
  </div>
</template>

<script>
// Shared Canvas 2D renderer for the 16 registered components (Vue 3 Options API).
// Draws real data only; 999 / <=-999 / null are treated as missing and never drawn.
export default {
  name: 'LeiceCanvasChart',
  props: {
    kind: { type: String, required: true },
    payload: { type: Object, default: () => ({}) },
    width: { type: Number, default: 480 },
    height: { type: Number, default: 260 }
  },
  watch: {
    payload: { handler() { this.render() }, deep: true },
    kind() { this.render() }
  },
  mounted() { this.render() },
  methods: {
    isMissing(v) {
      return v === null || v === undefined || v === '' || Number.isNaN(Number(v)) || Number(v) === 999 || Number(v) <= -999;
    },
    ctx2d() {
      const c = this.$refs.cv;
      if (!c) return null;
      const g = c.getContext('2d');
      g.clearRect(0, 0, c.width, c.height);
      g.fillStyle = '#020617';
      g.fillRect(0, 0, c.width, c.height);
      return g;
    },
    color(v, lo, hi) {
      const t = Math.max(0, Math.min(1, (Number(v) - lo) / Math.max(1e-9, hi - lo)));
      const r = Math.round(15 + t * 240), g2 = Math.round(200 - t * 120), b = Math.round(180 - t * 120);
      return 'rgb(' + r + ',' + g2 + ',' + b + ')';
    },
    render() {
      const g = this.ctx2d();
      if (!g) return;
      const p = this.payload || {};
      const fn = this['draw_' + this.kind];
      if (typeof fn === 'function') fn(g, p);
    },
    draw_profile(g, p) {
      const hs = p.heightArr || [], vs = p.values || [];
      if (!hs.length) return;
      let lo = Infinity, hi = -Infinity;
      vs.forEach(v => { if (!this.isMissing(v)) { lo = Math.min(lo, v); hi = Math.max(hi, v); } });
      if (!isFinite(lo)) return;
      g.strokeStyle = '#38bdf8'; g.lineWidth = 1.8; g.beginPath();
      let down = false;
      for (let i = 0; i < hs.length; i++) {
        const v = vs[i];
        if (this.isMissing(v)) { down = false; continue; }
        const x = 36 + (Number(v) - lo) / Math.max(1e-9, hi - lo) * (this.width - 60);
        const y = this.height - 22 - i / Math.max(1, hs.length - 1) * (this.height - 40);
        if (!down) { g.moveTo(x, y); down = true; } else { g.lineTo(x, y); }
      }
      g.stroke();
    },
    draw_dual(g, p) {
      const a = p.a || [], b = p.b || [], n = Math.max(a.length, b.length);
      if (!n) return;
      const plot = (arr, color) => {
        g.strokeStyle = color; g.lineWidth = 1.6; g.beginPath();
        for (let i = 0; i < arr.length; i++) {
          if (this.isMissing(arr[i])) continue;
          const x = 30 + i / Math.max(1, n - 1) * (this.width - 50);
          const y = this.height - 20 - Number(arr[i]) / 100 * (this.height - 40);
          i === 0 ? g.moveTo(x, y) : (g.lineTo(x, y));
        }
        g.stroke();
      };
      plot(a, '#f59e0b'); plot(b, '#22d3ee');
    },
    draw_heatmap(g, p) {
      const m = p.matrix || [];
      if (!m.length) return;
      const rows = m.length, cols = m[0].length;
      const cw = (this.width - 8) / cols, ch = (this.height - 8) / rows;
      for (let r = 0; r < rows; r++) {
        for (let c = 0; c < cols; c++) {
          const v = m[r][c];
          if (this.isMissing(v)) continue;
          g.fillStyle = this.color(v, p.lo !== undefined ? p.lo : -6, p.hi !== undefined ? p.hi : 20);
          g.fillRect(4 + c * cw, 4 + (rows - 1 - r) * ch, Math.ceil(cw), Math.ceil(ch));
        }
      }
    },
    draw_polar(g, p) {
      const cx = this.width / 2, cy = this.height / 2, R = Math.min(cx, cy) - 10;
      const m = p.matrix || [];
      const rings = m.length, gates = rings ? m[0].length : 0;
      if (rings && gates) {
        for (let i = 0; i < rings; i++) {
          for (let j = 0; j < gates; j++) {
            const v = m[i][j];
            if (this.isMissing(v)) continue;
            const a0 = i / rings * Math.PI * 2, a1 = (i + 1) / rings * Math.PI * 2;
            const r0 = j / gates * R, r1 = (j + 1) / gates * R;
            g.beginPath();
            g.arc(cx, cy, r1, a0, a1);
            g.arc(cx, cy, r0, a1, a0, true);
            g.closePath();
            g.fillStyle = this.color(v, -8, 8);
            g.fill();
          }
        }
      }
      g.strokeStyle = '#1e3a5f'; g.lineWidth = 1;
      for (let k = 1; k <= 4; k++) { g.beginPath(); g.arc(cx, cy, R * k / 4, 0, Math.PI * 2); g.stroke(); }
      for (let a = 0; a < 360; a += 30) {
        const rad = a * Math.PI / 180;
        g.beginPath(); g.moveTo(cx, cy); g.lineTo(cx + R * Math.cos(rad), cy - R * Math.sin(rad)); g.stroke();
      }
    },
    draw_bars(g, p) {
      const vs = p.values || [], lb = p.labels || [];
      if (!vs.length) return;
      const bw = (this.width - 30) / vs.length;
      for (let i = 0; i < vs.length; i++) {
        if (this.isMissing(vs[i])) continue;
        const h = Math.max(1, Number(vs[i]) / Math.max(1e-9, p.hi || 20) * (this.height - 40));
        g.fillStyle = i % 2 ? '#38bdf8' : '#34d399';
        g.fillRect(15 + i * bw + 1, this.height - 20 - h, Math.max(1, bw - 3), h);
      }
      g.fillStyle = '#94a3b8'; g.font = '10px sans-serif';
      lb.slice(0, 8).forEach((t, i) => g.fillText(String(t).slice(0, 6), 15 + i * bw, this.height - 6));
    },
    draw_gauge(g, p) {
      const cx = this.width / 2, cy = this.height * 0.7, R = Math.min(cx, cy) - 12;
      const v = Number(p.value) || 0, max = Number(p.max) || 100;
      const t = Math.max(0, Math.min(1, v / max));
      g.lineWidth = 14; g.strokeStyle = '#1e293b';
      g.beginPath(); g.arc(cx, cy, R, Math.PI, Math.PI * 2); g.stroke();
      g.strokeStyle = t < 0.34 ? '#10b981' : (t < 0.67 ? '#fbbf24' : '#f43f5e');
      g.beginPath(); g.arc(cx, cy, R, Math.PI, Math.PI + Math.PI * t); g.stroke();
      g.fillStyle = '#e2e8f0'; g.font = 'bold 20px sans-serif'; g.textAlign = 'center';
      g.fillText(String(Math.round(v)), cx, cy - 6);
      g.font = '11px sans-serif'; g.fillStyle = '#94a3b8'; g.fillText('/ ' + max, cx, cy + 12);
      g.textAlign = 'start';
    },
    draw_scatter(g, p) {
      const pts = p.points || [];
      if (!pts.length) return;
      pts.forEach(pt => {
        if (this.isMissing(pt[0]) || this.isMissing(pt[1])) return;
        const x = 20 + Number(pt[0]) / 100 * (this.width - 40);
        const y = this.height - 20 - Number(pt[1]) / 100 * (this.height - 40);
        g.beginPath(); g.arc(x, y, 3.2, 0, Math.PI * 2); g.fillStyle = '#22d3ee'; g.fill();
      });
    },
    draw_iso(g, p) {
      const layers = p.layers || [];
      if (!layers.length) return;
      const n = layers.length, stepY = (this.height - 70) / Math.max(1, n);
      layers.forEach((ly, li) => {
        const y0 = 40 + li * stepY, skew = 28;
        g.beginPath(); g.moveTo(30, y0); g.lineTo(this.width - 60, y0 - 12);
        g.lineTo(this.width - 30, y0 + 10); g.lineTo(60, y0 + 22); g.closePath();
        g.fillStyle = 'rgba(56,189,248,' + (0.06 + li * 0.03) + ')'; g.fill();
        g.strokeStyle = '#0ea5e9'; g.stroke();
        const prof = ly.profile || [];
        g.strokeStyle = ['#34d399', '#fbbf24', '#f43f5e', '#a855f7'][li % 4];
        g.beginPath();
        prof.forEach((v, i) => {
          if (this.isMissing(v)) return;
          const x = 40 + i / Math.max(1, prof.length - 1) * (this.width - 100);
          const y = y0 + 8 - Number(v) / 25 * 14;
          i === 0 ? g.moveTo(x, y) : g.lineTo(x, y);
        });
        g.stroke();
        g.fillStyle = '#94a3b8'; g.font = '10px sans-serif';
        g.fillText(String(ly.label || ''), 8, y0 + 4);
      });
    },
    draw_barbs(g, p) {
      const m = p.matrix || [];
      if (!m.length) return;
      const rows = m.length, cols = m[0].length;
      const sx = (this.width - 30) / Math.max(1, cols), sy = (this.height - 30) / Math.max(1, rows);
      for (let r = 0; r < rows; r++) {
        for (let c = 0; c < cols; c++) {
          const v = m[r][c];
          if (this.isMissing(v)) continue;
          const x = 15 + c * sx, y = 15 + r * sy;
          const len = 6 + Math.min(10, Math.abs(Number(v)) / 3);
          g.strokeStyle = '#38bdf8'; g.lineWidth = 1.2;
          g.beginPath(); g.moveTo(x, y); g.lineTo(x, y - len); g.stroke();
          g.fillStyle = '#38bdf8'; g.beginPath(); g.arc(x, y, 1.4, 0, Math.PI * 2); g.fill();
        }
      }
    }
  }
};
</script>
