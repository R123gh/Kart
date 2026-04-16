# Arduino Flask Backend

This backend exposes a single control API that translates dashboard commands into
serial commands for an Arduino Uno.

## Install

```powershell
pip install -r requirements.txt
```

## Configuration

Set the serial port and optional runtime settings with environment variables:

```powershell
$env:ARDUINO_SERIAL_PORT = "COM4"
$env:ARDUINO_SERIAL_BAUDRATE = "9600"
$env:ARDUINO_SERIAL_TIMEOUT = "1.0"
$env:ARDUINO_SERIAL_WRITE_TIMEOUT = "1.0"
$env:ARDUINO_SERIAL_CONNECT_DELAY = "2.0"
```

Optional Flask settings:

```powershell
$env:FLASK_HOST = "127.0.0.1"
$env:FLASK_PORT = "5000"
$env:FLASK_DEBUG = "false"
```

## Run

```powershell
python arduino_backend.py
```

## API

`POST /api/control`

Request body:

```json
{
  "command": "forward"
}
```

Supported commands:

- `forward` -> `F`
- `backward` -> `B`
- `left` -> `L`
- `right` -> `R`
- `stop` -> `S`

Success response:

```json
{
  "status": "success",
  "command_sent": "F"
}
```

Error responses use this shape:

```json
{
  "status": "error",
  "message": "Unable to open Arduino serial port COM4."
}
```

## Manual Test Script

Talk to the Arduino directly over serial:

```powershell
python manual_control_test.py forward
python manual_control_test.py left
python manual_control_test.py stop
```

Or run it interactively:

```powershell
python manual_control_test.py --port COM7
```
