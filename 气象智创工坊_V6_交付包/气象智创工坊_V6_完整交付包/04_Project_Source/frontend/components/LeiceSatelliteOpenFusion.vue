<template>
  <leice-canvas-chart kind="scatter" :payload="payload" />
</template>

<script>
// New component: satellite and open data fusion scatter (satellite-open-fusion-engine).
// Vue 3 Options API, real Canvas rendering, 999 treated as missing.
import LeiceCanvasChart from './LeiceCanvasChart.vue';

export default {
  name: 'LeiceSatelliteOpenFusion',
  components: { LeiceCanvasChart },
  props: {
    points: { type: Array, default: () => [] }
  },
  computed: {
    payload() {
      return { points: this.points };
    }
  }
};
</script>
