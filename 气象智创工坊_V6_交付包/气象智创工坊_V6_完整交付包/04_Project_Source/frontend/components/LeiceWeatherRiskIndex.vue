<template>
  <leice-canvas-chart kind="gauge" :payload="payload" />
</template>

<script>
// New component: composite weather risk index gauge (weather-risk-index).
// Vue 3 Options API, real Canvas rendering, 999 treated as missing.
import LeiceCanvasChart from './LeiceCanvasChart.vue';

export default {
  name: 'LeiceWeatherRiskIndex',
  components: { LeiceCanvasChart },
  props: {
    value: { type: Number, default: 0 },
    max: { type: Number, default: 100 }
  },
  computed: {
    payload() {
      return { value: this.value, max: this.max };
    }
  }
};
</script>
