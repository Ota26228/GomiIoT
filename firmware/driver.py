from machine import Pin, PWM, time_pulse_us
import time
import neopixel

# ── ピン定義 ─────────────────────────────────
# モーター（DRV8837: IN1=1,IN2=0→前進 / IN1=0,IN2=1→後退）
M1_IN1, M1_IN2 = 18, 19   # 右前
M2_IN1, M2_IN2 = 20, 21   # 右後
M3_IN1, M3_IN2 = 6,  7    # 左前
M4_IN1, M4_IN2 = 8,  9    # 左後

# ラインセンサ（黒検知=1、白=0 ※実機で要確認）
TRACK1, TRACK2, TRACK3 = 10, 11, 12

# 超音波センサ
TRIG, ECHO = 4, 5

# WS2812 RGB LED
LED_PIN   = 17
LED_COUNT = 4   # 個数はキットで要確認

# ── モーター ─────────────────────────────────
class Motor:
    def __init__(self, pin_in1, pin_in2):
        self.in1 = PWM(Pin(pin_in1))
        self.in2 = PWM(Pin(pin_in2))
        self.in1.freq(20000)
        self.in2.freq(20000)
        self.stop()

    def forward(self, speed=65535):
        self.in1.duty_u16(speed)
        self.in2.duty_u16(0)

    def reverse(self, speed=65535):
        self.in1.duty_u16(0)
        self.in2.duty_u16(speed)

    def stop(self):
        self.in1.duty_u16(0)
        self.in2.duty_u16(0)

class Drive:
    """メカナムホイール4WD"""
    SPEED_NORMAL = 40000
    SPEED_FAST   = 60000

    def __init__(self):
        self.m1 = Motor(M1_IN1, M1_IN2)  # 右前
        self.m2 = Motor(M2_IN1, M2_IN2)  # 右後
        self.m3 = Motor(M3_IN1, M3_IN2)  # 左前
        self.m4 = Motor(M4_IN1, M4_IN2)  # 左後

    def forward(self, speed=None):
        s = speed or self.SPEED_NORMAL
        self.m1.forward(s); self.m2.forward(s)
        self.m3.forward(s); self.m4.forward(s)

    def turn_left(self, speed=None):
        s = speed or self.SPEED_NORMAL
        self.m1.forward(s); self.m2.forward(s)
        self.m3.reverse(s); self.m4.reverse(s)

    def turn_right(self, speed=None):
        s = speed or self.SPEED_NORMAL
        self.m1.reverse(s); self.m2.reverse(s)
        self.m3.forward(s); self.m4.forward(s)

    def stop(self):
        self.m1.stop(); self.m2.stop()
        self.m3.stop(); self.m4.stop()

# ── ラインセンサ ──────────────────────────────
class LineSensor:
    def __init__(self):
        self.t1 = Pin(TRACK1, Pin.IN)
        self.t2 = Pin(TRACK2, Pin.IN)
        self.t3 = Pin(TRACK3, Pin.IN)

    def read(self):
        """(左, 中, 右) の3値を返す。黒=1、白=0"""
        return self.t1.value(), self.t2.value(), self.t3.value()

    def all_black(self):
        """全センサが黒 → 交差点（駅）"""
        return all(v == 1 for v in self.read())

    def on_line(self):
        """いずれかのセンサが黒ならライン上"""
        return any(v == 1 for v in self.read())

# ── 超音波センサ ──────────────────────────────
class Ultrasonic:
    OBSTACLE_CM = 20  # この距離以下で緊急停止

    def __init__(self):
        self.trig = Pin(TRIG, Pin.OUT)
        self.echo = Pin(ECHO, Pin.IN, Pin.PULL_DOWN)

    def distance_cm(self):
        self.trig.low()
        time.sleep_us(2)
        self.trig.high()
        time.sleep_us(10)
        self.trig.low()
        time.sleep_us(200)  # TRIGの漏れが落ち着くまで待つ
        duration = time_pulse_us(self.echo, 1, 30000)
        if duration < 0:
            return 999  # タイムアウト=障害物なし扱い
        if duration < 150:
            return 999  # 2.5cm以下は誤検知として無視
        return duration * 0.0343 / 2

    def obstacle(self):
        return self.distance_cm() < self.OBSTACLE_CM

# ── RGB LED（WS2812）────────────────────────
class StatusLED:
    # 状態カラー (R, G, B)
    COLOR_PATROL   = (0,   80,  80)   # シアン: 巡回中
    COLOR_MOVING   = (0,   200, 0)    # 緑: 移動中
    COLOR_WAITING  = (0,   0,   200)  # 青: 待機中
    COLOR_OBSTACLE = (200, 50,  0)    # オレンジ: 障害物停止
    COLOR_OFF      = (0,   0,   0)

    def __init__(self):
        self.np = neopixel.NeoPixel(Pin(LED_PIN), LED_COUNT)
        self.set(self.COLOR_OFF)

    def set(self, color):
        for i in range(LED_COUNT):
            self.np[i] = color
        self.np.write()

    def patrolling(self): self.set(self.COLOR_PATROL)
    def moving(self):     self.set(self.COLOR_MOVING)
    def waiting(self):    self.set(self.COLOR_WAITING)
    def obstacle(self):   self.set(self.COLOR_OBSTACLE)
    def off(self):        self.set(self.COLOR_OFF)
