from __future__ import annotations

import atexit
import logging
import os
from dataclasses import dataclass
from http import HTTPStatus

from flask import Flask, jsonify, request
from flask_cors import CORS

from serial_controller import (
    COMMAND_MAP,
    ArduinoSerialController,
    InvalidControlCommand,
    SerialConnectionError,
    SerialFactory,
    SerialSettings,
)


logger = logging.getLogger(__name__)


def _read_int(name: str, default: int) -> int:
    value = os.getenv(name)
    if not value:
        return default
    return int(value)


def _read_float(name: str, default: float) -> float:
    value = os.getenv(name)
    if not value:
        return default
    return float(value)


def _read_bool(name: str, default: bool) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class AppSettings:
    host: str
    port: int
    debug: bool
    serial: SerialSettings

    @classmethod
    def from_env(cls) -> "AppSettings":
        return cls(
            host=os.getenv("FLASK_HOST", "127.0.0.1"),
            port=_read_int("FLASK_PORT", 5000),
            debug=_read_bool("FLASK_DEBUG", False),
            serial=SerialSettings(
                port=(os.getenv("ARDUINO_SERIAL_PORT") or "AUTO"),
                baudrate=_read_int("ARDUINO_SERIAL_BAUDRATE", 9600),
                timeout=_read_float("ARDUINO_SERIAL_TIMEOUT", 1.0),
                write_timeout=_read_float("ARDUINO_SERIAL_WRITE_TIMEOUT", 1.0),
                connect_delay=_read_float("ARDUINO_SERIAL_CONNECT_DELAY", 2.0),
            ),
        )


def create_app(
    settings: AppSettings | None = None,
    serial_factory: SerialFactory | None = None,
) -> Flask:
    resolved_settings = settings or AppSettings.from_env()

    app = Flask(__name__)
    CORS(app)

    controller = ArduinoSerialController(
        resolved_settings.serial,
        serial_factory=serial_factory,
    )
    app.config["APP_SETTINGS"] = resolved_settings
    app.extensions["arduino_controller"] = controller
    atexit.register(controller.close)

    @app.post("/api/control")
    def control() -> tuple[object, int] | object:
        payload = request.get_json(silent=True)
        if not isinstance(payload, dict):
            return (
                jsonify(
                    {
                        "status": "error",
                        "message": "Request body must be valid JSON.",
                    }
                ),
                HTTPStatus.BAD_REQUEST,
            )

        command = payload.get("command")
        if not isinstance(command, str) or not command.strip():
            return (
                jsonify(
                    {
                        "status": "error",
                        "message": "Field 'command' is required.",
                    }
                ),
                HTTPStatus.BAD_REQUEST,
            )

        try:
            command_sent = controller.send_command(command)
        except InvalidControlCommand as exc:
            return (
                jsonify(
                    {
                        "status": "error",
                        "message": str(exc),
                        "allowed_commands": sorted(COMMAND_MAP),
                    }
                ),
                HTTPStatus.BAD_REQUEST,
            )
        except SerialConnectionError as exc:
            logger.exception("Arduino serial communication failed.")
            return (
                jsonify(
                    {
                        "status": "error",
                        "message": str(exc),
                    }
                ),
                HTTPStatus.SERVICE_UNAVAILABLE,
            )

        return jsonify(
            {
                "status": "success",
                "command_sent": command_sent,
            }
        )

    @app.get("/health")
    def health() -> object:
        return jsonify(
            {
                "status": "ok",
                "serial_port": resolved_settings.serial.port,
            }
        )

    return app


app = create_app()


if __name__ == "__main__":
    logging.basicConfig(
        level=os.getenv("LOG_LEVEL", "INFO").upper(),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    app_settings: AppSettings = app.config["APP_SETTINGS"]
    app.run(host=app_settings.host, port=app_settings.port, debug=app_settings.debug)
