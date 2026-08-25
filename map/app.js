(function () {
  const APP_VERSION = "1.0.1";
  const canvas = document.getElementById("mapCanvas");
  const ctx = canvas.getContext("2d");

  const state = {
    config: { mode: "snapshot", dataUrl: "live-map.json", pollIntervalMs: 5000, mapImageUrl: "", tileBaseUrl: "" },
    data: null,
    filters: new Set(),
    view: { scale: 0.7, x: 0, y: 0 },
    pointer: null,
    hover: null,
    mapImage: null,
    mapImageUrl: "",
    tileManifest: null,
    tiles: [],
    tilesLoaded: false,
    tileBaseUrl: "",
    lastFetch: null,
    filtersInitialized: false
  };

  const els = {
    prospectName: document.getElementById("prospectName"),
    appVersion: document.getElementById("appVersion"),
    connectionDot: document.getElementById("connectionDot"),
    connectionText: document.getElementById("connectionText"),
    lastUpdated: document.getElementById("lastUpdated"),
    playerCount: document.getElementById("playerCount"),
    resourceCount: document.getElementById("resourceCount"),
    deepOreCount: document.getElementById("deepOreCount"),
    weather: document.getElementById("weather"),
    worldTime: document.getElementById("worldTime"),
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

  const olympusGrid = {
    originX: -403915,
    originY: -402703,
    tileWidth: 50496,
    tileHeight: 50348,
    cols: 16,
    rows: 16,
    mapSize: 4096
  };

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

  function mapToOlympus(point) {
    const xRatio = point.x / olympusGrid.mapSize;
    const yRatio = point.y / olympusGrid.mapSize;
    return {
      worldX: olympusGrid.originX + xRatio * olympusGrid.tileWidth * olympusGrid.cols,
      worldY: olympusGrid.originY + yRatio * olympusGrid.tileHeight * olympusGrid.rows,
      grid: gridCell(point.x, point.y)
    };
  }

  function gridCell(x, y) {
    const col = Math.max(0, Math.min(olympusGrid.cols - 1, Math.floor((x / olympusGrid.mapSize) * olympusGrid.cols)));
    const row = Math.max(0, Math.min(olympusGrid.rows - 1, Math.floor((y / olympusGrid.mapSize) * olympusGrid.rows)));
    return String.fromCharCode(65 + col) + (row + 1);
  }

  function formatGrid(point) {
    return point.grid || mapToOlympus(point).grid;
  }

  function formatWorld(point) {
    const world = point.worldX === undefined || point.worldY === undefined ? mapToOlympus(point) : point;
    return Math.round(world.worldX) + ", " + Math.round(world.worldY);
  }

  function fitMap() {
    const map = mapDimensions();
    const panelReserve = window.innerWidth > 760 ? 380 : 0;
    const availableWidth = Math.max(320, window.innerWidth - panelReserve);
    const availableHeight = Math.max(320, window.innerHeight - 40);
    state.view.scale = Math.min(availableWidth / map.width, availableHeight / map.height) * 0.92;
    state.view.x = (availableWidth - map.width * state.view.scale) / 2 + 70;
    state.view.y = (window.innerHeight - map.height * state.view.scale) / 2 + 30;
    draw();
  }

  async function loadConfig() {
    try {
      const response = await fetch("map-config.json", { cache: "no-store" });
      if (response.ok) state.config = Object.assign(state.config, await response.json());
    } catch (error) {
      console.warn("Using default map config", error);
    }
    state.config.mode = normalizeMode(state.config.mode);
    loadMapImage(state.config.mapImageUrl);
    loadTiles(state.config.tileBaseUrl);
  }

  function normalizeMode(mode) {
    return String(mode || "snapshot").toLowerCase() === "live" ? "live" : "snapshot";
  }

  function loadMapImage(url) {
    if (!url || url === state.mapImageUrl) return;
    const image = new Image();
    image.onload = function () {
      state.mapImage = image;
      state.mapImageUrl = url;
      draw();
    };
    image.src = url;
  }

  async function loadTiles(baseUrl) {
    if (!baseUrl || baseUrl === state.tileBaseUrl) return;
    state.tileBaseUrl = baseUrl.replace(/\/$/, "");
    state.tilesLoaded = false;
    try {
      const response = await fetch(state.tileBaseUrl + "/manifest.json", { cache: "force-cache" });
      if (!response.ok) throw new Error("Tile manifest returned " + response.status);
      state.tileManifest = await response.json();
      let loaded = 0;
      const total = state.tileManifest.tiles.flat().length;
      state.tiles = state.tileManifest.tiles.map(function (row) {
        return row.map(function (filename) {
          const image = new Image();
          image.onload = image.onerror = function () {
            loaded += 1;
            if (loaded >= total) {
              state.tilesLoaded = true;
              draw();
            }
          };
          image.src = state.tileBaseUrl + "/" + filename;
          return image;
        });
      });
    } catch (error) {
      console.warn("Map tiles unavailable", error);
    }
  }

  async function fetchMap() {
    try {
      const response = await fetch(state.config.dataUrl, { cache: "no-store" });
      if (!response.ok) throw new Error("Map feed returned " + response.status);
      const firstLoad = !state.data;
      state.data = await response.json();
      state.lastFetch = new Date();
      setStatus(true, feedUpdatedText());
      updateHud();
      buildLegend();
      if (firstLoad) fitMap();
      draw();
    } catch (error) {
      setStatus(false, error.message);
    }
  }

  function setStatus(online, message) {
    els.connectionDot.classList.toggle("online", online);
    els.connectionText.textContent = online ? statusLabel() : "Offline";
    els.lastUpdated.textContent = online ? message || feedUpdatedText() : message || "Waiting for feed";
  }

  function statusLabel() {
    return state.config.mode === "live" ? "Live Feed" : "Snapshot";
  }

  function feedUpdatedText() {
    const updatedAt = state.data && state.data.updatedAt ? new Date(state.data.updatedAt) : state.lastFetch;
    if (!updatedAt || Number.isNaN(updatedAt.getTime())) return "Loaded";
    return "Updated " + updatedAt.toLocaleTimeString([], { hour: "numeric", minute: "2-digit", second: "2-digit" });
  }

  function filterKey(group, value) {
    return group + ":" + String(value || group).toLowerCase();
  }

  function buildLegend() {
    if (!state.data) return;
    const desired = legendItems();
    if (!state.filtersInitialized) {
      desired.forEach(function (item) { state.filters.add(item.key); });
      state.filtersInitialized = true;
    }
    els.layerList.innerHTML = "";
    addLegendGroup("Core", desired.filter(function (item) { return item.group === "core"; }));
    addLegendGroup("Deep Ore Deposits", desired.filter(function (item) { return item.group === "deepOreSites"; }));
    addLegendGroup("Ore Nodes", desired.filter(function (item) { return item.group === "ore"; }));
    addLegendGroup("Other Markers", desired.filter(function (item) { return item.group === "other"; }));
  }

  function legendItems() {
    const data = state.data || {};
    const summary = data.summary || {};
    const oreCounts = summary.ores || {};
    const deepOreSiteCounts = summary.deepOreSiteTypes || summary.deepOres || {};
    const otherCounts = summary.otherMarkers || {};
    const items = [
      { group: "core", key: filterKey("core", "players"), label: "Players", count: (data.players || []).length, color: markerPalette.player, shape: "circle" },
      { group: "core", key: filterKey("core", "bases"), label: "Structures", count: (data.bases || []).length, color: markerPalette.base, shape: "square" },
      { group: "core", key: filterKey("core", "drops"), label: "Drop Ships", count: (data.drops || []).length, color: markerPalette.drop, shape: "diamond" },
      { group: "core", key: filterKey("core", "caves"), label: "Caves", count: (data.caves || []).length, color: markerPalette.cave, shape: "triangle" }
    ];
    Object.keys(deepOreSiteCounts).sort().forEach(function (ore) {
      items.push({ group: "deepOreSites", key: filterKey("deepOreSites", ore), label: ore, count: deepOreSiteCounts[ore], color: oreColor(ore), shape: "diamond" });
    });
    Object.keys(oreCounts).sort().forEach(function (ore) {
      items.push({ group: "ore", key: filterKey("ore", ore), label: ore, count: oreCounts[ore], color: oreColor(ore), shape: "circle" });
    });
    Object.keys(otherCounts).sort().forEach(function (name) {
      items.push({ group: "other", key: filterKey("other", name), label: name, count: otherCounts[name], color: markerPalette[name.toLowerCase()] || "#d9a1ff", shape: "diamond" });
    });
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
        '<i class="swatch ' + escapeAttr(item.shape) + '" style="background:' + escapeAttr(item.color) + ';--swatch:' + escapeAttr(item.color) + '"></i>',
        "<span>" + escapeHtml(item.label) + "</span>",
        "</span>",
        '<span class="layer-count">' + item.count + "</span>",
        '<input type="checkbox" data-filter="' + escapeAttr(item.key) + '"' + (state.filters.has(item.key) ? " checked" : "") + ">"
      ].join("");
      group.appendChild(label);
    });
    els.layerList.appendChild(group);
  }

  function updateHud() {
    const data = state.data || {};
    const resources = data.resources || [];
    const deepOreSites = getDeepOreSites(data);
    const players = data.players || [];
    const summary = data.summary || {};
    els.prospectName.textContent = data.prospect || "Unknown prospect";
    els.playerCount.textContent = String(players.length);
    els.resourceCount.textContent = String(summary.resources || resources.length);
    els.deepOreCount.textContent = String(summary.deepOreSites || summary.deepOre || deepOreSites.length);
    els.structureCount.textContent = String(summary.bases || (data.bases || []).length);
    els.caveCount.textContent = String(summary.caves || (data.caves || []).length);
    els.dropCount.textContent = String(summary.drops || (data.drops || []).length);
    els.otherCount.textContent = String(summary.other || (data.other || []).length);
    els.weather.textContent = data.weather || "--";
    els.worldTime.textContent = data.worldTime || "--";
    els.playerList.innerHTML = players.map(function (player) {
      return [
        '<article class="player">',
        '<span class="player-color" style="background:' + escapeAttr(player.color || markerPalette.player) + '"></span>',
        "<div><strong>" + escapeHtml(player.name || "Player") + "</strong><span>" + escapeHtml(formatGrid(player)) + "</span></div>",
        '<span class="health">' + Math.round(player.health || 0) + "%</span>",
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
    drawResources();
    drawDeepOreSites();
    drawCaves();
    drawDrops();
    drawOther();
    drawBases();
    drawPlayers();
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
    const cellW = width / 16;
    const cellH = height / 16;
    ctx.strokeStyle = state.tilesLoaded ? "rgba(255,255,255,0.16)" : "rgba(238,244,232,0.14)";
    ctx.lineWidth = 1;
    ctx.fillStyle = state.tilesLoaded ? "rgba(255,255,255,0.72)" : "rgba(238,244,232,0.48)";
    ctx.font = "11px ui-monospace, Consolas, monospace";
    ctx.textAlign = "center";
    for (let i = 0; i <= 16; i += 1) {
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
      if (i < 16) {
        ctx.fillText(String.fromCharCode(65 + i), origin.x + (i + 0.5) * cellW, origin.y - 8);
        ctx.fillText(String(i + 1), origin.x - 16, origin.y + (i + 0.5) * cellH + 3);
      }
    }
    ctx.textAlign = "start";
  }

  function drawResources() {
    (state.data.resources || []).forEach(function (resource) {
      if (!state.filters.has(filterKey("ore", resource.type))) return;
      drawMarker(resource, oreColor(resource.type), state.hover && state.hover.item === resource ? 7 : 4.5, "circle");
    });
  }

  function drawDeepOreSites() {
    getDeepOreSites(state.data).forEach(function (deposit) {
      if (!state.filters.has(filterKey("deepOreSites", deposit.type))) return;
      drawDeepOreMarker(deposit, state.hover && state.hover.item === deposit);
    });
  }

  function drawCaves() {
    if (!state.filters.has(filterKey("core", "caves"))) return;
    (state.data.caves || []).forEach(function (cave) {
      drawMarker(cave, markerPalette.cave, 7, "triangle");
    });
  }

  function drawDrops() {
    if (!state.filters.has(filterKey("core", "drops"))) return;
    (state.data.drops || []).forEach(function (drop) {
      drawMarker(drop, markerPalette.drop, 7, "diamond");
      if (state.view.scale > 0.42) drawLabel(worldToScreen(drop), "Drop Ship");
    });
  }

  function drawOther() {
    (state.data.other || []).forEach(function (item) {
      if (!state.filters.has(filterKey("other", item.name))) return;
      drawMarker(item, markerPalette[String(item.name || "").toLowerCase()] || "#d9a1ff", 6, "diamond");
    });
  }

  function drawBases() {
    if (!state.filters.has(filterKey("core", "bases"))) return;
    (state.data.bases || []).forEach(function (base) {
      drawMarker(base, markerPalette.base, 6, "square");
    });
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

  function drawDeepOreMarker(point, active) {
    const screen = worldToScreen(point);
    const radius = active ? 8 : 5.5;
    if (screen.x < -30 || screen.x > canvas.clientWidth + 30 || screen.y < -30 || screen.y > canvas.clientHeight + 30) return;
    ctx.save();
    ctx.fillStyle = oreColor(point.type);
    ctx.strokeStyle = point.kind === "Cave" ? "#ffffff" : "rgba(0,0,0,0.72)";
    ctx.lineWidth = point.kind === "Cave" ? 2.2 : 1.6;
    ctx.beginPath();
    ctx.moveTo(screen.x, screen.y - radius);
    ctx.lineTo(screen.x + radius, screen.y);
    ctx.lineTo(screen.x, screen.y + radius);
    ctx.lineTo(screen.x - radius, screen.y);
    ctx.closePath();
    ctx.fill();
    ctx.stroke();
    ctx.fillStyle = "rgba(8,13,12,0.72)";
    ctx.fillRect(screen.x - 2, screen.y - radius - 2, 4, radius * 2 + 4);
    ctx.restore();
  }

  function drawHover() {
    if (!state.hover) return;
    const screen = worldToScreen(state.hover.item);
    ctx.strokeStyle = "#ffffff";
    ctx.lineWidth = 2;
    ctx.beginPath();
    ctx.arc(screen.x, screen.y, 12, 0, Math.PI * 2);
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
    if (!state.data) return null;
    const candidates = [];
    addHoverCandidates(candidates, state.data.players || [], "Player", filterKey("core", "players"));
    addHoverCandidates(candidates, state.data.bases || [], "Base", filterKey("core", "bases"));
    addHoverCandidates(candidates, state.data.drops || [], "Drop Ship", filterKey("core", "drops"));
    addHoverCandidates(candidates, state.data.caves || [], "Cave", filterKey("core", "caves"));
    (state.data.resources || []).forEach(function (item) { addHoverPoint(candidates, item, item.type || "Ore", filterKey("ore", item.type)); });
    getDeepOreSites(state.data).forEach(function (item) { addHoverPoint(candidates, item, (item.type || "Unknown") + " Deep Ore Deposit", filterKey("deepOreSites", item.type)); });
    (state.data.other || []).forEach(function (item) { addHoverPoint(candidates, item, item.name || "Marker", filterKey("other", item.name)); });
    return candidates.reduce(function (best, candidate) {
      const screen = worldToScreen(candidate.item);
      const dx = x - screen.x;
      const dy = y - screen.y;
      const distance = dx * dx + dy * dy;
      if (distance > 225) return best;
      if (!best || distance < best.distance) return Object.assign(candidate, { distance });
      return best;
    }, null);
  }

  function addHoverCandidates(candidates, items, label, key) {
    items.forEach(function (item) { addHoverPoint(candidates, item, item.name || label, key); });
  }

  function addHoverPoint(candidates, item, label, key) {
    if (!state.filters.has(key)) return;
    candidates.push({ item, label });
  }

  function getDeepOreSites(data) {
    if (!data) return [];
    return data.deepOreSites || data.deepOre || [];
  }

  function showTooltip(hover, pageX, pageY) {
    const details = [];
    if (hover.item.kind) details.push("Kind: " + escapeHtml(hover.item.kind));
    if (hover.item.rawClass) details.push("Class: " + escapeHtml(hover.item.rawClass));
    els.tooltip.innerHTML = [
      "<strong>" + escapeHtml(hover.label) + "</strong>",
      "Grid: " + escapeHtml(formatGrid(hover.item)),
      "<br>World: " + escapeHtml(formatWorld(hover.item)),
      details.length ? "<br>" + details.join("<br>") : ""
    ].join("");
    els.tooltip.style.left = Math.min(canvas.clientWidth - 280, pageX + 14) + "px";
    els.tooltip.style.top = Math.min(canvas.clientHeight - 90, pageY + 14) + "px";
    els.tooltip.style.display = "block";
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
    state.pointer = { id: event.pointerId, x: event.clientX, y: event.clientY };
  });

  canvas.addEventListener("pointermove", function (event) {
    const rect = canvas.getBoundingClientRect();
    const local = { x: event.clientX - rect.left, y: event.clientY - rect.top };
    const world = screenToWorld(local);
    const olympus = mapToOlympus(world);
    els.coordReadout.textContent = olympus.grid + " | x: " + Math.round(olympus.worldX) + " y: " + Math.round(olympus.worldY);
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

  canvas.addEventListener("pointerup", function () {
    canvas.classList.remove("dragging");
    state.pointer = null;
  });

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

  window.addEventListener("resize", resize);

  loadConfig().then(function () {
    resize();
    fetchMap();
    if (state.config.mode === "live") {
      window.setInterval(fetchMap, Math.max(1000, state.config.pollIntervalMs));
    }
  });
})();
