# GomiIoT

人に近づいてゴミを受け取り、分別して反応する「ゴミ箱ロボット」作品。

## 全体構成（サーバー方式）

- **PC（頭脳 / Python）**: カメラ映像を解析（人検出・ゴミ分別）して、各マイコンに指令を送る
- **マイコン4個（C / C++）**:
  | 役割 | ボード | 言語 |
  |---|---|---|
  | カメラ（人／投入口） | XIAO ESP32S3 Sense ×2 | C/C++ |
  | 顔＋タッチ設定UI | 4" スマートディスプレイ (ESP32-S3) | C (LVGL) |
  | 制御（モーター/サーボ/音/センサ） | Freenove ESP32-S3 | C++ (Arduino) |

データの流れ:

```
XIAO×2 ──映像──▶ PC ──┬─ {turn,fwd} ─▶ 制御ESP32 → モーター
                      ├─ state ──────▶ ディスプレイ(顔) / 制御ESP32(音)
                      └─ fire ───────▶ 制御ESP32 → お尻サーボ(保留中)
```

## フォルダ構成

```
GomiIoT/
├── firmware/            マイコン側 (C/C++)
│   ├── control/         制御ESP32: モーター・サーボ・音・センサ   ← いまここ
│   ├── display/         4"ディスプレイ: 顔 + タッチUI (LVGL)      (後で)
│   └── camera/          XIAO: カメラ映像配信                      (後で)
└── pc/                  PC側 (Python): 人検出・分別・サーバー       (後で)
```

## いまの進捗

- [x] 部品選定・購入（ESP32-S3 / XIAO×2 / DRV8833 / DFPlayer+スピーカー / 4"ディスプレイ）
- [x] **開発環境: Arduino IDE(FHS) + ESP32書き込み + Serial 動作確認済み（hello.ino）**
- [x] **firmware/control: モーターを回す（前進/後退/旋回 動作確認済み・ハンダ付けで固定）**
  - ハマり1: DRV8833はラベルが裏面印刷→表から挿すと左右ミラー。VM/STBYの穴ズレで無反応だった
  - ハマり2: ハンダ付け後にブリッジ（隣ピン短絡）で停止→ハンダし直しで復活
  - 方針変更: ハンダ苦手＆接触不良多発のため L298N(ねじ端子)に切替。`firmware/control_l298n/` に用意済み（届いたら配線→書込）。DRV8833×5は温存
- [x] **pc: YOLOv8(yolov8m)で人検出 → {turn,fwd} 算出 → /drive 配信（高精度で動作確認済み）**
  - 小型ゴミ箱=カメラ低い→脚しか映らない問題。対策=カメラ上向き＋YOLO(部分的な体でも検出・移動中もOK)
  - nix opencvはGUI無効→ウィンドウ無しでコンソール表示。ultralytticsはnixpkgsから（pip不要）
  - CPU=i5-1340P(GPU無し)でyolov8m 〜4-6fps。軽くするなら YOLO_MODEL=yolov8s.pt
- [x] **つなぐ: ESP32がWiFiでPCの /drive を読んで {turn,fwd,person} 受信（通信確立）**
  - ハマり: NixOSのfirewallが8765を遮断→ `networking.firewall.allowedTCPPorts = [ 8765 ]` で開放
  - YOLO推論でサーバー応答が遅れ時々タイムアウト→ESP32のHTTPタイムアウトを1000msに延長
- [x] **実走行(L298N): follow_l298n で WiFi受信→モーター駆動＝実機で人を追う追従デモ成功**
- [x] **顔ディスプレイ(ESP32-4848S040): display_face で表情3種(MOVING/THANKS/REJECT)表示成功**
- [x] **顔とロボット連動: PCが face を配信→display_face が人検知でMOVING/いないでWAITING**
- [x] **XIAOカメラ: CameraWebServerでMJPEG配信→pc_serverが読んでYOLO。ロボット自身の目で人検出成功**
  - ハマり: XIAOは内蔵アンテナだと電波弱く接続不可→付属の外部アンテナ(2.4G U.FL)を挿して解決
- [x] **mDNS+WiFiMulti: otto.local自動解決・STCN/テザリング自動接続（IP手打ち不要）**
- [x] **分別: 2台目XIAO(投入口カメラ)→YOLOで判定→/classifyで顔切替（動作確認済み）**
  - 方針「基本は受け取り(THANKS)、明らかな不燃物(ボトル/缶/コップ/スマホ等)か人の時だけ怒る(REJECT)」
  - 理由: YOLO(COCO80種)はティッシュ/紙くず/生ゴミ等の多くが“見えない”(何も検出されない)。
    「燃える物だけ受け取り」だと現実のゴミが殆どNoになるので反転。NONBURNリスト+personだけ拒否
  - ハマり: 片方のXIAOにdisplay_faceを誤って書込み→Arduino_GFXのRGBパネルがPSRAM確保失敗
    (no mem for frame buffer)で起動ループ。正しくCameraWebServer(Board=XIAO_ESP32S3)を焼き直して解決
  - auhikariへ移行: カメラ①=192.168.0.14(前方/追従) ②=192.168.0.15(投入口/分別)。DHCPでIP変動あり
- [x] **投入検知の自動化: 投入口カメラの画像変化で「投入された」を検知→自動で分別（動作確認済み）**
  - 物理センサ(break-beam)は使わず、投入口カメラ②の映像をPCで常時監視しフレーム差分で検知（配線ゼロ）
  - 走行中は背景が流れて誤検知するので停止中だけ検知 / クールダウン4秒で1投入=1判定
  - つまみ: INTAKE_MOTION_TH(感度) / INTAKE_COOLDOWN。手動 curl /classify も併用可
- [x] **カメラmDNS化: gomi-cam-front.local / gomi-cam-intake.local でIP手打ち完全廃止**
  - CameraWebServer.ino に #define CAM_HOST + MDNS.begin。2台は同ファーム→焼く前にCAM_HOSTをfront/intakeに書換
  - PC側は NixOS avahi に nssmdns4=true 追加(dotfiles→rebuild)で \*.local を解決
  - ハマり: nix-shell内のOpenCV(ffmpeg)は \*.local を解決できない(nixのglibcがnss-mdns不可)。
    pingは通るのにpc_serverだけ"Failed to resolve hostname"。→ pc_serverに resolve_url() を追加し
    system の avahi-resolve-host-name でIPに直してからVideoCaptureに渡す(nix-shell内でも効く)
  - ハマり: カメラが開けないと camera_loop が return→pc_server終了→ESP32が「取得失敗」。
    → open_camera() で開けるまで粘る(returnしない)＋読取失敗が続いたら開き直す(IP変化/再起動に強い)
- [x] **統合走行: 制御ESP32(follow_l298n)＋ディスプレイ＋カメラ2台＋PCを全部つないで実機で一連の動作成功**
  - 人を追う→止まる→投入→分別→顔変化 までを電源ONだけで。制御ESP32のSerialはネイティブUSB(303a:1001)
    で繋ぐ場合 USB CDC On Boot=Enabled(CH343=1a86なら Disabled)。挿すポートで設定が逆なので注意
- [x] **ティッシュ分類モデル(カスタム学習): /capture で撮影→yolov8n-cls学習→best.pt組込**
  - 方針「tissue→THANK YOU / それ以外(不明・空・他)→全部NO!」。best.ptが有れば自動で二択、無ければCOCO暫定
  - 撮影= POST /capture/<label> で投入口映像をtrash_dataset/{train,val}/<label>に保存。学習= python train_tissue.py
  - 現状: val精度100%だがtrain/valが連続撮影でほぼ瓜二つ=過学習気味。ライブではほぼ"other"(=NO)に倒れる
  - → 「弾くのもエンタメ(気まぐれなゴミ箱)」として現状維持。本気で効かせるなら色々な条件で撮り直し再学習
- [x] **電源統合(方式確定＋実機動作): 5V系は複数ポートUSBで各マイコンへ、L298Nだけ別給電**
  - マイコン4つ(ディスプレイ/制御/カメラ×2)は各USBポートで5V給電(挿すだけ)。WiFi通信なので相互の配線/共通GND不要
  - 制御ESP32はブレッドボードに挿して固定、GPIO4-7→L298N IN1-4・GND→L298N GND(共通GND)を隣穴からジャンパー
  - L298Nのモーター電源= USB電源取り出し(赤5V→+12V端子, 黒→GND端子)。+12V↔+5Vブリッジで5V運用(12V時は外す)
  - コンデンサは無しでも動いた(モーターが別ポートで制御ESP32と電源分離のため)。リセットするなら足す
  - 必要部品: 5ポート(最低5)USBバッテリー / 1→2 USB分配 or ポート数 / USB電源取り出しモジュール / ブレボ+ジャンパー
  - ハマり: 共通GND(ESP32 GND↔L298N GND)を繋がないとIN信号が効かずモーター無反応。ENA/ENBジャンパーも要
- [ ] 声(DFPlayer) / 筐体 / 電源の本番化(5ポートバッテリー調達) ← 残り
- [保留] お尻排出(サーボ)：一旦ナシにして他を完成させる方針（2026-10-23）

### ハマりメモ（この基板の注意）

- 書き込み/Serial用ポートは **CH343 UART変換(`/dev/ttyACM0`, USB ID 1a86:55d3)** で、ESP32の **UART0(GPIO43/44)** に接続。
- このポートでSerialを見るには **Tools → USB CDC On Boot = `Disabled`**（Enabledだと native USB 側に出て文字化け/無表示）。
- → GPIO43/44 は Serial 用に空けておく。

## pc/ の動かし方

```sh
cd pc
nix-shell          # python + opencv の環境に入る
python pc_server.py
```

- ウィンドウにカメラ映像＋人の緑枠＋ `turn / fwd` が出る（`q`で終了）
- 別端末で `curl http://localhost:8765/drive` → `{"turn":..,"fwd":..,"person":..}` が返る
- 全身が映るよう少し離れて立つと検出しやすい（HOGは全身向け）

## firmware/control の書き込み方（Arduino）

1. Arduino IDE に ESP32 ボードパッケージ（Espressif の「esp32」）を入れる
2. ボード: 「ESP32S3 Dev Module」、ポート: USB-C接続のものを選ぶ
3. `control/control.ino` を開いて書き込み（→）
4. シリアルモニタ 115200bps で動作ログが見える
