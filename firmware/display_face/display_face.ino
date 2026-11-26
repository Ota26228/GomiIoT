/*
 * GomiIoT - 顔ディスプレイ（4" ESP32-4848S040）★WiFi連動版
 *   PCの /drive の "face" を読んで、ロボットの状況に合わせて表情を変える。
 *     IDLE   : 待機（誰もいない）         薄シアン・穏やかな目
 *     MOVING : 移動中（人を追う）         シアン・瞳ロックオン
 *     THANKS : ゴミを受け取った            緑・嬉しい目
 *     REJECT : ゴミを排出（却下）          赤・怒り顔
 *
 * ※環境: esp32 core 2.0.17 / Arduino_GFX-master /
 *   Tools: ESP32S3 Dev Module, PSRAM=OPI, Flash=16MB(このボードは16MB), Partition=Huge App
 * ※ラベルは英語（標準フォントは日本語非対応）。
 *
 * テスト: PCで  curl -X POST http://localhost:8765/face/THANKS  などで表情を出せる。
 */

#include <Arduino_GFX_Library.h>
#include <WiFi.h>
#include <WiFiMulti.h>
#include <ESPmDNS.h>
#include <HTTPClient.h>

// ===== WiFi / サーバー（mDNS: IP手打ち不要）=====
// 使うWiFiを両方登録→あるやつに自動接続。PCは otto.local をmDNSで解決。
WiFiMulti wifiMulti;
const char* PC_HOST = "otto";    // PCのホスト名（otto.local）
String driveUrl = "";            // 解決後に http://<ip>:8765/drive が入る
// ================================================

// ===== ディスプレイ初期化（ESP32-4848S040）=====
#define GFX_BL 38
Arduino_ESP32RGBPanel *bus = new Arduino_ESP32RGBPanel(
    39, 48, 47, 18, 17, 16, 21,
    11, 12, 13, 14, 0, 8, 20, 3, 46, 9, 10, 4, 5, 6, 7, 15);
Arduino_ST7701_RGBPanel *gfx = new Arduino_ST7701_RGBPanel(
    bus, GFX_NOT_DEFINED, 0, true, 480, 480,
    st7701_type1_init_operations, sizeof(st7701_type1_init_operations), true,
    10, 8, 50, 10, 8, 20);
// ===============================================

const int W = 480, H = 480, CX = 240, CY = 240;

enum State { IDLE, MOVING, THANKS, REJECT };
const char *stateName[] = {"WAITING", "MOVING", "THANK YOU", "NO!"};

uint16_t rgb(uint8_t r, uint8_t g, uint8_t b) {
  return ((r & 0xF8) << 8) | ((g & 0xFC) << 3) | (b >> 3);
}
uint16_t stateColor(State s) {
  switch (s) {
    case IDLE:   return rgb(0, 130, 170);
    case MOVING: return rgb(0, 200, 255);
    case THANKS: return rgb(0, 255, 100);
    case REJECT: return rgb(255, 40, 40);
  }
  return rgb(0, 200, 255);
}

void drawMouth(uint16_t c) {
  int mw = 240, mh = 46, mx = CX - mw / 2, my = 330;
  gfx->drawRoundRect(mx, my, mw, mh, 10, c);
  for (int i = 1; i < 5; i++)
    gfx->drawFastHLine(mx + 6, my + i * mh / 5, mw - 12, c);
}
void drawLabel(const char *t, uint16_t c) {
  gfx->setTextColor(c);
  gfx->setTextSize(3);
  int16_t x1, y1; uint16_t tw, th;
  gfx->getTextBounds(t, 0, 0, &x1, &y1, &tw, &th);
  gfx->setCursor(CX - tw / 2, 410);
  gfx->print(t);
}

void drawFace(State s) {
  uint16_t c = stateColor(s);
  gfx->fillScreen(BLACK);
  int eyeW = 120, eyeH = 90, eyeY = 175;
  int lx = CX - 70 - eyeW, rx = CX + 70;

  if (s == THANKS) {
    for (int o = 0; o < 10; o++) {
      gfx->drawLine(lx, eyeY + eyeH, lx + eyeW / 2, eyeY + o, c);
      gfx->drawLine(lx + eyeW / 2, eyeY + o, lx + eyeW, eyeY + eyeH, c);
      gfx->drawLine(rx, eyeY + eyeH, rx + eyeW / 2, eyeY + o, c);
      gfx->drawLine(rx + eyeW / 2, eyeY + o, rx + eyeW, eyeY + eyeH, c);
    }
    gfx->fillRoundRect(CX - 110, 335, 220, 44, 12, c);
  } else if (s == REJECT) {
    gfx->fillRoundRect(lx, eyeY, eyeW, eyeH, 14, c);
    gfx->fillRoundRect(rx, eyeY, eyeW, eyeH, 14, c);
    for (int o = 0; o < 12; o++) {   // 怒り眉
      gfx->drawLine(lx, eyeY - 40 + o, lx + eyeW, eyeY - 8 + o, c);
      gfx->drawLine(rx, eyeY - 8 + o, rx + eyeW, eyeY - 40 + o, c);
    }
    for (int o = 0; o < 8; o++) {     // への字口
      gfx->drawLine(CX - 110, 375 + o, CX, 345 + o, c);
      gfx->drawLine(CX, 345 + o, CX + 110, 375 + o, c);
    }
  } else {  // IDLE / MOVING
    gfx->fillRoundRect(lx, eyeY, eyeW, eyeH, 14, c);
    gfx->fillRoundRect(rx, eyeY, eyeW, eyeH, 14, c);
    if (s == MOVING) {   // 瞳（ロックオン）
      gfx->fillCircle(lx + eyeW / 2, eyeY + eyeH / 2, 16, BLACK);
      gfx->fillCircle(rx + eyeW / 2, eyeY + eyeH / 2, 16, BLACK);
    }
    drawMouth(c);
  }
  gfx->drawRect(6, 6, W - 12, H - 12, c);
  drawLabel(stateName[s], c);
}

// JSON本文から face を判定
State parseFace(const String &b) {
  if (b.indexOf("THANK") >= 0)  return THANKS;
  if (b.indexOf("REJECT") >= 0) return REJECT;
  if (b.indexOf("MOVING") >= 0) return MOVING;
  return IDLE;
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
  MDNS.begin("gomibako-disp");   // 自分のmDNS開始（queryHostに必要）
  resolvePC();
}

void setup() {
  Serial.begin(115200);
  gfx->begin();
  pinMode(GFX_BL, OUTPUT);
  digitalWrite(GFX_BL, HIGH);
  drawFace(IDLE);          // 起動時は待機顔
  wifiMulti.addAP("STCN_Wireless2", "REDACTED");
  wifiMulti.addAP("auhikari-a3660f", "REDACTED");  // テザリングも登録（増やしてOK）
  wifiMulti.addAP("obnizAP2", "REDACTED");             // IFLINK EXPO 会場WiFi
  connectWiFi();
}

void loop() {
  static State last = (State)-1;
  static int fails = 0;
  State keep = (last == (State)-1) ? IDLE : last;   // 一時失敗時に維持する顔
  State face = keep;

  if (WiFi.status() != WL_CONNECTED) {
    connectWiFi();
    face = IDLE;
  } else if (driveUrl == "") {
    resolvePC();                 // PC未発見→解決
  } else {
    HTTPClient http;
    http.begin(driveUrl);
    http.setConnectTimeout(1000);
    http.setTimeout(1000);
    int code = http.GET();
    if (code == 200) {
      face = parseFace(http.getString());
      fails = 0;
    } else {
      face = keep;               // 一時失敗は今の顔を維持（チラつき防止）
      if (++fails > 20) { driveUrl = ""; fails = 0; }  // 失敗が続いたらIP再解決
    }
    http.end();
  }

  if (face != last) {            // 変化したときだけ描き直す
    drawFace(face);
    last = face;
  }

  
  delay(150);
}
