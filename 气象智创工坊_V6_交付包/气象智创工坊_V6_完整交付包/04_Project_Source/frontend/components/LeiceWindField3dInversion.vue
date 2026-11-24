<template>
  <leice-canvas-chart kind="iso" :payload="payload" />
</template>

<script>
// New component: layered pseudo-3D wind field inversion (wind-field-3d-inversion).
// Vue 3 Options API, real Canvas rendering, 999 treated as missing.
import LeiceCanvasChart from './LeiceCanvasChart.vue';

export default {
  name: 'LeiceWindField3dInversion',
  components: { LeiceCanvasChart },
  props: {
    layers: { type: Array, default: () => [] }
  },
  computed: {
    payload() {
      return { layers: this.layers };
    }
  }
};
</script>
