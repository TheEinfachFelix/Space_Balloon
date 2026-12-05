from __future__ import annotations

from typing import Literal

from pydantic import BaseModel
from pydantic import ConfigDict
from pydantic_settings import BaseSettings
from pydantic_settings import PydanticBaseSettingsSource
from pydantic_settings import SettingsConfigDict
from pydantic_settings import YamlConfigSettingsSource


class StrictModel(BaseModel):
    model_config = ConfigDict(
        extra='forbid',
        strict=True,
    )


class InfluxDBSharedConfig(StrictModel):
    url: str
    org: str
    bucket: str


class APIConfig(StrictModel):
    host: str
    port: int


class ReticulumConfig(StrictModel):
    timeout_s: float
    config_path: str
    identity_path: str
    app_name: str = 'ReticulumBridge'


class InfluxDBConfig(StrictModel):
    token: str
    telemetry_measurement: str
    command_measurement: str
    command_id_measurement: str


class ReticulumBridgeConfig(StrictModel):
    influxdb: InfluxDBConfig
    logging_level: Literal['DEBUG', 'INFO', 'WARNING', 'ERROR', 'CRITICAL']
    api: APIConfig
    reticulum: ReticulumConfig
    use_dummy_bridge: bool = False
    BalloonNodeNames: list[str]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        yaml_file='config.yml',
        yaml_file_encoding='utf-8',
        extra='ignore',
    )

    influxdb_shared_config: InfluxDBSharedConfig
    reticulum_bridge: ReticulumBridgeConfig

    @classmethod
    def settings_customise_sources(
        cls,
        settings_cls: type[BaseSettings],
        init_settings: PydanticBaseSettingsSource,
        env_settings: PydanticBaseSettingsSource,
        dotenv_settings: PydanticBaseSettingsSource,
        file_secret_settings: PydanticBaseSettingsSource,
    ) -> tuple[PydanticBaseSettingsSource, ...]:
        return (
            init_settings,
            env_settings,
            dotenv_settings,
            YamlConfigSettingsSource(settings_cls),
            file_secret_settings,
        )
