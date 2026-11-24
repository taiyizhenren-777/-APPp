<template>
  <leice-canvas-chart kind="dual" :payload="payload" />
</template>

<script>
// Direction 1 component: temperature/humidity dual line (temp-humidity-dual-line).
// Vue 3 Options API, real Canvas rendering, 999 treated as missing.
import LeiceCanvasChart from './LeiceCanvasChart.vue';

export default {
  name: 'LeiceTempHumDualLine',
  components: { LeiceCanvasChart },
  props: {
    temperature: { type: Array, default: () => [] },
    humidity: { type: Array, default: () => [] }
  },
  computed: {
    payload() {
      return { a: this.temperature, b: this.humidity };
    }
  }
};
</script>
