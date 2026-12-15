#!/usr/bin/env python3
"""Convert an Icarus dedicated-server prospect save into the website map feed."""

from __future__ import annotations

import argparse
import base64
import json
import math
import os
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
# Both local terrain sets use this extent; do not infer it from actor bounds.
MAP_PROFILES = {
    "olympus": {"prospectKeys": ["Outpost006_Olympus", "OpenWorld_Olympus"],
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
        component_class = value_of(element.find("ComponentClassName"))
        binary_data = value_of(element.find("BinaryData"))
        if not isinstance(binary_data, bytes):
            continue
        try:
            inner_props = UeReader(binary_data).read_properties()
        except Exception:
            continue

        actor_class = value_of(find_property(inner_props, "ActorClassName"))
        object_name = value_of(find_property(inner_props, "ObjectFName"))
        class_name = actor_class or object_name or component_class
        transform = find_property(inner_props, "ActorTransform")
        translation = None
        if transform:
            translation_prop = transform.find("Translation")
            translation = value_of(translation_prop)
        if class_name and translation:
            records.append(
                {
                    "class": class_name,
                    "component": component_class,
                    "object": object_name,
                    "translation": translation,
                    "resource": normalized_resource(value_of(find_property(inner_props, "ResourceDTKey"))),
                    "player_id": value_of(find_property(inner_props, "PlayerID")),
                    "chr_slot": value_of(find_property(inner_props, "ChrSlot")),
                    "health": value_of(find_property(inner_props, "Health")),
                    "alive": value_of(find_property(inner_props, "bIsAlive")),
                }
            )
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
    class_name = record["class"]
    lower = class_name.lower()
    resource = record.get("resource")
    if "deep_mining_ore_deposit" in lower or "metadeposit" in lower:
        return "deepOreSites", str(resource or "Unknown")
    if resource and "deposit" in lower:
        return "resources", str(resource)
    if "caveentrance" in lower:
        return "caves", clean_name(class_name)
    if "caveaispawner" in lower:
        return None
    if "enzymegeyser" in lower:
        return "other", "Enzyme Geyser"
    if "oilgeyser" in lower:
        return "other", "Oil Geyser"
    if "dropship" in lower or "droppod" in lower or "drop" in lower:
        return "drops", clean_name(class_name)
    if "grid_base" in lower or "prebuilt_base" in lower or "structure" in lower or "building" in lower or "deployable" in lower:
        return "bases", "Structure"
    return None


def ore_type(class_name: str) -> str:
    lower = class_name.lower()
    for name in ("Exotic", "Titanium", "Platinum", "Gold", "Copper", "Iron", "Coal", "Oxite", "Sulfur", "Silica"):
        if name.lower() in lower:
            return name
    return "Ore"


def dedupe_points(items: list[dict[str, Any]], grid: int = 28) -> list[dict[str, Any]]:
    seen: set[tuple[Any, int, int]] = set()
    unique = []
    for item in items:
        key = (item.get("type") or item.get("name"), round(item["x"] / grid), round(item["y"] / grid))
        if key in seen:
            continue
        seen.add(key)
        unique.append(item)
    return unique


def make_feed(source: Path, debug: bool = False) -> dict[str, Any]:
    root, props = load_prospect(source)
    records = actor_records(props)
    if not records:
        raise ValueError("No readable actors; retaining the last successful export")
    prospect_info = root.get("ProspectInfo", {})
    map_id = map_for_prospect(prospect_info.get("ProspectDTKey", ""))
    bounds = fixed_bounds(map_id)
    members = prospect_info.get("AssociatedMembers", [])
    player_record_by_key = {
        (str(record.get("player_id")), record.get("chr_slot")): record
        for record in records
        if record.get("class") == "BP_IcarusPlayerCharacterSurvival_C"
        and record.get("player_id") is not None
        and record.get("chr_slot") is not None
    }

    players = []
    colors = ["#62c8a4", "#f0b85a", "#89c2ff", "#ff8d7a", "#c6e56f", "#c99cff"]
    for index, member in enumerate(members):
        if not member.get("IsCurrentlyPlaying"):
            continue
        player_record = player_record_by_key.get((str(member.get("UserID")), member.get("ChrSlot")))
        if not player_record or not valid_vector(player_record["translation"]):
            continue
        point = map_point(player_record["translation"], bounds)
        health = None
        if player_record and valid_vector(player_record["translation"]):
            point = map_point(player_record["translation"], bounds)
            raw_health = player_record.get("health")
            if isinstance(raw_health, (int, float)):
                health = max(0, min(100, round((raw_health / 675) * 100)))
        players.append(
            {
                "name": member.get("CharacterName") or member.get("AccountName") or "Player",
                **point,
                "health": health,
                "color": colors[index % len(colors)],
                "status": "Saved position",
            }
        )

    save_time = datetime.fromtimestamp(root["_snapshotModifiedAt"], timezone.utc).isoformat()
    feed: dict[str, Any] = {
        "prospect": prospect_info.get("ProspectID") or source.stem,
        "updatedAt": save_time,
        "exportedAt": datetime.now(timezone.utc).isoformat(),
        "weather": "Unknown",
        "worldTime": "",
        "map": {"id": map_id, "width": MAP_SIZE, "height": MAP_SIZE, "cols": GRID_COLS, "rows": GRID_ROWS, "bounds": bounds},
        "players": players,
        "bases": [],
        "resources": [],
        "deepOreSites": [],
        "caves": [],
        "drops": [],
        "other": [],
        "summary": {},
        "oreTypes": [],
        "source": {
            "lastModified": save_time,
            "prospectKey": prospect_info.get("ProspectDTKey", ""),
            "bounds": bounds,
        },
    }

    for record in records:
        if not valid_vector(record["translation"]):
            continue
        classification = classify_record(record)
        if not classification:
            continue
        layer, label = classification
        point = map_point(record["translation"], bounds)
        if layer == "resources":
            feed[layer].append({"type": label, "rawClass": record["class"], **point})
        elif layer == "deepOreSites":
            lower_class = record["class"].lower()
            feed[layer].append(
                {
                    "type": label,
                    "name": f"{label} Deep Ore Deposit",
                    "kind": "Cave" if "cave" in lower_class else "Surface",
                    "rawClass": record["class"],
                    **point,
                }
            )
        else:
            feed[layer].append({"name": label, **point})

    feed["resources"] = dedupe_points(feed["resources"])
    feed["deepOreSites"] = dedupe_points(feed["deepOreSites"])
    feed["bases"] = dedupe_points(feed["bases"], grid=40)
    feed["caves"] = dedupe_points(feed["caves"])
    feed["drops"] = dedupe_points(feed["drops"], grid=6)
    feed["other"] = dedupe_points(feed["other"])
    feed["oreTypes"] = sorted({item["type"] for item in feed["resources"]})
    feed["summary"] = {
        "players": len(feed["players"]),
        "resources": len(feed["resources"]),
        "oreDeposits": len(feed["resources"]),
        "deepOreSites": len(feed["deepOreSites"]),
        "bases": len(feed["bases"]),
        "caves": len(feed["caves"]),
        "drops": len(feed["drops"]),
        "other": len(feed["other"]),
        "ores": {ore_type: sum(1 for item in feed["resources"] if item["type"] == ore_type) for ore_type in feed["oreTypes"]},
        "deepOreSiteTypes": {
            ore_type: sum(1 for item in feed["deepOreSites"] if item["type"] == ore_type)
            for ore_type in sorted({item["type"] for item in feed["deepOreSites"]})
        },
        "otherMarkers": dict(sorted(Counter(item["name"] for item in feed["other"]).items())),
    }

    if debug:
        feed["_debug"] = {
            "actorRecordCount": len(records),
            "componentClasses": Counter(record["class"] for record in records).most_common(40),
        }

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
