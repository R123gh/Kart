#define IN1 8
#define IN2 9
#define IN3 11
#define IN4 7

#define ENA 10
#define ENB 5

int speedVal = 180;

void setup() {
  Serial.begin(9600);

  pinMode(IN1, OUTPUT);
  pinMode(IN2, OUTPUT);
  pinMode(IN3, OUTPUT);
  pinMode(IN4, OUTPUT);
  pinMode(ENA, OUTPUT);
  pinMode(ENB, OUTPUT);

  stopMotors();
}

void loop() {
  if (Serial.available()) {
    char cmd = Serial.read();

    switch (cmd) {
      case 'F': forward(); break;
      case 'B': backward(); break;
      case 'L': left(); break;
      case 'R': right(); break;
      case 'S': stopMotors(); break;
    }
  }
}

void setLeftForward() {
  digitalWrite(IN1, LOW);
  digitalWrite(IN2, HIGH);
}

void setLeftReverse() {
  digitalWrite(IN1, HIGH);
  digitalWrite(IN2, LOW);
}

void setRightForward() {
  digitalWrite(IN3, LOW);
  digitalWrite(IN4, HIGH);
}

void setRightReverse() {
  digitalWrite(IN3, HIGH);
  digitalWrite(IN4, LOW);
}

void forward() {
  Serial.println("FORWARD");

  setLeftForward();
  setRightForward();

  analogWrite(ENA, speedVal);
  analogWrite(ENB, speedVal);
}

void backward() {
  Serial.println("BACKWARD");

  setLeftReverse();
  setRightReverse();

  analogWrite(ENA, speedVal);
  analogWrite(ENB, speedVal);
}

void left() {
  Serial.println("LEFT");

  setLeftReverse();
  setRightForward();

  analogWrite(ENA, speedVal);
  analogWrite(ENB, speedVal);
}

void right() {
  Serial.println("RIGHT");

  setLeftForward();
  setRightReverse();

  analogWrite(ENA, speedVal);
  analogWrite(ENB, speedVal);
}

void stopMotors() {
  Serial.println("STOP");

  digitalWrite(IN1, LOW);
  digitalWrite(IN2, LOW);
  digitalWrite(IN3, LOW);
  digitalWrite(IN4, LOW);

  analogWrite(ENA, 0);
  analogWrite(ENB, 0);
}
