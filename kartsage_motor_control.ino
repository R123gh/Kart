// ═══════════════════════════════════════════════════════════
//  KARTSAGE – L298N DUAL MOTOR + HC-SR04 ULTRASONIC
//  Arduino UNO · L298N Driver · 2× DC Motors · HC-SR04
//  Serial commands: F B L R S D  (9600 baud)
//
//  WIRING (unchanged):
//    Motor A (Left):  IN1=8, IN2=9,  ENA=5  (PWM)
//    Motor B (Right): IN3=10, IN4=11, ENB=6 (PWM)
//    HC-SR04 (Rear):  TRIG=2, ECHO=3
//
//  ASSIST FEATURES:
//    • Forward Speed Assist – continuously adjusts PWM by
//      rear distance (person-following behaviour)
//    • Backward Anti-Collision – auto-stops when rear
//      obstacle is closer than COLLISION_CM
//    • Distance Query ('D') – returns live sensor reading
//
//  SERIAL PROTOCOL (responses):
//    OK:F:SPD=nnn:DIST=xx.x   – forward accepted
//    OK:B:DIST=xx.x           – backward accepted
//    OK:L / OK:R / OK:S       – turn / stop accepted
//    BLOCKED:F:DIST=xx.x      – forward refused (too far)
//    BLOCKED:B:DIST=xx.x      – backward refused (too close)
//    AUTOSTOP:F:DIST=xx.x     – auto-stopped while forward
//    AUTOSTOP:B:DIST=xx.x     – auto-stopped while backward
//    DIST=xx.x                – distance query response
//    READY                    – boot complete
// ═══════════════════════════════════════════════════════════

// ── PIN DEFINITIONS (same wiring as before) ─────────────
// Left motor (Motor A)
#define IN1  8
#define IN2  9
#define ENA  5    // PWM speed

// Right motor (Motor B)
#define IN3  10
#define IN4  11
#define ENB  6    // PWM speed

// Rear ultrasonic sensor (HC-SR04)
#define TRIG_PIN 2
#define ECHO_PIN 3

// ── TUNING CONSTANTS ────────────────────────────────────
#define DEFAULT_SPEED       180   // PWM for turns / backward
#define SENSOR_INTERVAL_MS  100   // continuous-check period (ms)
#define NUM_SAMPLES         3     // averaged readings per check
#define SAMPLE_GAP_MS       5     // gap between pings (ms)
#define COLLISION_CM        6.0   // backward safety threshold
#define MAX_FOLLOW_CM       30.0  // forward: stop if person > this
#define ECHO_TIMEOUT_US     30000 // pulseIn timeout (~515 cm max)

// ── STATE MACHINE ───────────────────────────────────────
enum State {
  ST_STOPPED,
  ST_FORWARD,
  ST_BACKWARD,
  ST_LEFT,
  ST_RIGHT
};

State  currentState   = ST_STOPPED;
int    currentSpeed   = 0;
float  lastDistance    = 999.0;
unsigned long lastSensorTime = 0;

// ═════════════════════════════════════════════════════════
//  SETUP
// ═════════════════════════════════════════════════════════
void setup() {
  Serial.begin(9600);

  // Direction pins
  pinMode(IN1, OUTPUT);
  pinMode(IN2, OUTPUT);
  pinMode(IN3, OUTPUT);
  pinMode(IN4, OUTPUT);

  // PWM enable pins
  pinMode(ENA, OUTPUT);
  pinMode(ENB, OUTPUT);

  // Ultrasonic sensor
  pinMode(TRIG_PIN, OUTPUT);
  pinMode(ECHO_PIN, INPUT);
  digitalWrite(TRIG_PIN, LOW);   // start LOW

  // Motors off
  allMotorsOff();
  currentState = ST_STOPPED;

  Serial.println("READY");
}

// ═════════════════════════════════════════════════════════
//  MAIN LOOP
// ═════════════════════════════════════════════════════════
void loop() {

  // ── 1. Handle incoming serial commands ────────────────
  if (Serial.available()) {
    char cmd = Serial.read();

    // Consume any trailing CR / LF so they don't re-trigger
    while (Serial.available()) {
      char c = Serial.peek();
      if (c == '\n' || c == '\r') { Serial.read(); }
      else { break; }
    }

    switch (cmd) {
      case 'F': cmdForward();       break;
      case 'B': cmdBackward();      break;
      case 'L': cmdLeft();          break;
      case 'R': cmdRight();         break;
      case 'S': cmdStop();          break;
      case 'D': cmdDistanceQuery(); break;
      default:  break;              // ignore unknown
    }
  }

  // ── 2. Continuous sensor monitoring (every 100 ms) ────
  unsigned long now = millis();
  if (now - lastSensorTime >= SENSOR_INTERVAL_MS) {
    lastSensorTime = now;

    if (currentState == ST_FORWARD) {
      loopForwardAssist();
    }
    else if (currentState == ST_BACKWARD) {
      loopBackwardSafety();
    }
  }
}

// ═════════════════════════════════════════════════════════
//  ULTRASONIC HELPERS
// ═════════════════════════════════════════════════════════

// Single HC-SR04 ping → distance in cm (999.0 = no echo)
float pingOnce() {
  digitalWrite(TRIG_PIN, LOW);
  delayMicroseconds(4);
  digitalWrite(TRIG_PIN, HIGH);
  delayMicroseconds(10);
  digitalWrite(TRIG_PIN, LOW);

  long dur = pulseIn(ECHO_PIN, HIGH, ECHO_TIMEOUT_US);
  if (dur == 0) return 999.0;
  return (dur * 0.0343) / 2.0;
}

// Average several pings to smooth out noise
float getDistance() {
  float sum = 0;
  int   ok  = 0;

  for (int i = 0; i < NUM_SAMPLES; i++) {
    float d = pingOnce();
    if (d < 998.0) { sum += d; ok++; }
    if (i < NUM_SAMPLES - 1) delay(SAMPLE_GAP_MS);
  }

  if (ok == 0) return 999.0;
  return sum / (float)ok;
}

// ═════════════════════════════════════════════════════════
//  LOW-LEVEL MOTOR PRIMITIVES
// ═════════════════════════════════════════════════════════

void leftMotorForward()  { digitalWrite(IN1, HIGH); digitalWrite(IN2, LOW);  }
void leftMotorReverse()  { digitalWrite(IN1, LOW);  digitalWrite(IN2, HIGH); }
void rightMotorForward() { digitalWrite(IN3, HIGH); digitalWrite(IN4, LOW);  }
void rightMotorReverse() { digitalWrite(IN3, LOW);  digitalWrite(IN4, HIGH); }

void setSpeed(int spd) {
  currentSpeed = constrain(spd, 0, 255);
  analogWrite(ENA, currentSpeed);
  analogWrite(ENB, currentSpeed);
}

void allMotorsOff() {
  digitalWrite(IN1, LOW);
  digitalWrite(IN2, LOW);
  digitalWrite(IN3, LOW);
  digitalWrite(IN4, LOW);
  analogWrite(ENA, 0);
  analogWrite(ENB, 0);
  currentSpeed = 0;
}

// ═════════════════════════════════════════════════════════
//  SPEED-ASSIST MAPPING  (rear distance → PWM)
//
//  Closer person  →  faster cart   (following behaviour)
//  Too far away   →  cart stops    (lost contact)
// ═════════════════════════════════════════════════════════
int assistSpeedFromDist(float dist) {
  if (dist <  8.0) return 255;   // BOOST  – very close
  if (dist < 14.0) return 220;   // fast
  if (dist < 20.0) return 180;   // normal
  if (dist < 26.0) return 140;   // slow
  if (dist < MAX_FOLLOW_CM) return 100;  // very slow
  return 0;                      // too far → stop
}

// ═════════════════════════════════════════════════════════
//  COMMAND HANDLERS  (called once per serial command)
// ═════════════════════════════════════════════════════════

void cmdForward() {
  float dist = getDistance();
  lastDistance = dist;
  int spd = assistSpeedFromDist(dist);

  if (spd == 0) {
    allMotorsOff();
    currentState = ST_STOPPED;
    Serial.print("BLOCKED:F:DIST=");
    Serial.println(dist, 1);
    return;
  }

  leftMotorForward();
  rightMotorForward();
  setSpeed(spd);
  currentState = ST_FORWARD;

  Serial.print("OK:F:SPD=");
  Serial.print(spd);
  Serial.print(":DIST=");
  Serial.println(dist, 1);
}

void cmdBackward() {
  float dist = getDistance();
  lastDistance = dist;

  if (dist < COLLISION_CM) {
    allMotorsOff();
    currentState = ST_STOPPED;
    Serial.print("BLOCKED:B:DIST=");
    Serial.println(dist, 1);
    return;
  }

  leftMotorReverse();
  rightMotorReverse();
  setSpeed(DEFAULT_SPEED);
  currentState = ST_BACKWARD;

  Serial.print("OK:B:DIST=");
  Serial.println(dist, 1);
}

void cmdLeft() {
  leftMotorReverse();
  rightMotorForward();
  setSpeed(DEFAULT_SPEED);
  currentState = ST_LEFT;
  Serial.println("OK:L");
}

void cmdRight() {
  leftMotorForward();
  rightMotorReverse();
  setSpeed(DEFAULT_SPEED);
  currentState = ST_RIGHT;
  Serial.println("OK:R");
}

void cmdStop() {
  allMotorsOff();
  currentState = ST_STOPPED;
  Serial.println("OK:S");
}

void cmdDistanceQuery() {
  float dist = getDistance();
  lastDistance = dist;
  Serial.print("DIST=");
  Serial.println(dist, 1);
}

// ═════════════════════════════════════════════════════════
//  CONTINUOUS LOOP MONITORS  (called every SENSOR_INTERVAL)
// ═════════════════════════════════════════════════════════

// While moving FORWARD: re-read sensor and adjust speed,
// auto-stop if person walks too far away.
void loopForwardAssist() {
  float dist = getDistance();
  lastDistance = dist;
  int spd = assistSpeedFromDist(dist);

  if (spd == 0) {
    allMotorsOff();
    currentState = ST_STOPPED;
    Serial.print("AUTOSTOP:F:DIST=");
    Serial.println(dist, 1);
    return;
  }

  // Smoothly adjust speed without changing direction
  setSpeed(spd);
}

// While moving BACKWARD: re-read sensor and auto-stop
// if obstacle gets too close.
void loopBackwardSafety() {
  float dist = getDistance();
  lastDistance = dist;

  if (dist < COLLISION_CM) {
    allMotorsOff();
    currentState = ST_STOPPED;
    Serial.print("AUTOSTOP:B:DIST=");
    Serial.println(dist, 1);
  }
}
