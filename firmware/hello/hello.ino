/*
 * GomiIoT - 環境確認用の極小スケッチ
 * これが書き込めてSerialに出れば「Arduino環境＋ESP32書き込み」が完成。
 *
 * 大事: Tools メニューで
 *   Board = "ESP32S3 Dev Module"
 *   USB CDC On Boot = "Enabled"   ← これをONにしないとUSB-C経由のSerialが出ない
 */
void setup() {
  Serial.begin(115200);
}

void loop() {
  Serial.println("GomiIoT: ESP32-S3 hello! toolchain OK");
  delay(1000);
}
