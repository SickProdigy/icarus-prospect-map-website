(function () {
  "use strict";
  window.IcarusMapTools = function (api) {
    const els = {};
    ["mapSearch", "searchQuery", "searchOrigin", "searchResults", "navigationStatus", "measureTool", "pinTool", "clearMapTools",
      "pinForm", "pinName", "cancelPin", "pinList", "navigationDetails"].forEach(function (id) { els[id] = document.getElementById(id); });
    let prospect = "", pins = [], pendingPin = null, mode = "browse", measure = [], selectedGrid = null;
    let storageWarning = "";
    function dimensions() { return (api.getData() || {}).map || { width: 4096, height: 4096, cols: 16, rows: 16, bounds: { min_x: -403200, max_x: 403200, min_y: -403200, max_y: 403200 } }; }
    function inside(point) { const map = dimensions(); return Number.isFinite(point.x) && Number.isFinite(point.y) && point.x >= 0 && point.y >= 0 && point.x < map.width && point.y < map.height; }
    function key() { return "sg-icarus:pins:v1:" + prospect; }
    function status(text) { els.navigationStatus.textContent = text + (storageWarning ? " " + storageWarning : ""); }
    function distance(a, b) {
      const map = dimensions(), bounds = map.bounds;
      return Math.hypot((b.x - a.x) * (bounds.max_x - bounds.min_x) / map.width,
        (b.y - a.y) * (bounds.max_y - bounds.min_y) / map.height) / 100;
    }
    function formatDistance(value) { return value >= 1000 ? (value / 1000).toFixed(2) + " km" : Math.round(value).toLocaleString() + " m"; }
    function savePins() {
      try { localStorage.setItem(key(), JSON.stringify(pins)); storageWarning = ""; }
      catch (_error) { storageWarning = "Browser storage unavailable; pins will last for this visit."; }
    }
    function setMode(value) {
      mode = value;
      els.measureTool.setAttribute("aria-pressed", String(mode === "measure"));
      els.pinTool.setAttribute("aria-pressed", String(mode === "pin"));
      api.canvas.classList.toggle("placing-marker", mode !== "browse");
    }
    function renderPins() {
      els.pinList.replaceChildren();
      pins.forEach(function (pin) {
        const row = document.createElement("div"); row.className = "personal-pin";
        const button = document.createElement("button"); button.type = "button"; button.textContent = pin.name;
        button.addEventListener("click", function () { api.focus(pin); });
        const remove = document.createElement("button"); remove.type = "button"; remove.textContent = "×";
        remove.setAttribute("aria-label", "Remove pin " + pin.name);
        remove.addEventListener("click", function () { pins = pins.filter(function (item) { return item.id !== pin.id; }); savePins(); renderPins(); refreshOrigins(); api.redraw(); });
        row.append(button, remove); els.pinList.appendChild(row);
      });
    }
    function refreshOrigins() {
      const selected = els.searchOrigin.value;
      els.searchOrigin.replaceChildren();
      const add = function (value, text) { const option = document.createElement("option"); option.value = value; option.textContent = text; els.searchOrigin.appendChild(option); };
      add("centre", "Map centre");
      ((api.getData() || {}).players || []).forEach(function (player, index) { add("player:" + index, "Saved player: " + player.name); });
      pins.forEach(function (pin) { add("pin:" + pin.id, "Pin: " + pin.name); });
      if (Array.from(els.searchOrigin.options).some(function (option) { return option.value === selected; })) els.searchOrigin.value = selected;
    }
    function origin() {
      const choice = els.searchOrigin.value, data = api.getData() || {};
      if (choice.startsWith("player:")) return (data.players || [])[Number(choice.slice(7))] || { x: 2048, y: 2048 };
      if (choice.startsWith("pin:")) return pins.find(function (pin) { return pin.id === choice.slice(4); }) || { x: 2048, y: 2048 };
      return { x: dimensions().width / 2, y: dimensions().height / 2 };
    }
    function search() {
      const query = els.searchQuery.value.trim(), lower = query.toLowerCase();
      els.searchResults.replaceChildren(); selectedGrid = null;
      const match = /^([a-p])(1[0-6]|[1-9])$/i.exec(query);
      if (match) {
        const map = dimensions(), col = match[1].toUpperCase().charCodeAt(0) - 65, row = Number(match[2]) - 1;
        selectedGrid = { col: col, row: row };
        api.focus({ x: (col + 0.5) * map.width / (map.cols || 16), y: (row + 0.5) * map.height / (map.rows || 16) });
        status("Grid " + query.toUpperCase() + " highlighted. Each square is 504 × 504 m."); api.redraw(); return;
      }
      if (query.length < 2) { status("Enter a grid such as H14, a resource, landmark or saved animal name."); api.redraw(); return; }
      const start = origin();
      const results = api.getEntries().filter(function (entry) {
        return [entry.label, entry.item.type, entry.item.species, entry.item.kind, entry.item.name, entry.item.grid].join(" ").toLowerCase().includes(lower) ||
          (entry.item.type && window.IcarusIcons.resourceKey(entry.item.type) === window.IcarusIcons.resourceKey(query));
      }).map(function (entry) { return Object.assign({}, entry, { distance: distance(start, entry.item) }); })
        .sort(function (a, b) { return a.distance - b.distance; });
      results.slice(0, 12).forEach(function (entry) {
        const button = document.createElement("button"); button.type = "button";
        button.textContent = entry.label + " · " + (entry.item.grid || "") + " · " + formatDistance(entry.distance);
        button.addEventListener("click", function () { api.reveal(entry); api.focus(entry.item); });
        els.searchResults.appendChild(button);
      });
      status(results.length ? results.length + " matches; nearest first. Straight-line distances from " + els.searchOrigin.selectedOptions[0].textContent.toLowerCase() + "." : "No matching saved markers. Try another search or include depleted sites.");
      api.redraw();
    }
    function selectProspect(id) {
      prospect = id; pins = []; measure = []; selectedGrid = null; pendingPin = null; storageWarning = "";
      setMode("browse"); els.pinForm.hidden = true; els.pinName.value = ""; els.searchResults.replaceChildren(); els.searchQuery.value = "";
      try {
        const stored = JSON.parse(localStorage.getItem(key()) || "[]");
        if (Array.isArray(stored)) pins = stored.filter(function (pin) { return pin && typeof pin.id === "string" && typeof pin.name === "string" && pin.name.length <= 80 && inside(pin); }).slice(0, 100)
          .map(function (pin) { return { id: pin.id, name: pin.name, x: pin.x, y: pin.y }; });
      } catch (_error) { storageWarning = "Browser storage unavailable; pins will last for this visit."; }
      renderPins(); refreshOrigins(); status("Search a grid/resource, measure a route, or add a pin private to this browser."); api.redraw();
    }
    els.mapSearch.addEventListener("submit", function (event) { event.preventDefault(); search(); });
    els.searchOrigin.addEventListener("change", function () { if (els.searchQuery.value.trim()) search(); });
    els.measureTool.addEventListener("click", function () { els.navigationDetails.open = true; measure = []; setMode(mode === "measure" ? "browse" : "measure"); status(mode === "measure" ? "Click two points on the map to measure horizontal distance." : "Measurement paused."); api.redraw(); });
    els.pinTool.addEventListener("click", function () { els.navigationDetails.open = true; setMode(mode === "pin" ? "browse" : "pin"); status(mode === "pin" ? "Click the map to place a personal pin." : "Pin placement paused."); });
    els.clearMapTools.addEventListener("click", function () { measure = []; selectedGrid = null; pendingPin = null; els.pinForm.hidden = true; els.searchResults.replaceChildren(); setMode("browse"); status("Map tools cleared. Saved personal pins remain."); api.redraw(); });
    els.cancelPin.addEventListener("click", function () { pendingPin = null; els.pinForm.hidden = true; setMode("browse"); api.redraw(); });
    els.pinForm.addEventListener("submit", function (event) {
      event.preventDefault(); const name = els.pinName.value.trim().slice(0, 80);
      if (!pendingPin || !name) return;
      if (pins.length >= 100) { status("Remove a pin before adding more (100 per prospect)."); return; }
      pins.push({ id: crypto.randomUUID(), name: name, x: pendingPin.x, y: pendingPin.y }); savePins();
      pendingPin = null; els.pinForm.hidden = true; els.pinName.value = ""; setMode("browse"); renderPins(); refreshOrigins(); status("Personal pin saved for this prospect in this browser."); api.redraw();
    });
    return {
      selectProspect: selectProspect, refresh: refreshOrigins, pins: function () { return pins; }, search: search,
      mapClick: function (point) {
        if (mode === "browse") return;
        if (!inside(point)) { status("Choose a point inside the map."); return; }
        if (mode === "measure") {
          if (measure.length === 2) measure = [];
          measure.push({ x: point.x, y: point.y });
          status(measure.length === 2 ? "Horizontal distance: " + formatDistance(distance(measure[0], measure[1])) + ". Click to start another measurement." : "Start selected. Click the end point.");
        } else {
          pendingPin = { x: point.x, y: point.y }; els.navigationDetails.open = true; els.pinForm.hidden = false; els.pinName.focus();
          status("Name this pin and choose Save pin. It stays private to this browser.");
        }
        api.redraw();
      },
      draw: function (ctx, project, scale) {
        ctx.save();
        if (selectedGrid) {
          const map = dimensions(), width = map.width / (map.cols || 16), height = map.height / (map.rows || 16);
          const point = project({ x: selectedGrid.col * width, y: selectedGrid.row * height });
          ctx.strokeStyle = "#ffd071"; ctx.lineWidth = 3; ctx.fillStyle = "rgba(255,208,113,0.12)";
          ctx.fillRect(point.x, point.y, width * scale, height * scale); ctx.strokeRect(point.x, point.y, width * scale, height * scale);
        }
        pins.concat(pendingPin ? [Object.assign({ name: "New pin" }, pendingPin)] : []).forEach(function (pin) {
          const point = project(pin); ctx.fillStyle = "#82d7ff"; ctx.strokeStyle = "#08110d"; ctx.lineWidth = 2;
          ctx.beginPath(); ctx.arc(point.x, point.y - 5, 7, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
          ctx.beginPath(); ctx.moveTo(point.x - 4, point.y); ctx.lineTo(point.x, point.y + 8); ctx.lineTo(point.x + 4, point.y); ctx.fill();
          if (scale > 0.25) { ctx.fillStyle = "#eefaff"; ctx.font = "12px system-ui"; ctx.fillText(pin.name, point.x + 11, point.y - 7); }
        });
        if (measure.length) {
          const points = measure.map(project); ctx.strokeStyle = "#82d7ff"; ctx.lineWidth = 2; ctx.setLineDash([6, 4]); ctx.beginPath(); ctx.moveTo(points[0].x, points[0].y);
          if (points[1]) ctx.lineTo(points[1].x, points[1].y); ctx.stroke(); ctx.setLineDash([]);
          points.forEach(function (point) { ctx.fillStyle = "#82d7ff"; ctx.beginPath(); ctx.arc(point.x, point.y, 5, 0, Math.PI * 2); ctx.fill(); });
          if (points[1]) { ctx.fillStyle = "#e6f8ff"; ctx.font = "bold 14px system-ui"; ctx.fillText(formatDistance(distance(measure[0], measure[1])), (points[0].x + points[1].x) / 2 + 8, (points[0].y + points[1].y) / 2 - 8); }
        }
        ctx.restore();
      }
    };
  };
})();
