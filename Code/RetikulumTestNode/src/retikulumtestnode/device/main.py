import time

import config
import network
import uasyncio as asyncio
from remote_node import RemoteNode


def _connect_wifi():
    print('Verbinde mit WLAN...')
    wlan = network.WLAN(network.STA_IF)
    wlan.active(True)
    if not wlan.isconnected():
        print('WLAN nicht verbunden, versuche Verbindung herzustellen...')
        wlan.connect(config.WIFI_SSID, config.WIFI_PASS)
        for _ in range(30):
            if wlan.isconnected():
                break
            time.sleep(0.5)
    print('WLAN IP:', wlan.ifconfig()[0] if wlan.isconnected() else 'nicht verbunden')


async def _node_loop(node):
    node.start()
    try:
        while True:
            node.step()
            await asyncio.sleep_ms(50)
    finally:
        node.stop()


async def _main_async():
    node = RemoteNode(
        node_name=config.NODE_NAME,
        app_name=config.APP_NAME,
        storage_dir=config.STORAGE_DIR,
        telemetry_interval_sec=config.TELEMETRY_INTERVAL_SEC,
        announce_interval_sec=config.ANNOUNCE_INTERVAL_SEC,
    )
    rns_task = asyncio.create_task(node.reticulum.run())
    node_task = asyncio.create_task(_node_loop(node))
    try:
        await asyncio.gather(rns_task, node_task)
    finally:
        rns_task.cancel()
        node_task.cancel()


def main():
    time.sleep(2)
    _connect_wifi()
    try:
        asyncio.run(_main_async())
    except KeyboardInterrupt:
        pass


if __name__ == '__main__':
    main()
