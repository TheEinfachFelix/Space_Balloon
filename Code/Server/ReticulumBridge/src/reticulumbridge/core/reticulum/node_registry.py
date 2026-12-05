from __future__ import annotations

from loguru import logger


class KnownNodesRegistry:
    """Merkt sich aus Announces gelernte Nodes anhand ihres node_name."""

    def __init__(self) -> None:
        self._by_name: dict[str, bytes] = {}

    def register_announce(self, dest_hash: bytes, app_data: bytes | None) -> None:
        if not app_data:
            return
        node_name = app_data.decode('utf-8', errors='ignore').strip()
        if node_name:
            self._by_name[node_name] = dest_hash
            logger.debug('Announce gemerkt: node_name="{}" -> {}', node_name, dest_hash.hex())

    def get_dest_hash(self, node_name: str) -> bytes | None:
        return self._by_name.get(node_name)
