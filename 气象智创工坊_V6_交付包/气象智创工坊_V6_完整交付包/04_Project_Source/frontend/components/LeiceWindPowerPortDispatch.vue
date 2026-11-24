<template>
  <leice-canvas-chart kind="bars" :payload="payload" />
</template>

<script>
// New component: wind power and port dispatch window bars (wind-power-port-dispatch).
// Vue 3 Options API, real Canvas rendering, 999 treated as missing.
import LeiceCanvasChart from './LeiceCanvasChart.vue';

export default {
  name: 'LeiceWindPowerPortDispatch',
  components: { LeiceCanvasChart },
  props: {
    labels: { type: Array, default: () => [] },
    values: { type: Array, default: () => [] },
    hi: { type: Number, default: 25 }
  },
  computed: {
    payload() {
      return { labels: this.labels, values: this.values, hi: this.hi };
    }
  }
};
</script>
