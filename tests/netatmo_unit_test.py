import asyncio
import io
import os
import tempfile
import unittest
from unittest.mock import patch, MagicMock

# Ensure pyatmo has the classes the tests need to patch, even if
# the locally-installed version is too old/new.
import pyatmo
for _cls in ('NetatmoOAuth2', 'HomeStatus'):
    if not hasattr(pyatmo, _cls):
        setattr(pyatmo, _cls, MagicMock())

import common
import netatmo


class LoopBreak(Exception):
    pass


class TestFileIO(unittest.TestCase):
    def setUp(self):
        self._orig_file_path = netatmo.file_path
        fd, self.tmp_path = tempfile.mkstemp(suffix='.token')
        os.close(fd)
        netatmo.file_path = self.tmp_path

    def tearDown(self):
        netatmo.file_path = self._orig_file_path
        if os.path.exists(self.tmp_path):
            os.unlink(self.tmp_path)

    def test_save_writes_refresh_token(self):
        netatmo.save_string_to_file({'refresh_token': 'abc123'})
        with open(self.tmp_path) as f:
            self.assertEqual('abc123', f.read())

    def test_save_only_writes_token_not_whole_dict(self):
        netatmo.save_string_to_file({
            'refresh_token': 'the_token',
            'access_token': 'should_not_appear',
        })
        with open(self.tmp_path) as f:
            content = f.read()
        self.assertEqual('the_token', content)

    def test_read_returns_content(self):
        with open(self.tmp_path, 'w') as f:
            f.write('my_token')
        self.assertEqual('my_token', netatmo.read_string_from_file())

    def test_read_strips_whitespace(self):
        with open(self.tmp_path, 'w') as f:
            f.write('  token_with_spaces  \n')
        self.assertEqual('token_with_spaces',
                         netatmo.read_string_from_file())

    def test_read_missing_file_returns_none(self):
        netatmo.file_path = '/tmp/nonexistent_netatmo_token_file_12345'
        self.assertIsNone(netatmo.read_string_from_file())

    def test_roundtrip_save_then_read(self):
        netatmo.save_string_to_file({'refresh_token': 'roundtrip_token'})
        self.assertEqual('roundtrip_token',
                         netatmo.read_string_from_file())


class TestHeatingPowerNormalization(unittest.TestCase):
    """Verify heating_power_request is divided by 100 before publishing."""

    @patch('netatmo.time.sleep', side_effect=LoopBreak)
    @patch('netatmo.pyatmo.HomeStatus')
    @patch('netatmo.pyatmo.NetatmoOAuth2')
    @patch('netatmo.read_string_from_file', return_value="fake")
    @patch('netatmo.connect_mqtt')
    def test_full_power_published_as_1(self, mock_mqtt, mock_read,
                                       mock_oauth, mock_home, mock_sleep):
        mock_client = MagicMock()
        mock_client.publish.return_value = MagicMock()
        mock_mqtt.return_value = mock_client
        home = MagicMock()
        mock_home.return_value = home
        home.rooms.get.return_value = {
            'therm_measured_temperature': 22.0,
            'heating_power_request': 100,
            'therm_setpoint_temperature': 21.5,
        }

        with self.assertRaises(LoopBreak):
            asyncio.run(netatmo.main())

        on_calls = [
            call for call in mock_client.publish.call_args_list
            if "home/netatmo/on/" in call[0][0]
        ]
        # All 7 rooms should publish 1.0 (100/100)
        for call in on_calls:
            self.assertEqual(1.0, call[0][1])

    @patch('netatmo.time.sleep', side_effect=LoopBreak)
    @patch('netatmo.pyatmo.HomeStatus')
    @patch('netatmo.pyatmo.NetatmoOAuth2')
    @patch('netatmo.read_string_from_file', return_value="fake")
    @patch('netatmo.connect_mqtt')
    def test_zero_power_published_as_0(self, mock_mqtt, mock_read,
                                       mock_oauth, mock_home, mock_sleep):
        mock_client = MagicMock()
        mock_client.publish.return_value = MagicMock()
        mock_mqtt.return_value = mock_client
        home = MagicMock()
        mock_home.return_value = home
        home.rooms.get.return_value = {
            'therm_measured_temperature': 18.0,
            'heating_power_request': 0,
            'therm_setpoint_temperature': 20.0,
        }

        with self.assertRaises(LoopBreak):
            asyncio.run(netatmo.main())

        on_calls = [
            call for call in mock_client.publish.call_args_list
            if "home/netatmo/on/" in call[0][0]
        ]
        for call in on_calls:
            self.assertEqual(0.0, call[0][1])

    @patch('netatmo.time.sleep', side_effect=LoopBreak)
    @patch('netatmo.pyatmo.HomeStatus')
    @patch('netatmo.pyatmo.NetatmoOAuth2')
    @patch('netatmo.read_string_from_file', return_value="fake")
    @patch('netatmo.connect_mqtt')
    def test_all_seven_rooms_published(self, mock_mqtt, mock_read,
                                       mock_oauth, mock_home, mock_sleep):
        mock_client = MagicMock()
        mock_client.publish.return_value = MagicMock()
        mock_mqtt.return_value = mock_client
        home = MagicMock()
        mock_home.return_value = home
        home.rooms.get.return_value = {
            'therm_measured_temperature': 20.0,
            'heating_power_request': 50,
            'therm_setpoint_temperature': 21.0,
        }

        with self.assertRaises(LoopBreak):
            asyncio.run(netatmo.main())

        temp_topics = [
            call[0][0] for call in mock_client.publish.call_args_list
            if "home/netatmo/temp_curr/" in call[0][0]
        ]
        expected_rooms = {"hala", "kupelna", "chodba", "hostovska",
                          "julinka", "kubo", "spalna"}
        actual_rooms = {t.split("/")[-1] for t in temp_topics}
        self.assertEqual(expected_rooms, actual_rooms)

    @patch('netatmo.time.sleep', side_effect=LoopBreak)
    @patch('netatmo.pyatmo.HomeStatus')
    @patch('netatmo.pyatmo.NetatmoOAuth2')
    @patch('netatmo.read_string_from_file', return_value="fake")
    @patch('netatmo.connect_mqtt')
    def test_target_temp_published_for_all_rooms(
            self, mock_mqtt, mock_read, mock_oauth, mock_home,
            mock_sleep):
        mock_client = MagicMock()
        mock_client.publish.return_value = MagicMock()
        mock_mqtt.return_value = mock_client
        home = MagicMock()
        mock_home.return_value = home
        home.rooms.get.return_value = {
            'therm_measured_temperature': 20.0,
            'heating_power_request': 50,
            'therm_setpoint_temperature': 21.0,
        }

        with self.assertRaises(LoopBreak):
            asyncio.run(netatmo.main())

        target_calls = [
            call for call in mock_client.publish.call_args_list
            if "home/netatmo/temp_target/" in call[0][0]
        ]
        target_rooms = {c[0][0].split("/")[-1] for c in target_calls}
        expected_rooms = {"hala", "kupelna", "chodba", "hostovska",
                          "julinka", "kubo", "spalna"}
        self.assertEqual(expected_rooms, target_rooms)
        for call in target_calls:
            self.assertEqual(21.0, call[0][1])

    @patch('netatmo.time.sleep', side_effect=LoopBreak)
    @patch('netatmo.pyatmo.HomeStatus')
    @patch('netatmo.pyatmo.NetatmoOAuth2')
    @patch('netatmo.read_string_from_file', return_value="fake")
    @patch('netatmo.connect_mqtt')
    def test_target_temp_skipped_when_missing(
            self, mock_mqtt, mock_read, mock_oauth, mock_home,
            mock_sleep):
        mock_client = MagicMock()
        mock_client.publish.return_value = MagicMock()
        mock_mqtt.return_value = mock_client
        home = MagicMock()
        mock_home.return_value = home
        home.rooms.get.return_value = {
            'therm_measured_temperature': 20.0,
            'heating_power_request': 50,
        }

        with self.assertRaises(LoopBreak):
            asyncio.run(netatmo.main())

        target_calls = [
            call for call in mock_client.publish.call_args_list
            if "home/netatmo/temp_target/" in call[0][0]
        ]
        self.assertEqual(0, len(target_calls))


ROOMS = ["hala", "kupelna", "chodba", "hostovska", "julinka", "kubo", "spalna"]
GOOD_ROOM = {
    'therm_measured_temperature': 20.0,
    'heating_power_request': 50,
    'therm_setpoint_temperature': 21.0,
}


class TestRoomWithoutData(unittest.TestCase):
    """048: on 2026-12-29 the valve battery of julinka was flat. Netatmo sent the room with no
    temperature, and kubo and spalna, which come after it, were not published."""

    def _run(self, polls):
        """Run one poll for each item of polls: the data of julinka. The clock moves 60 s a poll.
        Returns the topics of each poll and the log output of each poll."""
        ids = {netatmo.netatmoConfig["room_id_" + r]: r for r in ROOMS}
        self.assertEqual(7, len(ids))
        state = {"poll": 0}
        topics, logs = [], []
        client = MagicMock()
        out = io.StringIO()

        def get(room_id):
            return polls[state["poll"]] if ids[room_id] == "julinka" else dict(GOOD_ROOM)

        def sleep(_):
            topics.append([c[0][0] for c in client.publish.call_args_list])
            logs.append(out.getvalue())
            client.publish.reset_mock()
            out.seek(0)
            out.truncate()
            state["poll"] += 1
            if state["poll"] == len(polls):
                raise LoopBreak

        def fresh(name):
            return common.ConnectionLog(netatmo.log, name, grace=netatmo.NETATMO_GRACE_S,
                                        alert_after=common.HTTP_ALERT_AFTER)

        with patch('netatmo.connect_mqtt', return_value=client), \
                patch('netatmo.read_string_from_file', return_value="fake"), \
                patch('netatmo.pyatmo.NetatmoOAuth2'), \
                patch('netatmo.pyatmo.HomeStatus') as home, \
                patch('netatmo.time.sleep', side_effect=sleep), \
                patch('common.time.monotonic', side_effect=lambda: 1000.0 + 60 * state["poll"]), \
                patch.object(netatmo, "api_log", fresh("Netatmo")), \
                patch.object(netatmo, "room_logs", {r: fresh("Netatmo room " + r) for r in ROOMS},
                             create=True), \
                patch("sys.stdout", out):
            home.return_value.rooms.get.side_effect = get
            with self.assertRaises(LoopBreak):
                asyncio.run(netatmo.main())
        return topics, logs

    def _assert_only_julinka_missing(self, topics):
        expected = {f"home/netatmo/{kind}/{room}" for kind in ("temp_curr", "on", "temp_target")
                    for room in ROOMS if room != "julinka"}
        self.assertEqual(expected, set(topics))

    def test_room_without_temperature_does_not_stop_others(self):
        topics, _ = self._run([{'heating_power_request': 0, 'therm_setpoint_temperature': 20.5}])
        self._assert_only_julinka_missing(topics[0])

    def test_room_without_power_or_missing_does_not_stop_others(self):
        for data in ({'therm_measured_temperature': 20.0}, None):
            with self.subTest(data=data):
                topics, _ = self._run([data])
                self._assert_only_julinka_missing(topics[0])

    def test_room_without_data_log_names_room(self):
        # 16 polls with no temperature: the last one is 15 min after the first. Then it is back.
        _, logs = self._run([{'heating_power_request': 0}] * 16 + [dict(GOOD_ROOM)] * 2)
        line = "netatmo: Netatmo room julinka failed: no therm_measured_temperature\n"
        for poll in range(15):
            self.assertIn("WARNING " + line, logs[poll])
        self.assertNotIn("ERROR", "".join(logs[:15]))
        self.assertEqual("ERROR " + line, logs[15])   # one line, no traceback
        self.assertEqual("INFO netatmo: Netatmo room julinka restored\n", logs[16])
        self.assertEqual("", logs[17])

    def test_room_missing_from_response_log(self):
        _, logs = self._run([None])
        self.assertIn("WARNING netatmo: Netatmo room julinka failed: not in the response\n", logs[0])

    def test_room_that_leaves_the_response_is_not_published_again(self):
        """The real HomeStatus keeps a room of an earlier poll, so its old values must go."""
        def response(rooms):
            resp = MagicMock()
            resp.json.return_value = {"body": {"home": {"id": "h", "rooms": [
                dict(GOOD_ROOM, id=netatmo.netatmoConfig["room_id_" + r]) for r in rooms]}}}
            return resp

        client = MagicMock()
        out = io.StringIO()
        topics = []

        def sleep(_):
            topics.append([c[0][0] for c in client.publish.call_args_list])
            client.publish.reset_mock()
            if len(topics) == 2:
                raise LoopBreak

        with patch('netatmo.connect_mqtt', return_value=client), \
                patch('netatmo.read_string_from_file', return_value="fake"), \
                patch('netatmo.pyatmo.NetatmoOAuth2') as auth, \
                patch('netatmo.time.sleep', side_effect=sleep), \
                patch("sys.stdout", out):
            auth.return_value.post_api_request.side_effect = [
                response(ROOMS), response([r for r in ROOMS if r != "julinka"])]
            with self.assertRaises(LoopBreak):
                asyncio.run(netatmo.main())
        self.assertEqual(21, len(topics[0]))
        self._assert_only_julinka_missing(topics[1])
        self.assertIn("WARNING netatmo: Netatmo room julinka failed: not in the response\n", out.getvalue())

    def test_room_is_not_restored_when_its_publish_fails(self):
        room_log = MagicMock()
        client = MagicMock()
        client.publish.side_effect = Exception("broker away")
        with patch('netatmo.connect_mqtt', return_value=client), \
                patch('netatmo.read_string_from_file', return_value="fake"), \
                patch('netatmo.pyatmo.NetatmoOAuth2'), \
                patch('netatmo.pyatmo.HomeStatus') as home, \
                patch('netatmo.time.sleep', side_effect=LoopBreak), \
                patch.object(netatmo, "api_log", MagicMock()) as api_log, \
                patch.object(netatmo, "room_logs", {r: room_log for r in ROOMS}):
            home.return_value.rooms.get.return_value = dict(GOOD_ROOM)
            with self.assertRaises(LoopBreak):
                asyncio.run(netatmo.main())
        room_log.ok.assert_not_called()
        api_log.failed.assert_called_once()


# NOTE: until change 020 revision 5 (2026-09-30), tokenRefresher was never
# incremented, so the 2 h token refresh never ran. The loop now counts one per
# poll; tests/service_error_lines_unit_test.py::TestNetatmoRevision5 covers it.


if __name__ == '__main__':
    unittest.main()
