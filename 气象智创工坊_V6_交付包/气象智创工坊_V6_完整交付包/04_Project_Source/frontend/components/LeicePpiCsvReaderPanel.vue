<template>
  <leice-data-panel :title="'PPI CSV Reader'" :columns="['Item', 'Value']" :rows="rows" />
</template>

<script>
// Data layer component: PPI CSV reader summary (ppi-csv-reader).
import LeiceDataPanel from './LeiceDataPanel.vue';

export default {
  name: 'LeicePpiCsvReaderPanel',
  components: { LeiceDataPanel },
  props: {
    fileName: { type: String, default: '' },
    rayCount: { type: Number, default: 0 },
    gateCount: { type: Number, default: 0 },
    elevation: { type: Number, default: 0 }
  },
  computed: {
    rows() {
      return [['File', this.fileName], ['Rays', this.rayCount], ['Gates', this.gateCount], ['Elevation', this.elevation]];
    }
  }
};
</script>
