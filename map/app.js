(function () {
  const APP_VERSION = "1.2.5";
  const icons = window.IcarusIcons;
  const canvas = document.getElementById("mapCanvas");
  const ctx = canvas.getContext("2d");

  const state = {
    config: { mode: "snapshot", dataUrl: "live-map.json", pollIntervalMs: 5000, mapImageUrl: "", tileBaseUrl: "" },
    data: null,
    filters: new Set(),
    knownFilters: new Set(),
    view: { scale: 0.7, x: 0, y: 0 },
    pointer: null,
    hover: null,
    terrainError: "",
    mapImage: null,
    mapImageUrl: "",
    tileManifest: null,
    tiles: [],
    tilesLoaded: false,
    tileBaseUrl: "",
    lastFetch: null,
    filtersInitialized: false,
    catalog: null,
    selected: null,
    followLastPlayed: true,
    generation: 0,
    timer: null,
    controller: null
  };

  const els = {
    prospectName: document.getElementById("prospectName"),
    prospectSelect: document.getElementById("prospectSelect"),
    prospectNote: document.getElementById("prospectNote"),
    appVersion: document.getElementById("appVersion"),
    connectionDot: document.getElementById("connectionDot"),
    connectionText: document.getElementById("connectionText"),
    lastUpdated: document.getElementById("lastUpdated"),
    playerCount: document.getElementById("playerCount"),
    resourceCount: document.getElementById("resourceCount"),
    deepOreCount: document.getElementById("deepOreCount"),
    weather: document.getElementById("weather"),
    tameCount: document.getElementById("tameCount"),
    exoticCount: document.getElementById("exoticCount"),
    uraniumCount: document.getElementById("uraniumCount"),
    landmarkCount: document.getElementById("landmarkCount"),
    weatherEvents: document.getElementById("weatherEvents"),
    hideDepleted: document.getElementById("hideDepleted"),
    structureCount: document.getElementById("structureCount"),
    caveCount: document.getElementById("caveCount"),
    dropCount: document.getElementById("dropCount"),
    otherCount: document.getElementById("otherCount"),
    playerList: document.getElementById("playerList"),
    coordReadout: document.getElementById("coordReadout"),
    layerList: document.getElementById("layerList"),
    tooltip: document.getElementById("mapTooltip")
  };

  const orePalette = {
    aluminium: "#b7c0c8",
    coal: "#39454b",
    copper: "#d1843b",
    exotic: "#b02cff",
    gold: "#ffd21e",
    iron: "#d6d8d2",
    limestone: "#ded7bd",
    obsidian: "#2a203f",
    oxite: "#83d8f6",
    platinum: "#f1f4ff",
    salt: "#f7f7ef",
    silicon: "#c8d8f5",
    stone: "#8e928b",
    sulfur: "#e7ed20",
    titanium: "#aab1bd"
  };

  const markerPalette = {
    cave: "#ff9b25",
    base: "#1dff86",
    drop: "#8ac7ff",
    player: "#62c8a4",
    "enzyme geyser": "#ff2bdb",
    "oil geyser": "#b98a1a"
  };

  function currentGrid() {
    const map = mapDimensions();
    return { cols: map.cols || 16, rows: map.rows || 16, mapSize: map.width,
      bounds: map.bounds || { min_x: -403200, max_x: 403200, min_y: -403200, max_y: 403200 } };
  }


  const mapTools = window.IcarusMapTools({
    canvas: canvas, getData: function () { return state.data; }, getEntries: allEntries,
    focus: focusPoint, redraw: draw,
    reveal: function (entry) { state.filters.add(entry.key); buildLegend(); draw(); }
  });

  if (els.appVersion) els.appVersion.textContent = "v" + APP_VERSION;

  function resize() {
    const ratio = window.devicePixelRatio || 1;
    canvas.width = Math.floor(canvas.clientWidth * ratio);
    canvas.height = Math.floor(canvas.clientHeight * ratio);
    ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
    draw();
  }

  function mapDimensions() {
    return state.data && state.data.map ? state.data.map : { width: 4096, height: 4096 };
  }

  function worldToScreen(point) {
    return { x: point.x * state.view.scale + state.view.x, y: point.y * state.view.scale + state.view.y };
  }

  function screenToWorld(point) {
    return { x: (point.x - state.view.x) / state.view.scale, y: (point.y - state.view.y) / state.view.scale };
  }

  function mapToCoordinates(point) {
    const grid = currentGrid();
    const xRatio = point.x / mapDimensions().width;
    const yRatio = point.y / mapDimensions().height;
    return {
      worldX: grid.bounds.min_x + xRatio * (grid.bounds.max_x - grid.bounds.min_x),
      worldY: grid.bounds.min_y + yRatio * (grid.bounds.max_y - grid.bounds.min_y),
      grid: gridCell(point.x, point.y)
    };
  }

  function gridCell(x, y) {
    const grid = currentGrid();
    const map = mapDimensions();
    if (x < 0 || y < 0 || x > map.width || y > map.height) return "—";
    const col = Math.max(0, Math.min(grid.cols - 1, Math.floor((x / mapDimensions().width) * grid.cols)));
    const row = Math.max(0, Math.min(grid.rows - 1, Math.floor((y / mapDimensions().height) * grid.rows)));
    return String.fromCharCode(65 + col) + (row + 1);
  }

  function formatGrid(point) {
    return point.grid || mapToCoordinates(point).grid;
  }

  function gridLocation(point) {
    return '<span class="grid-label">Grid</span> <b class="grid-location">' + escapeHtml(formatGrid(point)) + '</b>';
  }

  function fitMap() {
    const map = mapDimensions();
    const mobile = window.innerWidth <= 760;
    const left = mobile ? 16 : 86;
    const top = mobile ? 132 : 104;
    const right = mobile ? 16 : 372;
    const bottom = mobile ? canvas.clientHeight * 0.42 + 32 : 16;
    const availableWidth = Math.max(100, canvas.clientWidth - left - right);
    const availableHeight = Math.max(100, canvas.clientHeight - top - bottom);
    state.view.scale = Math.min(availableWidth / map.width, availableHeight / map.height) * 0.95;
    state.view.x = left + (availableWidth - map.width * state.view.scale) / 2;
    state.view.y = top + (availableHeight - map.height * state.view.scale) / 2;
    draw();
  }

  async function loadConfig() {
    const response = await fetch("map-config.json", { cache: "no-store" });
    if (!response.ok) throw new Error("Map configuration unavailable");
    state.config = Object.assign(state.config, await response.json());
    if (state.config.catalogUrl) {
      await refreshCatalog();
      const requested = new URLSearchParams(location.search).get("prospect");
      await selectProspect(requested || state.catalog.activeProspect, Boolean(requested));
    } else {
      // Existing single-feed installations remain supported.
      state.config.mode = normalizeMode(state.config.mode);
      state.selected = Object.assign({ id: "default", label: "Prospect" }, state.config);
      await loadTerrain(state.selected, state.generation);
      await fetchMap();
    }
  }

  function normalizeMode(mode) {
    return String(mode || "snapshot").toLowerCase() === "live" ? "live" : "snapshot";
  }

  async function refreshCatalog() {
    const response = await fetch(state.config.catalogUrl, { cache: "no-store" });
    if (!response.ok) throw new Error("Prospect list unavailable");
    const catalog = await response.json();
    if (!Array.isArray(catalog.prospects) || !catalog.prospects.length) throw new Error("No prospects published");
    state.catalog = catalog;
    els.prospectSelect.replaceChildren();
    catalog.prospects.forEach(function (prospect) {
      const option = document.createElement("option");
      option.value = prospect.id;
      option.textContent = (prospect.id === catalog.activeProspect ? "Last played · " : "") + prospect.label + (prospect.id === catalog.activeProspect ? "" : " · Snapshot");
      els.prospectSelect.appendChild(option);
    });
    if (state.selected) els.prospectSelect.value = state.selected.id;
  }

  async function selectProspect(id, explicitSelection = true) {
    state.followLastPlayed = !explicitSelection;
    const prospect = state.catalog.prospects.find(function (item) { return item.id === id; }) ||
      state.catalog.prospects.find(function (item) { return item.id === state.catalog.activeProspect; }) || state.catalog.prospects[0];
    state.generation += 1;
    const generation = state.generation;
    if (state.controller) state.controller.abort();
    state.selected = Object.assign({}, prospect, { mode: prospect.id === state.catalog.activeProspect ? "live" : "snapshot" });
    state.data = null;
    mapTools.selectProspect(prospect.id);
    state.hover = null;
    state.filters.clear();
    state.knownFilters.clear();
    state.filtersInitialized = false;
    state.terrainError = "";
    state.mapImage = null;
    state.tileManifest = null;
    state.tiles = [];
    state.tilesLoaded = false;
    hideTooltip();
    els.prospectSelect.value = prospect.id;
    els.prospectName.textContent = prospect.label;
    els.playerList.replaceChildren();
    els.layerList.replaceChildren();
    setStatus(false, "Loading prospect…");
    const url = new URL(location.href);
    if (explicitSelection) url.searchParams.set("prospect", prospect.id);
    else url.searchParams.delete("prospect");
    history.replaceState(null, "", url);
    draw();
    await Promise.all([loadTerrain(prospect, generation), fetchMap()]);
  }

  async function loadTerrain(prospect, generation) {
    if (prospect.tileBaseUrl) {
      try {
        const response = await fetch(prospect.tileBaseUrl + "/manifest.json", { cache: "force-cache" });
        if (!response.ok) throw new Error("Terrain unavailable");
        const manifest = await response.json();
        const tiles = await Promise.all(manifest.tiles.map(function (row) {
          return Promise.all(row.map(function (filename) {
            return new Promise(function (resolve, reject) {
              const image = new Image();
              image.onload = function () { resolve(image); };
              image.onerror = function () { reject(new Error("Terrain tile unavailable")); };
              image.src = prospect.tileBaseUrl + "/" + filename;
            });
          }));
        }));
        if (generation !== state.generation) return;
        state.tileManifest = manifest;
        state.tiles = tiles;
        state.tilesLoaded = true;
        draw();
      } catch (error) {
        if (generation === state.generation) {
          state.terrainError = " Terrain unavailable. Markers remain available on the coordinate grid.";
          els.prospectNote.textContent += state.terrainError;
        }
      }
    } else if (prospect.mapImageUrl) {
      const image = new Image();
      image.onload = function () { if (generation === state.generation) { state.mapImage = image; draw(); } };
      image.src = prospect.mapImageUrl;
    }
  }

  async function fetchMap() {
    if (!state.selected) return;
    const generation = state.generation;
    const controller = new AbortController();
    state.controller = controller;
    try {
      const response = await fetch(state.selected.dataUrl, { cache: "no-store", signal: controller.signal });
      if (!response.ok) throw new Error("Map feed returned " + response.status);
      const data = await response.json();
      if (generation !== state.generation) return;
      if (state.selected.mapId && (!data.map || data.map.id !== state.selected.mapId)) throw new Error("Feed terrain does not match this prospect");
      const firstLoad = !state.data;
      state.data = data;
      state.lastFetch = new Date();
      updateFreshness();
      updateHud();
      mapTools.refresh();
      buildLegend();
      if (firstLoad) fitMap();
      draw();
    } catch (error) {
      if (generation === state.generation && error.name !== "AbortError") setStatus(false, error.message + (state.data ? " · showing last successful save" : ""));
    }
  }

  function updateFreshness() {
    if (!state.data) return;
    const date = new Date(state.data.updatedAt);
    const stale = state.selected.mode === "live" && (!Number.isFinite(date.getTime()) || Date.now() - date.getTime() > (state.config.staleAfterMs || 180000));
    setStatus(!stale, feedUpdatedText());
    if (stale) els.connectionText.textContent = "Save is old";
    els.prospectNote.textContent = state.selected.mode === "live"
      ? "Last played on the server. Refreshes automatically. Player markers show positions at the last save, not confirmed online status."
      : "Archived prospect snapshot. Player markers show positions recorded in this save.";
    els.prospectNote.textContent += state.terrainError;
  }

  function setStatus(online, message) {
    els.connectionDot.classList.toggle("online", online);
    els.connectionText.textContent = online ? statusLabel() : "Offline";
    els.lastUpdated.textContent = online ? message || feedUpdatedText() : message || "Waiting for feed";
  }

  function statusLabel() {
    return state.selected && state.selected.mode === "live" ? "Auto refresh" : "Snapshot";
  }

  function feedUpdatedText() {
    const updatedAt = state.data && state.data.updatedAt ? new Date(state.data.updatedAt) : state.lastFetch;
    if (!updatedAt || Number.isNaN(updatedAt.getTime())) return "Loaded";
    return "Saved " + updatedAt.toLocaleString([], { year: "numeric", month: "short", day: "numeric", hour: "numeric", minute: "2-digit", second: "2-digit" });
  }

  function filterKey(group, value) {
    return group + ":" + String(value || group).toLowerCase();
  }

  function buildLegend() {
    if (!state.data) return;
    const desired = legendItems();
    desired.forEach(function (item) {
      if (!state.knownFilters.has(item.key) && item.defaultChecked !== false) state.filters.add(item.key);
      state.knownFilters.add(item.key);
    });
    els.layerList.innerHTML = "";
    addLegendGroup("Core", desired.filter(function (item) { return item.group === "core"; }));
    addLegendGroup("Deep Deposits", desired.filter(function (item) { return item.group === "deepOreSites"; }));
    addLegendGroup("Exotics", desired.filter(function (item) { return item.group === "exotics"; }));
    addLegendGroup("Uranium", desired.filter(function (item) { return item.group === "uranium"; }));
    addLegendGroup("Saved Rocks", desired.filter(function (item) { return item.group === "ore"; }));
    addLegendGroup("Other Markers", desired.filter(function (item) { return item.group === "other"; }));
  }

  const resourceLayers = [
    { layer: "resources", group: "ore", title: "Rock" },
    { layer: "deepOreSites", group: "deepOreSites", title: "Deep deposit" },
    { layer: "exotics", group: "exotics", title: "Exotic deposit" },
    { layer: "uranium", group: "uranium", title: "Uranium deposit" }
  ];
  const coreLayers = [
    { layer: "players", title: "Players", color: "#62c8a4" },
    { layer: "bases", title: "Building groups", icon: "base" },
    { layer: "drops", title: "Dropships", icon: "drop" },
    { layer: "caves", title: "Caves", icon: "cave" },
    { layer: "tames", title: "Tames & mounts", icon: "tame" },
    { layer: "landmarks", title: "Landmarks & NPCs", icon: "landmark", defaultChecked: false }
  ];

  function siteVisible(item) { return !els.hideDepleted.checked || !item.depleted; }

  function allEntries() {
    if (!state.data) return [];
    const entries = [];
    coreLayers.forEach(function (definition) {
      (state.data[definition.layer] || []).forEach(function (item) {
        entries.push({ item: item, layer: definition.layer, key: filterKey("core", definition.layer),
          label: item.name || definition.title, icon: definition.icon });
      });
    });
    resourceLayers.forEach(function (definition) {
      const items = definition.layer === "deepOreSites" ? getDeepOreSites(state.data) : state.data[definition.layer] || [];
      items.filter(siteVisible).forEach(function (item) {
        entries.push({ item: item, layer: definition.layer, key: filterKey(definition.group, item.type),
          label: icons.resourceLabel(item.type) + (definition.layer === "resources" ? "" : " · " + definition.title),
          deep: definition.layer === "deepOreSites", resource: true });
      });
    });
    (state.data.other || []).forEach(function (item) { entries.push({ item: item, layer: "other", key: filterKey("other", item.name), label: item.name }); });
    return entries;
  }

  function legendItems() {
    if (!state.data) return [];
    const items = coreLayers.map(function (definition) {
      return { group: "core", key: filterKey("core", definition.layer), label: definition.title,
        count: (state.data[definition.layer] || []).length, mapSymbol: definition.icon, color: definition.color || "#62c8a4",
        shape: "circle", defaultChecked: definition.defaultChecked };
    });
    resourceLayers.forEach(function (definition) {
      const data = definition.layer === "deepOreSites" ? getDeepOreSites(state.data) : state.data[definition.layer] || [];
      const counts = new Map();
      data.forEach(function (item) { const count = counts.get(item.type) || { total: 0, visible: 0 }; count.total++; if (siteVisible(item)) count.visible++; counts.set(item.type, count); });
      Array.from(counts.keys()).sort().forEach(function (type) {
        const count = counts.get(type);
        items.push({ group: definition.group, key: filterKey(definition.group, type), label: icons.resourceLabel(type),
          resource: type, deep: definition.layer === "deepOreSites", count: count.visible + "/" + count.total,
          color: oreColor(type), shape: "circle", defaultChecked: definition.layer !== "deepOreSites" && icons.resourceKey(type) !== "unidentifiedrock" });
      });
    });
    const others = new Map();
    (state.data.other || []).forEach(function (item) { others.set(item.name, (others.get(item.name) || 0) + 1); });
    Array.from(others.keys()).sort().forEach(function (name) { items.push({ group: "other", key: filterKey("other", name), label: name, count: others.get(name), color: markerPalette[name.toLowerCase()] || "#d9a1ff", shape: "diamond" }); });
    return items;
  }

  function addLegendGroup(title, items) {
    if (!items.length) return;
    const group = document.createElement("div");
    group.className = "layer-group";
    group.innerHTML = [
      '<div class="layer-group-title">',
      "<span>" + escapeHtml(title) + "</span>",
      '<span class="group-actions">',
      '<button type="button" data-group-action="show" data-group="' + escapeAttr(items[0].group) + '" title="Show ' + escapeAttr(title) + '">+</button>',
      '<button type="button" data-group-action="hide" data-group="' + escapeAttr(items[0].group) + '" title="Hide ' + escapeAttr(title) + '">-</button>',
      "</span>",
      "</div>"
    ].join("");
    items.forEach(function (item) {
      const label = document.createElement("label");
      label.className = "toggle";
      label.innerHTML = [
        "<span>",
        legendSymbol(item),
        "<span>" + escapeHtml(item.label) + "</span>",
        "</span>",
        '<span class="layer-count">' + item.count + "</span>",
        '<input type="checkbox" data-filter="' + escapeAttr(item.key) + '"' + (state.filters.has(item.key) ? " checked" : "") + ">"
      ].join("");
      group.appendChild(label);
    });
    els.layerList.appendChild(group);
  }

  function legendSymbol(item) {
    const badge = item.resource ? icons.resource(item.resource, item.deep, false) : item.mapSymbol ? icons.core(item.mapSymbol) : null;
    return badge ? '<img class="resource-icon" src="' + badge.url + '" alt="" width="26" height="26">'
      : '<i class="swatch ' + escapeAttr(item.shape) + '" style="background:' + escapeAttr(item.color) + ';--swatch:' + escapeAttr(item.color) + '"></i>';
  }

  function resourceMarkerSize(active) {
    return active ? 30 : Math.max(14, Math.min(24, 18 + (state.view.scale - 0.12) * 20));
  }

  function drawBadge(point, badge, size) {
    const screen = worldToScreen(point);
    if (screen.x < -size || screen.x > canvas.clientWidth + size || screen.y < -size || screen.y > canvas.clientHeight + size) return;
    ctx.drawImage(badge.canvas, screen.x - size / 2, screen.y - size / 2, size, size);
  }

  function updateHud() {
    const data = state.data || {};
    const resources = data.resources || [];
    const deepOreSites = getDeepOreSites(data);
    const players = data.players || [];
    const summary = data.summary || {};
    els.prospectName.textContent = data.prospect || "Unknown prospect";
    els.playerCount.textContent = String(players.length);
    els.resourceCount.textContent = String(resources.filter(siteVisible).length);
    els.deepOreCount.textContent = String(deepOreSites.filter(siteVisible).length);
    els.structureCount.textContent = String(summary.bases || (data.bases || []).length);
    els.caveCount.textContent = String(summary.caves || (data.caves || []).length);
    els.dropCount.textContent = String(summary.drops || (data.drops || []).length);
    els.otherCount.textContent = String(summary.other || (data.other || []).length);
    els.weather.textContent = data.weather || "--";
    els.tameCount.textContent = String((data.tames || []).length);
    els.exoticCount.textContent = String((data.exotics || []).filter(siteVisible).length);
    els.uraniumCount.textContent = String((data.uranium || []).filter(siteVisible).length);
    els.landmarkCount.textContent = String((data.landmarks || []).length);
    els.weatherEvents.replaceChildren();
    (data.weatherEvents || []).forEach(function (event) {
      const row = document.createElement("li");
      row.textContent = event.region + ": " + event.event + (Number.isFinite(event.tier) ? " · tier " + event.tier : "");
      els.weatherEvents.appendChild(row);
    });
    els.playerList.innerHTML = players.map(function (player) {
      return [
        '<article class="player">',
        '<span class="player-color" style="background:' + escapeAttr(player.color || markerPalette.player) + '"></span>',
        "<div><strong>" + escapeHtml(player.name || "Player") + "</strong><span>" + escapeHtml(formatGrid(player)) + "</span></div>",
        '<span class="health">' + (Number.isFinite(player.healthPoints) ? Math.round(player.healthPoints) + " HP" : Number.isFinite(player.health) ? Math.round(player.health) + "%" : "—") + "</span>",
        "</article>"
      ].join("");
    }).join("");
  }

  function draw() {
    const width = canvas.clientWidth;
    const height = canvas.clientHeight;
    ctx.clearRect(0, 0, width, height);
    drawBackdrop(width, height);
    drawMapSurface();
    if (!state.data) {
      drawLoading(width, height);
      return;
    }
    allEntries().filter(function (entry) { return entry.layer !== "players" && state.filters.has(entry.key); }).forEach(function (entry) {
      const active = state.hover && state.hover.item === entry.item;
      const size = resourceMarkerSize(active);
      if (entry.resource) drawBadge(entry.item, icons.resource(entry.item.type, entry.deep, entry.item.kind === "Cave"), size + (entry.deep ? 2 : 0));
      else if (entry.layer === "tames") drawBadge(entry.item, icons.tame(entry.item.species), size);
      else if (entry.icon) drawBadge(entry.item, icons.core(entry.icon), size);
      else drawMarker(entry.item, markerPalette[String(entry.item.name || "").toLowerCase()] || "#d9a1ff", active ? 9 : 6, "diamond");
    });
    drawPlayers();
    mapTools.draw(ctx, worldToScreen, state.view.scale);
    drawHover();
  }

  function drawBackdrop(width, height) {
    ctx.fillStyle = "#111323";
    ctx.fillRect(0, 0, width, height);
  }

  function drawMapSurface() {
    const map = mapDimensions();
    const origin = worldToScreen({ x: 0, y: 0 });
    const width = map.width * state.view.scale;
    const height = map.height * state.view.scale;
    ctx.save();
    ctx.beginPath();
    ctx.rect(origin.x, origin.y, width, height);
    ctx.clip();
    if (state.tilesLoaded && state.tileManifest) drawTiles(origin, width, height);
    else if (state.mapImage) ctx.drawImage(state.mapImage, origin.x, origin.y, width, height);
    else drawGeneratedTerrain(origin, width, height);
    drawGrid(origin, width, height);
    ctx.restore();
    ctx.strokeStyle = "rgba(240, 184, 90, 0.55)";
    ctx.lineWidth = 2;
    ctx.strokeRect(origin.x, origin.y, width, height);
  }

  function drawTiles(origin, width, height) {
    const manifest = state.tileManifest;
    const grid = manifest.grid || state.tiles.length || 1;
    const tileW = width / grid;
    const tileH = height / grid;
    state.tiles.forEach(function (row, rowIndex) {
      row.forEach(function (image, colIndex) {
        if (!image.complete || !image.naturalWidth) return;
        ctx.drawImage(image, origin.x + colIndex * tileW, origin.y + rowIndex * tileH, tileW, tileH);
      });
    });
  }

  function drawGeneratedTerrain(origin, width, height) {
    const terrain = ctx.createLinearGradient(origin.x, origin.y, origin.x + width, origin.y + height);
    terrain.addColorStop(0, "#253e2d");
    terrain.addColorStop(0.5, "#6a6d4c");
    terrain.addColorStop(1, "#203447");
    ctx.fillStyle = terrain;
    ctx.fillRect(origin.x, origin.y, width, height);
  }

  function drawGrid(origin, width, height) {
    const grid = currentGrid();
    const cellW = width / grid.cols;
    const cellH = height / grid.rows;
    ctx.strokeStyle = state.tilesLoaded ? "rgba(255,255,255,0.16)" : "rgba(238,244,232,0.14)";
    ctx.lineWidth = 1;
    ctx.fillStyle = state.tilesLoaded ? "rgba(255,255,255,0.72)" : "rgba(238,244,232,0.48)";
    ctx.font = "11px ui-monospace, Consolas, monospace";
    ctx.textAlign = "center";
    for (let i = 0; i <= grid.cols; i += 1) {
      const x = origin.x + i * cellW;
      const y = origin.y + i * cellH;
      ctx.beginPath();
      ctx.moveTo(x, origin.y);
      ctx.lineTo(x, origin.y + height);
      ctx.stroke();
      ctx.beginPath();
      ctx.moveTo(origin.x, y);
      ctx.lineTo(origin.x + width, y);
      ctx.stroke();
      if (i < grid.cols) {
        ctx.fillText(String.fromCharCode(65 + i), origin.x + (i + 0.5) * cellW, origin.y - 8);
        ctx.fillText(String(i + 1), origin.x - 16, origin.y + (i + 0.5) * cellH + 3);
      }
    }
    ctx.textAlign = "start";
  }

  function drawPlayers() {
    if (!state.filters.has(filterKey("core", "players"))) return;
    (state.data.players || []).forEach(function (player) {
      const screen = worldToScreen(player);
      const color = player.color || markerPalette.player;
      ctx.fillStyle = "rgba(0,0,0,0.5)";
      ctx.beginPath();
      ctx.arc(screen.x, screen.y, 18, 0, Math.PI * 2);
      ctx.fill();
      ctx.fillStyle = color;
      ctx.beginPath();
      ctx.moveTo(screen.x, screen.y - 19);
      ctx.lineTo(screen.x + 13, screen.y + 13);
      ctx.lineTo(screen.x, screen.y + 7);
      ctx.lineTo(screen.x - 13, screen.y + 13);
      ctx.closePath();
      ctx.fill();
      drawLabel(screen, player.name || "Player");
    });
  }

  function drawMarker(point, color, radius, shape) {
    const screen = worldToScreen(point);
    if (screen.x < -30 || screen.x > canvas.clientWidth + 30 || screen.y < -30 || screen.y > canvas.clientHeight + 30) return;
    ctx.fillStyle = color;
    ctx.strokeStyle = "rgba(0,0,0,0.62)";
    ctx.lineWidth = 1.4;
    ctx.beginPath();
    if (shape === "square") ctx.rect(screen.x - radius, screen.y - radius, radius * 2, radius * 2);
    else if (shape === "diamond") {
      ctx.moveTo(screen.x, screen.y - radius);
      ctx.lineTo(screen.x + radius, screen.y);
      ctx.lineTo(screen.x, screen.y + radius);
      ctx.lineTo(screen.x - radius, screen.y);
      ctx.closePath();
    } else if (shape === "triangle") {
      ctx.moveTo(screen.x, screen.y - radius);
      ctx.lineTo(screen.x + radius, screen.y + radius);
      ctx.lineTo(screen.x - radius, screen.y + radius);
      ctx.closePath();
    } else {
      ctx.arc(screen.x, screen.y, radius, 0, Math.PI * 2);
    }
    ctx.fill();
    ctx.stroke();
  }



  function drawHover() {
    if (!state.hover) return;
    const screen = worldToScreen(state.hover.item);
    ctx.strokeStyle = "#ffffff";
    ctx.lineWidth = 2;
    ctx.beginPath();
    ctx.arc(screen.x, screen.y, state.hover.item.type ? 19 : 17, 0, Math.PI * 2);
    ctx.stroke();
  }

  function drawLabel(screen, text) {
    ctx.font = "12px system-ui";
    const label = String(text).slice(0, 28);
    const metrics = ctx.measureText(label);
    const x = screen.x + 14;
    const y = screen.y - 8;
    ctx.fillStyle = "rgba(8,13,12,0.76)";
    ctx.fillRect(x - 6, y - 15, metrics.width + 12, 21);
    ctx.fillStyle = "#f8fbf4";
    ctx.fillText(label, x, y);
  }

  function drawLoading(width, height) {
    ctx.fillStyle = "rgba(8,13,12,0.72)";
    ctx.fillRect(width / 2 - 130, height / 2 - 28, 260, 56);
    ctx.fillStyle = "#eef4e8";
    ctx.font = "16px system-ui";
    ctx.textAlign = "center";
    ctx.fillText("Loading map snapshot", width / 2, height / 2 + 5);
    ctx.textAlign = "start";
  }

  function findHover(x, y) {
    const candidates = allEntries().filter(function (entry) { return state.filters.has(entry.key); });
    mapTools.pins().forEach(function (pin) { candidates.push({ item: pin, label: pin.name + " · Personal pin" }); });
    return candidates.reduce(function (best, candidate) {
      const screen = worldToScreen(candidate.item), dx = x - screen.x, dy = y - screen.y;
      const distance = dx * dx + dy * dy;
      return distance <= 225 && (!best || distance < best.distance) ? Object.assign({}, candidate, { distance: distance }) : best;
    }, null);
  }

  function getDeepOreSites(data) {
    if (!data) return [];
    return data.deepOreSites || data.deepOre || [];
  }

  function showTooltip(hover, pageX, pageY) {
    const details = [];
    const item = hover.item;
    if (item.kind) details.push(escapeHtml(item.kind));
    if (item.depleted) details.push("Depleted / fully mined");
    else if (Number.isFinite(item.remaining)) details.push("Remaining: " + item.remaining.toLocaleString());
    else if (item.unlimited) details.push("Unlimited deep deposit");
    if (Number.isFinite(item.remainingPercent)) details.push("Remaining: " + item.remainingPercent + "%");
    if (item.materialKnown === false) details.push("Material not recorded");
    if (item.species) details.push("Species: " + escapeHtml(item.species));
    if (Number.isFinite(item.healthPoints)) details.push("Saved health: " + Math.round(item.healthPoints) + " HP");
    if (item.pieceCount) {
      details.push(item.pieceCount + " building pieces");
      details.push(Object.entries(item.pieces || {}).slice(0, 5).map(function (entry) { return escapeHtml(entry[0]) + " ×" + entry[1]; }).join(", "));
      if (item.recordedDamagedPieces) details.push(item.recordedDamagedPieces + " pieces recorded damaged");
      if (Number.isFinite(item.minimumRecordedHealth)) details.push("Lowest recorded piece health: " + item.minimumRecordedHealth + "%");
    }

    const deep = getDeepOreSites(state.data).includes(hover.item);
    const badge = hover.item.type ? icons.resource(hover.item.type, deep, hover.item.kind === "Cave") : null;
    els.tooltip.innerHTML = [
      badge ? '<img class="tooltip-resource-icon" src="' + badge.url + '" alt="" width="44" height="44">' : "",
      "<strong>" + escapeHtml(hover.label) + "</strong>",
      '<span class="tooltip-grid">' + gridLocation(hover.item) + "</span>",
      details.length ? "<br>" + details.join("<br>") : ""
    ].join("");
    els.tooltip.style.display = "block";
    els.tooltip.style.left = Math.max(8, Math.min(canvas.clientWidth - els.tooltip.offsetWidth - 8, pageX + 14)) + "px";
    els.tooltip.style.top = Math.max(8, Math.min(canvas.clientHeight - els.tooltip.offsetHeight - 8, pageY + 14)) + "px";
  }

  function hideTooltip() {
    els.tooltip.style.display = "none";
  }

  function oreColor(type) {
    return orePalette[String(type || "").toLowerCase()] || "#d7e17d";
  }

  function zoomAt(factor, center) {
    const before = screenToWorld(center);
    state.view.scale = Math.max(0.12, Math.min(4.5, state.view.scale * factor));
    const after = worldToScreen(before);
    state.view.x += center.x - after.x;
    state.view.y += center.y - after.y;
    draw();
  }

  function centerPlayers() {
    const players = state.data && state.data.players ? state.data.players : [];
    if (!players.length) return;
    const average = players.reduce(function (acc, player) {
      acc.x += player.x;
      acc.y += player.y;
      return acc;
    }, { x: 0, y: 0 });
    average.x /= players.length;
    average.y /= players.length;
    state.view.x = canvas.clientWidth / 2 - average.x * state.view.scale;
    state.view.y = canvas.clientHeight / 2 - average.y * state.view.scale;
    draw();
  }

  function focusPoint(point) {
    const mobile = window.innerWidth <= 760;
    state.view.scale = Math.max(state.view.scale, mobile ? 0.5 : 0.8);
    const left = mobile ? 16 : 86, right = mobile ? 16 : 372, top = mobile ? 132 : 104;
    const bottom = mobile ? canvas.clientHeight * 0.42 + 32 : 16;
    state.view.x = left + (canvas.clientWidth - left - right) / 2 - point.x * state.view.scale;
    state.view.y = top + (canvas.clientHeight - top - bottom) / 2 - point.y * state.view.scale;
    draw();
  }

  function escapeHtml(value) {
    return String(value).replace(/[&<>"']/g, function (char) {
      return ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[char];
    });
  }

  function escapeAttr(value) {
    return escapeHtml(value).replace(/`/g, "&#96;");
  }

  canvas.addEventListener("pointerdown", function (event) {
    canvas.setPointerCapture(event.pointerId);
    canvas.classList.add("dragging");
    state.pointer = { id: event.pointerId, x: event.clientX, y: event.clientY, startX: event.clientX, startY: event.clientY };
  });

  canvas.addEventListener("pointermove", function (event) {
    const rect = canvas.getBoundingClientRect();
    const local = { x: event.clientX - rect.left, y: event.clientY - rect.top };
    const world = screenToWorld(local);
    els.coordReadout.innerHTML = gridLocation(world);
    if (state.pointer && state.pointer.id === event.pointerId) {
      state.view.x += event.clientX - state.pointer.x;
      state.view.y += event.clientY - state.pointer.y;
      state.pointer.x = event.clientX;
      state.pointer.y = event.clientY;
      hideTooltip();
      draw();
      return;
    }
    state.hover = findHover(local.x, local.y);
    if (state.hover) showTooltip(state.hover, local.x, local.y);
    else hideTooltip();
    draw();
  });

  canvas.addEventListener("pointerup", function (event) {
    const pointer = state.pointer;
    canvas.classList.remove("dragging"); state.pointer = null;
    if (pointer && Math.hypot(event.clientX - pointer.startX, event.clientY - pointer.startY) < 5) {
      const rect = canvas.getBoundingClientRect();
      mapTools.mapClick(screenToWorld({ x: event.clientX - rect.left, y: event.clientY - rect.top }));
    }
  });
  canvas.addEventListener("pointercancel", function () { state.pointer = null; canvas.classList.remove("dragging"); });

  canvas.addEventListener("wheel", function (event) {
    event.preventDefault();
    const rect = canvas.getBoundingClientRect();
    zoomAt(event.deltaY < 0 ? 1.12 : 0.88, { x: event.clientX - rect.left, y: event.clientY - rect.top });
  }, { passive: false });

  document.getElementById("zoomIn").addEventListener("click", function () {
    zoomAt(1.18, { x: canvas.clientWidth / 2, y: canvas.clientHeight / 2 });
  });
  document.getElementById("zoomOut").addEventListener("click", function () {
    zoomAt(0.84, { x: canvas.clientWidth / 2, y: canvas.clientHeight / 2 });
  });
  document.getElementById("resetView").addEventListener("click", fitMap);
  document.getElementById("locateParty").addEventListener("click", centerPlayers);

  els.layerList.addEventListener("change", function (event) {
    if (!event.target.matches("[data-filter]")) return;
    if (event.target.checked) state.filters.add(event.target.dataset.filter);
    else state.filters.delete(event.target.dataset.filter);
    draw();
  });

  els.layerList.addEventListener("click", function (event) {
    const button = event.target.closest("[data-group-action]");
    if (!button) return;
    const shouldShow = button.dataset.groupAction === "show";
    legendItems().filter(function (item) {
      return item.group === button.dataset.group;
    }).forEach(function (item) {
      if (shouldShow) state.filters.add(item.key);
      else state.filters.delete(item.key);
    });
    buildLegend();
    draw();
  });

  document.getElementById("showAllLayers").addEventListener("click", function () {
    legendItems().forEach(function (item) { state.filters.add(item.key); });
    buildLegend();
    draw();
  });

  document.getElementById("hideAllLayers").addEventListener("click", function () {
    state.filters.clear();
    buildLegend();
    draw();
  });

  els.hideDepleted.addEventListener("change", function () { state.hover = null; hideTooltip(); buildLegend(); updateHud(); mapTools.search(); draw(); });

  window.addEventListener("resize", function () { resize(); fitMap(); });

  els.prospectSelect.addEventListener("change", function () { selectProspect(els.prospectSelect.value); });
  icons.ready.then(function () { buildLegend(); draw(); });
  resize();
  loadConfig().then(function () {
    // Serial polling avoids overlapping requests and discards old-prospect responses.
    async function poll() {
      try {
        if (state.config.catalogUrl) {
          await refreshCatalog();
          if (state.followLastPlayed && state.selected.id !== state.catalog.activeProspect) {
            await selectProspect(state.catalog.activeProspect, false);
          }
          const current = state.catalog.prospects.find(function (item) { return item.id === state.selected.id; });
          if (current) state.selected = Object.assign({}, current, { mode: current.id === state.catalog.activeProspect ? "live" : "snapshot" });
        }
        await fetchMap();
      } catch (error) { setStatus(false, error.message); }
      state.timer = window.setTimeout(poll, Math.max(5000, state.config.pollIntervalMs || 30000));
    }
    state.timer = window.setTimeout(poll, Math.max(5000, state.config.pollIntervalMs || 30000));
  }).catch(function (error) { setStatus(false, error.message); });
})();
