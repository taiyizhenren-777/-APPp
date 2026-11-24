<template>
  <leice-canvas-chart kind="heatmap" :payload="payload" />
</template>

<script>
// Direction 1 component: vertical wind time-height heatmap (vertical-wind-thi).
// Vue 3 Options API, real Canvas rendering, 999 treated as missing.
import LeiceCanvasChart from './LeiceCanvasChart.vue';

export default {
  name: 'LeiceVerticalWindThi',
  components: { LeiceCanvasChart },
  props: {
    matrix: { type: Array, default: () => [] },
    lo: { type: Number, default: -4 },
    hi: { type: Number, default: 6 }
  },
  computed: {
    payload() {
      return { matrix: this.matrix, lo: this.lo, hi: this.hi };
    }
  }
};
</script>
