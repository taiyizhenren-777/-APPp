<template>
  <leice-data-panel :title="'DBS CSV Reader'" :columns="['Item', 'Value']" :rows="rows" />
</template>

<script>
// Data layer component: DBS CSV reader summary (dbs-csv-reader).
import LeiceDataPanel from './LeiceDataPanel.vue';

export default {
  name: 'LeiceDbsCsvReaderPanel',
  components: { LeiceDataPanel },
  props: {
    fileName: { type: String, default: '' },
    frameCount: { type: Number, default: 0 },
    heightCount: { type: Number, default: 0 },
    validCells: { type: Number, default: 0 }
  },
  computed: {
    rows() {
      return [['File', this.fileName], ['Frames', this.frameCount], ['Heights', this.heightCount], ['Valid cells', this.validCells]];
    }
  }
};
</script>
