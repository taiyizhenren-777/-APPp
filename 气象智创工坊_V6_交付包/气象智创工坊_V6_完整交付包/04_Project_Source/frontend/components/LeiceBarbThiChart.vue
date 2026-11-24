<template>
  <leice-canvas-chart kind="barbs" :payload="payload" />
</template>

<script>
// Direction 1 component: time-height wind barb chart (barb-thi-chart).
// Vue 3 Options API, real Canvas rendering, 999 treated as missing.
import LeiceCanvasChart from './LeiceCanvasChart.vue';

export default {
  name: 'LeiceBarbThiChart',
  components: { LeiceCanvasChart },
  props: {
    times: { type: Array, default: () => [] },
    heightArr: { type: Array, default: () => [] },
    matrix: { type: Array, default: () => [] }
  },
  computed: {
    payload() {
      return { matrix: this.matrix };
    }
  }
};
</script>
