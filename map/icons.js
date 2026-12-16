(function () {
  "use strict";
  const resourceFiles = {
    clay: "clay", redexotic: "red-exotic", aluminium: "aluminium", coal: "coal", copper: "copper", exotic: "exotic", gold: "gold", iron: "iron",
    limestone: "limestone", obsidian: "obsidian", oxite: "oxite", platinum: "platinum", salt: "salt",
    scoria: "scoria", silica: "silica", stone: "stone", sulfur: "sulfur", titanium: "titanium",
    unidentifiedrock: "unidentified-rock", uranium: "uranium", supercooledice: "super-cooled-ice"
  };
  const aliases = { exoticredraw: "redexotic", aluminum: "aluminium", bauxite: "aluminium", metal: "iron", silicon: "silica",
    sulphur: "sulfur", exoticrawuranium: "uranium", ice: "supercooledice" };
  const labels = { redexotic: "Red exotic", supercooledice: "Super-cooled ice", uranium: "Uranium", silica: "Silica" };
  const animals = ["moa", "chicken", "rooster", "tusker", "raptor", "buffalo", "slinker", "cow", "bull", "arcticmoa", "chew", "dog", "cat", "storca", "tundramonkey"];
  const sprites = new Map();
  const badges = new Map();
  const coreColors = { cave: "#ffb85b", base: "#62d8a4", drop: "#8ac7ff", tame: "#d8b987", landmark: "#e0a3ff" };

  function resourceKey(type) {
    const key = String(type || "unknown").toLowerCase().replace(/[^a-z0-9]/g, "");
    return aliases[key] || key;
  }

  function resourceLabel(type) {
    return labels[resourceKey(type)] || String(type || "Unknown").replace(/_/g, " ");
  }

  function loadSprite(key, path) {
    return new Promise(function (resolve, reject) {
      const image = new Image();
      image.onload = function () {
        // Trim transparent padding at render time; keep the original game asset unchanged.
        const canvas = document.createElement("canvas");
        canvas.width = image.naturalWidth;
        canvas.height = image.naturalHeight;
        const context = canvas.getContext("2d");
        context.drawImage(image, 0, 0);
        const pixels = context.getImageData(0, 0, canvas.width, canvas.height).data;
        let minX = canvas.width, minY = canvas.height, maxX = -1, maxY = -1;
        for (let y = 0; y < canvas.height; y += 1) {
          for (let x = 0; x < canvas.width; x += 1) {
            if (pixels[(y * canvas.width + x) * 4 + 3] < 16) continue;
            minX = Math.min(minX, x); minY = Math.min(minY, y);
            maxX = Math.max(maxX, x); maxY = Math.max(maxY, y);
          }
        }
        if (maxX < minX) { reject(new Error("Empty game icon")); return; }
        sprites.set(key, { image, x: minX, y: minY, width: maxX - minX + 1, height: maxY - minY + 1 });
        resolve();
      };
      image.onerror = reject;
      image.src = path;
    });
  }

  function deepOutline(ctx) {
    // Four recessed notches and clipped corners distinguish deep sites from loose nodes.
    const points = [[-20,-29],[-6,-29],[-6,-24],[6,-24],[6,-29],[20,-29],[29,-20],
      [29,-6],[24,-6],[24,6],[29,6],[29,20],[20,29],[6,29],[6,24],[-6,24],[-6,29],
      [-20,29],[-29,20],[-29,6],[-24,6],[-24,-6],[-29,-6],[-29,-20]];
    ctx.moveTo(points[0][0], points[0][1]);
    points.slice(1).forEach(function (point) { ctx.lineTo(point[0], point[1]); });
    ctx.closePath();
  }

  function makeBadge(key, deep, cave, core) {
    const cacheKey = [key, deep, cave, core].join(":");
    if (badges.has(cacheKey)) return badges.get(cacheKey);
    const canvas = document.createElement("canvas");
    canvas.width = canvas.height = 64;
    const ctx = canvas.getContext("2d");
    ctx.translate(32, 32);
    const backing = ctx.createRadialGradient(0, 0, 2, 0, 0, 30);
    backing.addColorStop(0, ["coal", "obsidian", "scoria"].includes(key) ? "#56615a" : "#2d3b33");
    backing.addColorStop(1, "#09100f");
    ctx.fillStyle = backing;
    ctx.strokeStyle = core ? coreColors[core] : deep ? (cave ? "#f1f7f2" : "#d3ad67") : "#849e94";
    ctx.lineWidth = deep ? 3.5 : 2.5;
    ctx.beginPath();
    if (deep) deepOutline(ctx);
    else ctx.arc(0, 0, 29, 0, Math.PI * 2);
    ctx.fill();
    ctx.stroke();
    const sprite = sprites.get(key);
    if (sprite) {
      const extent = core ? 42 : 44;
      const ratio = Math.min(extent / sprite.width, extent / sprite.height);
      const width = sprite.width * ratio, height = sprite.height * ratio;
      ctx.drawImage(sprite.image, sprite.x, sprite.y, sprite.width, sprite.height, -width / 2, -height / 2, width, height);
    } else if (key.startsWith("animal-")) {
      ctx.fillStyle = "#d8b987";
      [[-14, -12], [-5, -20], [6, -20], [15, -11]].forEach(function (point) { ctx.beginPath(); ctx.arc(point[0], point[1], 5, 0, Math.PI * 2); ctx.fill(); });
      ctx.beginPath(); ctx.ellipse(0, 5, 15, 12, 0, 0, Math.PI * 2); ctx.fill();
    } else {
      ctx.fillStyle = "#e5ece7";
      ctx.font = "bold 24px system-ui";
      ctx.textAlign = "center";
      ctx.textBaseline = "middle";
      ctx.fillText(resourceLabel(key).slice(0, 2).toUpperCase(), 0, 1);
    }
    const badge = { canvas, url: canvas.toDataURL("image/png"), authentic: Boolean(sprite) };
    badges.set(cacheKey, badge);
    return badge;
  }

  const loads = Object.keys(resourceFiles).map(function (key) {
    return loadSprite(key, "icons/resources/" + resourceFiles[key] + ".png");
  });
  animals.forEach(function (key) { loads.push(loadSprite("animal-" + key, "icons/animals/" + key + ".png")); });
  Object.keys(coreColors).forEach(function (key) { loads.push(loadSprite("core-" + key, "icons/map/" + key + ".png")); });

  window.IcarusIcons = {
    resourceKey, resourceLabel,
    resource: function (type, deep, cave) { return makeBadge(resourceKey(type), Boolean(deep), Boolean(cave), null); },
    tame: function (species) {
      let key = resourceKey(species);
      key = { dogb1: "dog", raptordesert: "raptor" }[key] || key;
      return key === "horse" ? makeBadge("core-tame", false, false, "tame") : makeBadge("animal-" + key, false, false, "tame");
    },
    core: function (type) { return makeBadge("core-" + type, false, false, type); },
    ready: Promise.allSettled(loads).then(function (results) {
      badges.clear();
      return results.filter(function (result) { return result.status === "fulfilled"; }).length;
    })
  };
})();
