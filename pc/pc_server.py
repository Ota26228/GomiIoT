#!/usr/bin/env python3
"""
GomiIoT PCサーバー（頭脳）ステップ1
  カメラ → 人検出 → 走行コマンド {turn, fwd} を計算 → HTTP GET /drive で配信

いま:  PC内蔵カメラ (CAMERA = 0) で開発。
あと:  XIAO ESP32S3 が届いたら CAMERA を "http://<XIAOのIP>:81/stream" に変えるだけ。

人検出は OpenCV の HOG（追加インストール不要・今の環境でそのまま動く）。
精度を上げたくなったら detect_person() を MediaPipe / YOLO に差し替えればOK。

座標の約束:
  turn  + = 右へ曲がる / - = 左へ曲がる   (人が画面の右にいる → 右旋回)
  fwd   0〜1  (0 = 停止/到着, 大きいほど速く前進)
"""

import cv2
import os
import re
import json
import time
import threading
import subprocess
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler

# ===== 設定（調整はここ）=========================================
CAMERA        = "http://gomi-cam-front.local:81/stream"  # 前方カメラ(追従用) XIAO① mDNSで解決=IP手打ち不要
PROC_WIDTH    = 384      # 検出用に縮小する幅（小さいほど速い）
ARRIVE_SIZE   = 0.45     # 人の枠の高さがフレームのこの割合で「到着」= 前進0（下げる=手前で止まる。突っ込むなら下げる）
TURN_DEADZONE = 0.08     # 中央付近(±8%)はまっすぐ扱い
TURN_GAIN     = 2.0      # 旋回の効き
FWD_GAIN      = 2.0      # 前進の効き
SMOOTH        = 0.25     # 0=生の値 / 1に近いほど滑らか(鈍い)。下げると反応が機敏(ラグ減)
PERSON_HOLD   = 1.0      # 人を見失ってもこの秒数は「いる」扱い（検出漏れで顔がチカチカ/ガタつくの防止）
SEARCH_AFTER  = 2.0      # 人がこの秒数いなくなったら「探索モード」(その場でキョロキョロ回って人を探す)
SHOW_WINDOW   = False    # デバッグ映像を出す（nixのopencvはGUI無効なのでFalse。状況はコンソールに出る）
PORT          = 8765
# --- YOLO（人検出）---
YOLO_MODEL    = "yolov8n.pt"  # ラグ対策で軽量nに変更(mの数倍速い)。精度欲しければ yolov8s.pt / 精度優先なら yolov8m.pt
YOLO_IMGSZ    = 320           # 推論解像度（下げるほど速い。遠く/小さい人は検出しにくくなる。384→320で高速化）
YOLO_CONF     = 0.4           # 検出の信頼度しきい値（上げると誤検出減・見逃え増）
# --- ゴミ分別（投入口カメラ）---
INTAKE_CAMERA    = "http://gomi-cam-intake.local:81/stream"  # 投入口カメラ(分別用) XIAO② mDNSで解決=IP手打ち不要
INTAKE_MOTION_TH = 0.06   # 投入検知: 画面のこの割合が変化したら「投入された」(上げる=鈍感/誤検知減)
INTAKE_COOLDOWN  = 4.0    # 一度判定したら数秒クールダウン（連続誤検知防止。顔の表示3秒より長く）
# --- カスタム分類モデル（ティッシュ検知）---
# 学習(yolo classify train ...)で best.pt ができたらここが自動で使われる。
# 方針: tissue と判定→受け取り(THANKS) / それ以外→拒否(NO!)。モデルが無ければ下のCOCO判定で暫定動作。
CLS_MODEL   = "tissue_model.pt"  # 学習成果物(train_tissue.pyが固定でここに出力)。pcフォルダ基準
TISSUE_CONF = 0.6         # tissueと認める最低確信度（上げる=厳しめ/誤受け取り減）
# ================================================================

# ----- 共有状態（カメラスレッド → HTTP）-----
_lock = threading.Lock()
_drive = {"turn": 0.0, "fwd": 0.0, "person": False, "search": False}

_frame_lock = threading.Lock()
_latest_frame = None   # 前方カメラの最新フレーム

_intake_lock = threading.Lock()
_latest_intake_frame = None   # 投入口カメラの最新フレーム（投入検知＋分別で共有）


def set_drive(d):
    global _drive
    with _lock:
        _drive = d


def get_drive():
    with _lock:
        return dict(_drive)


def clamp(v, lo, hi):
    return max(lo, min(hi, v))


# ===== カメラURLの解決＆オープン ===================================
# nix-shellのglibcはnss-mdnsを引けず、OpenCV(ffmpeg)が *.local を解決できない。
# → systemの avahi-resolve-host-name でIPに直してから渡す（nix-shell内でも効く）。
def resolve_url(url):
    """URL中の <host>.local をIPに置換。.local以外や解決失敗時は元のまま返す。
    OS横断対応:
      Linux(nix-shell含む): avahi-resolve-host-name（nixのglibcはnss-mdns不可なのでこれが要る）
      Windows/Mac:          OS標準のmDNSで socket.getaddrinfo が.localを解決できる
    """
    m = re.match(r"^(https?://)([^/:]+)(.*)$", url)
    if not m or not m.group(2).endswith(".local"):
        return url
    scheme, host, rest = m.groups()

    # ① avahi-resolve-host-name（あれば使う。Linux/nix-shell向け）
    try:
        out = subprocess.run(["avahi-resolve-host-name", "-4", host],
                             capture_output=True, text=True, timeout=5).stdout
        ip = out.split()[-1].strip() if out.split() else ""
        if re.match(r"^\d+\.\d+\.\d+\.\d+$", ip):
            return f"{scheme}{ip}{rest}"
    except FileNotFoundError:
        pass   # avahiが無い環境(Windows/Mac) → ②へ
    except Exception as e:
        print(f"[mDNS] avahi解決エラー: {e}")

    # ② OS標準の名前解決（Windows/Mac はこれで .local を引ける）
    try:
        import socket
        ip = str(socket.getaddrinfo(host, None, socket.AF_INET)[0][4][0])
        if re.match(r"^\d+\.\d+\.\d+\.\d+$", ip):
            return f"{scheme}{ip}{rest}"
    except Exception:
        pass

    print(f"[mDNS] {host} 未解決（カメラの電源/接続を確認）")
    return url


def open_camera(url, name):
    """カメラを開く。.localはIPに解決。開けるまで（＝電源が入るまで）諦めずに再試行。
    ここで return せず粘ることで、カメラが落ちていてもpc_server自体は終了しない。"""
    while True:
        real = resolve_url(url)
        cap = cv2.VideoCapture(real)
        if cap.isOpened():
            cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)   # バッファ最小化=古いフレームを溜めない(ラグ減)
            print(f"[ok] {name} 接続: {real}")
            return cap
        cap.release()
        print(f"[ERR] {name} を開けません: {real} → 2秒後に再試行（カメラの電源/アンテナ確認）")
        time.sleep(2)
# ================================================================


# ===== 顔(表情) =====
# 基本は人検出から決める（person→MOVING / いない→IDLE）。
# 受け取り/排出などのイベントは set_face() で数秒だけ上書き（将来の分別機能から呼ぶ）。
_face_override = None
_face_until = 0.0


def set_face(name, secs=3.0):
    global _face_override, _face_until
    _face_override = name
    _face_until = time.time() + secs


def current_face():
    if _face_override and time.time() < _face_until:
        return _face_override
    return "MOVING" if get_drive()["person"] else "IDLE"


# ===== 人検出（YOLOv8 / ultralytics）==============================
# COCOクラス0 = person。脚だけ・上半身だけ等の部分的な姿でも検出でき、
# ロボットが動いていてもフレーム単位で検出できる（動き検出と違い移動中もOK）。
from ultralytics import YOLO

_model = YOLO(YOLO_MODEL)   # 初回だけモデルを自動ダウンロード（要ネット）

# カスタム分類モデル（ティッシュ検知）。学習後に best.pt があれば読み込む。
_cls_model = None
if os.path.exists(CLS_MODEL):
    _cls_model = YOLO(CLS_MODEL)
    print(f"[分別] カスタム分類モデルを読込: {CLS_MODEL}  クラス={_cls_model.names}")
else:
    print(f"[分別] カスタムモデル未学習（{CLS_MODEL} なし）→ COCO判定で暫定動作")


def detect_person(frame):
    """最も大きく写っている人を返す。
    戻り値: (cx, size, box)  cx/size は 0..1 正規化, box=(x,y,w,h) px / いなければ None
    """
    results = _model(frame, classes=[0], imgsz=YOLO_IMGSZ,
                     conf=YOLO_CONF, verbose=False)
    boxes = results[0].boxes
    if boxes is None or len(boxes) == 0:
        return None
    h_frame, w_frame = frame.shape[:2]
    best = None
    best_h = -1.0
    for xyxy in boxes.xyxy:                 # 検出された各人の枠
        x1, y1, x2, y2 = (float(v) for v in xyxy)
        if (y2 - y1) > best_h:              # 一番背が高い = 一番近い人
            best_h = y2 - y1
            best = (x1, y1, x2, y2)
    if best is None:
        return None
    x1, y1, x2, y2 = best
    cx = ((x1 + x2) / 2) / w_frame
    size = (y2 - y1) / h_frame
    return cx, size, (int(x1), int(y1), int(x2 - x1), int(y2 - y1))
# ================================================================


# ===== ゴミ分別（YOLO物体検出 → 燃える/燃えない対応表）=================
# COCOクラス名で判定。展示で使う品に合わせて増やしてOK（誤判定はエンタメ）。
NONBURN = {"bottle", "cup", "wine glass", "fork", "knife", "spoon", "bowl",
           "cell phone", "remote", "scissors", "mouse", "keyboard", "laptop"}  # 燃えない(資源/不燃)
BURN = {"banana", "apple", "orange", "sandwich", "carrot", "hot dog",
        "pizza", "donut", "cake", "book"}                                      # 燃える(生ゴミ/紙)


def grab_intake_frame():
    """分別用の1フレームを取得。intake_loopが保持する最新フレームを使う。
    INTAKE_CAMERA未設定なら前方カメラの最新フレームで代用(テスト)。"""
    if INTAKE_CAMERA is None:
        with _frame_lock:
            return None if _latest_frame is None else _latest_frame.copy()
    with _intake_lock:
        return None if _latest_intake_frame is None else _latest_intake_frame.copy()


# ===== 学習データ撮影（カスタムモデル用）============================
# 投入口カメラの今の映像をラベル別フォルダに保存していく。
#   例: curl -X POST http://localhost:8765/capture/tissue   ← ティッシュを置いて連打
#       curl -X POST http://localhost:8765/capture/other    ← 缶/ペット/手/空 など
# 5枚に1枚を val/ に回すので、撮り終えたらそのまま学習できる。
CAPTURE_ROOT = "trash_dataset"
_capture_counts = {}


def save_capture(label):
    frame = grab_intake_frame()
    if frame is None:
        print("[撮影] 映像が取れません（投入口カメラを確認）")
        return None
    n = _capture_counts.get(label, 0)
    sub = "val" if n % 5 == 4 else "train"          # 5枚に1枚を検証用に
    d = os.path.join(CAPTURE_ROOT, sub, label)
    os.makedirs(d, exist_ok=True)
    path = os.path.join(d, f"{label}_{n:04d}.jpg")
    cv2.imwrite(path, frame)
    _capture_counts[label] = n + 1
    print(f"[撮影] {path}  （{label} 計{n + 1}枚）")
    return path
# ================================================================


def do_classify():
    """分別を実行して顔をセット。手動(/classify)と自動(投入検知)で共通に使う。
    燃える→THANKS / 不燃・人→REJECT / 不明→顔を触らない(無反応)。"""
    result, name = classify_trash()
    if result == "burnable":
        set_face("THANKS")
    elif result == "non_burnable":
        set_face("REJECT")
    # unknown は set_face しない＝今の顔のまま（無反応）
    return result, name


def intake_loop():
    """投入口カメラを常時監視。画面が急に変化した=ゴミが投入された とみなし自動で分別。
    物理センサ不要。走行中は誤検知しやすいので、停止中だけ検知する。"""
    global _latest_intake_frame
    if INTAKE_CAMERA is None:
        return
    cap = open_camera(INTAKE_CAMERA, "投入口カメラ")   # .local解決＋開けるまで粘る
    prev = None
    last_trigger = 0.0
    fails = 0
    while True:
        ok, frame = cap.read()
        if not ok:
            fails += 1
            if fails > 40:                 # 読めない状態が続いたら開き直す(IP変化/再起動対応)
                cap.release()
                cap = open_camera(INTAKE_CAMERA, "投入口カメラ")
                fails = 0
            time.sleep(0.05)
            continue
        fails = 0
        small = cv2.resize(frame, (320, 240))
        with _intake_lock:
            _latest_intake_frame = small

        gray = cv2.GaussianBlur(cv2.cvtColor(small, cv2.COLOR_BGR2GRAY), (21, 21), 0)
        now = time.time()
        d = get_drive()
        moving = d["fwd"] > 0.1 or abs(d["turn"]) > 0.1 or d.get("search")   # 走行/探索中は検知しない(誤検知防止)

        if prev is not None and not moving and now - last_trigger > INTAKE_COOLDOWN:
            diff = cv2.absdiff(gray, prev)
            _, th = cv2.threshold(diff, 25, 255, cv2.THRESH_BINARY)
            ratio = cv2.countNonZero(th) / th.size
            if ratio > INTAKE_MOTION_TH:
                last_trigger = now
                print(f"[投入検知] 変化率={ratio:.2f} → 分別実行")
                time.sleep(0.4)                 # 物が落ち着くまで少し待つ
                ok2, f2 = False, None
                for _ in range(3):              # 落ち着いた新しいフレームを取り直す
                    ok2, f2 = cap.read()
                if ok2:
                    with _intake_lock:
                        _latest_intake_frame = cv2.resize(f2, (320, 240))
                do_classify()
                prev = None                     # 判定後は差分をリセット
                continue
        prev = gray
        time.sleep(0.05)


def classify_trash():
    """投入物をYOLOで判定。
      burnable     : 燃える物(BURN) → THANK YOU
      non_burnable : 不燃物(NONBURN)・人・それ以外(不明/空) → NO!  ※tissue以外は全部No
      unknown      : 映像が取れない時のみ（顔は変えない）
    ※カスタムモデル(best.pt)があれば tissue→受け取り / それ以外→NO の二択。
      未学習時はCOCO判定で、燃える物だけ受け取り・他は全部No。
    戻り値: (result, name)
    """
    frame = grab_intake_frame()
    if frame is None:
        print("[分別] 映像が取れません（投入口カメラを確認）")
        return ("unknown", "")

    # --- カスタム分類モデルがあればそれで判定（tissue→受け取り / それ以外→NO）---
    if _cls_model is not None:
        r = _cls_model(frame, verbose=False)[0]
        name = _cls_model.names[int(r.probs.top1)]
        conf = float(r.probs.top1conf)
        if name == "tissue" and conf >= TISSUE_CONF:
            print(f"[分別] (model) {name} {conf:.2f} → burnable")
            return ("burnable", name)
        print(f"[分別] (model) {name} {conf:.2f} → non_burnable")
        return ("non_burnable", name)

    # --- モデル未学習時のフォールバック：COCO判定（従来の3分岐）---
    res = _model(frame, imgsz=YOLO_IMGSZ, conf=0.4, verbose=False)
    found = [_model.names[int(b.cls)] for b in res[0].boxes]
    for n in found:                         # 不燃物 or 人 → NO
        if n in NONBURN or n == "person":
            print(f"[分別] 検出={found} → 判定=non_burnable ({n})")
            return ("non_burnable", n)
    for n in found:                         # 燃える物 → THANK YOU
        if n in BURN:
            print(f"[分別] 検出={found} → 判定=burnable ({n})")
            return ("burnable", n)
    name = found[0] if found else ""        # それ以外（不明・空）も → NO
    print(f"[分別] 検出={found or '(なし)'} → 判定=non_burnable ({name or '不明/空'})")
    return ("non_burnable", name)
# ================================================================


def camera_loop():
    global _latest_frame
    cap = open_camera(CAMERA, "前方カメラ")   # .local解決＋開けるまで粘る
    s_turn = s_fwd = 0.0
    last_log = 0.0
    last_seen = 0.0   # 最後に人を検出した時刻（PERSON_HOLD判定用）
    fails = 0
    while True:
        ok, frame = cap.read()
        if not ok:
            fails += 1
            if fails > 40:                 # 読めない状態が続いたら開き直す(IP変化/再起動対応)
                cap.release()
                cap = open_camera(CAMERA, "前方カメラ")
                fails = 0
            time.sleep(0.05)
            continue
        fails = 0

        # 検出用に縮小（速度優先）
        scale = PROC_WIDTH / frame.shape[1]
        small = cv2.resize(frame, (PROC_WIDTH, int(frame.shape[0] * scale)))

        with _frame_lock:           # 分別判定用に最新フレームを保持
            _latest_frame = small

        found = detect_person(small)
        now0 = time.time()
        search = False
        if found:
            cx, size, box = found
            off = cx - 0.5
            turn = 0.0 if abs(off) < TURN_DEADZONE else clamp(off * TURN_GAIN, -1, 1)
            fwd = 0.0 if size >= ARRIVE_SIZE else clamp((ARRIVE_SIZE - size) * FWD_GAIN, 0, 1)
            person = True
            last_seen = now0
        elif now0 - last_seen < PERSON_HOLD:
            # 一瞬の検出漏れ：直前の指令と person=True を保持（顔チカチカ/ガタつき防止）
            turn, fwd = s_turn, s_fwd
            person = True
            box = None
        elif now0 - last_seen > SEARCH_AFTER:
            # 人を見失って一定時間→探索モード（その場でキョロキョロ回って人を探す）
            turn, fwd = 0.0, 0.0   # 回転の実際の動きはESP32側(search中は間欠回転)
            person = False
            search = True
            box = None
        else:
            turn = fwd = 0.0
            person = False
            box = None

        # スムージング（ガタつき防止）
        s_turn = s_turn * SMOOTH + turn * (1 - SMOOTH)
        s_fwd = s_fwd * SMOOTH + fwd * (1 - SMOOTH)
        set_drive({"turn": round(s_turn, 2), "fwd": round(s_fwd, 2),
                   "person": person, "search": search})

        # コンソールに状況を表示（GUI無しでも確認できるように、0.5秒ごと）
        now = time.time()
        if now - last_log > 0.5:
            tag = " [探索中]" if search else ""
            print(f"person={person}  turn={s_turn:+.2f}  fwd={s_fwd:.2f}{tag}")
            last_log = now

        if SHOW_WINDOW:
            try:
                if box is not None:
                    x, y, w, h = box
                    cv2.rectangle(small, (x, y), (x + w, y + h), (0, 255, 0), 2)
                cv2.putText(small, f"turn={s_turn:+.2f} fwd={s_fwd:.2f} person={person}",
                            (8, 22), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (0, 255, 255), 2)
                cv2.imshow("GomiIoT  (q=quit)", small)
                if cv2.waitKey(1) & 0xFF == ord('q'):
                    break
            except cv2.error:
                pass  # このopencvビルドはGUI非対応 → ウィンドウはスキップ

    cap.release()
    cv2.destroyAllWindows()


# ===== HTTP サーバー（マイコンが /drive を GET で読む）==========
class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path.startswith("/drive"):
            d = get_drive()
            d["face"] = current_face()   # 表情も同じエンドポイントで配る
            body = json.dumps(d).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        else:
            self.send_response(404)
            self.end_headers()

    def do_POST(self):
        # /face/THANKS などで表情を数秒出す（テスト用＆将来の分別イベント用）
        #   例: curl -X POST http://localhost:8765/face/THANKS
        if self.path.startswith("/face/"):
            set_face(self.path.rsplit("/", 1)[-1].upper())
            self.send_response(200)
            self.send_header("Access-Control-Allow-Origin", "*")
            self.end_headers()
        elif self.path.startswith("/capture/"):
            # 学習データ撮影: /capture/tissue や /capture/other で今の投入口映像を保存
            label = self.path.rsplit("/", 1)[-1]
            path = save_capture(label)
            body = json.dumps({"saved": path, "count": _capture_counts.get(label, 0)}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        elif self.path.startswith("/classify"):
            # 手動トリガ（投入検知は intake_loop が自動でやる）。基本受け取り・不燃/人だけ拒否
            result, name = do_classify()
            body = json.dumps({"result": result, "object": name}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        else:
            self.send_response(404)
            self.end_headers()

    def log_message(self, format, *args):
        pass  # アクセスログを抑制


def http_server():
    ThreadingHTTPServer(("0.0.0.0", PORT), Handler).serve_forever()


if __name__ == "__main__":
    threading.Thread(target=http_server, daemon=True).start()
    threading.Thread(target=intake_loop, daemon=True).start()   # 投入口カメラ監視（自動分別）
    print(f"[ok] /drive => http://localhost:{PORT}/drive  (別端末で curl して確認可)")
    print(f"[ok] 投入口カメラ={INTAKE_CAMERA} を監視中（投入されたら自動で分別）")
    camera_loop()
