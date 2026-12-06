from machine import Pin, PWM
import time

# TODO: ピン番号をFreenoveのチュートリアルPDFで確認する
BUZZER_PIN = 17

class Buzzer:
    def __init__(self):
        self.pwm = PWM(Pin(BUZZER_PIN))
        self.pwm.duty_u16(0)

    def intercom(self):
        """ピンポーン（到着・インターホンモード）"""
        self._tone(880, 200)
        time.sleep_ms(50)
        self._tone(660, 400)

    def klaxon(self):
        """クラクション（障害物で緊急停止）"""
        for _ in range(3):
            self._tone(440, 80)
            time.sleep_ms(60)

    def leave(self):
        """プップー（タイムアウトで去るとき）"""
        self._tone(330, 150)
        time.sleep_ms(50)
        self._tone(330, 150)

    def _tone(self, freq, ms):
        self.pwm.freq(freq)
        self.pwm.duty_u16(32768)
        time.sleep_ms(ms)
        self.pwm.duty_u16(0)
