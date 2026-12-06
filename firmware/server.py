import socket
import json

class Server:
    def __init__(self, robot):
        self.robot = robot
        addr = socket.getaddrinfo("0.0.0.0", 80)[0][-1]
        self.sock = socket.socket()
        self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.sock.bind(addr)
        self.sock.listen(2)
        self.sock.setblocking(False)

    def handle(self):
        try:
            conn, _ = self.sock.accept()
        except OSError:
            return
        try:
            conn.settimeout(3)
            raw = self._recv_all(conn)
            if not raw:
                return
            method, path, body = self._parse(raw)
            self._route(conn, method, path, body)
        except Exception as e:
            print("Server error:", e)
        finally:
            conn.close()

    def _recv_all(self, conn):
        data = b""
        while True:
            try:
                chunk = conn.recv(512)
                if not chunk:
                    break
                data += chunk
                if b"\r\n\r\n" in data:
                    header_end = data.index(b"\r\n\r\n") + 4
                    headers    = data[:header_end].decode()
                    body       = data[header_end:]
                    length     = 0
                    for line in headers.split("\r\n"):
                        if line.lower().startswith("content-length:"):
                            length = int(line.split(":")[1].strip())
                    while len(body) < length:
                        body += conn.recv(512)
                    break
            except OSError:
                break
        return data

    def _parse(self, raw):
        try:
            header_part = raw.split(b"\r\n\r\n", 1)
            first_line  = header_part[0].split(b"\r\n")[0].decode()
            method, path, _ = first_line.split(" ")
            body = header_part[1] if len(header_part) > 1 else b""
            return method, path, body
        except Exception:
            return "GET", "/", b""

    def _route(self, conn, method, path, body):
        cors = (
            "Access-Control-Allow-Origin: *\r\n"
            "Access-Control-Allow-Methods: GET, POST, OPTIONS\r\n"
            "Access-Control-Allow-Headers: Content-Type\r\n"
        )

        if method == "OPTIONS":
            self._respond(conn, 200, "text/plain", "", cors)

        elif method == "GET" and path in ("/", "/app.html"):
            try:
                with open("app.html", "r") as f:
                    html = f.read()
                self._respond(conn, 200, "text/html; charset=utf-8", html, cors)
            except OSError:
                self._respond(conn, 404, "text/plain", "app.html not found on Pico W\nUpload web/app.html as app.html")

        elif method == "GET" and path == "/status":
            self._respond(conn, 200, "application/json", json.dumps(self.robot.status()), cors)

        elif method == "POST" and path == "/order":
            try:
                data    = json.loads(body.decode())
                station = data.get("station")
                mode    = data.get("mode", "intercom")
                if not station:
                    self._respond(conn, 400, "application/json", '{"error":"missing station"}', cors)
                    return
                self.robot.add_order(station, mode)
                self._respond(conn, 200, "application/json", '{"ok":true}', cors)
            except Exception as e:
                self._respond(conn, 400, "application/json", f'{{"error":"{e}"}}', cors)

        elif method == "POST" and path == "/arrived":
            # タクトスイッチが押されたときにロボット側から呼ぶ（またはデバッグ用）
            self.robot.on_delivered()
            self._respond(conn, 200, "application/json", '{"ok":true}', cors)

        else:
            self._respond(conn, 404, "text/plain", "Not found")

    def _respond(self, conn, status, content_type, body, extra=""):
        b = body.encode() if isinstance(body, str) else body
        header = (
            f"HTTP/1.1 {status} OK\r\n"
            f"Content-Type: {content_type}\r\n"
            f"Content-Length: {len(b)}\r\n"
            f"{extra}"
            f"Connection: close\r\n\r\n"
        ).encode()
        conn.send(header + b)
