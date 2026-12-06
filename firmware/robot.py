import time
from buzzer import Buzzer
from driver import Drive, LineSensor, Ultrasonic, StatusLED

# ── 状態定数 ─────────────────────────────────
PATROLLING = "patrolling"
MOVING     = "moving"
WAITING    = "waiting"

WAIT_TIMEOUT  = 15   # 誰も来ない場合のタイムアウト（秒）
STATION_BRAKE = 500  # 駅検知後にブレーキをかける時間（ms）

class Robot:
    def __init__(self):
        self.state           = PATROLLING
        self.current_station = None
        self.queue           = []
        self._target         = None
        self._wait_start     = None
        self._station_count  = 0   # 通過した交差点の数

        self.buzzer    = Buzzer()
        self.drive     = Drive()
        self.line      = LineSensor()
        self.sonic     = Ultrasonic()
        self.led       = StatusLED()

        self.led.patrolling()

    # ── 外部API ───────────────────────────────

    def status(self):
        return {
            "state":   self.state,
            "current": self.current_station,
            "queue":   self.queue,
        }

    def add_order(self, station, mode="intercom"):
        self.queue.append({"station": station, "mode": mode})
        print(f"注文追加: 駅{station} ({mode})  キュー={len(self.queue)}件")
        if self.state == PATROLLING:
            self._dequeue()

    def on_delivered(self):
        """タクトスイッチが押されたら呼ぶ"""
        if self.state != WAITING:
            return
        print("受け取り完了")
        self._next()

    # ── 状態更新（メインループから10msごとに呼ぶ） ───

    def update(self):
        if self.state == PATROLLING:
            self._do_patrol()

        elif self.state == MOVING:
            if self._check_obstacle():
                return
            self._do_line_follow()
            if self._arrived():
                self._on_arrive()

        elif self.state == WAITING:
            if time.time() - self._wait_start > WAIT_TIMEOUT:
                print("タイムアウト: 誰も来なかった")
                self.buzzer.leave()
                self._next()

    # ── ライントレース ────────────────────────

    def _do_line_follow(self):
        left, center, right = self.line.read()

        if center:                          # ライン中央
            self.drive.forward()
        elif left and not right:            # 左にずれ → 左旋回
            self.drive.turn_left()
        elif right and not left:            # 右にずれ → 右旋回
            self.drive.turn_right()
        elif not any([left, center, right]):
            self.drive.forward()            # ライン見失い → 直進継続

    def _do_patrol(self):
        if self._check_obstacle():
            return
        self._do_line_follow()

    # ── 障害物検知 ────────────────────────────

    def _check_obstacle(self):
        if self.sonic.obstacle():
            self.drive.stop()
            self.led.obstacle()
            self.buzzer.klaxon()
            # 障害物がなくなるまで待機
            while self.sonic.obstacle():
                time.sleep_ms(100)
            self.led.moving() if self.state == MOVING else self.led.patrolling()
            return True
        return False

    # ── 駅の到着判定 ──────────────────────────

    def _arrived(self):
        """全センサ黒（交差点）を検知したら True"""
        if self.line.all_black():
            # 目標駅に到達したか確認（駅カウント方式）
            # TODO: 駅ごとのマーカー識別方式に変更も可
            self._station_count += 1
            target_num = ord(self._target["station"]) - ord("A") + 1
            if self._station_count >= target_num:
                return True
            # 通過駅 → 減速せず通過
            time.sleep_ms(200)
        return False

    # ── 内部遷移 ──────────────────────────────

    def _dequeue(self):
        if not self.queue:
            self.state = PATROLLING
            self.led.patrolling()
            return
        self._target         = self.queue.pop(0)
        self.current_station = self._target["station"]
        self._station_count  = 0
        self.state           = MOVING
        self.led.moving()
        self.drive.forward(Drive.SPEED_FAST)
        print(f"出発: 駅{self.current_station}へ")

    def _on_arrive(self):
        self.drive.stop()
        time.sleep_ms(STATION_BRAKE)
        self.state       = WAITING
        self._wait_start = time.time()
        self.led.waiting()
        mode = self._target["mode"]
        print(f"到着: 駅{self.current_station} ({mode})")
        if mode == "intercom":
            self.buzzer.intercom()

    def _next(self):
        if self.queue:
            self._dequeue()
        else:
            self.state = PATROLLING
            self.led.patrolling()
            self.drive.forward()
