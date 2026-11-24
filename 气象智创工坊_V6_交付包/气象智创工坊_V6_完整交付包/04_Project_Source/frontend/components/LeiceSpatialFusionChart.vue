<template>
  <leice-canvas-chart kind="heatmap" :payload="payload" />
</template>

<script>
// New component: multi-source spatial distribution overlay (spatial-fusion-gis-chart).
// Vue 3 Options API, real Canvas rendering, 999 treated as missing.
import LeiceCanvasChart from './LeiceCanvasChart.vue';

export default {
  name: 'LeiceSpatialFusionChart',
  components: { LeiceCanvasChart },
  props: {
    matrix: { type: Array, default: () => [] },
    lo: { type: Number, default: -8 },
    hi: { type: Number, default: 8 }
  },
  computed: {
    payload() {
      return { matrix: this.matrix, lo: this.lo, hi: this.hi };
    }
  }
};
</script>
