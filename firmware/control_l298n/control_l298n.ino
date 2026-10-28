/*
 * GomiIoT - 制御マイコン (Freenove ESP32-S3)  ★L298N版
 * ステップ1: L298N でモーターを回す（まずは「方向」だけ。速度PWMは次のステップ）
 *
 * ■ なぜL298N版？
 *   バラのDRV8833はピンヘッダのハンダが必要＆接触不良で苦戦したため、
 *   ハンダ不要で線をねじ止めできる L298N に切り替え。ロジックはDRV8833と同じ。
 *
 * ■ 配線  L298N → ESP32-S3
 *   信号(ジャンパーを挿すだけ):
 *     IN1 -> GPIO4   IN2 -> GPIO5     (左モーター)
 *     IN3 -> GPIO6   IN4 -> GPIO7     (右モーター)
 *   電源:
 *     L298N GND  -> ESP32 GND（★共通GND必須）
 *     L298N +12V -> モーター電源(5〜7V。TTモーターなら6Vくらい)
 *     L298N +5V  -> 基板上の5Vレギュレータ有効ジャンパーが付いていれば自動供給(触らない)
 *   モーター(ねじ端子に締めるだけ):
 *     OUT1 / OUT2 -> 左モーター
 *     OUT3 / OUT4 -> 右モーター
 *   ENA / ENB:
 *     ★黒いジャンパーキャップは「付けたまま」。これで常時ON(=DRV8833のSTBY役)。
 *     速度調整(PWM)したくなったら、このジャンパーを外してENA/ENBをGPIOに繋ぐ。
 *
 * ■ L298Nの動かし方（1モーター＝入力2本の組み合わせ・DRV8833と同じ）
 *     IN1=HIGH IN2=LOW  → 正転
 *     IN1=LOW  IN2=HIGH → 逆転
 *     IN1=LOW  IN2=LOW  → 停止
 *
 * ■ 注意: L298Nは約1.5〜2Vの電圧降下あり。6V入れてもモーターには約4V。
 *         動作確認だけなら ESP32の5VピンをL298N +12Vに繋いでもOK(弱め)。
 */

// --- ピン設定（配線に合わせて変える場所）---
const int L_IN1 = 4;   // 左モーター (L298N IN1)
const int L_IN2 = 5;   //           (L298N IN2)
const int R_IN1 = 6;   // 右モーター (L298N IN3)
const int R_IN2 = 7;   //           (L298N IN4)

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
  drive(0, 0);                   // 念のため停止から始める
  Serial.println("GomiIoT motor test (L298N) start");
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
