/*
 * GomiIoT - 追従スケッチ（★L298N版）
 *   WiFiでPCの /drive を読む → {turn,fwd,person} でモーターを動かす＝人を追う
 *
 *   このバージョンは「方向だけ」の制御（PWMなし）。
 *   ENA/ENBのジャンパーはONのまま＝全速。まず"追う"を成立させる版。
 *   （速度を滑らかにしたくなったら、ENA/ENBをGPIOに繋いでPWM化する）
 *
 * ■ 環境: esp32 core 2.0.17（ディスプレイと同じ。ledcは使わないのでcore問わず可）
 * ■ 配線（L298N）: IN1->GPIO4 IN2->GPIO5(左) / IN3->GPIO6 IN4->GPIO7(右)
 *                  GND共通 / +12V=モーター電源 / ENA・ENBジャンパーON
 *   ※5Vテスト時は +12V↔+5V を橋渡し（12V使用時は必ず外す）
 *
 * ⚠️ タイヤを浮かせてテスト！
 */

#include <WiFi.h>
#include <WiFiMulti.h>
#include <ESPmDNS.h>
#include <HTTPClient.h>

// ===== WiFi/サーバー（mDNS: IP手打ち不要）=====
// 使うWiFiを両方登録→あるやつに自動接続。PCは otto.local をmDNSで解決。
WiFiMulti wifiMulti;
const char* PC_HOST = "otto";   // PCのホスト名（otto.local）
String driveUrl = "";           // 解決後 http://<ip>:8765/drive
// ==============================================

// モーターピン
const int L_IN1 = 4, L_IN2 = 5;   // 左
const int R_IN1 = 6, R_IN2 = 7;   // 右

// 判定しきい値（調整可）
const float TURN_TH = 0.20;   // これ以上のズレで旋回
const float FWD_TH  = 0.10;   // これ以上で前進
const unsigned long POLL_MS    = 100;
const unsigned long DEADMAN_MS = 500;

float g_turn = 0, g_fwd = 0;
bool  g_person = false;
bool  g_search = false;        // 人がいない時の探索モード(キョロキョロ回る)
unsigned long lastOk = 0;

// 探索の間欠回転: SEARCH_ON の間だけ回し、SEARCH_OFF の間は止まって見る、を繰り返す
const unsigned long SEARCH_ON  = 350;   // 回す時間(ms)。短いほどチョコチョコ
const unsigned long SEARCH_OFF = 650;   // 止まって探す時間(ms)。この間にカメラが人を探す

float jsonFloat(const String& s, const char* key, float def) {
  int k = s.indexOf(key); if (k < 0) return def;
  int c = s.indexOf(':', k); if (c < 0) return def;
  return s.substring(c + 1).toFloat();
}

// "key": true/false を正しく読む（indexOf("true")だと他キーのtrueに引っかかるため）
bool jsonBool(const String& s, const char* key) {
  int k = s.indexOf(key); if (k < 0) return false;
  int c = s.indexOf(':', k); if (c < 0) return false;
  return s.substring(c + 1, c + 7).indexOf("true") >= 0;  // コロン直後の数文字に true があるか
}

// 1モーター: dir +1=正転 / -1=逆転 / 0=停止
void motor(int in1, int in2, int dir) {
  digitalWrite(in1, dir > 0 ? HIGH : LOW);
  digitalWrite(in2, dir < 0 ? HIGH : LOW);
}
void drive(int left, int right) {
  motor(L_IN1, L_IN2, left);
  motor(R_IN1, R_IN2, right);
}

// {turn,fwd} → 左右モーター（方向のみ）
void applyDrive() {
  // 通信切れ=安全停止
  if (millis() - lastOk > DEADMAN_MS) { drive(0, 0); return; }

  if (g_person) {                                  // 人がいる→追従
    if (g_turn >  TURN_TH)       drive(+1, -1);    // 右旋回（人が右）
    else if (g_turn < -TURN_TH)  drive(-1, +1);    // 左旋回（人が左）
    else if (g_fwd  >  FWD_TH)    drive(+1, +1);    // 前進
    else                         drive(0, 0);       // 真ん中＆近い＝到着
  } else if (g_search) {                           // 人がいない→探索(間欠回転でキョロキョロ)
    unsigned long phase = millis() % (SEARCH_ON + SEARCH_OFF);
    if (phase < SEARCH_ON)       drive(+1, -1);    // 少し右に回す
    else                         drive(0, 0);       // 止まって探す（この間カメラが見る）
  } else {
    drive(0, 0);                                    // 待機
  }
}

void resolvePC() {
  IPAddress ip = MDNS.queryHost(PC_HOST);   // otto.local → IP
  if ((uint32_t)ip != 0) {
    driveUrl = "http://" + ip.toString() + ":8765/drive";
    Serial.println("PC found: " + driveUrl);
  } else {
    Serial.println("otto.local 未解決(再試行)");
  }
}

void connectWiFi() {
  Serial.print("WiFi...");
  while (wifiMulti.run() != WL_CONNECTED) { delay(300); Serial.print("."); }
  Serial.print(" OK IP="); Serial.println(WiFi.localIP());
  MDNS.begin("gomibako-ctrl");   // 自分のmDNS開始（queryHostに必要）
  resolvePC();
}

void setup() {
  Serial.begin(115200);
  pinMode(L_IN1, OUTPUT); pinMode(L_IN2, OUTPUT);
  pinMode(R_IN1, OUTPUT); pinMode(R_IN2, OUTPUT);
  drive(0, 0);
  Serial.println("GomiIoT follow (L298N) start");
  wifiMulti.addAP("STCN_Wireless2", "REDACTED");
  wifiMulti.addAP("auhikari-a3660f", "REDACTED");  // テザリングも登録（増やしてOK）
  wifiMulti.addAP("obnizAP2", "REDACTED");             // IFLINK EXPO 会場WiFi
  connectWiFi();
}

void loop() {
  if (WiFi.status() != WL_CONNECTED) {
    connectWiFi();
  } else if (driveUrl == "") {
    resolvePC();                 // まだPCが見つかってない→再解決
  } else {
    HTTPClient http;
    http.begin(driveUrl);
    http.setConnectTimeout(1000);
    http.setTimeout(1000);
    int code = http.GET();
    static int fails = 0;
    if (code == 200) {
      String body = http.getString();
      g_turn = jsonFloat(body, "\"turn\"", 0);
      g_fwd  = jsonFloat(body, "\"fwd\"",  0);
      g_person = jsonBool(body, "\"person\"");
      g_search = jsonBool(body, "\"search\"");
      lastOk = millis();
      fails = 0;
      Serial.printf("turn=%+.2f fwd=%.2f person=%d\n", g_turn, g_fwd, g_person);
    } else {
      Serial.println("取得失敗");
      if (++fails > 20) { driveUrl = ""; fails = 0; }   // 失敗が続いたらIP再解決
    }
    http.end();
    // ※一時的な取得失敗は applyDrive 内のデッドマン(0.5秒)で安全停止
  }

  applyDrive();
  delay(POLL_MS);
}
