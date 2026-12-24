import asyncio
import io
import unittest
from unittest.mock import patch, MagicMock, AsyncMock

from estia import hex_to_number, hex_to_number_2


class LoopBreak(Exception):
    pass


class TestHexToNumber(unittest.TestCase):
    def test_zero_offset(self):
        # "20" = 32, (32-32)/2 = 0
        self.assertEqual(0, hex_to_number("20"))

    def test_basic(self):
        # "80" = 128, (128-32)/2 = 48
        self.assertEqual(48, hex_to_number("80"))

    def test_min_hex(self):
        # "00" = 0, (0-32)/2 = -16
        self.assertEqual(-16, hex_to_number("00"))

    def test_max_hex(self):
        # "ff" = 255, (255-32)/2 = 111.5
        self.assertEqual(111.5, hex_to_number("ff"))


class TestHexToNumber2(unittest.TestCase):
    """Tests based on inline comment examples in estia.py (lines 19-26)."""

    def test_a4_gives_60(self):
        # "a4" = 164, (164-48)/2 + 2 = 60
        self.assertEqual(60, hex_to_number_2("a4"))

    def test_86_gives_43(self):
        # "86" = 134, (134-48)/2 = 43
        self.assertEqual(43, hex_to_number_2("86"))

    def test_74_gives_34(self):
        self.assertEqual(34, hex_to_number_2("74"))

    def test_64_gives_26(self):
        self.assertEqual(26, hex_to_number_2("64"))

    def test_60_gives_24(self):
        self.assertEqual(24, hex_to_number_2("60"))

    def test_6c_gives_30_not_29_5(self):
        # Comment says "6c -> 29.5" but formula gives 30.0
        # "6c" = 108, (108-48)/2 = 30.0 (108 < 150, no +2)
        self.assertEqual(30.0, hex_to_number_2("6c"))

    def test_boundary_below_150_no_correction(self):
        # "95" = 149, (149-48)/2 = 50.5, no +2
        self.assertEqual(50.5, hex_to_number_2("95"))

    def test_boundary_at_150_adds_correction(self):
        # "96" = 150, (150-48)/2 + 2 = 53
        self.assertEqual(53, hex_to_number_2("96"))


class TestACStateDataParsing(unittest.TestCase):
    """Verify the hex string slicing produces correct parsed data."""

    def _build_state(self, **overrides):
        """Build a 34-char ACStateData hex string with defaults."""
        # Default: water active, 48°C, no TUV, heating active,
        # manual 32°C, auto 28°C, no compressor/coil heating
        fields = {
            "water_mode": "0c",     # s[0:2]
            "water_temp": "80",     # s[2:4] -> hex_to_number = 48
            "tuv_comp": "00",       # s[4:6]
            "tuv_coil": "00",       # s[6:8]
            "heating": "03",        # s[8:10]
            "f1112": "00",          # s[10:12]
            "manual_temp": "60",    # s[12:14] -> 32
            "auto_temp": "58",      # s[14:16] -> 28
            "heat_comp": "00",      # s[16:18]
            "heat_coil": "00",      # s[18:20]
            "f2122": "00",          # s[20:22]
            "f2324": "00",          # s[22:24]
            "f2526": "00",          # s[24:26]
            "temp_min": "50",       # s[26:28] -> 24
            "f2930": "50",          # s[28:30]
            "f3132": "00",          # s[30:32]
            "f3334": "00",          # s[32:34]
        }
        fields.update(overrides)
        return "".join(fields.values())

    @patch('estia.time.sleep', side_effect=LoopBreak)
    @patch('estia.connect_mqtt')
    @patch('estia.ToshibaAcHttpApi')
    def test_parses_water_temp_and_heating_temps(self, mock_api_cls,
                                                  mock_mqtt, mock_sleep):
        mock_client = MagicMock()
        mock_client.publish.return_value = MagicMock()
        mock_mqtt.return_value = mock_client
        mock_api = AsyncMock()
        mock_api_cls.return_value = mock_api
        state = self._build_state()
        mock_api.get_device_detail = AsyncMock(return_value={
            "ACStateData": state,
            "TWI_Temp": "80",
            "TWO_Temp": "70",
            "TO_Temp": "60",
        })

        import estia
        with self.assertRaises(LoopBreak):
            asyncio.run(estia.main())

        published = {
            call[0][0]: call[0][1]
            for call in mock_client.publish.call_args_list
        }
        # auto_temp "58" = 28
        self.assertEqual(28, published["home/estia/target_temp"])
        # outside_temp "60": hex_to_number_2 = (96-48)/2 = 24
        self.assertEqual(24, published["home/estia/outside_temp"])

    @patch('estia.time.sleep', side_effect=LoopBreak)
    @patch('estia.connect_mqtt')
    @patch('estia.ToshibaAcHttpApi')
    def test_compressor_active_from_water(self, mock_api_cls,
                                          mock_mqtt, mock_sleep):
        mock_client = MagicMock()
        mock_client.publish.return_value = MagicMock()
        mock_mqtt.return_value = mock_client
        mock_api = AsyncMock()
        mock_api_cls.return_value = mock_api
        state = self._build_state(tuv_comp="01")
        mock_api.get_device_detail = AsyncMock(return_value={
            "ACStateData": state,
            "TWI_Temp": "80",
            "TWO_Temp": "70",
            "TO_Temp": "60",
        })

        import estia
        with self.assertRaises(LoopBreak):
            asyncio.run(estia.main())

        published = {
            call[0][0]: call[0][1]
            for call in mock_client.publish.call_args_list
        }
        self.assertTrue(published["bool/estia/compressor_active"])

    @patch('estia.time.sleep', side_effect=LoopBreak)
    @patch('estia.connect_mqtt')
    @patch('estia.ToshibaAcHttpApi')
    def test_compressor_active_from_heating(self, mock_api_cls,
                                             mock_mqtt, mock_sleep):
        mock_client = MagicMock()
        mock_client.publish.return_value = MagicMock()
        mock_mqtt.return_value = mock_client
        mock_api = AsyncMock()
        mock_api_cls.return_value = mock_api
        state = self._build_state(heat_comp="01")
        mock_api.get_device_detail = AsyncMock(return_value={
            "ACStateData": state,
            "TWI_Temp": "80",
            "TWO_Temp": "70",
            "TO_Temp": "60",
        })

        import estia
        with self.assertRaises(LoopBreak):
            asyncio.run(estia.main())

        published = {
            call[0][0]: call[0][1]
            for call in mock_client.publish.call_args_list
        }
        self.assertTrue(published["bool/estia/compressor_active"])

    @patch('estia.time.sleep', side_effect=LoopBreak)
    @patch('estia.connect_mqtt')
    @patch('estia.ToshibaAcHttpApi')
    def test_no_compressor_when_all_off(self, mock_api_cls,
                                        mock_mqtt, mock_sleep):
        mock_client = MagicMock()
        mock_client.publish.return_value = MagicMock()
        mock_mqtt.return_value = mock_client
        mock_api = AsyncMock()
        mock_api_cls.return_value = mock_api
        state = self._build_state()
        mock_api.get_device_detail = AsyncMock(return_value={
            "ACStateData": state,
            "TWI_Temp": "80",
            "TWO_Temp": "70",
            "TO_Temp": "60",
        })

        import estia
        with self.assertRaises(LoopBreak):
            asyncio.run(estia.main())

        published = {
            call[0][0]: call[0][1]
            for call in mock_client.publish.call_args_list
        }
        self.assertFalse(published["bool/estia/compressor_active"])


class TestCompressorAndCoilStatus(unittest.TestCase):
    """Verify compressor_on and coil_on float publishes."""

    def _build_state(self, **overrides):
        fields = {
            "water_mode": "0c", "water_temp": "80",
            "tuv_comp": "00", "tuv_coil": "00",
            "heating": "03", "f1112": "00",
            "manual_temp": "60", "auto_temp": "58",
            "heat_comp": "00", "heat_coil": "00",
            "f2122": "00", "f2324": "00", "f2526": "00",
            "temp_min": "50", "f2930": "50",
            "f3132": "00", "f3334": "00",
        }
        fields.update(overrides)
        return "".join(fields.values())

    def _run(self, **state_overrides):
        mock_client = MagicMock()
        mock_client.publish.return_value = MagicMock()
        state = self._build_state(**state_overrides)
        with patch('estia.time.sleep', side_effect=LoopBreak), \
             patch('estia.connect_mqtt', return_value=mock_client), \
             patch('estia.ToshibaAcHttpApi') as mock_api_cls:
            mock_api = AsyncMock()
            mock_api_cls.return_value = mock_api
            mock_api.get_device_detail = AsyncMock(return_value={
                "ACStateData": state,
                "TWI_Temp": "80", "TWO_Temp": "70", "TO_Temp": "60",
            })
            import estia
            with self.assertRaises(LoopBreak):
                asyncio.run(estia.main())
        return {
            call[0][0]: call[0][1]
            for call in mock_client.publish.call_args_list
        }

    def test_all_off(self):
        pub = self._run()
        self.assertEqual(0.0, pub["home/estia/compressor_on"])
        self.assertEqual(0.0, pub["home/estia/coil_on"])

    def test_water_compressor_on(self):
        pub = self._run(tuv_comp="01")
        self.assertEqual(1.0, pub["home/estia/compressor_on"])
        self.assertEqual(0.0, pub["home/estia/coil_on"])

    def test_heating_compressor_on(self):
        pub = self._run(heat_comp="01")
        self.assertEqual(1.0, pub["home/estia/compressor_on"])
        self.assertEqual(0.0, pub["home/estia/coil_on"])

    def test_water_coil_on(self):
        pub = self._run(tuv_coil="01")
        self.assertEqual(0.0, pub["home/estia/compressor_on"])
        self.assertEqual(1.0, pub["home/estia/coil_on"])

    def test_heating_coil_on(self):
        pub = self._run(heat_coil="01")
        self.assertEqual(0.0, pub["home/estia/compressor_on"])
        self.assertEqual(1.0, pub["home/estia/coil_on"])

    def test_compressor_and_coil_both_on(self):
        pub = self._run(tuv_comp="01", heat_coil="01")
        self.assertEqual(1.0, pub["home/estia/compressor_on"])
        self.assertEqual(1.0, pub["home/estia/coil_on"])


class TestTUVSuppression(unittest.TestCase):
    """When TUV (hot water) is active, in/out temps use previous values."""

    def _build_state(self, tuv_comp="00", tuv_coil="00"):
        return ("0c" + "80" + tuv_comp + tuv_coil + "03" + "00"
                + "60" + "58" + "00" + "00" + "00" + "00"
                + "00" + "50" + "50" + "00" + "00")

    @patch('estia.time.sleep', side_effect=LoopBreak)
    @patch('estia.connect_mqtt')
    @patch('estia.ToshibaAcHttpApi')
    def test_tuv_off_reads_fresh_temps(self, mock_api_cls,
                                       mock_mqtt, mock_sleep):
        mock_client = MagicMock()
        mock_client.publish.return_value = MagicMock()
        mock_mqtt.return_value = mock_client
        mock_api = AsyncMock()
        mock_api_cls.return_value = mock_api
        mock_api.get_device_detail = AsyncMock(return_value={
            "ACStateData": self._build_state(),
            "TWI_Temp": "80",  # hex_to_number_2 = (128-48)/2 = 40
            "TWO_Temp": "70",  # (112-48)/2 = 32
            "TO_Temp": "60",
        })

        import estia
        with self.assertRaises(LoopBreak):
            asyncio.run(estia.main())

        published = {
            call[0][0]: call[0][1]
            for call in mock_client.publish.call_args_list
        }
        # tuv_active_latest starts at 999, so >20 on first iteration
        self.assertEqual(40, published["home/estia/in_temp"])
        self.assertEqual(32, published["home/estia/out_temp"])

    @patch('estia.time.sleep', side_effect=[None, LoopBreak])
    @patch('estia.connect_mqtt')
    @patch('estia.ToshibaAcHttpApi')
    def test_tuv_on_uses_previous_temps(self, mock_api_cls,
                                        mock_mqtt, mock_sleep):
        mock_client = MagicMock()
        mock_client.publish.return_value = MagicMock()
        mock_mqtt.return_value = mock_client
        mock_api = AsyncMock()
        mock_api_cls.return_value = mock_api

        # Iteration 1: TUV off → reads fresh temps (40, 32)
        # Iteration 2: TUV compressor on → uses previous (40, 32)
        mock_api.get_device_detail = AsyncMock(side_effect=[
            {
                "ACStateData": self._build_state(),
                "TWI_Temp": "80",  # 40
                "TWO_Temp": "70",  # 32
                "TO_Temp": "60",
            },
            {
                "ACStateData": self._build_state(tuv_comp="01"),
                "TWI_Temp": "90",  # would be 33 if read
                "TWO_Temp": "90",  # would be 33 if read
                "TO_Temp": "60",
            },
        ])

        import estia
        with self.assertRaises(LoopBreak):
            asyncio.run(estia.main())

        # Get the second set of publishes (iteration 2)
        in_temp_calls = [
            call for call in mock_client.publish.call_args_list
            if call[0][0] == "home/estia/in_temp"
        ]
        out_temp_calls = [
            call for call in mock_client.publish.call_args_list
            if call[0][0] == "home/estia/out_temp"
        ]
        # Iteration 2 should reuse iteration 1's values
        self.assertEqual(40, in_temp_calls[1][0][1])
        self.assertEqual(32, out_temp_calls[1][0][1])



def _good_detail():
    state = TestACStateDataParsing._build_state(None)
    return {"ACStateData": state, "TWI_Temp": "80", "TWO_Temp": "70",
            "TO_Temp": "60"}


class TestLogInAgain(unittest.TestCase):
    """Change 019: a failed Toshiba call leads to a new login, not a crash."""

    @patch('estia.time.sleep', side_effect=[None, LoopBreak])
    @patch('estia.connect_mqtt')
    @patch('estia.ToshibaAcHttpApi')
    def test_failed_first_login_does_not_end_process(self, mock_api_cls,
                                                      mock_mqtt, mock_sleep):
        from estia_api import ToshibaAcHttpApiRateLimitError
        mock_client = MagicMock()
        mock_mqtt.return_value = mock_client
        mock_api = AsyncMock()
        mock_api_cls.return_value = mock_api
        mock_api.connect = AsyncMock(side_effect=[
            ToshibaAcHttpApiRateLimitError(
                "HTTP 429: Too many requests. Try again in 60 seconds."),
            None,
        ])
        mock_api.get_device_detail = AsyncMock(return_value=_good_detail())

        import estia
        with self.assertRaises(LoopBreak):
            asyncio.run(estia.main())

        self.assertEqual(mock_sleep.call_args_list[0][0][0], 60)
        self.assertEqual(mock_api.connect.await_count, 2)
        topics = [call[0][0] for call in mock_client.publish.call_args_list]
        self.assertIn("home/estia/in_temp", topics)

    @patch('estia.time.sleep', side_effect=[None, LoopBreak])
    @patch('estia.connect_mqtt')
    @patch('estia.ToshibaAcHttpApi')
    def test_failed_read_logs_in_again(self, mock_api_cls, mock_mqtt,
                                       mock_sleep):
        from estia_api import ToshibaAcHttpApiError
        mock_mqtt.return_value = MagicMock()
        mock_api = AsyncMock()
        mock_api_cls.return_value = mock_api
        order = []
        mock_api.connect = AsyncMock(
            side_effect=lambda: order.append("connect"))

        async def detail(_):
            order.append("read")
            if order.count("read") == 1:
                raise ToshibaAcHttpApiError("HTTP 401: token expired")
            return _good_detail()
        mock_api.get_device_detail = AsyncMock(side_effect=detail)

        import estia
        with self.assertRaises(LoopBreak):
            asyncio.run(estia.main())

        self.assertEqual(order, ["connect", "read", "connect", "read"])


class TestForgetToken(unittest.TestCase):
    """Change 019 revision 2: the Device-ID, the token file, and when to forget the token."""

    def _run(self, detail_error, sleeps):
        from estia_api import ToshibaAcHttpApiError  # noqa: F401
        with patch('estia.time.sleep', side_effect=sleeps) as mock_sleep, \
             patch('estia.connect_mqtt', return_value=MagicMock()), \
             patch('estia.ToshibaAcHttpApi') as mock_api_cls:
            mock_api = AsyncMock()
            mock_api.forget_token = MagicMock()
            mock_api_cls.return_value = mock_api
            if detail_error is None:
                mock_api.get_device_detail = AsyncMock(return_value=_good_detail())
            else:
                mock_api.get_device_detail = AsyncMock(side_effect=detail_error)
            import estia
            with self.assertRaises(LoopBreak):
                asyncio.run(estia.main())
        return estia, mock_api_cls, mock_api, mock_sleep

    def test_client_gets_device_id_and_token_path(self):
        estia, cls, _, _ = self._run(None, LoopBreak)
        name = "toshiba_token_estia.dev.json" if estia.c["debug"] else "toshiba_token_estia.json"
        self.assertEqual(cls.call_args.kwargs["device_id"], "f358e8c78fffd63f")
        self.assertEqual(cls.call_args.kwargs["token_path"], name)

    def test_auth_error_forgets_token(self):
        from estia_api import ToshibaAcHttpApiAuthError
        _, _, api, _ = self._run(ToshibaAcHttpApiAuthError("HTTP 401: "), LoopBreak)
        self.assertEqual(api.forget_token.call_count, 1)

    def test_generic_error_keeps_token(self):
        from estia_api import ToshibaAcHttpApiError
        _, _, api, _ = self._run(ToshibaAcHttpApiError("HTTP 500: x"), LoopBreak)
        self.assertEqual(api.forget_token.call_count, 0)

    def test_fourth_failure_forgets_token(self):
        from estia_api import ToshibaAcHttpApiError
        _, _, api, sleep = self._run(ToshibaAcHttpApiError("HTTP 500: x"),
                                     [None, None, None, LoopBreak])
        self.assertEqual([c[0][0] for c in sleep.call_args_list], [60, 300, 600, 3600])
        self.assertEqual(api.forget_token.call_count, 1)


class TestPumpState(unittest.TestCase):
    """Change 047: byte 20 of ACStateData, bit 0x04, is the water pump."""

    # Read live on 2026-12-24 13:50 CET: the pump on, the compressor and both coils off.
    LIVE_STATE = "0884000003064848000000030648480000000004636363633600ff010000844848524e52"

    CURRENT_TOPICS = [
        "home/estia/in_temp", "home/estia/out_temp", "home/estia/target_temp", "home/estia/outside_temp",
        "bool/estia/compressor_active", "home/estia/compressor_on", "home/estia/coil_on",
        "bool/estia/heating_compressor_active",
    ]

    def _with_byte_20(self, value):
        return self.LIVE_STATE[:38] + value + self.LIVE_STATE[40:]

    def _run(self, *states):
        """Run one cycle for each state. Returns the publishes [(topic, payload)] and the log output."""
        mock_client = MagicMock()
        sleeps = [None] * (len(states) - 1) + [LoopBreak]
        details = [{"ACStateData": s, "TWI_Temp": "63", "TWO_Temp": "63", "TO_Temp": "36"} for s in states]
        with patch('estia.time.sleep', side_effect=sleeps), \
                patch('estia.connect_mqtt', return_value=mock_client), \
                patch('estia.ToshibaAcHttpApi') as mock_api_cls, \
                patch('sys.stdout', new_callable=io.StringIO) as out:
            mock_api_cls.return_value = AsyncMock()
            mock_api_cls.return_value.get_device_detail = AsyncMock(side_effect=details)
            import estia
            with self.assertRaises(LoopBreak):
                asyncio.run(estia.main())
        return [call[0] for call in mock_client.publish.call_args_list], out.getvalue()

    def test_decode_pump_on(self):
        from estia import decode_pump
        for value in ("04", "06"):
            with self.subTest(value):
                self.assertIs(decode_pump(self._with_byte_20(value)), True)

    def test_decode_pump_off(self):
        from estia import decode_pump
        for value in ("00", "02"):
            with self.subTest(value):
                self.assertIs(decode_pump(self._with_byte_20(value)), False)

    def test_decode_pump_unknown(self):
        from estia import decode_pump
        states = {
            "ff": self._with_byte_20("ff"), "34 characters": self.LIVE_STATE[:34],
            "39 characters": self.LIVE_STATE[:39], "empty": "", "not hexadecimal": self._with_byte_20("zz"),
        }
        for name, state in states.items():
            with self.subTest(name):
                self.assertIsNone(decode_pump(state))

    def test_live_state_publishes_pump_on(self):
        published, _ = self._run(self.LIVE_STATE)
        self.assertEqual(1.0, dict(published)["home/estia/pump_on"])
        self.assertEqual(0.0, dict(published)["home/estia/compressor_on"])

    def test_pump_off_publishes_zero(self):
        published, _ = self._run(self._with_byte_20("00"))
        self.assertEqual(0.0, dict(published)["home/estia/pump_on"])

    def test_short_state_keeps_the_current_topics(self):
        published, out = self._run(self.LIVE_STATE[:34])
        self.assertEqual(self.CURRENT_TOPICS, [topic for topic, _ in published])
        self.assertNotIn("ERROR", out)

    def test_pump_is_published_last(self):
        published, _ = self._run(self.LIVE_STATE)
        self.assertEqual(self.CURRENT_TOPICS + ["home/estia/pump_on"], [topic for topic, _ in published])

    def test_state_is_logged_only_on_change(self):
        _, out = self._run(*[self._with_byte_20(value) for value in ("04", "04", "06", "06")])
        lines = [line for line in out.splitlines() if "State bytes 1-20:" in line]
        self.assertEqual(lines, [
            "INFO estia: State bytes 1-20: " + self._with_byte_20(value)[:40] for value in ("04", "06")])


if __name__ == '__main__':
    unittest.main()
