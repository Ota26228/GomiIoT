/*
 * GomiIoT - 制御マイコン (Freenove ESP32-S3)  ★WiFiクライアント（ステップ②）
 *
 * やること:
 *   WiFiに繋ぐ → PCの /drive を定期的に読む → 受け取った {turn,fwd,person} をSerialに表示
 *   ※まだモーターは動かさない。「PC↔ESP32の通信」を完成させるのが目的。
 *     L298Nが届いたら、ここに drive(turn,fwd) を足せば「人を追う」が動く。
 *
 * 前提:
 *   - PC側で pc_server.py を起動しておく（/drive が返るようにする）
 *   - ESP32を「PCと同じWiFi」に繋ぐ
 *
 * 使うライブラリ: WiFi.h / HTTPClient.h は ESP32ボードパッケージに最初から入ってる（追加インストール不要）
 *
 * 書き込み後、Serial Monitor(115200)で受信値が流れればOK。
 *   （このボードは USB CDC On Boot = Disabled でSerialが出る）
 */

#include <WiFi.h>
#include <HTTPClient.h>

// ===== ここを自分の環境に合わせて書き換える =====
const char* WIFI_SSID = "STCN_Wireless2";
const char* WIFI_PASS = "REDACTED";
const char* DRIVE_URL = "http://10.17.64.39:8765/drive";  // ← PCのLAN IP
// ================================================

const unsigned long POLL_MS    = 100;   // 10Hzで読む
const unsigned long DEADMAN_MS = 500;    // 0.5秒コマンドが来なければ停止扱い

// 受信した走行コマンド（将来ここでモーターを回す）
float g_turn = 0.0f;
float g_fwd  = 0.0f;
bool  g_person = false;
unsigned long lastOk = 0;

// JSON文字列から "key": の後ろの数値を取り出す簡易パーサ（ライブラリ不要）
//   例: body='{"turn": -0.40, "fwd": 0.60, "person": true}'
float jsonFloat(const String& s, const char* key, float def) {
  int k = s.indexOf(key);
  if (k < 0) return def;
  int c = s.indexOf(':', k);
  if (c < 0) return def;
  return s.substring(c + 1).toFloat();   // toFloatは先頭の空白を飛ばし、数字以外で止まる
}

void connectWiFi() {
  Serial.printf("WiFi接続中: %s ", WIFI_SSID);
  WiFi.mode(WIFI_STA);
  WiFi.begin(WIFI_SSID, WIFI_PASS);
  while (WiFi.status() != WL_CONNECTED) {
    delay(300);
    Serial.print(".");
  }
  Serial.println();
  Serial.print("接続OK  ESP32のIP = ");
  Serial.println(WiFi.localIP());
}

void setup() {
  Serial.begin(115200);
  delay(500);
  Serial.println("GomiIoT WiFiクライアント start");
  connectWiFi();
}

void loop() {
  // WiFiが切れていたら繋ぎ直す
  if (WiFi.status() != WL_CONNECTED) {
    Serial.println("WiFi切断 → 再接続");
    connectWiFi();
  }

  // /drive を読む
  HTTPClient http;
  http.begin(DRIVE_URL);
  http.setConnectTimeout(1000);  // YOLO推論でサーバー応答が遅れることがあるので長めに
  http.setTimeout(1000);
  int code = http.GET();

  if (code == 200) {
    String body = http.getString();
    g_turn = jsonFloat(body, "\"turn\"", 0.0f);
    g_fwd  = jsonFloat(body, "\"fwd\"",  0.0f);
    g_person = (body.indexOf("true") >= 0);   // "person": true
    lastOk = millis();
    Serial.printf("turn=%+.2f  fwd=%.2f  person=%d\n", g_turn, g_fwd, g_person);
  } else {
    Serial.printf("取得失敗 code=%d (pc_server.py 起動してる? IP/ポート/ファイアウォールは?)\n", code);
  }
  http.end();

  // デッドマン: 一定時間 /drive が取れなければ停止扱い（暴走防止）
  if (millis() - lastOk > DEADMAN_MS) {
    g_turn = 0.0f;
    g_fwd  = 0.0f;
    // L298Nを繋いだら、ここで drive(0,0) 等で確実に止める
  }

  // === L298Nが届いたら、ここで g_turn / g_fwd を使ってモーターを回す ===
  //   例: 左右の出力に turn/fwd を混ぜて drive(...) する（ステップ③で実装）

  delay(POLL_MS);
}
