/*
 * GomiIoT - 追従スケッチ（★DRV8833版・テスト用）
 *   WiFiでPCの /drive を読む → 受け取った {turn,fwd,person} でモーターを回す
 *   = 「人を見つけて近づく」を実機で動かす
 *
 * ※L298Nが届くまでの間、手持ちのDRV8833で試すための版。
 *   L298N版は speed制御の仕方が違う（ENA/ENBにPWM）ので届いたら別途用意する。
 *
 * ■ 配線（DRV8833・前にやったのと同じ）
 *     IN1->GPIO4  IN2->GPIO5 (左モーター)   IN3(BIN1)->GPIO6  IN4(BIN2)->GPIO7 (右)
 *     STBY -> 3.3V（ハードで固定・コード不要）
 *     VM -> モーター電源 / GND -> ESP32 GND共通 / OUT -> モーター
 *
 * ■ 速度制御：DRV8833はIN側にPWMを入れると速度が変わる（core 3.xの ledcAttach/ledcWrite）
 *
 * ⚠️ 最初のテストは必ず「タイヤを浮かせて固定」して！机から走り出す事故防止。
 */

#include <WiFi.h>
#include <HTTPClient.h>

// ===== 環境に合わせて =====
const char* WIFI_SSID = "auhikari-a3660f";
const char* WIFI_PASS = "REDACTED";
const char* DRIVE_URL = "http://192.168.0.23:8765/drive";
// ==========================

// --- モーターピン（配線に合わせる）---
const int L_IN1 = 4, L_IN2 = 5;   // 左
const int R_IN1 = 6, R_IN2 = 7;   // 右

// --- PWM設定 ---
const int PWM_FREQ = 20000;  // 20kHz（可聴域外で静か）
const int PWM_RES  = 8;      // 8bit → 0..255
const int MAX_PWM  = 160;    // 最高速（まずは控えめ。慣れたら上げる）
const int MIN_PWM  = 70;     // これ未満だとTTモーターが回り出さない→下駄をはかせる

const unsigned long POLL_MS    = 100;
const unsigned long DEADMAN_MS = 500;   // 0.5秒コマンドが来なければ停止

float g_turn = 0, g_fwd = 0;
bool  g_person = false;
unsigned long lastOk = 0;

// ---- JSON簡易パーサ ----
float jsonFloat(const String& s, const char* key, float def) {
  int k = s.indexOf(key);
  if (k < 0) return def;
  int c = s.indexOf(':', k);
  if (c < 0) return def;
  return s.substring(c + 1).toFloat();
}

// ---- モーター1個をPWMで回す（sp: -255..255）----
void motorPWM(int in1, int in2, int sp) {
  sp = constrain(sp, -255, 255);
  if (sp >= 0) { ledcWrite(in1, sp);  ledcWrite(in2, 0);  }  // 正転
  else         { ledcWrite(in1, 0);   ledcWrite(in2, -sp); } // 逆転
}

void stopMotors() {
  ledcWrite(L_IN1, 0); ledcWrite(L_IN2, 0);
  ledcWrite(R_IN1, 0); ledcWrite(R_IN2, 0);
}

// -1..1 の指令を PWM値へ（始動できるよう下駄つき）
int scaleSpeed(float v) {
  v = constrain(v, -1.0f, 1.0f);
  if (fabs(v) < 0.05f) return 0;
  int s = (int)(fabs(v) * MAX_PWM);
  if (s < MIN_PWM) s = MIN_PWM;
  return (v >= 0) ? s : -s;
}

// {turn,fwd} を左右モーターに変換して動かす
void applyDrive() {
  // 人がいない or コマンドが古い（通信途切れ）→ 止める（暴走防止）
  if (!g_person || (millis() - lastOk > DEADMAN_MS)) {
    stopMotors();
    return;
  }
  float left  = g_fwd + g_turn;   // turn>0(右に曲がる)=左輪を速く
  float right = g_fwd - g_turn;
  motorPWM(L_IN1, L_IN2, scaleSpeed(left));
  motorPWM(R_IN1, R_IN2, scaleSpeed(right));
}

void connectWiFi() {
  Serial.printf("WiFi接続中: %s ", WIFI_SSID);
  WiFi.mode(WIFI_STA);
  WiFi.begin(WIFI_SSID, WIFI_PASS);
  while (WiFi.status() != WL_CONNECTED) { delay(300); Serial.print("."); }
  Serial.print("\n接続OK  IP="); Serial.println(WiFi.localIP());
}

void setup() {
  Serial.begin(115200);
  delay(500);
  Serial.println("GomiIoT follow (DRV8833) start");

  // PWMを4本のINピンに割り当て（core 3.xの新API）
  ledcAttach(L_IN1, PWM_FREQ, PWM_RES);
  ledcAttach(L_IN2, PWM_FREQ, PWM_RES);
  ledcAttach(R_IN1, PWM_FREQ, PWM_RES);
  ledcAttach(R_IN2, PWM_FREQ, PWM_RES);
  stopMotors();

  connectWiFi();
}

void loop() {
  if (WiFi.status() != WL_CONNECTED) { connectWiFi(); }

  HTTPClient http;
  http.begin(DRIVE_URL);
  http.setConnectTimeout(1000);
  http.setTimeout(1000);
  int code = http.GET();
  if (code == 200) {
    String body = http.getString();
    g_turn   = jsonFloat(body, "\"turn\"", 0);
    g_fwd    = jsonFloat(body, "\"fwd\"",  0);
    g_person = (body.indexOf("true") >= 0);
    lastOk   = millis();
    Serial.printf("turn=%+.2f fwd=%.2f person=%d\n", g_turn, g_fwd, g_person);
  } else {
    Serial.printf("取得失敗 code=%d\n", code);
  }
  http.end();

  applyDrive();   // ← 受信値でモーターを動かす
  delay(POLL_MS);
}
