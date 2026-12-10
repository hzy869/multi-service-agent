"""一键启动 SmartVoyage 全部服务（3个MCP + 3个A2A + 1个FastAPI后端）"""
import os
import signal
import socket
import subprocess
import sys
import time

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
PARENT_DIR = os.path.dirname(BASE_DIR)

ENV = os.environ.copy()
ENV["PYTHONPATH"] = f"{BASE_DIR}{os.pathsep}{PARENT_DIR}{os.pathsep}{ENV.get('PYTHONPATH', '')}"
ENV["PYTHONIOENCODING"] = "utf-8"

SERVICES = [
    ("MCP-Ticket", os.path.join(BASE_DIR, "mcp_server", "mcp_ticket_server.py"), 8001),
    ("MCP-Weather", os.path.join(BASE_DIR, "mcp_server", "mcp_weather_server.py"), 8012),
    ("MCP-Trip", os.path.join(BASE_DIR, "mcp_server", "mcp_trip_server.py"), 8003),
    ("A2A-Weather", os.path.join(BASE_DIR, "a2a_server", "weather_server.py"), 5005),
    ("A2A-Ticket", os.path.join(BASE_DIR, "a2a_server", "ticket_server.py"), 5006),
    ("A2A-Trip", os.path.join(BASE_DIR, "a2a_server", "trip_server.py"), 5007),
    ("API-Server", os.path.join(BASE_DIR, "api_server.py"), 8080),
]


def wait_port(port: int, timeout: float = 30.0) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            if s.connect_ex(("127.0.0.1", port)) == 0:
                return True
        time.sleep(0.5)
    return False


def main():
    procs = []
    log_dir = os.path.join(BASE_DIR, "service_logs")
    os.makedirs(log_dir, exist_ok=True)

    try:
        for idx, (name, script, port) in enumerate(SERVICES):
            log_path = os.path.join(log_dir, f"{name}.log")
            log_file = open(log_path, "w", encoding="utf-8")
            print(f"[{idx + 1}/{len(SERVICES)}] Starting {name} on port {port}...", flush=True)
            p = subprocess.Popen(
                [sys.executable, script],
                cwd=BASE_DIR,
                env=ENV,
                stdout=log_file,
                stderr=subprocess.STDOUT,
            )
            procs.append((name, p, log_file))
            if not wait_port(port, timeout=60.0):
                print(f"[ERROR] {name} failed to listen on port {port}. Check {log_path}", flush=True)
                return 1
            print(f"[OK] {name} is listening on port {port}", flush=True)

        print("\nAll SmartVoyage services are running! Open http://127.0.0.1:8080", flush=True)
        while True:
            for name, p, _ in procs:
                if p.poll() is not None:
                    print(f"[WARN] {name} exited with code {p.returncode}", flush=True)
                    return p.returncode or 1
            time.sleep(2)
    except KeyboardInterrupt:
        print("\nStopping all services...", flush=True)
    finally:
        for _, p, log_file in procs:
            if p.poll() is None:
                p.terminate()
            log_file.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
