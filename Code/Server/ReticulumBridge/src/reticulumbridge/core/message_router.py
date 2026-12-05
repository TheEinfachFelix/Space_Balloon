from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable
from typing import TypeVar

from loguru import logger

Handler = Callable[..., object]
F = TypeVar('F', bound=Handler)


def msg_destination(dest_name: str) -> Callable[[F], F]:
    """Markiert eine Methode als Handler für ein Event."""

    def decorator(func: F) -> F:
        setattr(func, '__route_event__', dest_name)
        return func

    return decorator


class MsgRouter:
    def __init__(self) -> None:
        self._dest_list: defaultdict[str, list[Handler]] = defaultdict(list)
        logger.debug('MsgRouter initialized')

    def register(self, dest_name: str, dest: Handler) -> None:
        if dest in self._dest_list[dest_name]:
            logger.debug('Handler already registered: {}', dest_name)
            return

        self._dest_list[dest_name].append(dest)
        logger.debug(f'Handler registered: {dest_name}')

    def register_destination(self, dest: object) -> None:
        """Registriert alle dekorierten Methoden eines Objekts."""
        registered = 0

        for name in dir(dest):
            method = getattr(dest, name)
            event_name = getattr(method, '__route_event__', None)

            if isinstance(event_name, str) and callable(method):
                before = len(self._dest_list[event_name])
                self.register(event_name, method)
                registered += len(self._dest_list[event_name]) > before

        logger.debug(f'Registered {registered} routes for {type(dest).__name__}')

    def route_message(self, dest_name: str, data: object) -> None:
        dests = self._dest_list.get(dest_name, [])

        if not dests:
            logger.warning(f'No handlers registered for event: {dest_name}')
            return

        logger.debug(f"Routing event '{dest_name}' to {len(dests)} handler(s)")

        for dest in dests:
            try:
                dest(data)
            except Exception:
                logger.exception(f'Handler failed for event: {dest_name}')
                raise
