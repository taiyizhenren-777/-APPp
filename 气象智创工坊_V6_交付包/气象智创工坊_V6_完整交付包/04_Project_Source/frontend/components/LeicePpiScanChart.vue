<template>
  <leice-canvas-chart kind="polar" :payload="payload" />
</template>

<script>
// Direction 1 component: PPI polar scan (ppi-scan-chart), 84 rays x 229 gates.
// Vue 3 Options API, real Canvas rendering, 999 treated as missing.
import LeiceCanvasChart from './LeiceCanvasChart.vue';

export default {
  name: 'LeicePpiScanChart',
  components: { LeiceCanvasChart },
  props: {
    pitch: { type: Array, default: () => [] },
    angles: { type: Array, default: () => [] },
    matrix: { type: Array, default: () => [] }
  },
  computed: {
    payload() {
      return { matrix: this.matrix };
    }
  }
};
</script>
