from __future__ import annotations

import asyncio
from datetime import datetime
from datetime import timezone

from loguru import logger
from reticulumbridge.core.message_router import msg_destination
from reticulumbridge.core.reticulum import reticulum_send
from reticulumbridge.models import CommandData
from reticulumbridge.models import ResponseData


class CommandHandler:
    def __init__(self):
        logger.info('CommandHandler initializing...')
        self._pending_commands: dict[int, asyncio.Future] = {}

        from reticulumbridge.dependencies import get_settings
        settings = get_settings()
        self.timeout_s = settings.reticulum_bridge.reticulum.timeout_s

        logger.success('CommandHandler initialized successfully.')

    async def send_command(self, command: CommandData) -> ResponseData:
        """
        Sendet einen Befehl an Reticulum und wartet auf die Antwort.
        Die Id und der Timestamp werden automatisch gesetzt.
        """
        command.timestamp = datetime.now(timezone.utc).isoformat()
        from reticulumbridge.dependencies import get_influx_connector
        command.id = await asyncio.to_thread(
            get_influx_connector().generate_id,
        )

        logger.info(f"Sending command: {command}")

        loop = asyncio.get_running_loop()
        future = loop.create_future()

        # Command registrieren
        self._pending_commands[command.id] = future

        try:
            # Senden an Reticulum
            from reticulumbridge.dependencies import get_msg_router
            get_msg_router().route_message(reticulum_send, command)

            # Warten auf Antwort mit konfigurierbarem Timeout
            response = await asyncio.wait_for(future, timeout=self.timeout_s)

            logger.success(f"Command {command.id} successfully completed.")
            return response

        except TimeoutError:
            logger.error(
                f"Timeout ({self.timeout_s}s) reached "
                f'while waiting for command: {command.id}',
            )
            raise TimeoutError(f"Command {command.id} timed out.")
        except Exception as e:
            logger.error(f"Error while sending command {command.id}: {e}")
            raise
        finally:
            # Cleanup der Registrierung
            self._pending_commands.pop(command.id, None)

    @msg_destination('response')
    def _handle_response(self, response: ResponseData) -> None:
        logger.info(
            f"Handling incoming response for command ID: {response.id}",
        )

        future = self._pending_commands.get(response.id)
        if future and not future.done():
            #  Setzt das Ergebnis des Futures, wodurch send_command aufwacht
            future.set_result(response)
            logger.success(
                'Response successfully assigned to '
                f'future for command: {response.id}',
            )
        else:
            logger.warning(
                'Received response for unknown or '
                f'already completed command: {response.id}',
            )
