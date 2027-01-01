/* Shared Leaflet.js helpers locked strictly to Kuttikkanam pilot bounds.
 * Zero API keys required:
 *  - Street & Buildings (OpenStreetMap DE): full buildings, roads, hospitals, colleges, landmarks
 *  - Satellite View (Esri World Imagery + place labels overlay)
 *  - Terrain / Topographic (Esri World Topo Map)
 */
const KUTTIKKANAM_CENTER = [9.5850, 76.9730];
const KUTTIKKANAM_BOUNDS = L.latLngBounds(
  [9.5400, 76.9200],
  [9.6300, 77.0300]
);

function buildBaseLayers() {
  const streetLayer = L.tileLayer(
    "https://tile.openstreetmap.de/{z}/{x}/{y}.png",
    {
      attribution:
        '&copy; <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener">OpenStreetMap</a> contributors',
      maxNativeZoom: 18,
      maxZoom: 20,
    }
  );

  const satelliteImagery = L.tileLayer(
    "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
    {
      attribution: "Tiles &copy; Esri, Maxar, Earthstar Geographics",
      maxNativeZoom: 19,
      maxZoom: 20,
    }
  );

  const satelliteLabels = L.tileLayer(
    "https://server.arcgisonline.com/ArcGIS/rest/services/Reference/World_Boundaries_and_Places/MapServer/tile/{z}/{y}/{x}",
    {
      maxNativeZoom: 19,
      maxZoom: 20,
    }
  );

  const satelliteLayer = L.layerGroup([satelliteImagery, satelliteLabels]);

  const topoLayer = L.tileLayer(
    "https://server.arcgisonline.com/ArcGIS/rest/services/World_Topo_Map/MapServer/tile/{z}/{y}/{x}",
    {
      attribution: "Tiles &copy; Esri, USGS, OpenStreetMap",
      maxNativeZoom: 18,
      maxZoom: 20,
    }
  );

  return { streetLayer, satelliteLayer, topoLayer };
}

function createLockedKuttikkanamMap(elementId, centerLat, centerLng, zoom = 14) {
  const { streetLayer, satelliteLayer, topoLayer } = buildBaseLayers();

  const map = L.map(elementId, {
    center: [centerLat || KUTTIKKANAM_CENTER[0], centerLng || KUTTIKKANAM_CENTER[1]],
    zoom: zoom,
    minZoom: 12,
    maxZoom: 20,
    maxBounds: KUTTIKKANAM_BOUNDS,
    maxBoundsViscosity: 1.0,
    layers: [streetLayer],
  });

  map._gbLayers = { streetLayer, satelliteLayer, topoLayer };

  L.control
    .layers(
      {
        "Street & Buildings (OSM)": streetLayer,
        "Satellite View (Esri)": satelliteLayer,
        "Terrain / Topo (Esri)": topoLayer,
      },
      null,
      { position: "topright", collapsed: false }
    )
    .addTo(map);

  L.rectangle(KUTTIKKANAM_BOUNDS, {
    color: "#e09153",
    weight: 2,
    dashArray: "6,6",
    fill: false,
    interactive: false,
  }).addTo(map);

  return map;
}

function createRadarPulseIcon() {
  return L.divIcon({
    className: "",
    html: '<div class="gb-radar-pin"><div class="gb-radar-ring"></div><div class="gb-radar-core"></div></div>',
    iconSize: [22, 22],
    iconAnchor: [11, 11],
  });
}

function switchMapToSatellite(map, lat, lng, zoom = 18) {
  if (!map || !map._gbLayers) return;
  const { streetLayer, satelliteLayer, topoLayer } = map._gbLayers;
  if (map.hasLayer(streetLayer)) map.removeLayer(streetLayer);
  if (map.hasLayer(topoLayer)) map.removeLayer(topoLayer);
  if (!map.hasLayer(satelliteLayer)) map.addLayer(satelliteLayer);
  if (lat != null && lng != null) {
    map.flyTo([lat, lng], zoom, { duration: 1.1, easeLinearity: 0.25 });
  }
}

function createRouteLayerGroup(map) {
  return L.layerGroup().addTo(map);
}

function drawGoogleStyleRoute(map, routeGroup, routeData, destinationLabel, destLat, destLng, color = "#e09153") {
  routeGroup.clearLayers();
  if (!routeData || !routeData.coordinates || !routeData.coordinates.length) return;

  const isRoad = routeData.mode === "road";
  L.polyline(routeData.coordinates, {
    color: "#0b1311",
    weight: isRoad ? 9 : 6,
    opacity: 0.8,
    lineCap: "round",
    lineJoin: "round",
  }).addTo(routeGroup);

  const line = L.polyline(routeData.coordinates, {
    color: color,
    weight: isRoad ? 5 : 4,
    opacity: 0.98,
    dashArray: isRoad ? null : "8,8",
    lineCap: "round",
    lineJoin: "round",
  }).addTo(routeGroup);

  const destMarker = L.circleMarker([destLat, destLng], {
    radius: 9,
    color: "#ffffff",
    weight: 2.5,
    fillColor: color,
    fillOpacity: 1,
  }).addTo(routeGroup);

  destMarker.bindPopup(
    `<div style="min-width:170px"><strong>${destinationLabel}</strong><br>` +
      `<span class="small">${routeData.distance_km} km • ~${routeData.duration_min} min (${isRoad ? "OSRM Road" : "Straight-line"})</span></div>`
  ).openPopup();

  map.flyToBounds(line.getBounds(), {
    padding: [58, 58],
    maxZoom: 17,
    duration: 1.1,
    easeLinearity: 0.25,
  });
}

function attachCoordinatePicker(mapId, latInputId, lngInputId) {
  const latInput = document.getElementById(latInputId);
  const lngInput = document.getElementById(lngInputId);
  if (!latInput || !lngInput) return null;

  const initLat = parseFloat(latInput.value) || KUTTIKKANAM_CENTER[0];
  const initLng = parseFloat(lngInput.value) || KUTTIKKANAM_CENTER[1];
  const map = createLockedKuttikkanamMap(mapId, initLat, initLng, 15);
  const marker = L.marker([initLat, initLng], { draggable: true }).addTo(map);

  function clampAndSet(lat, lng) {
    const cLat = Math.max(9.5400, Math.min(9.6300, lat));
    const cLng = Math.max(76.9200, Math.min(77.0300, lng));
    marker.setLatLng([cLat, cLng]);
    latInput.value = cLat.toFixed(6);
    lngInput.value = cLng.toFixed(6);
  }

  marker.on("dragend", (e) => {
    const pos = e.target.getLatLng();
    clampAndSet(pos.lat, pos.lng);
  });

  map.on("click", (e) => {
    clampAndSet(e.latlng.lat, e.latlng.lng);
  });

  return map;
}
