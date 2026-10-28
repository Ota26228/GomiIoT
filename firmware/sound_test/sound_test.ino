/*
 * GomiIoT - DFPlayer 単体テスト
 *   配線とSDカードが正しいかを確認するためのスケッチ。
 *   起動したら 0001.mp3 → 0002.mp3 → 0003.mp3 を5秒おきに順番に鳴らし続ける。
 *
 * ■ 必要ライブラリ: Library Manager で「DFRobotDFPlayerMini」をインストール
 *
 * ■ 配線（DFPlayer → 制御ESP32 Freenove ESP32-S3）
 *     VCC    -> 5V（VIN/5Vピン。DFPlayerは5V駆動）
 *     GND    -> GND
 *     RX     -> GPIO17（できれば1kΩ抵抗を挟む。無くても鳴ることが多い）
 *     TX     -> GPIO18
 *     SPK_1  -> スピーカー＋
 *     SPK_2  -> スピーカー−   （アンプ内蔵なので直結OK）
 *   ※モーターのGPIO4-7、SerialのGPIO43/44 は避けてある
 *
 * ■ SDカード（FAT32フォーマット, 32GB以下）
 *     SD/
 *     └── mp3/
 *         ├── 0001.mp3   ← 4桁ゼロ埋め。後ろに文字付けてもOK(0001_thanks.mp3)
 *         ├── 0002.mp3
 *         └── 0003.mp3
 */

#include <HardwareSerial.h>
#include <DFRobotDFPlayerMini.h>

HardwareSerial dfSerial(1);          // ESP32のUART1を使う
DFRobotDFPlayerMini player;

const int DF_RX = 18;   // ESP32が受信 ← DFPlayer TX
const int DF_TX = 17;   // ESP32が送信 → DFPlayer RX

void setup() {
  Serial.begin(115200);
  delay(500);
  Serial.println("DFPlayer test start");

  dfSerial.begin(9600, SERIAL_8N1, DF_RX, DF_TX);   // DFPlayerは9600bps固定
  if (!player.begin(dfSerial)) {
    Serial.println("DFPlayer が見つからない！配線とSDカードを確認");
    while (true) delay(1000);
  }
  Serial.println("DFPlayer OK");
  player.volume(25);     // 音量 0〜30
}

void loop() {
  for (int i = 1; i <= 3; i++) {
    Serial.printf("再生: %04d.mp3\n", i);
    player.playMp3Folder(i);   // mp3フォルダの i番(0001.mp3 等)を鳴らす
    delay(5000);
  }
}
