import network
import time
from server import Server
from robot import Robot

# WiFi AP 設定
SSID     = "UberDustBox"
PASSWORD = "dustbox123"

ap = network.WLAN(network.AP_IF)
ap.config(ssid=SSID, password=PASSWORD, security=4)
ap.active(True)

while not ap.active():
    time.sleep(0.1)

print("AP起動:", ap.ifconfig()[0])
print("SSID:", SSID, "/ PASS:", PASSWORD)

robot  = Robot()
server = Server(robot)

print("サーバー起動 → http://192.168.4.1/")

while True:
    server.handle()   # HTTPリクエストを1件処理（ノンブロッキング）
    robot.update()    # ロボット状態を更新
    time.sleep_ms(10)
