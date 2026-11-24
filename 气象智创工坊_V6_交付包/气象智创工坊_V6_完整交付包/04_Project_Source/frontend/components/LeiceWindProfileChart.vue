<template>
  <leice-canvas-chart kind="profile" :payload="payload" />
</template>

<script>
// Direction 1 component: DBS vertical wind profile (wind-profile-chart).
// Vue 3 Options API, real Canvas rendering, 999 treated as missing.
import LeiceCanvasChart from './LeiceCanvasChart.vue';

export default {
  name: 'LeiceWindProfileChart',
  components: { LeiceCanvasChart },
  props: {
    heightArr: { type: Array, default: () => [] },
    windSpeedArr: { type: Array, default: () => [] }
  },
  computed: {
    payload() {
      return { heightArr: this.heightArr, values: this.windSpeedArr };
    }
  }
};
</script>
