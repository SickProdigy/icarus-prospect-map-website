import copy
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "deployment")]
import export_prospect_map as exporter
import publish_maps
import receive_maps


def feed():
    return {"prospect": "Test", "updatedAt": "2026-12-15T00:00:00+00:00",
            "exportedAt": "2026-12-15T00:01:00+00:00",
            "map": {"id": "elysium", "width": 4096, "height": 4096,
                    "bounds": exporter.fixed_bounds("elysium")},
            **{key: [] for key in receive_maps.LAYERS}}


def catalog():
    return {"activeProspect": "elysium", "prospects": [{"id": "elysium", "mapId": "elysium",
            "label": "Elysium", "dataUrl": "feeds/elysium.json", "tileBaseUrl": "tiles/elysium"}]}


class SnapshotTests(unittest.TestCase):
    def test_world_grid_matches_terrain_extent(self):
        self.assertEqual(exporter.world_to_map({"x": -403200, "y": -403200}), {"x": 0, "y": 0})
        self.assertEqual(exporter.world_to_map({"x": 403200, "y": 403200}), {"x": 4096, "y": 4096})
        self.assertEqual(exporter.grid_cell(2048, 2048), "I9")
        with self.assertRaises(ValueError):
            exporter.map_for_prospect("UnknownTerrain")

    def test_missing_player_position_is_omitted_and_save_date_preserved(self):
        root = {"_snapshotModifiedAt": 0, "ProspectInfo": {"ProspectDTKey": "OpenWorld_Elysium",
                "AssociatedMembers": [{"IsCurrentlyPlaying": True, "UserID": "private-id", "ChrSlot": 0}]}}
        actors = [{"class": "BP_OilGeyser_C", "translation": {"x": 0, "y": 0}}]
        with patch.object(exporter, "load_prospect", return_value=(root, [])), patch.object(exporter, "actor_records", return_value=actors):
            result = exporter.make_feed(Path("/private-server-location/Prospect.json"))
        self.assertEqual(result["players"], [])
        self.assertEqual(result["updatedAt"], "1970-01-01T00:00:00+00:00")
        self.assertNotIn("private-id", json.dumps(result))
        self.assertNotIn("private-server-location", json.dumps(result))

    def test_failed_atomic_serialization_preserves_last_good_file(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "feed.json"
            exporter.atomic_json(path, {"good": True})
            with self.assertRaises(ValueError):
                exporter.atomic_json(path, {"x": float("nan")})
            self.assertEqual(json.loads(path.read_text()), {"good": True})
            self.assertEqual(len(list(Path(directory).iterdir())), 1)

    def test_changing_source_is_not_exported(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "save.json"
            path.write_text("{}"); counter = [0]
            def mutate(_seconds):
                counter[0] += 1
                path.write_text("x" * (counter[0] + 2))
            with patch.object(exporter.time, "sleep", side_effect=mutate):
                with self.assertRaises(RuntimeError):
                    exporter.stable_save_copy(path)

    def test_receiver_rejects_complete_bad_envelope_before_writing(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory)
            payload = {"catalog": catalog(), "feeds": {"elysium": feed()}}
            receive_maps.receive(payload, target)
            previous = (target / "elysium.json").read_bytes()
            bad = copy.deepcopy(payload)
            bad["feeds"]["elysium"]["players"] = [{"x": float("nan"), "y": 0}]
            with self.assertRaises(ValueError):
                receive_maps.receive(bad, target)
            self.assertEqual((target / "elysium.json").read_bytes(), previous)
            for bad_id in ["../escape", "unknown"]:
                with self.assertRaises(ValueError):
                    receive_maps.receive({"catalog": catalog(), "feeds": {bad_id: feed()}}, target)
            bad = copy.deepcopy(payload)
            bad["catalog"]["prospects"][0]["dataUrl"] = "https://external.invalid/map.json"
            with self.assertRaises(ValueError):
                receive_maps.receive(bad, target)

    def test_last_selected_prospect_changes_catalog_without_changing_saves(self):
        config = {"activeProspect": "elysium", "sshKey": "/key", "knownHosts": "/hosts", "destination": "publisher@host",
                  "prospects": [{"id": "elysium", "label": "Elysium", "mapId": "elysium", "source": "/Elysium Try.json"},
                                {"id": "olympus", "label": "Olympus", "mapId": "olympus", "source": "/SG-Olympus.json"}]}
        with tempfile.TemporaryDirectory() as directory:
            settings = Path(directory) / "ServerSettings.ini"
            settings.write_text("[/Script/Icarus.DedicatedServerSettings]\nLastProspectName=SG-Olympus\n")
            config["serverSettings"] = str(settings)
            def make(path):
                result = feed()
                result["map"]["id"] = "olympus" if path.stem == "SG-Olympus" else "elysium"
                return result
            with patch.object(publish_maps, "make_feed", side_effect=make), patch.object(publish_maps.subprocess, "run") as run:
                run.return_value.returncode = 0
                previous = publish_maps.publish_once(config, {})
                payload = json.loads(run.call_args.kwargs["input"])
                self.assertEqual(payload["catalog"]["activeProspect"], "olympus")
                replacement = settings.with_suffix(".replacement")
                replacement.write_text("[/Script/Icarus.DedicatedServerSettings]\nLastProspectName=Elysium Try\n")
                os.replace(replacement, settings)
                publish_maps.publish_once(config, previous)
                payload = json.loads(run.call_args.kwargs["input"])
                self.assertEqual(payload["catalog"]["activeProspect"], "elysium")
                self.assertEqual(payload["feeds"], {})

    def test_receiver_does_not_publish_missing_prospect(self):
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaises(ValueError):
                receive_maps.receive({"catalog": catalog(), "feeds": {}}, Path(directory))
            self.assertFalse(list(Path(directory).iterdir()))

    def test_publisher_deduplicates_and_retries_failed_delivery(self):
        config = {"activeProspect": "elysium", "sshKey": "/key", "knownHosts": "/hosts", "destination": "publisher@host",
                  "prospects": [{"id": "elysium", "label": "Elysium", "mapId": "elysium", "source": "/save"}]}
        with patch.object(publish_maps, "make_feed", return_value=feed()), patch.object(publish_maps.subprocess, "run") as run:
            run.return_value.returncode = 0
            previous = publish_maps.publish_once(config, {})
            self.assertEqual(run.call_count, 1)
            self.assertEqual(publish_maps.publish_once(config, previous), previous)
            self.assertEqual(run.call_count, 1)
            run.return_value.returncode = 1
            with self.assertRaises(RuntimeError):
                publish_maps.publish_once(config, {})
            run.return_value.returncode = 0
            publish_maps.publish_once(config, {})
            self.assertEqual(run.call_count, 3)


if __name__ == "__main__":
    unittest.main()
