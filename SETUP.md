# GomiIoT セットアップ手順（チーム向け）

ロボット本体＝ESP32マイコン4つ（カメラ2・顔ディスプレイ・制御）＋ PC（頭脳）。
PCで `pc_server.py` を動かすと、ロボットがWiFi越しに繋がって動く。

---

## 1. コードを取得

```sh
git clone https://github.com/Ota26228/GomiIoT.git
cd GomiIoT
```

---

## 2. PC側サーバーを動かす

### Windows / Mac / 普通のLinux（pip）

```sh
cd pc
python -m venv venv
# Windows:
venv\Scripts\activate
# Mac/Linux:
source venv/bin/activate

pip install -r requirements.txt
python pc_server.py
```
- 初回は YOLOモデル(yolov8n.pt)を自動ダウンロードする（要ネット）
- `[ok] 前方カメラ 接続` と `[ok] 投入口カメラ 接続` が両方出れば成功

### NixOS（nix-shell）

```sh
cd pc
nix-shell
python pc_server.py
```

---

## 3. ⚠️ 重要：どのPCで動かすか（otto.local 問題）

ロボットのESP32（制御・ディスプレイ）は **「otto」という名前のPC** を mDNS で探す設定（`PC_HOST = "otto"`）。
→ **サーバーは otto（開発用NixOSマシン）で動かすのが基本**。

別のPC（Windowsノート等）でサーバーを動かすと、ロボットがPCを見つけられない。その場合の対処は後述の「別PCで動かしたい場合」を参照。

### カメラのIPは自動（mDNS）
カメラは `gomi-cam-front.local` / `gomi-cam-intake.local` で自動解決されるのでIP設定は不要。
（Windows/Mmacは標準で.localを引ける。Linux/nix-shellは avahi-resolve を使う＝pc_serverが自動でやる）

---

## 4. 使い方

1. **ロボットの電源を入れる**（カメラ2台・ディスプレイ・制御ESP32、全部）
2. **PCで `python pc_server.py`** を起動
3. 数秒で各マイコンがWiFi＆PCに自動接続 → 人を追う・ゴミを分別・顔が変わる

テスト用コマンド（別端末）:
```sh
curl -X POST http://localhost:8765/classify     # 分別を手動トリガ
curl -X POST http://localhost:8765/face/THANKS   # 顔を数秒だけTHANKSに
```

---

## 5. ファーム（ESP32）を書き込む（必要な時だけ）

Arduino IDE 2.x を使用。ボード/ライブラリ設定は各 `.ino` 先頭コメント参照。要点:

| マイコン | スケッチ | Board | Flash | USB CDC On Boot |
|---|---|---|---|---|
| 前方/投入口カメラ | `firmware/camera/CameraWebServer` | XIAO_ESP32S3 | - | - |
| 顔ディスプレイ | `firmware/display_face` | ESP32S3 Dev Module | 16MB | - |
| 制御(モーター/音) | `firmware/follow_l298n` | ESP32S3 Dev Module | 8MB | ネイティブUSB=Enabled / CH343=Disabled |

- **カメラは2台とも同じファーム** → 焼く前に `#define CAM_HOST` を front/intake に書き換える
- NixOSは `firmware/arduino-fhs.nix` のFHS版IDEを使う（素のIDEだとESP32ツールチェーンが動かない）
- WiFi認証情報は各 `.ino` に直書き（STCN / auhikari）。ネットワークが変わったら `wifiMulti.addAP(...)` を追加

---

## 6. 分別モデルの再学習（配置を変えた時など）

```sh
cd pc
# 投入口カメラの前に物を置いて撮影（pc_server起動中に別端末で）
for i in $(seq 30); do curl -s -X POST http://localhost:8765/capture/tissue; sleep 0.4; done   # ティッシュ
for i in $(seq 30); do curl -s -X POST http://localhost:8765/capture/other;  sleep 0.4; done   # 空/手/缶など
# 学習（tissue_model.pt が更新される）
python train_tissue.py
# pc_server 再起動で反映
```
コツ: 撮影中はこまめに動かす（連写で同じ画像ばかりだと過学習する）。otherには「ティッシュ以外の色々」を入れる。

---

## 別PCで動かしたい場合（otto以外をサーバーにする）

ESP32は `otto.local` を探すので、そのままでは別PCを見つけられない。選択肢:

- **A（簡単）**: サーバーは常に otto で動かす。他メンバーはコードをGitHubで共有・編集し、実行は otto（物理 or SSH）で行う
- **B（各自のPCをサーバーに）**: ESP32の `PC_HOST` を書き換えて焼き直す＋そのPCが `<PC_HOST>.local` を広告する必要あり（WindowsはBonjour等が必要）。手間が大きい

→ 迷ったら A。チーム作業＝コードはGitHubで共有、ロボット実行はotto、が現実的。
