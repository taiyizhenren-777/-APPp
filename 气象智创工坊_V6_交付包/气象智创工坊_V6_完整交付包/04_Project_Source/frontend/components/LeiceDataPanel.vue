<template>
  <div class="leice-panel">
    <div class="leice-panel-title">{{ title }}</div>
    <table class="leice-panel-table">
      <thead><tr><th v-for="c in columns" :key="c">{{ c }}</th></tr></thead>
      <tbody>
        <tr v-for="(row, i) in rows" :key="i">
          <td v-for="(cell, j) in row" :key="j">{{ cell === null || cell === 999 ? '缺测' : cell }}</td>
        </tr>
      </tbody>
    </table>
  </div>
</template>

<script>
export default {
  name: 'LeiceDataPanel',
  props: {
    title: { type: String, default: 'Data Panel' },
    columns: { type: Array, default: () => [] },
    rows: { type: Array, default: () => [] }
  }
};
</script>
