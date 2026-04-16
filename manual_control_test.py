import argparse
import os
import time

try:
    import serial
except ModuleNotFoundError:
    serial = None

from serial_controller import SerialConnectionError, SerialDependencyError, SerialSettings, ArduinoSerialController


COMMAND_ALIASES = {
    "f": "F",
    "forward": "F",
    "b": "B",
    "back": "B",
    "backward": "B",
    "l": "L",
    "left": "L",
    "r": "R",
    "right": "R",
    "s": "S",
    "stop": "S",
}

COMMAND_LABELS = {
    "F": "forward",
    "B": "backward",
    "L": "left",
    "R": "right",
    "S": "stop",
}


def normalize_command(value: str) -> str | None:
    return COMMAND_ALIASES.get(value.strip().lower())


def send_command(ser: serial.Serial, command: str) -> None:
    ser.write(command.encode("utf-8"))
    print(f"Sent: {command} ({COMMAND_LABELS[command]})")

    response = ser.readline().decode("utf-8", errors="replace").strip()
    if response:
        print(f"Arduino: {response}")
    else:
        print("Arduino: No response")


def main() -> int:
    if serial is None:
        print("pyserial is not installed. Run: pip install -r requirements.txt")
        return 1

    parser = argparse.ArgumentParser(description="Manual Arduino motor controller")
    parser.add_argument("command", nargs="?", help="Optional command: forward/backward/left/right/stop")
    parser.add_argument(
        "--port",
        default=(os.getenv("ARDUINO_SERIAL_PORT") or "AUTO"),
        help="Arduino COM port, or AUTO to detect automatically",
    )
    parser.add_argument("--baudrate", type=int, default=9600, help="Serial baud rate")
    parser.add_argument("--timeout", type=float, default=1.0, help="Read timeout in seconds")
    args = parser.parse_args()

    try:
        controller = ArduinoSerialController(
            SerialSettings(
                port=args.port,
                baudrate=args.baudrate,
                timeout=args.timeout,
                write_timeout=args.timeout,
                connect_delay=2.0,
            )
        )

        target_port = controller.resolve_port()

        with serial.Serial(target_port, args.baudrate, timeout=args.timeout) as ser:
            time.sleep(2)
            ser.reset_input_buffer()
            print(f"Connected to {target_port}")

            if args.command:
                command = normalize_command(args.command)
                if not command:
                    print("Invalid command. Use forward, backward, left, right, or stop.")
                    return 1
                send_command(ser, command)
                return 0

            print("Commands: F=forward, B=backward, L=left, R=right, S=stop, Q=quit")
            while True:
                command_text = input("Enter command: ").strip()
                if not command_text:
                    continue

                if command_text.upper() == "Q":
                    print("Exiting.")
                    return 0

                command = normalize_command(command_text)
                if not command:
                    print("Invalid command. Use F, B, L, R, S, or Q.")
                    continue

                send_command(ser, command)
    except (SerialConnectionError, SerialDependencyError) as exc:
        print(f"Serial error: {exc}")
        return 1
    except serial.SerialException as exc:
        print(f"Serial error: {exc}")
        return 1
    except KeyboardInterrupt:
        print("\nInterrupted.")
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
