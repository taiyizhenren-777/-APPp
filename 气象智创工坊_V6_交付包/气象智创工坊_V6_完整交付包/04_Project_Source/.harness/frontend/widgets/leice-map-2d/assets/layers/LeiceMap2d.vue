<template>
  <div class="leice-map-2d">
    <div ref="host" class="leice-map-2d-host"></div>
    <slot />
  </div>
</template>

<script>
import L from "leaflet";
import { onBeforeUnmount, onMounted, provide, ref, watch } from "vue";
import { REFERENCE_VIEW } from "../logic/view.mjs";
import { LEICE_MAP_KEY } from "./mapKey.js";

export default {
  name: "LeiceMap2d",
  props: {
    tileUrl: { type: String, required: true },
    center: { type: Array, default: () => REFERENCE_VIEW.center },
    zoom: { type: Number, default: REFERENCE_VIEW.zoom },
    minZoom: { type: Number, default: REFERENCE_VIEW.minZoom },
    maxZoom: { type: Number, default: REFERENCE_VIEW.maxZoom },
    zoomSnap: { type: Number, default: REFERENCE_VIEW.zoomSnap },
    maxBounds: { type: Array, default: () => REFERENCE_VIEW.maxBounds },
  },
  emits: ["ready"],
  setup(props, { emit }) {
    const host = ref(null);
    const map = ref(null);
    let tiles = null;
    provide(LEICE_MAP_KEY, map);

    function mountTiles(url) {
      if (!map.value || !url) return;
      if (tiles) map.value.removeLayer(tiles);
      tiles = L.tileLayer(url);
      tiles.addTo(map.value);
    }

    onMounted(() => {
      const instance = L.map(host.value, {
        center: props.center,
        zoom: props.zoom,
        zoomControl: false,
        minZoom: props.minZoom,
        maxZoom: props.maxZoom,
        zoomSnap: props.zoomSnap,
        attributionControl: false,
        maxBounds: props.maxBounds,
      });
      map.value = instance;
      mountTiles(props.tileUrl);
      emit("ready", instance);
    });

    watch(
      () => props.tileUrl,
      (url) => mountTiles(url),
    );

    onBeforeUnmount(() => {
      if (map.value) {
        map.value.remove();
        map.value = null;
      }
      tiles = null;
    });

    return { host };
  },
};
</script>

<style>
.leice-map-2d,
.leice-map-2d-host {
  width: 100%;
  height: 100%;
}

.leice-map-2d {
  position: relative;
}

/* Leaflet 1.9 uses 0.75rem. The platform root is clientWidth/24, so reset to design px. */
.leice-map-2d .leaflet-container {
  font-size: 12px;
  line-height: 1.5;
}

.leice-map-2d .leaflet-popup-content,
.leice-map-2d .leaflet-tooltip {
  font-size: 13px;
  line-height: 1.4;
}
</style>
