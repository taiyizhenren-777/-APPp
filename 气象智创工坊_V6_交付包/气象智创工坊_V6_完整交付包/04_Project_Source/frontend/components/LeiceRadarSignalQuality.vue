<template>
  <leice-data-panel :title="'Radar Signal Quality'" :columns="['Height', 'SNR(dB)', 'SpectralWidth']" :rows="rows" />
</template>

<script>
// New component: radar signal quality table (radar-signal-quality).
import LeiceDataPanel from './LeiceDataPanel.vue';

export default {
  name: 'LeiceRadarSignalQuality',
  components: { LeiceDataPanel },
  props: {
    rows: { type: Array, default: () => [] }
  },
  computed: {
    rows() {
      return this.rows;
    }
  }
};
</script>
