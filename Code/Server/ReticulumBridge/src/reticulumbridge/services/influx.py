from __future__ import annotations

import json
import threading
from datetime import datetime
from datetime import timezone

from influxdb_client.client.influxdb_client import InfluxDBClient
from influxdb_client.client.write_api import SYNCHRONOUS
from loguru import logger
from reticulumbridge.core.reticulum_router import reticulum_response_route
from reticulumbridge.models import CommandData
from reticulumbridge.models import CommandType
from reticulumbridge.models import ResponseData
from reticulumbridge.models import TelemetryData
from reticulumbridge.models.dtos import CommandLogDTO


class InfluxConnector:
    _id_generation_lock = threading.Lock()

    def __init__(self) -> None:
        logger.info('InfluxConnector wird initialisiert...')
        from reticulumbridge.dependencies import get_settings
        settings = get_settings()

        self.url = settings.influxdb_shared_config.url
        self.token = settings.reticulum_bridge.influxdb.token

        self.org = settings.influxdb_shared_config.org
        self.bucket = settings.influxdb_shared_config.bucket
        self.telemetry_measurement = (
            settings.reticulum_bridge.
            influxdb.telemetry_measurement
        )
        self.command_measurement = (
            settings.reticulum_bridge.
            influxdb.command_measurement
        )
        self.command_id_measurement = (
            settings.reticulum_bridge.
            influxdb.command_id_measurement
        )
        self.client = InfluxDBClient(
            url=self.url,
            token=self.token,
            org=self.org,
        )
        logger.success('InfluxConnector erfolgreich initialisiert.')

    def generate_id(self) -> int:
        with self._id_generation_lock:
            query = (
                f'from(bucket: {json.dumps(self.bucket)})'
                '\n  |> range(start: 0)'
                f'\n  |> filter(fn: (r) => r["_measurement"] == '
                f'{json.dumps(self.command_id_measurement)})'
                '\n  |> filter(fn: (r) => r["_field"] == "id")'
                '\n  |> group(columns: [])'
                '\n  |> max(column: "_value")'
            )
            tables = self.client.query_api().query(
                query=query,
                org=self.org,
            )
            table = next(iter(tables), None)
            last_id = (
                table.records[0].get_value()
                if table is not None and table.records
                else 0
            )
            next_id = last_id + 1
            record = {
                'measurement': self.command_id_measurement,
                'fields': {'id': next_id},
                'time': datetime.now(timezone.utc),
            }

            with self.client.write_api(
                write_options=SYNCHRONOUS,
            ) as write_api:
                write_api.write(
                    bucket=self.bucket,
                    org=self.org,
                    record=record,
                )

            return next_id

    def __del__(self) -> None:
        logger.info('InfluxConnector wird beendet...')
        try:
            if hasattr(self, 'client') and self.client:
                self.client.close()
            logger.success('InfluxConnector erfolgreich beendet.')
        except Exception as e:
            logger.error(f"Fehler beim Schließen des InfluxDB-Clients: {e}")

    def _write_to_db(
        self,
        node_name: str,
        timestamp: str | None,
        fields: dict,
        measurement: str,
        tags: dict[str, str] | None = None,
    ) -> None:
        logger.debug(
            f"Schreibe Daten in InfluxDB: {node_name}, {timestamp}, {fields}",
        )
        try:
            record_tags = {'node_name': node_name}
            if tags:
                record_tags.update(tags)

            record = {
                'measurement': measurement,
                'tags': record_tags,
                'fields': fields,
                'time': timestamp,
            }

            write_api = self.client.write_api(
                error_callback=self._log_async_write_error,
            )
            write_api.write(
                bucket=self.bucket,
                org=self.org,
                record=record,
            )
            logger.debug('Daten erfolgreich in InfluxDB geschrieben')

        except Exception as e:
            logger.error(f"Fehler beim Schreiben in InfluxDB: {e}")
            raise

    @reticulum_response_route('telemetry')
    def write_telemetry(self, telemetry_data: TelemetryData) -> None:
        node_name = str(telemetry_data.node_name)
        timestamp = telemetry_data.timestamp

        fields = telemetry_data.model_dump(
            exclude={'node_name', 'timestamp'},
        )

        self._write_to_db(
            node_name, timestamp, fields,
            self.telemetry_measurement,
        )

    @reticulum_response_route('response')
    def write_response(self, response_data: ResponseData) -> None:

        node_name = str(response_data.node_name)
        timestamp = response_data.timestamp

        fields = response_data.model_dump(
            exclude={'node_name', 'timestamp', 'result', 'id'},
        )
        fields['result'] = str(response_data.result)

        self._write_to_db(
            node_name, timestamp, fields,
            self.command_measurement,
            tags={
                'command_id': str(response_data.id),
                'event_type': 'response',
            },
        )

    @reticulum_response_route('send')
    def write_send(self, send_data: CommandData) -> None:

        node_name = str(send_data.node_name)
        timestamp = send_data.timestamp

        fields = send_data.model_dump(
            exclude={'node_name', 'timestamp', 'parameters', 'id'},
        )
        fields['parameters'] = str(send_data.parameters)

        self._write_to_db(
            node_name, timestamp, fields,
            self.command_measurement,
            tags={
                'command_id': str(send_data.id),
                'event_type': 'command',
            },
        )

    def get_command_exchanges(
        self,
        start: str = '-24h',
        stop: str = 'now()',
        node_name: str | None = None,
    ) -> list[CommandLogDTO]:
        node_filter = (
            f'\n  |> filter(fn: (r) => r["node_name"] == {
                json.dumps(node_name)
            })'
            if node_name is not None
            else ''
        )
        query = (
            f'from(bucket: {json.dumps(self.bucket)})'
            f'\n  |> range(start: {start}, stop: {stop})'
            f'\n  |> filter(fn: (r) => r["_measurement"] == '
            f'{json.dumps(self.command_measurement)})'
            f'{node_filter}'
            '\n  |> filter(fn: (r) => exists r["command_id"] and '
            'exists r["event_type"])'
            '\n  |> pivot('
            'rowKey: ["_time", "node_name", "command_id", "event_type"], '
            'columnKey: ["_field"], '
            'valueColumn: "_value"'
            ')'
        )
        tables = self.client.query_api().query(
            query=query,
            org=self.org,
        )

        exchanges: dict[tuple[str, int], CommandLogDTO] = {}

        for table in tables:
            for record in table.records:
                values = record.values
                raw_cmd_id = values.get('command_id')
                if raw_cmd_id is None:
                    continue

                try:
                    command_id = int(raw_cmd_id)
                except (TypeError, ValueError):
                    logger.warning(
                        f"Ungültige command_id in InfluxDB: {raw_cmd_id}",
                    )
                    continue

                rec_node_name = str(values.get('node_name') or '')
                event_type = values.get('event_type')
                rec_time = record.get_time()
                timestamp = (
                    rec_time.isoformat()
                    if isinstance(rec_time, datetime)
                    else str(rec_time or '')
                )

                key = (rec_node_name, command_id)
                exchange = exchanges.setdefault(
                    key,
                    CommandLogDTO(
                        command_id=command_id,
                        node_name=rec_node_name,
                    ),
                )

                if event_type == 'command':
                    raw_params = values.get('parameters')
                    parsed_params: dict[str, str | int | float | bool] = {}
                    if isinstance(raw_params, dict):
                        parsed_params = raw_params
                    elif isinstance(raw_params, str) and raw_params:
                        try:
                            loaded = json.loads(raw_params)
                            if isinstance(loaded, dict):
                                parsed_params = loaded
                        except json.JSONDecodeError:
                            parsed_params = {'raw': raw_params}

                    exchange.command = CommandData(
                        timestamp=timestamp,
                        id=command_id,
                        node_name=rec_node_name,
                        command=values.get('command') or CommandType.ping,
                        parameters=parsed_params,
                    )

                elif event_type == 'response':
                    raw_result = values.get('result')
                    parsed_result: dict[str, str | int | float | bool] = {}
                    if isinstance(raw_result, dict):
                        parsed_result = raw_result
                    elif isinstance(raw_result, str) and raw_result:
                        try:
                            loaded = json.loads(raw_result)
                            if isinstance(loaded, dict):
                                parsed_result = loaded
                        except json.JSONDecodeError:
                            parsed_result = {'raw': raw_result}

                    exchange.response = ResponseData(
                        timestamp=timestamp,
                        id=command_id,
                        node_name=rec_node_name,
                        success=bool(values.get('success', True)),
                        message=str(values.get('message') or ''),
                        result=parsed_result,
                    )

        return sorted(
            exchanges.values(),
            key=lambda item: (
                item.command.timestamp
                if item.command is not None
                else (
                    item.response.timestamp if
                    item.response is not None else ''
                ),
                item.command_id,
            ),
        )

    @staticmethod
    def _log_async_write_error(
        _conf: str,
        _data: str,
        exception: Exception,
    ) -> None:
        logger.opt(exception=exception).error(
            'Fehler beim asynchronen Schreiben in InfluxDB',
        )
