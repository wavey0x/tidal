"""Runtime configuration loading.

Precedence (highest wins): env vars > YAML config > Python defaults.

Every command loads ``config/server.yaml`` (or an explicit --config) and
``~/.tidal/server/.env`` (or TIDAL_ENV_FILE). There is no operator client config.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Literal

import yaml
from dotenv import dotenv_values
from pydantic import AliasChoices, BaseModel, Field, PrivateAttr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from tidal.paths import default_server_config_path, default_server_env_path, resolve_path, tidal_home
from tidal.transaction_service.kick_policy import KickConfig, build_kick_config


AUCTIONSCAN_API_BASE_URL = "https://api.auctionscan.info/api"


class MonitoredFeeBurner(BaseModel):
    """Static fee burner registration from server config."""

    address: str
    want_address: str
    label: str | None = None


class ExecutionProfile(BaseModel):
    """Explicit existing schedule policy, applied after shared base settings."""
    model_config = {"extra": "forbid"}
    txn_usd_threshold: float = Field(ge=0)
    txn_base_fee_cap_gwei: float = Field(ge=0)
    txn_require_curve_quote: bool
    txn_max_gas_limit: int | None = Field(default=None, ge=21000)


class Settings(BaseSettings):
    """Application settings.

    Env vars (including ``.env`` via dotenv) take highest priority,
    then YAML config values, then the defaults declared here.
    """

    model_config = SettingsConfigDict(
        extra="ignore",
        populate_by_name=True,
    )

    _resolved_home_path: Path = PrivateAttr(default_factory=tidal_home)
    _resolved_config_path: Path = PrivateAttr(default_factory=lambda: default_server_config_path() or Path("config/server.yaml").resolve())
    _resolved_env_path: Path = PrivateAttr(default_factory=default_server_env_path)
    _kick_config: KickConfig | None = PrivateAttr(default=None)

    @classmethod
    def settings_customise_sources(cls, settings_cls, init_settings, env_settings, dotenv_settings, file_secret_settings):
        # The process environment deliberately overrides the selected YAML
        # and secret file. Explicit action profiles are applied afterwards.
        return env_settings, init_settings, dotenv_settings, file_secret_settings

    rpc_url: str | None = Field(default=None, alias="RPC_URL")
    db_path: Path | None = Field(default=None, alias="DB_PATH")
    chain_id: int = Field(default=1, alias="CHAIN_ID")
    managed_signers: dict[str, str] = Field(default_factory=dict, alias="MANAGED_SIGNERS")
    execution_profiles: dict[str, ExecutionProfile] = Field(default_factory=dict, alias="EXECUTION_PROFILES")
    chain_read_max_age_seconds: int = Field(default=180, gt=0, alias="CHAIN_READ_MAX_AGE_SECONDS")

    scan_concurrency: int = Field(default=20, alias="SCAN_CONCURRENCY")
    rpc_timeout_seconds: int = Field(default=10, alias="RPC_TIMEOUT_SECONDS")
    rpc_retry_attempts: int = Field(default=3, alias="RPC_RETRY_ATTEMPTS")
    multicall_enabled: bool = Field(default=True, alias="MULTICALL_ENABLED")
    multicall_address: str = Field(
        default="0xca11bde05977b3631167028862be2a173976ca11",
        alias="MULTICALL_ADDRESS",
    )
    multicall_discovery_batch_calls: int = Field(
        default=800,
        alias="MULTICALL_DISCOVERY_BATCH_CALLS",
    )
    multicall_rewards_batch_calls: int = Field(
        default=500,
        alias="MULTICALL_REWARDS_BATCH_CALLS",
    )
    multicall_rewards_index_max: int = Field(
        default=16,
        alias="MULTICALL_REWARDS_INDEX_MAX",
    )
    multicall_balance_batch_calls: int = Field(
        default=1000,
        alias="MULTICALL_BALANCE_BATCH_CALLS",
    )
    multicall_overflow_queue_max: int = Field(
        default=32,
        alias="MULTICALL_OVERFLOW_QUEUE_MAX",
    )
    multicall_auction_batch_calls: int = Field(
        default=100,
        alias="MULTICALL_AUCTION_BATCH_CALLS",
    )
    auction_factory_address: str = Field(
        default="0x55b3830b4d85e6868c73f00a2e857e9adbf89568",
        alias="AUCTION_FACTORY_ADDRESS",
    )
    price_refresh_enabled: bool = Field(default=True, alias="PRICE_REFRESH_ENABLED")
    token_price_agg_base_url: str = Field(
        default="https://prices.wavey.info",
        alias="TOKEN_PRICE_AGG_BASE_URL",
        validation_alias=AliasChoices("TOKEN_PRICE_AGG_BASE_URL", "CURVE_API_BASE_URL"),
    )
    token_price_agg_key: str | None = Field(default=None, alias="TOKEN_PRICE_AGG_KEY")
    price_providers: list[Literal["defillama", "curve", "lifi", "enso"]] = Field(
        default_factory=lambda: ["defillama", "curve", "lifi"], min_length=1, alias="PRICE_PROVIDERS",
    )
    quote_providers: list[Literal["curve", "lifi", "enso"]] = Field(
        default_factory=lambda: ["curve", "lifi"], min_length=1, alias="QUOTE_PROVIDERS",
    )
    strategy_kick_compare_enso: bool = Field(default=False, alias="STRATEGY_KICK_COMPARE_ENSO")
    quote_failure_cooldown_minutes: int = Field(default=15, ge=0, alias="QUOTE_FAILURE_COOLDOWN_MINUTES")
    price_timeout_seconds: int = Field(default=10, alias="PRICE_TIMEOUT_SECONDS")
    price_retry_attempts: int = Field(default=3, alias="PRICE_RETRY_ATTEMPTS")
    price_concurrency: int = Field(default=10, alias="PRICE_CONCURRENCY")
    price_delay_seconds: float = Field(default=0.25, alias="PRICE_DELAY_SECONDS")
    auctionscan_base_url: str = Field(default="https://auctionscan.info", alias="AUCTIONSCAN_BASE_URL")
    auctionscan_api_base_url: str = Field(
        default=AUCTIONSCAN_API_BASE_URL,
        alias="AUCTIONSCAN_API_BASE_URL",
    )
    auctionscan_recheck_seconds: int = Field(default=90, alias="AUCTIONSCAN_RECHECK_SECONDS")
    auctionscan_enrichment_batch_size: int = Field(default=10, alias="AUCTIONSCAN_ENRICHMENT_BATCH_SIZE")
    scan_stale_after_minutes: int = Field(default=90, gt=0, alias="SCAN_STALE_AFTER_MINUTES")

    telegram_bot_token: str | None = Field(default=None, alias="TELEGRAM_BOT_TOKEN")
    telegram_admin_alert_chat_id: str | None = Field(default=None, alias="TELEGRAM_ADMIN_ALERT_CHAT_ID")
    telegram_operations_alert_chat_id: str | None = Field(
        default=None,
        alias="TELEGRAM_OPERATIONS_ALERT_CHAT_ID",
    )

    auction_kicker_address: str = Field(
        default="0x2a76c6ad151af2edbe16755fc3bff67176f01071",
        alias="AUCTION_KICKER_ADDRESS",
    )
    txn_usd_threshold: float = Field(default=250.0, alias="TXN_USD_THRESHOLD")
    txn_base_fee_cap_gwei: float = Field(default=5.0, alias="TXN_BASE_FEE_CAP_GWEI")
    txn_max_priority_fee_gwei: int = Field(default=2, alias="TXN_MAX_PRIORITY_FEE_GWEI")
    txn_max_gas_limit: int = Field(default=500000, alias="TXN_MAX_GAS_LIMIT")
    txn_start_price_buffer_bps: int = Field(default=1000, alias="TXN_START_PRICE_BUFFER_BPS")
    txn_min_price_buffer_bps: int = Field(default=500, alias="TXN_MIN_PRICE_BUFFER_BPS")
    txn_quote_spot_warning_threshold_pct: float = Field(
        default=2.0,
        alias="TXN_QUOTE_SPOT_WARNING_THRESHOLD_PCT",
    )
    txn_data_freshness_limit_seconds: int = Field(
        default=1200,
        alias="TXN_DATA_FRESHNESS_LIMIT_SECONDS",
        validation_alias=AliasChoices(
            "txn_data_freshness_limit_seconds",
            "TXN_DATA_FRESHNESS_LIMIT_SECONDS",
            "txn_max_data_age_seconds",
            "TXN_MAX_DATA_AGE_SECONDS",
        ),
    )
    prepared_action_max_age_seconds: int = Field(default=300, gt=0, alias="PREPARED_ACTION_MAX_AGE_SECONDS")
    txn_keystore_path: str | None = Field(default=None, alias="TXN_KEYSTORE_PATH")
    txn_keystore_passphrase: str | None = Field(default=None, alias="TXN_KEYSTORE_PASSPHRASE")

    txn_require_curve_quote: bool = Field(default=True, alias="TXN_REQUIRE_CURVE_QUOTE")

    max_batch_kick_size: int = Field(default=5, alias="MAX_BATCH_KICK_SIZE")
    batch_kick_delay_seconds: float = Field(default=5, alias="BATCH_KICK_DELAY_SECONDS")
    monitored_fee_burners: list[MonitoredFeeBurner] = Field(
        default_factory=list,
        alias="MONITORED_FEE_BURNERS",
    )
    tidal_ui_base_url: str = Field(default="https://tidal.wavey.info", alias="TIDAL_UI_BASE_URL")
    tidal_api_host: str = Field(default="0.0.0.0", alias="TIDAL_API_HOST")
    tidal_api_port: int = Field(default=8787, alias="TIDAL_API_PORT")
    tidal_api_cors_allowed_origins: list[str] = Field(
        default_factory=list,
        alias="TIDAL_API_CORS_ALLOWED_ORIGINS",
    )

    @field_validator("auctionscan_api_base_url")
    @classmethod
    def _migrate_auctionscan_api_origin(cls, value: str) -> str:
        # Older server configs explicitly pin the former public API origin.
        if value.rstrip("/") == "https://auctionscan.info/api":
            return AUCTIONSCAN_API_BASE_URL
        return value

    @field_validator("tidal_api_cors_allowed_origins", mode="before")
    @classmethod
    def _coerce_cors_origins(cls, value: object) -> object:
        if isinstance(value, str):
            stripped = value.strip()
            if not stripped:
                return []
            if stripped.startswith("["):
                return value
            return [item.strip() for item in stripped.split(",") if item.strip()]
        return value

    @model_validator(mode="after")
    def _validate_telegram_configuration(self) -> "Settings":
        values = (
            self.telegram_bot_token,
            self.telegram_admin_alert_chat_id,
            self.telegram_operations_alert_chat_id,
        )
        configured = tuple(bool(value and value.strip()) for value in values)
        if any(configured) and not all(configured):
            raise ValueError(
                "TELEGRAM_BOT_TOKEN, TELEGRAM_ADMIN_ALERT_CHAT_ID, and "
                "TELEGRAM_OPERATIONS_ALERT_CHAT_ID must be configured together"
            )
        return self

    @property
    def resolved_config_path(self) -> Path:
        return self._resolved_config_path

    @property
    def resolved_home_path(self) -> Path:
        return self._resolved_home_path

    @property
    def resolved_config_dir(self) -> Path:
        return self.resolved_config_path.parent

    @property
    def resolved_env_path(self) -> Path:
        return self._resolved_env_path

    @property
    def resolved_db_path(self) -> Path:
        if self.db_path is None:
            return (self.resolved_home_path / "server" / "tidal.db").resolve()
        return self._resolve_config_relative_path(self.db_path)

    @property
    def resolved_txn_keystore_path(self) -> Path | None:
        if not self.txn_keystore_path:
            return None
        return self._resolve_config_relative_path(self.txn_keystore_path)

    @property
    def database_url(self) -> str:
        return f"sqlite:///{self.resolved_db_path}"

    @property
    def kick_config(self) -> KickConfig:
        if self._kick_config is None:
            raise RuntimeError("server kick policy is not loaded for these settings")
        return self._kick_config

    def bind_runtime_paths(
        self,
        *,
        home_path: Path,
        config_path: Path,
        env_path: Path,
    ) -> None:
        self._resolved_home_path = home_path
        self._resolved_config_path = config_path
        self._resolved_env_path = env_path

    def bind_kick_config(self, kick_config: KickConfig | None) -> None:
        self._kick_config = kick_config

    def for_execution_profile(self, name: str) -> "Settings":
        if name not in self.execution_profiles:
            raise ValueError(f"Missing explicit execution profile: {name}")
        return self.model_copy(update=self.execution_profiles[name].model_dump(exclude_none=True))

    def _resolve_config_relative_path(self, value: str | Path) -> Path:
        path = Path(value).expanduser()
        if path.is_absolute():
            return path.resolve()
        return (self.resolved_config_dir / path).resolve()


SIGNING_ENV_FIELDS = frozenset({"TXN_KEYSTORE_PATH", "TXN_KEYSTORE_PASSPHRASE"})


class APISettings(Settings):
    """The same application configuration, without execution credentials."""

    @classmethod
    def settings_customise_sources(cls, settings_cls, init_settings, env_settings, dotenv_settings, file_secret_settings):
        def read_only(source):
            return lambda: {key: value for key, value in source().items()
                            if key.upper() not in SIGNING_ENV_FIELDS}
        return tuple(read_only(source) for source in
                     (env_settings, init_settings, dotenv_settings, file_secret_settings))


def _load_yaml_config(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as handle:
        raw = yaml.safe_load(handle) or {}
    if not isinstance(raw, dict):
        raise ValueError(f"Config file must contain a mapping object: {path}")
    return raw


def _resolve_explicit_file_path(path: str | Path, *, label: str) -> Path:
    resolved = resolve_path(path)
    if not resolved.is_file():
        raise FileNotFoundError(f"{label} not found: {resolved}")
    return resolved


def _resolve_explicit_or_env_config_path(config_path: Path | None = None) -> Path | None:
    if config_path is not None:
        return _resolve_explicit_file_path(config_path, label="Config file")

    env_override = os.getenv("TIDAL_CONFIG")
    if env_override:
        return _resolve_explicit_file_path(env_override, label="Config file")

    return None


def _resolve_server_config_path(config_path: Path | None = None) -> Path:
    explicit = _resolve_explicit_or_env_config_path(config_path)
    if explicit is not None:
        return explicit

    default_path = default_server_config_path()
    if default_path is not None and default_path.is_file():
        return default_path

    hint = default_path if default_path is not None else Path("config/server.yaml")
    raise FileNotFoundError(f"Server config file not found. Pass --config or create {hint}.")


def _load_settings(config_path: Path | None, settings_type: type[Settings]) -> Settings:
    """Load the single configuration and its explicitly selected secret file."""
    resolved_config_path = _resolve_server_config_path(config_path)
    override = os.getenv("TIDAL_ENV_FILE")
    resolved_env_path = _resolve_explicit_file_path(override, label="Environment file") if override else default_server_env_path()
    config_data = _load_yaml_config(resolved_config_path)
    kick_raw = config_data.pop("kick", None)
    if not isinstance(kick_raw, dict):
        raise ValueError(f"Config must define a 'kick' mapping: {resolved_config_path}")
    env_data = {
        key: value for key, value in dotenv_values(resolved_env_path).items() if value is not None
    } if resolved_env_path.is_file() else {}
    settings = settings_type(**{**config_data, **env_data})
    settings.bind_runtime_paths(home_path=tidal_home(), config_path=resolved_config_path, env_path=resolved_env_path)
    settings.bind_kick_config(build_kick_config(kick_raw))
    return settings


def load_settings(config_path: Path | None = None) -> Settings:
    return _load_settings(config_path, Settings)


def load_api_settings(config_path: Path | None = None) -> APISettings:
    return _load_settings(config_path, APISettings)


# Retain the server spelling for existing native callers of the same loader.
load_server_settings = load_settings
