"""분석 결과를 내 컴퓨터에서 웹 사이트로 띄운다.

목적
    site/index.html 이 data/map/ 과 results/ 의 CSV 를 읽어 지도·표로 보여 준다.
    브라우저는 보안 때문에 파일(file://)로 연 페이지에서 CSV 를 읽지 못하므로,
    파이썬 표준 라이브러리의 작은 웹 서버로 저장소 폴더를 띄워 http:// 주소로 연다.
    추가 설치가 필요 없다 (pandas 등도 쓰지 않음).

사용법 (저장소 맨 위 폴더에서)
    python src/serve_site.py               # http://localhost:8000/site/ 를 브라우저로 염
    python src/serve_site.py --port 8080   # 다른 포트
    python src/serve_site.py --lan         # 같은 와이파이의 휴대폰·다른 컴퓨터에서도 접속 (내 컴퓨터 IP 주소로)
    종료: 터미널에서 Ctrl + C

보안
    site/, data/map/, results/ 세 폴더만 보여 주고 나머지(.git, 원본 데이터 등)는 404 로 막는다.
    --lan 을 쓰면 같은 네트워크의 누구나 접속할 수 있으므로, 공용 와이파이에서는 쓰지 않는다.
"""
import argparse, os, posixpath, socket, sys, webbrowser
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import unquote, urlparse

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))   # 저장소 맨 위 폴더 (src/ 의 한 칸 위)
ALLOWED = ("/site/", "/data/map/", "/results/")                     # 보여 줄 폴더만


class Handler(SimpleHTTPRequestHandler):
    """허용한 폴더의 파일만 돌려주는 요청 처리기."""

    extensions_map = {**SimpleHTTPRequestHandler.extensions_map,
                      ".csv": "text/csv; charset=utf-8",           # 한글 CSV 가 깨지지 않게 UTF-8 명시
                      ".html": "text/html; charset=utf-8"}

    def allowed(self):
        # "/site/../.git" 같은 주소로 다른 폴더에 접근하지 못하게, 경로를 정리한 뒤 검사
        raw = unquote(urlparse(self.path).path)
        if raw in ("/", "/site"):                                   # 맨 위 주소나 끝에 / 가 없는 주소
            return "redirect"
        path = posixpath.normpath(raw) + ("/" if raw.endswith("/") else "")
        return any(path.startswith(p) for p in ALLOWED)

    def do_GET(self):
        ok = self.allowed()
        if ok == "redirect":                                       # 주소만 치고 들어오면 사이트로 보냄
            self.send_response(302); self.send_header("Location", "/site/"); self.end_headers(); return
        if not ok:
            self.send_error(404, "Not found"); return
        super().do_GET()

    def do_HEAD(self):
        if self.allowed() is not True:
            self.send_error(404, "Not found"); return
        super().do_HEAD()

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")              # 분석을 다시 실행해 CSV 가 바뀌면 새로고침에 바로 반영
        super().end_headers()

    def log_message(self, fmt, *args):                             # 요청마다 찍히는 기록은 생략 (오류만 표시)
        if args and str(args[1])[:1] in "45":
            sys.stderr.write("  [%s] %s\n" % (args[1], args[0]))


def lan_ip():
    """같은 네트워크에서 이 컴퓨터를 가리키는 IP 주소 (실제로 패킷을 보내지는 않음)."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("8.8.8.8", 80))
            return s.getsockname()[0]
    except OSError:
        return None


def main():
    ap = argparse.ArgumentParser(description="분석 결과 사이트를 로컬 웹 서버로 띄웁니다.")
    ap.add_argument("--port", type=int, default=8000, help="포트 번호 (기본 8000)")
    ap.add_argument("--lan", action="store_true", help="같은 네트워크의 다른 기기에서도 접속 허용")
    ap.add_argument("--no-browser", action="store_true", help="브라우저를 자동으로 열지 않음")
    args = ap.parse_args()

    for need in ["site/index.html", "data/map/flows_top.csv", "results/new_route_candidates.csv"]:
        if not os.path.exists(os.path.join(ROOT, need)):
            sys.exit(f"필요한 파일이 없습니다: {need}\n  README 의 실행 방법대로 python run_all.py 를 먼저 실행하세요.")

    host = "0.0.0.0" if args.lan else "127.0.0.1"                 # 127.0.0.1 = 내 컴퓨터에서만 접속 가능
    try:
        server = ThreadingHTTPServer((host, args.port), partial(Handler, directory=ROOT))
    except OSError:
        sys.exit(f"포트 {args.port} 를 이미 쓰고 있습니다. 예: python src/serve_site.py --port 8080")

    url = f"http://localhost:{args.port}/site/"
    print("지하철 동선 분석 사이트를 띄웠습니다.")
    print("  이 컴퓨터에서:", url)
    if args.lan:
        ip = lan_ip()
        print("  같은 와이파이의 다른 기기에서:", f"http://{ip}:{args.port}/site/" if ip else "(IP 주소를 찾지 못함)")
        print("  (Windows 방화벽 창이 뜨면 '개인 네트워크' 허용)")
    print("종료하려면 Ctrl + C")
    if not args.no_browser:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n종료했습니다.")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
