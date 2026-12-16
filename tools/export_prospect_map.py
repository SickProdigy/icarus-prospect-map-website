#!/usr/bin/env python3
"""Convert an Icarus dedicated-server prospect save into the website map feed."""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import math
import os
import re
import tempfile
import time
import struct
import zlib
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


DEFAULT_SOURCE = Path("/prospects/Elysium Try.json")
DEFAULT_OUTPUT = Path(__file__).resolve().parents[1] / "map" / "live-map.json"
GRID_COLS = 16
GRID_ROWS = 16
# Icarus Intel's 16 x 50400 cm world grid, centered at world (0, 0).
# All supported terrain sets use this extent; do not infer it from actor bounds.
MAP_PROFILES = {
    "olympus": {"prospectKeys": ["Outpost006_Olympus", "OpenWorld_Olympus"],
                "min_x": -403200, "max_x": 403200, "min_y": -403200, "max_y": 403200},
    "prometheus": {"prospectKeys": ["OpenWorld_Prometheus"],
                   "min_x": -403200, "max_x": 403200, "min_y": -403200, "max_y": 403200},
    "elysium": {"prospectKeys": ["OpenWorld_Elysium"],
                "min_x": -403200, "max_x": 403200, "min_y": -403200, "max_y": 403200},
}
MAP_SIZE = 4096
KNOWN_RESOURCE_TYPES = {
    "Aluminium",
    "Coal",
    "Copper",
    "Exotic",
    "Gold",
    "Iron",
    "Limestone",
    "Obsidian",
    "Oxite",
    "Platinum",
    "Salt",
    "Silicon",
    "Stone",
    "Sulfur",
    "Titanium",
}


@dataclass
class UeProperty:
    name: str
    type_name: str
    value: Any = None
    inner_type: str | None = None
    struct_type: str | None = None
    nested: list["UeProperty"] = field(default_factory=list)

    def find(self, name: str) -> "UeProperty | None":
        for prop in self.nested:
            if prop.name.lower() == name.lower():
                return prop
        return None


class UeReader:
    fixed_struct_sizes = {
        "Vector": 12,
        "Vector2D": 8,
        "Rotator": 12,
        "Quat": 16,
        "LinearColor": 16,
        "Color": 4,
        "Guid": 16,
        "DateTime": 8,
        "Timespan": 8,
    }

    def __init__(self, data: bytes):
        self.data = data
        self.pos = 0

    def remaining(self) -> int:
        return len(self.data) - self.pos

    def read(self, count: int) -> bytes:
        if self.pos + count > len(self.data):
            raise EOFError("Unexpected end of UE property data")
        value = self.data[self.pos : self.pos + count]
        self.pos += count
        return value

    def read_u8(self) -> int:
        return self.read(1)[0]

    def read_i32(self) -> int:
        return struct.unpack("<i", self.read(4))[0]

    def read_u32(self) -> int:
        return struct.unpack("<I", self.read(4))[0]

    def read_i64(self) -> int:
        return struct.unpack("<q", self.read(8))[0]

    def read_f32(self) -> float:
        return struct.unpack("<f", self.read(4))[0]

    def read_f64(self) -> float:
        return struct.unpack("<d", self.read(8))[0]

    def read_fstring(self) -> str | None:
        if self.remaining() < 4:
            return None
        length = self.read_i32()
        if length == 0:
            return ""
        if length < 0:
            byte_count = abs(length) * 2
            raw = self.read(byte_count)
            return raw[:-2].decode("utf-16-le", errors="replace")
        raw = self.read(length)
        return raw[:-1].decode("utf-8", errors="replace")

    def read_properties(self, end: int | None = None) -> list[UeProperty]:
        end = len(self.data) if end is None else end
        props: list[UeProperty] = []
        while self.pos < end and self.remaining() >= 4:
            prop = self.read_property()
            if prop is None or prop.name.lower() == "none":
                break
            props.append(prop)
        return props

    def read_property(self) -> UeProperty | None:
        name = self.read_fstring()
        if not name or name.lower() == "none":
            return UeProperty("None", "terminator")

        type_name = self.read_fstring() or ""
        size = self.read_i32()
        self.read_i32()
        prop = UeProperty(name, type_name)

        if type_name == "ArrayProperty":
            prop.inner_type = self.read_fstring()
            self.read_u8()
            self.read_array_value(prop, size)
        elif type_name == "StructProperty":
            prop.struct_type = self.read_fstring()
            self.read(17)
            self.read_struct_value(prop, size)
        elif type_name == "EnumProperty":
            self.read_fstring()
            self.read_u8()
            prop.value = self.read_fstring()
        elif type_name == "BoolProperty":
            prop.value = self.read_u8() != 0
            self.read_u8()
        else:
            self.read_u8()
            prop.value = self.read_simple_value(type_name, size)

        return prop

    def read_property_tag(self) -> UeProperty | None:
        name = self.read_fstring()
        if not name or name.lower() == "none":
            return None
        type_name = self.read_fstring() or ""
        self.read_i32()
        self.read_i32()
        prop = UeProperty(name, type_name)
        if type_name == "StructProperty":
            prop.struct_type = self.read_fstring()
            self.read(16)
        elif type_name == "ArrayProperty":
            prop.inner_type = self.read_fstring()
        elif type_name == "EnumProperty":
            self.read_fstring()
        self.read_u8()
        return prop

    def read_array_value(self, prop: UeProperty, size: int) -> None:
        value_end = self.pos + size
        count = self.read_i32()
        if prop.inner_type == "StructProperty":
            prototype = self.read_property_tag()
            if prototype:
                prop.struct_type = prototype.struct_type
                for _ in range(count):
                    element = UeProperty(prototype.name, "StructProperty", struct_type=prototype.struct_type)
                    element.nested.extend(self.read_properties(value_end))
                    prop.nested.append(element)
        elif prop.inner_type == "ByteProperty":
            prop.value = self.read(count)
        elif prop.inner_type in {"NameProperty", "StrProperty"}:
            prop.value = [self.read_fstring() for _ in range(count)]
        elif prop.inner_type == "IntProperty":
            prop.value = [self.read_i32() for _ in range(count)]

        self.pos = max(self.pos, value_end)

    def read_struct_value(self, prop: UeProperty, size: int) -> None:
        if prop.struct_type in self.fixed_struct_sizes:
            raw = self.read(self.fixed_struct_sizes[prop.struct_type])
            prop.value = decode_fixed_struct(prop.struct_type or "", raw)
            return

        end = self.pos + size
        prop.nested.extend(self.read_properties(end))
        self.pos = max(self.pos, end)

    def read_simple_value(self, type_name: str, size: int) -> Any:
        if type_name == "IntProperty":
            return self.read_i32()
        if type_name == "UInt32Property":
            return self.read_u32()
        if type_name == "Int64Property":
            return self.read_i64()
        if type_name == "FloatProperty":
            return self.read_f32()
        if type_name == "DoubleProperty":
            return self.read_f64()
        if type_name in {"StrProperty", "NameProperty"}:
            return self.read_fstring()
        return self.read(size)


def decode_fixed_struct(struct_type: str, raw: bytes) -> Any:
    if struct_type == "Vector":
        x, y, z = struct.unpack("<fff", raw)
        return {"x": x, "y": y, "z": z}
    if struct_type == "Vector2D":
        x, y = struct.unpack("<ff", raw)
        return {"x": x, "y": y}
    if struct_type in {"Rotator", "Quat", "LinearColor"}:
        return list(struct.unpack("<" + "f" * (len(raw) // 4), raw))
    return raw


def find_property(props: list[UeProperty], name: str) -> UeProperty | None:
    for prop in props:
        if prop.name.lower() == name.lower():
            return prop
        nested = find_property(prop.nested, name)
        if nested:
            return nested
    return None


def stable_save_copy(path: Path, attempts: int = 3) -> tuple[bytes, float]:
    """Copy a completed save; never export from a file changing during the read."""
    for attempt in range(attempts):
        before = path.stat()
        data = path.read_bytes()
        time.sleep(0.2)
        after = path.stat()
        if (before.st_ino, before.st_size, before.st_mtime_ns) == (after.st_ino, after.st_size, after.st_mtime_ns) and len(data) == after.st_size:
            return data, after.st_mtime
        time.sleep(0.3 * (attempt + 1))
    raise RuntimeError("Save changed during copy; retaining the last successful export")


def load_prospect(path: Path) -> tuple[dict[str, Any], list[UeProperty]]:
    # The immutable bytes object is the temporary copy. Decode only after checking stability.
    data, modified = stable_save_copy(path)
    root = json.loads(data.decode("utf-8-sig"))
    root["_snapshotModifiedAt"] = modified
    compressed = base64.b64decode(root["ProspectBlob"]["BinaryBlob"], validate=True)
    blob = zlib.decompress(compressed)
    props = UeReader(blob).read_properties()
    if not find_property(props, "StateRecorderBlobs"):
        raise ValueError("Save has no actor state; retaining the last successful export")
    return root, props


def atomic_json(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix="." + path.name, dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(data, stream, indent=2, allow_nan=False)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.chmod(temporary, 0o644)
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def actor_records(props: list[UeProperty]) -> list[dict[str, Any]]:
    state_blobs = find_property(props, "StateRecorderBlobs")
    if not state_blobs:
        return []
    records = []
    for element in state_blobs.nested:
        binary_data = value_of(element.find("BinaryData"))
        if not isinstance(binary_data, bytes):
            continue
        try:
            inner = UeReader(binary_data).read_properties()
        except (EOFError, ValueError, struct.error):
            continue
        cls = value_of(find_property(inner, "ActorClassName"))
        if not isinstance(cls, str):
            continue
        transform = find_property(inner, "ActorTransform") or find_property(inner, "GridTransform")
        translation = value_of(transform.find("Translation")) if transform else None
        guid = value_of(find_property(inner, "IcarusActorGUID"))
        identity = (guid if guid else value_of(find_property(inner, "ActorPathName"))) or repr(translation)
        identity = hashlib.sha256(f"{cls}:{identity}".encode()).hexdigest()[:20]
        records.append({
            "id": identity, "class": cls, "translation": translation,
            "resource": normalized_resource(value_of(find_property(inner, "ResourceDTKey"))),
            "player_id": value_of(find_property(inner, "PlayerID")),
            "chr_slot": value_of(find_property(inner, "ChrSlot")),
            "health": value_of(find_property(inner, "Health")),
            "remaining": value_of(find_property(inner, "ResourceRemaining")),
            "mined": value_of(find_property(inner, "bIsVoxelFullyMined")),
            "_props": inner,
        })
    return records


def value_of(prop: UeProperty | None) -> Any:
    return None if prop is None else prop.value


def world_to_map(point: dict[str, float], bounds: dict[str, float] | None = None, map_size: int = MAP_SIZE) -> dict[str, float]:
    bounds = bounds or fixed_bounds()
    span_x = max(bounds["max_x"] - bounds["min_x"], 1)
    span_y = max(bounds["max_y"] - bounds["min_y"], 1)
    return {
        "x": ((point["x"] - bounds["min_x"]) / span_x) * map_size,
        "y": ((point["y"] - bounds["min_y"]) / span_y) * map_size,
    }


def map_point(point: dict[str, float], bounds: dict[str, float]) -> dict[str, float]:
    mapped = world_to_map(point, bounds)
    return {
        **mapped,
        "worldX": point["x"],
        "worldY": point["y"],
        "worldZ": point.get("z", 0),
        "grid": grid_cell(mapped["x"], mapped["y"]),
    }


def grid_cell(x: float, y: float) -> str:
    col = max(0, min(GRID_COLS - 1, int((x / MAP_SIZE) * GRID_COLS)))
    row = max(0, min(GRID_ROWS - 1, int((y / MAP_SIZE) * GRID_ROWS)))
    return f"{chr(65 + col)}{row + 1}"


def fixed_bounds(map_id: str = "olympus") -> dict[str, float]:
    return {key: MAP_PROFILES[map_id][key] for key in ("min_x", "max_x", "min_y", "max_y")}


def map_for_prospect(key: str) -> str:
    for map_id, profile in MAP_PROFILES.items():
        if key in profile["prospectKeys"]:
            return map_id
    raise ValueError(f"Unsupported terrain/prospect key: {key!r}; configure a verified map profile first")


def valid_vector(point: Any) -> bool:
    return (
        isinstance(point, dict)
        and all(isinstance(point.get(axis), (int, float)) and math.isfinite(point[axis]) for axis in ("x", "y"))
    )


def clean_name(value: str) -> str:
    name = value.rsplit("/", 1)[-1].removesuffix("_C")
    name = name.replace("BP_", "").replace("DEP_", "").replace("_", " ")
    return " ".join(name.split())


def normalized_resource(value: Any) -> str | None:
    if not value:
        return None
    name = str(value)
    if name == "None":
        return None
    for resource_type in KNOWN_RESOURCE_TYPES:
        if name.lower() == resource_type.lower():
            return resource_type
    return name


def classify_record(record: dict[str, Any]) -> tuple[str, str] | None:
    cls = record["class"].lower()
    resource = record.get("resource")
    if "metadeposit" in cls:
        return ("uranium", "Exotic_Raw_Uranium") if "uranium" in cls or resource == "Exotic_Raw_Uranium" else ("exotics", str(resource or "Exotic"))
    if "deep_mining_ore_deposit" in cls or "deep_mining_ice_deposit" in cls:
        return "deepOreSites", str(resource or ("Super_Cooled_Ice" if "ice" in cls else "Unknown"))
    if cls.startswith(("bp_voxel_", "bp_vr_rock_", "bp_mission_meta_voxel")):
        return "resources", str(resource or "Unidentified rock")
    if "caveentrance" in cls:
        return "caves", "Cave entrance"
    if "enzymegeyser" in cls:
        return "other", "Enzyme Geyser"
    if "oilgeyser" in cls:
        return "other", "Oil Geyser"
    # Spawn managers and mission actors containing 'drop' are not actual ships.
    if cls in {"bp_dropship_c", "bp_droppod_c"}:
        return "drops", "Drop ship" if cls == "bp_dropship_c" else "Drop pod"
    if cls == "bp_grid_base_c":
        return "bases", "Building group"
    if cls.startswith(("bp_mount_", "bp_tame_", "bp_tamed_")):
        return "tames", "Tame"
    if cls.startswith("bp_mission_npc_dh_"):
        return "landmarks", "NPC"
    if "denentrance" in cls:
        return "landmarks", "Boss den"
    if "prebuilt_base" in cls:
        return "landmarks", "Prebuilt structure"
    if "securitydoor" in cls or ("mission_" in cls and "blocker" in cls):
        return "landmarks", "Mission passage"
    return None


def unique_actors(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Collapse duplicate component records for the same actor, never nearby sites."""
    seen = set()
    result = []
    for item in items:
        key = item.get("id") or (item.get("type"), item.get("name"), item["x"], item["y"], item.get("worldZ"))
        if key not in seen:
            seen.add(key)
            result.append(item)
    return result


def readable(value: Any, fallback: str = "Unknown") -> str:
    if not isinstance(value, str) or not value or value == "None":
        return fallback
    return re.sub(r"(?<=[a-z])(?=[A-Z])", " ", clean_name(value))[:120]


def number(value: Any) -> int | float | None:
    return value if type(value) in (int, float) and math.isfinite(value) else None


def building_group(record: dict[str, Any], bounds: dict[str, float]) -> dict[str, Any] | None:
    grid = find_property(record.get("_props", []), "BuildingGridRecord")
    types = grid.find("BuildingTypes") if grid else None
    positions = []
    materials = Counter()
    health = []
    for building in types.nested if types else []:
        label = readable(value_of(building.find("BuildingItemStaticRowName")), "Building piece")
        instances = building.find("BuildingInstances")
        for instance in instances.nested if instances else []:
            transform = instance.find("Transform")
            position = value_of(transform.find("Translation")) if transform else None
            if valid_vector(position):
                positions.append(position)
                materials[label] += 1
                percent = number(value_of(instance.find("HealthPercentage")))
                if percent is not None and 0 <= percent <= 100:
                    health.append(percent)
    if not positions:
        return None  # Empty/removed grid records are not bases.
    # Building instance translations are already world-space; do not rotate twice.
    center = {axis: sum(position.get(axis, 0) for position in positions) / len(positions) for axis in ("x", "y", "z")}
    return {"id": record["id"], "name": "Building group", "kind": "Building group", **map_point(center, bounds),
            "pieceCount": len(positions), "pieces": dict(sorted(materials.items())),
            "recordedDamagedPieces": sum(value < 100 for value in health),
            "minimumRecordedHealth": min(health) if health else None}


def saved_weather(records: list[dict[str, Any]], map_id: str) -> list[dict[str, Any]]:
    labels_path = Path(__file__).with_name("weather_labels.json")
    labels = json.loads(labels_path.read_text()) if labels_path.is_file() else {}
    events = []
    for record in records:
        if record["class"] != "BP_WeatherController_C":
            continue
        latest = find_property(record.get("_props", []), "LatestWeatherEvents")
        for event in latest.nested if latest else []:
            key = value_of(event.find("WeatherEventRowName"))
            biome = value_of(event.find("BiomeGroupRowName"))
            if not isinstance(key, str) or not isinstance(biome, str):
                continue
            if not biome.startswith({"elysium": "Ely_", "olympus": "Olympus_", "prometheus": "Pro_"}[map_id]):
                continue
            label = labels.get(key, {})
            elapsed = number(value_of(event.find("TimeElapsed")))
            events.append({"event": label.get("name", readable(key)), "region": readable(biome.split("_", 1)[-1]),
                           "tier": label.get("tier"), "elapsedSeconds": elapsed if elapsed is not None and elapsed >= 0 else None})
    return events


def make_feed(source: Path, debug: bool = False) -> dict[str, Any]:
    root, props = load_prospect(source)
    records = actor_records(props)
    if not records:
        raise ValueError("No readable actors; retaining the last successful export")
    info = root.get("ProspectInfo", {})
    map_id = map_for_prospect(info.get("ProspectDTKey", ""))
    bounds = fixed_bounds(map_id)
    save_time = datetime.fromtimestamp(root["_snapshotModifiedAt"], timezone.utc).isoformat()
    layers = ("players", "bases", "resources", "deepOreSites", "exotics", "uranium", "tames", "landmarks", "caves", "drops", "other")
    weather = saved_weather(records, map_id)
    feed = {"schemaVersion": 2, "prospect": info.get("ProspectID") or source.stem,
            "updatedAt": save_time, "exportedAt": datetime.now(timezone.utc).isoformat(),
            "weather": f"{len(weather)} saved event{'s' if len(weather) != 1 else ''}" if weather else "Not recorded", "weatherEvents": weather,
            "worldTime": "", "map": {"id": map_id, "width": MAP_SIZE, "height": MAP_SIZE,
             "cols": GRID_COLS, "rows": GRID_ROWS, "bounds": bounds}, **{layer: [] for layer in layers},
            "source": {"lastModified": save_time, "prospectKey": info.get("ProspectDTKey", ""), "bounds": bounds}}
    players = {(str(record.get("player_id")), record.get("chr_slot")): record for record in records
               if record["class"] == "BP_IcarusPlayerCharacterSurvival_C"}
    colors = ["#62c8a4", "#f0b85a", "#89c2ff", "#ff8d7a", "#c6e56f", "#c99cff"]
    for index, member in enumerate(info.get("AssociatedMembers", [])):
        record = players.get((str(member.get("UserID")), member.get("ChrSlot")))
        if not member.get("IsCurrentlyPlaying") or not record or not valid_vector(record["translation"]):
            continue
        feed["players"].append({"name": str(member.get("CharacterName") or "Player")[:120],
              **map_point(record["translation"], bounds), "health": None, "healthPoints": number(record.get("health")),
              "color": colors[index % len(colors)], "status": "Saved position"})
    for record in records:
        classified = classify_record(record)
        if not classified:
            continue
        layer, label = classified
        if layer == "bases":
            group = building_group(record, bounds)
            if group:
                feed[layer].append(group)
            continue
        if not valid_vector(record.get("translation")):
            continue
        point = {"id": record.get("id"), **map_point(record["translation"], bounds)}
        inner = record.get("_props", [])
        if layer in {"resources", "deepOreSites", "exotics", "uranium"}:
            remaining = number(record.get("remaining"))
            finite = remaining is not None and remaining >= 0
            point.update(type=label, remaining=remaining if finite else None,
                         unlimited=layer == "deepOreSites" and remaining is not None and remaining < 0,
                         depleted=record.get("mined") is True or (finite and remaining == 0))
            if layer == "deepOreSites":
                point["kind"] = "Cave" if "cave" in record["class"].lower() else "Surface"
            if layer == "resources":
                point["materialKnown"] = label != "Unidentified rock"
                voxel = find_property(inner, "VoxelSaveData")
                total = number(value_of(voxel.find("TotalUnminedVoxels"))) if voxel else None
                current = number(value_of(voxel.find("CurrentUnminedVoxels"))) if voxel else None
                if total and current is not None and 0 <= current <= total:
                    point["remainingPercent"] = round(100 * current / total)
        elif layer == "tames":
            species = readable(re.sub(r"^BP_(?:Mount|Tame|Tamed)_", "", record["class"]))
            point.update(name=str(value_of(find_property(inner, "MountName")) or species)[:120], species=species,
                         healthPoints=number(value_of(find_property(inner, "CurrentHealth"))), status="Saved position")
        elif layer == "landmarks":
            point.update(kind=label, name=readable(record["class"]))
            if label == "NPC":
                point["name"] = readable(record["class"].replace("BP_Mission_NPC_DH_", ""))
            elif label == "Prebuilt structure":
                point["name"] = "Prebuilt structure"
            elif label == "Mission passage":
                point["name"] = "Mission passage"
        else:
            point["name"] = label
        feed[layer].append(point)
    for layer in layers:
        feed[layer] = unique_actors(feed[layer])
    feed["oreTypes"] = sorted({item["type"] for item in feed["resources"]})
    feed["summary"] = {layer: len(feed[layer]) for layer in layers}
    for layer, key in [("resources", "ores"), ("deepOreSites", "deepOreSiteTypes"), ("exotics", "exoticTypes"), ("uranium", "uraniumTypes")]:
        feed["summary"][key] = dict(sorted(Counter(item["type"] for item in feed[layer]).items()))
    feed["summary"]["otherMarkers"] = dict(sorted(Counter(item["name"] for item in feed["other"]).items()))
    feed["summary"]["buildingPieces"] = sum(item["pieceCount"] for item in feed["bases"])
    feed["summary"]["depleted"] = sum(bool(item.get("depleted")) for layer in ("resources", "deepOreSites", "exotics", "uranium") for item in feed[layer])
    feed["coverage"] = {"rocks": "Only rock actors retained in the save are shown; unidentified materials are not guessed.",
                        "weather": "Saved per-region events, not a live forecast or a confirmed storm at the player location."}
    if debug:
        feed["_debug"] = {"actorRecordCount": len(records), "componentClasses": Counter(record["class"] for record in records).most_common(40)}
    return feed


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=Path(DEFAULT_SOURCE))
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--debug", action="store_true")
    args = parser.parse_args()

    feed = make_feed(args.source, debug=args.debug)
    atomic_json(args.output, feed)
    print(f"Wrote {args.output}")
    print(
        "Exported "
        f"{len(feed['players'])} players, {len(feed['resources'])} ore deposits, "
        f"{len(feed['deepOreSites'])} deep ore deposit sites, "
        f"{len(feed['bases'])} base objects, {len(feed['caves'])} caves, "
        f"{len(feed['drops'])} drops, {len(feed['other'])} other markers."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
