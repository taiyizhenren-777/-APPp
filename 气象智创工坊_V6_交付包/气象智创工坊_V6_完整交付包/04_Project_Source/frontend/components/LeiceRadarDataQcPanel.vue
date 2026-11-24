<template>
  <leice-data-panel :title="'Radar Data QC'" :columns="['Metric', 'Valid', 'Missing', 'Rate']" :rows="rows" />
</template>

<script>
// New component: radar data quality control table (radar-data-qc).
import LeiceDataPanel from './LeiceDataPanel.vue';

export default {
  name: 'LeiceRadarDataQcPanel',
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
