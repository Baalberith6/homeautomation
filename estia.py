import asyncio
import sys
from math import dist

from estia_api import LoginBackoff, ToshibaAcHttpApi, ToshibaAcHttpApiAuthError

import time

sys.stdout.reconfigure(line_buffering=True)

from common import connect_mqtt, get_logger, setup_logging  # noqa: E402
from secret import toshibaUsername, toshibaSecret  # noqa: E402
from config import generalConfig as c, estiaConfig  # noqa: E402

log = get_logger("estia")

# This service's own Device-ID for the Toshiba firewall (change 019, revision 2).
DEVICE_ID = "f358e8c78fffd63f"

def hex_to_number(hex_code):
    num = int(hex_code, 16)
    return (num - 32) / 2

def hex_to_number_2(hex_code):
    num = int(hex_code, 16)
    return (num - 48) / 2 + (0 if num < 150 else 2) # no idea why
# a4 -> 60
# a6 -> 62
# a7 -> 63 // 62,5?
# 86 -> 43
# 74 -> 34
# 6c -> 29.5
# 64 -> 26
# 60 -> 24

def decode_pump(state):
    """The water pump from byte 20 of ACStateData: True, False, or None if unknown (change 047).

    Bit 0x04 is the pump. "ff" means "no value". It raises no error on a short or changed string.
    """
    try:
        raw = bytes.fromhex(state[38:40])
    except ValueError:
        return None
    if len(raw) != 1 or raw[0] == 0xFF:
        return None
    return bool(raw[0] & 0x04)

async def main():
    client = connect_mqtt("toshiba-estia")
    client.loop_start()

    token_path = "toshiba_token_estia.dev.json" if c["debug"] else "toshiba_token_estia.json"
    api = ToshibaAcHttpApi(toshibaUsername, toshibaSecret, device_id=DEVICE_ID, token_path=token_path)
    backoff = LoginBackoff()
    logged_in = False
    print("[estia] Started")
    previous_in_temp = 0
    previous_out_temp = 0
    tuv_active_latest = 999
    previous_byte_20 = None
    while True:
        # Toshiba calls: a failure drops the token and waits for the backoff (change 019).
        try:
            if not logged_in:
                source = await api.connect()
                await api.get_devices()
                logged_in = True
                log.info(f"Toshiba login OK ({source})")
            sensors = await api.get_device_detail(estiaConfig["device_unique_id"])
            backoff.success(time.monotonic())
        except Exception as e:
            logged_in = False
            delay = backoff.failure(time.monotonic())
            if isinstance(e, ToshibaAcHttpApiAuthError) or delay >= backoff.last_step:
                api.forget_token()
            (log.error if backoff.alert else log.warning)(f"Toshiba error: {e}; next login in {delay} s")
            time.sleep(delay)
            continue

        try:
            if (c["debug"]): print(sensors)
            s = sensors["ACStateData"]
            tuv_compressor_active = s[4:6] == "01"
            tuv_coil_active = s[6:8] == "01"
            tuv_active = tuv_compressor_active or tuv_coil_active
            tuv_active_latest = 0 if tuv_active else tuv_active_latest + 1
            data = {
                "waterActive": s[:2] == "0c",
                "waterTemp": hex_to_number(s[2:4]),
                "waterActiveCompressor": tuv_compressor_active,
                "waterActiveCoil": tuv_coil_active,
                "heatingActive": s[8:10] == "03", # the heating switch, 03 on / 02 off (change 047)
                "1112": s[10:12],
                "manualHeatingTemp": hex_to_number(s[12:14]),
                "autoHeatingTemp": hex_to_number(s[14:16]),
                "heatingActiveCompressor": s[16:18] == "01",
                "heatingActiveCoil": s[18:20] == "01",
                "2122": s[20:22],
                "2324": s[22:24],
                "2526": s[24:26],
                "heatingTempMin": hex_to_number(s[26:28]),
                "2930": hex_to_number(s[28:30]),
                "3132": s[30:32],
                "3334": s[32:34],
            }
            if (c["debug"]): print(data)
            if not tuv_compressor_active and not tuv_coil_active and tuv_active_latest > 20: # TUV not active for 20 minutes
                in_temp = hex_to_number_2(sensors["TWI_Temp"])
                out_temp = hex_to_number_2(sensors["TWO_Temp"])
            else:
                in_temp = previous_in_temp
                out_temp = previous_out_temp
            target_temp = data["autoHeatingTemp"]
            compressor_active = data["waterActiveCompressor"] or data["heatingActiveCompressor"]
            coil_active = data["waterActiveCoil"] or data["heatingActiveCoil"]

            client.publish("home/estia/in_temp", in_temp).wait_for_publish()
            client.publish("home/estia/out_temp", out_temp).wait_for_publish()
            client.publish("home/estia/target_temp", target_temp).wait_for_publish()
            client.publish("home/estia/outside_temp", hex_to_number_2(sensors["TO_Temp"])).wait_for_publish()
            client.publish("bool/estia/compressor_active", compressor_active).wait_for_publish()
            client.publish("home/estia/compressor_on", 1.0 if compressor_active else 0.0).wait_for_publish()
            client.publish("home/estia/coil_on", 1.0 if coil_active else 0.0).wait_for_publish()
            client.publish(
                "bool/estia/heating_compressor_active",
                data["heatingActiveCompressor"]
            ).wait_for_publish()
            # After the current topics: an error here must not stop them (change 047).
            pump_on = decode_pump(s)
            if pump_on is not None:
                client.publish("home/estia/pump_on", 1.0 if pump_on else 0.0).wait_for_publish()
            if s[38:40] != previous_byte_20:
                log.info(f"State bytes 1-20: {s[:40]}")
                previous_byte_20 = s[38:40]

            previous_in_temp = in_temp
            previous_out_temp = out_temp
        except Exception as e:
            log.exception(f"Error: {e}")
        time.sleep(60)

if __name__ == "__main__":
    setup_logging()
    loop = asyncio.get_event_loop()
    loop.run_until_complete(main())
