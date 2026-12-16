import copy
import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'tools'), str(ROOT / 'deployment')]
import export_prospect_map as e
import receive_maps


def prop(name, value=None, children=()):
    return e.UeProperty(name, 'StructProperty' if children else 'NameProperty', value=value, nested=list(children))


def record(cls, identity, x=0, **values):
    return {'class': cls, 'id': identity, 'translation': {'x': x, 'y': 0, 'z': 0}, **values}


class MapDataTests(unittest.TestCase):
    def export(self, records):
        root = {'_snapshotModifiedAt': 0, 'ProspectInfo': {'ProspectDTKey': 'OpenWorld_Elysium', 'ProspectID': 'Test'}}
        with patch.object(e, 'load_prospect', return_value=(root, [])), patch.object(e, 'actor_records', return_value=records):
            return e.make_feed(Path('/private-source/Test.json'))

    def test_explicit_classification_does_not_count_spawn_managers_as_ships(self):
        self.assertIsNone(e.classify_record(record('BP_IcarusDynamicDropShipSpawn_C', 'a')))
        self.assertIsNone(e.classify_record(record('BP_Mission_Drop_Area_C', 'b')))
        self.assertEqual(e.classify_record(record('BP_DropShip_C', 'c'))[0], 'drops')
        self.assertEqual(e.classify_record(record('BP_Prebuilt_Base_C', 'd'))[0], 'landmarks')
        self.assertEqual(e.classify_record(record('BP_Deep_Mining_Ice_Deposit_v2_C', 'e'))[0], 'deepOreSites')

    def test_nearby_distinct_sites_survive_but_duplicate_actor_records_do_not(self):
        records = [record('BP_OilGeyser_C', 'a', 0), record('BP_OilGeyser_C', 'b', 1), record('BP_OilGeyser_C', 'a', 0)]
        self.assertEqual(len(self.export(records)['other']), 2)

    def test_finite_exotics_and_uranium_are_separate_from_unlimited_deep_ore(self):
        result = self.export([record('BP_MetaDeposit_Conifer_C', 'a', remaining=0),
                              record('BP_MetaDeposit_Uranium_Node_C', 'b', remaining=211),
                              record('BP_Deep_Mining_Ore_Deposit_C', 'c', remaining=-4721, resource='Iron')])
        self.assertTrue(result['exotics'][0]['depleted'])
        self.assertEqual(result['uranium'][0]['remaining'], 211)
        self.assertEqual(result['deepOreSites'][0]['remaining'], None)
        self.assertTrue(result['deepOreSites'][0]['unlimited'])
        self.assertFalse(result['deepOreSites'][0]['depleted'])

    def test_unknown_rock_material_is_not_guessed_and_mined_state_is_retained(self):
        result = self.export([record('BP_Voxel_GEN_05_C', 'a', mined=True)])
        self.assertEqual(result['resources'][0]['type'], 'Unidentified rock')
        self.assertFalse(result['resources'][0]['materialKnown'])
        self.assertTrue(result['resources'][0]['depleted'])

    def test_building_instances_use_world_positions_without_double_rotation(self):
        def instance(x, health=None):
            children = [prop('Transform', children=[prop('Translation', {'x': x, 'y': 100, 'z': 0})])]
            if health is not None: children.append(prop('HealthPercentage', health))
            return prop('BuildingInstances', children=children)
        building = prop('BuildingTypes', children=[prop('BuildingItemStaticRowName', 'Wood_Floor'),
                        prop('BuildingInstances', children=[instance(1000, 73), instance(1400)])])
        grid = prop('BuildingGridRecord', children=[prop('BuildingTypes', children=[building])])
        result = self.export([record('BP_Grid_Base_C', 'a', _props=[grid])])['bases'][0]
        self.assertEqual(result['pieceCount'], 2)
        self.assertEqual(result['worldX'], 1200)
        self.assertEqual(result['worldY'], 100)
        self.assertEqual(result['minimumRecordedHealth'], 73)
        self.assertEqual(result['recordedDamagedPieces'], 1)
        self.assertEqual(result['pieces'], {'Wood Floor': 2})
        self.assertEqual(self.export([record('BP_Grid_Base_C', 'empty', _props=[])])['bases'], [])

    def test_tames_publish_name_species_and_raw_health_without_owner_or_inventory(self):
        inner = [prop('MountName', 'Horse & friend'), prop('OwnerName', 'PRIVATE_OWNER'), prop('PlayerID', 'PRIVATE_ACCOUNT'),
                 prop('CurrentHealth', 1716), prop('SavedInventories', 'PRIVATE_INVENTORY')]
        feed = self.export([record('BP_Mount_Horse_C', 'a', _props=inner)])
        self.assertEqual(feed['tames'][0]['species'], 'Horse')
        self.assertEqual(feed['tames'][0]['healthPoints'], 1716)
        self.assertEqual(feed['tames'][0]['name'], 'Horse & friend')
        self.assertNotIn('PRIVATE_', json.dumps(feed))

    def test_saved_weather_is_filtered_to_the_selected_map(self):
        weather = prop('LatestWeatherEvents', children=[
            prop('Event', children=[prop('WeatherEventRowName', 'T0_Conifer_Rain'), prop('BiomeGroupRowName', 'Olympus_Conifer')]),
            prop('Event', children=[prop('WeatherEventRowName', 'T0_Conifer_Rain'), prop('BiomeGroupRowName', 'Ely_Tundra'), prop('TimeElapsed', 30)])])
        result = self.export([record('BP_WeatherController_C', 'weather', _props=[weather])])
        self.assertEqual(len(result['weatherEvents']), 1)
        self.assertEqual(result['weatherEvents'][0]['region'], 'Tundra')
        self.assertEqual(result['weatherEvents'][0]['elapsedSeconds'], 30)

    def test_prometheus_profile_weather_and_registered_feed(self):
        root = {'_snapshotModifiedAt': 0, 'ProspectInfo': {'ProspectDTKey': 'OpenWorld_Prometheus', 'ProspectID': 'Prometheus & Bob'}}
        weather = prop('LatestWeatherEvents', children=[
            prop('Event', children=[prop('WeatherEventRowName', 'Medium_Rain'), prop('BiomeGroupRowName', 'Pro_Conifer')]),
            prop('Event', children=[prop('WeatherEventRowName', 'Medium_Rain'), prop('BiomeGroupRowName', 'Ely_Tundra')])])
        records = [record('BP_WeatherController_C', 'weather', _props=[weather]),
                   record('BP_Deep_Mining_Ore_Deposit_C', 'coal', resource='Coal', remaining=-1)]
        with patch.object(e, 'load_prospect', return_value=(root, [])), patch.object(e, 'actor_records', return_value=records):
            feed = e.make_feed(Path('/private/Prometheus & Bob.json'))
        self.assertEqual(feed['map']['id'], 'prometheus')
        self.assertEqual(feed['map']['bounds'], e.fixed_bounds('olympus'))
        self.assertEqual([event['region'] for event in feed['weatherEvents']], ['Conifer'])
        receive_maps.validate_feed('prometheus-bob', feed)
        with self.assertRaises(ValueError): receive_maps.validate_feed('olympus', feed)


    def test_receiver_validates_new_layers_and_rejects_nonpublic_data(self):
        feed = self.export([record('BP_MetaDeposit_Uranium_Node_C', 'a', remaining=20)])
        receive_maps.validate_feed('elysium', feed)
        for field, value in [('ownerName', 'private'), ('remaining', -1), ('depleted', 'false')]:
            bad = copy.deepcopy(feed); bad['uranium'][0][field] = value
            with self.assertRaises(ValueError): receive_maps.validate_feed('elysium', bad)
        private = copy.deepcopy(feed); private['rawSave'] = {'owner': 'private'}
        with self.assertRaises(ValueError): receive_maps.validate_feed('elysium', private)
        del feed['landmarks']
        with self.assertRaises(KeyError): receive_maps.validate_feed('elysium', feed)


if __name__ == '__main__': unittest.main()
