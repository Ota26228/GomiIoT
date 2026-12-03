# GomiIoT — ライントレースで走る「動くゴミ箱」（Freenove Pico Car版）

床の線をなぞって自動で走り、顔と音で反応する“動くゴミ箱”。
**Freenove メカナムホイールカー（Raspberry Pi Pico用）** を土台に、上に小さいゴミ箱を載せる。
2人で開発（Arduino）。GitHubで共有。

## コンセプト
- **ライントレース**で床の線に沿って自動巡回（WiFi/PC/AI は使わない＝シンプル・確実）
- 人がゴミを入れる／近づくと、**顔（ドットマトリックス）と音**で反応
- 車体の上に小さいゴミ箱を載せる（軽く・重心低く）

## ハードウェア
- **車体キット**：Freenove Mecanum Wheel Car Kit for Raspberry Pi Pico（**Arduino IDE 対応**）
  - 付属：Pico用シールド／4WD（メカナムホイール）／**ライントラッキングモジュール**／**ドットマトリックスモジュール（顔）**／超音波／黒テープ（線用）／サーボ 等
- ★**別途必要（まだ未入手）**：
  - [ ] **Raspberry Pi Pico W**（本体。Wは無線対応でスマホ操作も可。ライントレースだけなら通常Picoでも可だがW推奨）
  - [ ] **バッテリー ×2 ＋ 充電器**（About_Battery.pdf で指定の型を確認。たぶん18650）
  - [ ] （音を出すなら）ブザー or 手持ちの DFPlayer

## 開発環境（Arduino）
- Arduino IDE ＋ **Raspberry Pi Pico 対応コア（arduino-pico）** を入れる
- Freenove 付属のチュートリアル＆サンプルコードを参照（ダウンロード・英語）
- NixOS の人は上の階層の `firmware/arduino-fhs.nix` で Arduino IDE を起動

## 2人の進め方（ゆるくGit運用）
1. 作業前に `git pull`
2. 書いたら `git add .` → `git commit -m "何をしたか"` → `git push`
3. 同じファイルを2人同時に触らない（役割で分担）
※コマンドが不安なら GitHub Desktop（GUI）でもOK

## ロードマップ
- [ ] Pico W・電池・充電器を入手
- [ ] キットを組み立て
- [ ] Arduino IDE ＋ Pico コア（arduino-pico）を導入
- [ ] ライントレースを素で動かす（付属サンプル）
- [ ] 小さいゴミ箱を載せて走れるか確認（重さ・重心）
- [ ] 顔（ドットマトリックス）＋音の反応を実装
- [ ] 線のコース＋ガワ（配線を隠す）

## メモ（経緯）
- mBot → mBot2（Arduino非対応で断念）→ **Freenove Pico Car（Arduino対応）** に決定。
- 旧構成（v1：移動ロボット＋PC＋WiFi）は Git の `v1-final` タグに保存（`git checkout v1-final` で参照可）。
- 検討の経緯・振り返りは `docs/` 参照。
