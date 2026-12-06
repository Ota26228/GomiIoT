import time
from buzzer import Buzzer

# ── 状態定数 ─────────────────────────────────
PATROLLING = "patrolling"   # ライントレース巡回中
MOVING     = "moving"       # 指定駅へ移動中
WAITING    = "waiting"      # 駅で待機中

# 誰も来なかったときのタイムアウト（秒）
WAIT_TIMEOUT = 15

class Robot:
    def __init__(self):
        self.state           = PATROLLING
        self.current_station = None
        self.queue           = []        # [{"station":"A","mode":"intercom"}, ...]
        self._target         = None
        self._wait_start     = None
        self.buzzer          = Buzzer()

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
        print("受け取り完了")
        self._next()

    # ── 状態更新（メインループから10msごとに呼ぶ） ───

    def update(self):
        if self.state == PATROLLING:
            self._do_patrol()

        elif self.state == MOVING:
            if self._arrived():
                self._on_arrive()

        elif self.state == WAITING:
            if self._wait_timed_out():
                print("タイムアウト: 誰も来なかった")
                self.buzzer.leave()
                self._next()

    # ── 内部遷移 ──────────────────────────────

    def _dequeue(self):
        if not self.queue:
            self.state = PATROLLING
            return
        self._target         = self.queue.pop(0)
        self.current_station = self._target["station"]
        self.state           = MOVING
        print(f"出発: 駅{self.current_station}へ")
        self._start_moving()

    def _on_arrive(self):
        self.state       = WAITING
        self._wait_start = time.time()
        mode = self._target["mode"]
        print(f"到着: 駅{self.current_station} ({mode})")
        self._stop()
        if mode == "intercom":
            self.buzzer.intercom()

    def _next(self):
        if self.queue:
            self._dequeue()
        else:
            self.state = PATROLLING
            self._start_patrol()

    def _wait_timed_out(self):
        return time.time() - self._wait_start > WAIT_TIMEOUT

    # ── ハードウェア操作（TODO: ピン番号をチュートリアルPDFで確認して実装） ──

    def _start_moving(self):
        # TODO: モーター前進 + ラインセンサ監視開始
        pass

    def _stop(self):
        # TODO: モーター停止
        pass

    def _start_patrol(self):
        # TODO: 通常速度でライントレース再開
        pass

    def _do_patrol(self):
        # TODO: ライントレースのPWM制御
        # TODO: 超音波センサで障害物検知 → 緊急停止 + buzzer.klaxon()
        pass

    def _arrived(self):
        # TODO: ラインセンサが全部黒(交差点)を検知したら True を返す
        # TODO: 目的駅かどうかの確認（駅カウント or マーカー識別）
        return False
