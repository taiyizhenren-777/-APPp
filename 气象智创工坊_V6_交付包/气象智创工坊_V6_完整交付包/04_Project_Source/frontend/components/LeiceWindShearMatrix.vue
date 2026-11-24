<template>
  <leice-canvas-chart kind="heatmap" :payload="payload" />
</template>

<script>
// New component: wind shear matrix over height and time (wind-shear-analyzer).
// Vue 3 Options API, real Canvas rendering, 999 treated as missing.
import LeiceCanvasChart from './LeiceCanvasChart.vue';

export default {
  name: 'LeiceWindShearMatrix',
  components: { LeiceCanvasChart },
  props: {
    matrix: { type: Array, default: () => [] },
    lo: { type: Number, default: 0 },
    hi: { type: Number, default: 0.05 }
  },
  computed: {
    payload() {
      return { matrix: this.matrix, lo: this.lo, hi: this.hi };
    }
  }
};
</script>
