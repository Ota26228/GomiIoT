/*
 * GomiIoT - 制御マイコン (Freenove ESP32-S3)
 * ステップ1: DRV8833 でモーターを回してみる
 *            （まずは「方向」だけ。速度調整(PWM)は次のステップで足す）
 *
 * ■ 配線  DRV8833 の入力ピン → ESP32-S3 の GPIO
 *     左モーター:  AIN1 -> GPIO4   AIN2 -> GPIO5
 *     右モーター:  BIN1 -> GPIO6   BIN2 -> GPIO7
 *     DRV8833:  VM = モーター電源(5〜6V) / GND = ESP32と共通(★必須) / OUT = モーターへ
 *     ※GPIO番号は自分の配線に合わせて変えてOK。
 *       ESP32-S3 では USB/PSRAM/ストラッピング用のピンは避けること。
 *
 * ■ DRV8833 の動かし方（1モーター＝入力2本の組み合わせ）
 *     IN1=HIGH IN2=LOW  → 正転
 *     IN1=LOW  IN2=HIGH → 逆転
 *     IN1=LOW  IN2=LOW  → 停止(空転)
 */

// --- ピン設定（配線に合わせて変える場所）---
const int L_IN1 = 4;   // 左モーター
const int L_IN2 = 5;
const int R_IN1 = 6;   // 右モーター
const int R_IN2 = 7;

// 1つのモーターを動かす関数
//   dir: +1=正転 / -1=逆転 / 0=停止
void motor(int in1, int in2, int dir) {
  if (dir > 0) {                 // 正転
    digitalWrite(in1, HIGH);
    digitalWrite(in2, LOW);
  } else if (dir < 0) {          // 逆転
    digitalWrite(in1, LOW);
    digitalWrite(in2, HIGH);
  } else {                       // 停止
    digitalWrite(in1, LOW);
    digitalWrite(in2, LOW);
  }
}

// 左右まとめて動かす（left, right: それぞれ +1/-1/0）
void drive(int left, int right) {
  motor(L_IN1, L_IN2, left);
  motor(R_IN1, R_IN2, right);
}

void setup() {
  Serial.begin(115200);
  pinMode(L_IN1, OUTPUT);
  pinMode(L_IN2, OUTPUT);
  pinMode(R_IN1, OUTPUT);
  pinMode(R_IN2, OUTPUT);
  drive(0, 0);                   // 念のため停止状態から始める
  Serial.println("GomiIoT motor test start");
}

void loop() {
  Serial.println("前進");
  drive(+1, +1);
  delay(2000);

  Serial.println("停止");
  drive(0, 0);
  delay(1000);

  Serial.println("後退");
  drive(-1, -1);
  delay(2000);

  Serial.println("停止");
  drive(0, 0);
  delay(1000);

  Serial.println("その場で右回転（左:正転 / 右:逆転）");
  drive(+1, -1);
  delay(1500);

  Serial.println("停止");
  drive(0, 0);
  delay(1000);
}
