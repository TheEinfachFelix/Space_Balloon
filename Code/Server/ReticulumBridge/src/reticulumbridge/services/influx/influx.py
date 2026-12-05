from __future__ import annotations

import json
import threading
from datetime import datetime
from datetime import timezone
from typing import Any

from influxdb_client.client.influxdb_client import InfluxDBClient
from influxdb_client.client.write_api import SYNCHRONOUS
from loguru import logger
from reticulumbridge.core.message_router import msg_destination
from reticulumbridge.core.reticulum import reticulum_send
from reticulumbridge.models import CommandData
from reticulumbridge.models import ResponseData
from reticulumbridge.models import TelemetryData
from reticulumbridge.models.dtos import CommandLogDTO
from reticulumbridge.services.influx.parsers import format_flux_bound
from reticulumbridge.services.influx.parsers import join_command_exchanges
from reticulumbridge.services.influx.query_builder import build_command_events_query
from reticulumbridge.services.influx.query_builder import build_last_command_id_query


class InfluxConnector:
    _id_generation_lock = threading.Lock()

    def __init__(self) -> None:
        logger.info('InfluxConnector wird initialisiert...')
        from reticulumbridge.dependencies import get_settings

        settings = get_settings()
        influx_cfg = settings.reticulum_bridge.influxdb

        self.url = settings.influxdb_shared_config.url
        self.token = influx_cfg.token
        self.org = settings.influxdb_shared_config.org
        self.bucket = settings.influxdb_shared_config.bucket

        self.telemetry_measurement = influx_cfg.telemetry_measurement
        self.command_measurement = influx_cfg.command_measurement
        self.command_id_measurement = influx_cfg.command_id_measurement

        self.client = InfluxDBClient(
            url=self.url,
            token=self.token,
            org=self.org,
        )
        logger.success('InfluxConnector erfolgreich initialisiert.')

    def generate_id(self) -> int:
        with self._id_generation_lock:
            query = build_last_command_id_query(
                bucket=self.bucket,
                measurement=self.command_id_measurement,
            )
            tables = self.client.query_api().query(query=query, org=self.org)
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
            with self.client.write_api(write_options=SYNCHRONOUS) as write_api:
                write_api.write(
                    bucket=self.bucket,
                    org=self.org, record=record,
                )

            return next_id

    def close(self) -> None:
        logger.info('InfluxConnector wird beendet...')
        try:
            if hasattr(self, 'client') and self.client:
                self.client.close()
            logger.success('InfluxConnector erfolgreich beendet.')
        except Exception as e:
            logger.error(f"Fehler beim Schließen des InfluxDB-Clients: {e}")

    def __del__(self) -> None:
        self.close()

    def _write_to_db(
        self,
        node_name: str,
        timestamp: str | None,
        fields: dict[str, Any],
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
            write_api.write(bucket=self.bucket, org=self.org, record=record)
            logger.debug('Daten erfolgreich in InfluxDB geschrieben')
        except Exception as e:
            logger.error(f"Fehler beim Schreiben in InfluxDB: {e}")
            raise

    @msg_destination('telemetry')
    def write_telemetry(self, telemetry_data: TelemetryData) -> None:
        fields = telemetry_data.model_dump(exclude={'node_name', 'timestamp'})
        self._write_to_db(
            node_name=str(telemetry_data.node_name),
            timestamp=telemetry_data.timestamp,
            fields=fields,
            measurement=self.telemetry_measurement,
        )

    @msg_destination('response')
    def write_response(self, response_data: ResponseData) -> None:
        fields = response_data.model_dump(
            exclude={'node_name', 'timestamp', 'result', 'id'},
        )
        fields['result'] = json.dumps(response_data.result)
        self._write_to_db(
            node_name=str(response_data.node_name),
            timestamp=response_data.timestamp,
            fields=fields,
            measurement=self.command_measurement,
            tags={
                'command_id': str(response_data.id),
                'event_type': 'response',
            },
        )

    @msg_destination(reticulum_send)
    def write_send(self, send_data: CommandData) -> None:
        fields = send_data.model_dump(
            exclude={'node_name', 'timestamp', 'parameters', 'id'},
        )
        fields['parameters'] = json.dumps(send_data.parameters)
        self._write_to_db(
            node_name=str(send_data.node_name),
            timestamp=send_data.timestamp,
            fields=fields,
            measurement=self.command_measurement,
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
        start = format_flux_bound(start)
        stop = format_flux_bound(stop)
        query_api = self.client.query_api()
        command_tables = query_api.query(
            query=build_command_events_query(
                bucket=self.bucket,
                measurement=self.command_measurement,
                event_type='command',
                start=start,
                stop=stop,
                node_name=node_name,
            ),
            org=self.org,
        )
        response_tables = query_api.query(
            query=build_command_events_query(
                bucket=self.bucket,
                measurement=self.command_measurement,
                event_type='response',
                start=start,
                stop=stop,
                node_name=node_name,
            ),
            org=self.org,
        )
        return join_command_exchanges(command_tables, response_tables)

    @staticmethod
    def _log_async_write_error(
        _conf: str,
        _data: str,
        exception: Exception,
    ) -> None:
        logger.opt(exception=exception).error(
            'Fehler beim asynchronen Schreiben in InfluxDB',
        )
