<template>
  <leice-canvas-chart kind="bars" :payload="payload" />
</template>

<script>
// New component: turbulence and gust bars (turbulence-gust-analyzer).
// Vue 3 Options API, real Canvas rendering, 999 treated as missing.
import LeiceCanvasChart from './LeiceCanvasChart.vue';

export default {
  name: 'LeiceTurbulenceGustAnalyzer',
  components: { LeiceCanvasChart },
  props: {
    labels: { type: Array, default: () => [] },
    values: { type: Array, default: () => [] },
    hi: { type: Number, default: 20 }
  },
  computed: {
    payload() {
      return { labels: this.labels, values: this.values, hi: this.hi };
    }
  }
};
</script>
