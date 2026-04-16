from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from threading import Lock
from typing import Callable, Protocol

try:
    import serial
    from serial import SerialException, SerialTimeoutException
    from serial.tools import list_ports
except ModuleNotFoundError:
    serial = None
    list_ports = None

    class SerialException(Exception):
        """Fallback when pyserial is not installed."""

    class SerialTimeoutException(SerialException):
        """Fallback when pyserial is not installed."""


logger = logging.getLogger(__name__)

COMMAND_MAP: dict[str, str] = {
    "forward": "F",
    "backward": "B",
    "left": "L",
    "right": "R",
    "stop": "S",
    "distance": "D",
}


class SerialPort(Protocol):
    is_open: bool

    def write(self, data: bytes) -> int:
        ...

    def readline(self) -> bytes:
        ...

    def read(self, size: int = 1) -> bytes:
        ...

    @property
    def in_waiting(self) -> int:
        ...

    def reset_input_buffer(self) -> None:
        ...

    def flush(self) -> None:
        ...

    def close(self) -> None:
        ...


SerialFactory = Callable[..., SerialPort]


class InvalidControlCommand(ValueError):
    """Raised when the requested dashboard command is unsupported."""


class SerialConnectionError(RuntimeError):
    """Raised when the Arduino cannot be reached or written to."""


class SerialDependencyError(SerialConnectionError):
    """Raised when the pyserial dependency is missing."""


PORT_HINT_KEYWORDS = (
    "arduino",
    "wch",
    "ch340",
    "cp210",
    "usb serial",
    "usb-serial",
)


@dataclass(frozen=True)
class SerialSettings:
    port: str
    baudrate: int = 9600
    timeout: float = 1.0
    write_timeout: float = 1.0
    connect_delay: float = 2.0


# ── Response parsing helpers ───────────────────────────────

@dataclass
class ArduinoResponse:
    """Parsed response from the Arduino."""
    raw: str
    ok: bool = True
    blocked: bool = False
    autostop: bool = False
    command: str = ""
    speed: int | None = None
    distance: float | None = None

    @classmethod
    def parse(cls, raw: str) -> ArduinoResponse:
        """Parse a single response line from the Arduino.

        Expected formats:
            OK:F:SPD=180:DIST=12.3
            OK:B:DIST=15.0
            OK:L / OK:R / OK:S
            BLOCKED:F:DIST=35.2
            BLOCKED:B:DIST=4.1
            AUTOSTOP:F:DIST=32.0
            AUTOSTOP:B:DIST=5.0
            DIST=18.4
            READY
        """
        resp = cls(raw=raw)
        line = raw.strip()
        if not line:
            return resp

        # Distance-only query response
        if line.startswith("DIST="):
            resp.distance = _parse_float(line.split("=", 1)[1])
            return resp

        # READY message
        if line == "READY":
            return resp

        parts = line.split(":")
        tag = parts[0]

        if tag == "OK":
            resp.ok = True
        elif tag == "BLOCKED":
            resp.ok = False
            resp.blocked = True
        elif tag == "AUTOSTOP":
            resp.ok = False
            resp.autostop = True
        else:
            return resp

        if len(parts) >= 2:
            resp.command = parts[1]

        for part in parts[2:]:
            if part.startswith("SPD="):
                resp.speed = _parse_int(part.split("=", 1)[1])
            elif part.startswith("DIST="):
                resp.distance = _parse_float(part.split("=", 1)[1])

        return resp


def _parse_float(s: str) -> float | None:
    try:
        return float(s)
    except (ValueError, TypeError):
        return None


def _parse_int(s: str) -> int | None:
    try:
        return int(s)
    except (ValueError, TypeError):
        return None


class ArduinoSerialController:
    """Owns the serial connection lifecycle and writes mapped commands."""

    def __init__(
        self,
        settings: SerialSettings,
        serial_factory: SerialFactory | None = None,
    ) -> None:
        self._settings = settings
        self._serial_factory = serial_factory or self._default_serial_factory
        self._connection: SerialPort | None = None
        self._resolved_port: str | None = None
        self._lock = Lock()

    @property
    def port(self) -> str:
        configured_port = self._settings.port.strip()
        return self._resolved_port or configured_port or "AUTO"

    @property
    def is_connected(self) -> bool:
        return self._connection is not None and self._connection.is_open

    def send_command(self, command: str) -> str:
        """Send a motor command and return the serial character sent."""
        serial_command = self._map_command(command)
        payload = serial_command.encode("ascii")

        with self._lock:
            connection = self._get_or_open_connection()
            try:
                bytes_written = connection.write(payload)
                connection.flush()
            except (OSError, SerialException, SerialTimeoutException) as exc:
                self._reset_connection()
                raise SerialConnectionError(
                    f"Failed to send command to Arduino on {self.port}: {exc}"
                ) from exc

            if bytes_written != len(payload):
                self._reset_connection()
                raise SerialConnectionError(
                    f"Incomplete serial write on {self.port}."
                )

            logger.info(
                "Sent command '%s' as '%s' on %s",
                command,
                serial_command,
                self._settings.port,
            )
            return serial_command

    def send_command_and_read(self, command: str) -> tuple[str, ArduinoResponse | None]:
        """Send a command, then read and parse the Arduino's response.

        Returns (serial_char_sent, parsed_response_or_None).
        """
        serial_command = self.send_command(command)
        response = self.read_response()
        return serial_command, response

    def read_response(self, timeout_ms: int = 500) -> ArduinoResponse | None:
        """Read the next line from Arduino and parse it.

        Uses a short polling loop so we don't block the web thread
        for more than *timeout_ms* milliseconds.
        """
        with self._lock:
            conn = self._connection
            if conn is None or not conn.is_open:
                return None

            deadline = time.time() + timeout_ms / 1000.0
            while time.time() < deadline:
                try:
                    line = conn.readline()
                except (OSError, SerialException, SerialTimeoutException):
                    logger.warning("Error reading from Arduino.", exc_info=True)
                    return None

                if line:
                    decoded = line.decode("ascii", errors="replace").strip()
                    if decoded:
                        logger.debug("Arduino response: %s", decoded)
                        return ArduinoResponse.parse(decoded)

            return None

    def query_distance(self) -> float | None:
        """Send 'D' (distance query) and return the distance in cm, or None."""
        try:
            _, resp = self.send_command_and_read("distance")
        except (InvalidControlCommand, SerialConnectionError):
            logger.warning("Distance query failed.", exc_info=True)
            return None
        if resp and resp.distance is not None:
            return resp.distance
        return None

    def drain_responses(self, max_lines: int = 10) -> list[ArduinoResponse]:
        """Read and return all buffered response lines (non-blocking)."""
        results: list[ArduinoResponse] = []
        with self._lock:
            conn = self._connection
            if conn is None or not conn.is_open:
                return results

            for _ in range(max_lines):
                try:
                    waiting = conn.in_waiting
                except (OSError, SerialException):
                    break
                if waiting == 0:
                    break
                try:
                    line = conn.readline()
                except (OSError, SerialException, SerialTimeoutException):
                    break
                if line:
                    decoded = line.decode("ascii", errors="replace").strip()
                    if decoded:
                        results.append(ArduinoResponse.parse(decoded))
        return results

    def close(self) -> None:
        with self._lock:
            self._reset_connection()

    def resolve_port(self) -> str:
        return self._resolve_port()

    def _map_command(self, command: str) -> str:
        normalized = command.strip().lower()
        if normalized not in COMMAND_MAP:
            allowed = ", ".join(sorted(COMMAND_MAP))
            raise InvalidControlCommand(
                f"Unsupported command '{command}'. Allowed commands: {allowed}."
            )
        return COMMAND_MAP[normalized]

    def _get_or_open_connection(self) -> SerialPort:
        if self._connection and self._connection.is_open:
            return self._connection

        target_port = self._resolve_port()
        try:
            logger.info(
                "Opening Arduino serial connection on %s at %s baud",
                target_port,
                self._settings.baudrate,
            )
            connection = self._serial_factory(
                port=target_port,
                baudrate=self._settings.baudrate,
                timeout=self._settings.timeout,
                write_timeout=self._settings.write_timeout,
            )
        except SerialDependencyError:
            raise
        except (OSError, SerialException, ValueError) as exc:
            self._reset_connection()
            raise SerialConnectionError(
                f"Unable to open Arduino serial port {target_port}: {exc}. "
                f"Available ports: {self._format_available_ports()}."
            ) from exc

        self._connection = connection
        self._resolved_port = target_port
        if self._settings.connect_delay > 0:
            # Arduino Uno boards often reset briefly when the port is opened.
            time.sleep(self._settings.connect_delay)
        return connection

    def _default_serial_factory(self, **kwargs: object) -> SerialPort:
        if serial is None:
            raise SerialDependencyError(
                "pyserial is not installed. Run 'pip install -r requirements.txt'."
            )
        return serial.Serial(**kwargs)

    def _resolve_port(self) -> str:
        configured_port = self._settings.port.strip()
        if configured_port and configured_port.lower() != "auto":
            return configured_port

        port_infos = self._available_port_infos()
        if not port_infos:
            raise SerialConnectionError(
                "No serial ports detected. Connect the Arduino and set ARDUINO_SERIAL_PORT if needed."
            )

        for port_info in port_infos:
            details = " ".join(
                str(value).lower()
                for value in (
                    getattr(port_info, "device", ""),
                    getattr(port_info, "description", ""),
                    getattr(port_info, "manufacturer", ""),
                    getattr(port_info, "hwid", ""),
                )
                if value
            )
            if any(keyword in details for keyword in PORT_HINT_KEYWORDS):
                return str(getattr(port_info, "device"))

        return str(getattr(port_infos[0], "device"))

    def _available_port_infos(self) -> list[object]:
        if list_ports is None:
            return []
        return sorted(list_ports.comports(), key=lambda port_info: port_info.device)

    def _format_available_ports(self) -> str:
        ports = [str(getattr(port_info, "device")) for port_info in self._available_port_infos()]
        return ", ".join(ports) if ports else "none detected"

    def _reset_connection(self) -> None:
        if not self._connection:
            self._resolved_port = None
            return

        try:
            if self._connection.is_open:
                self._connection.close()
        except (OSError, SerialException):
            logger.warning("Failed to close serial connection cleanly.", exc_info=True)
        finally:
            self._connection = None
            self._resolved_port = None
