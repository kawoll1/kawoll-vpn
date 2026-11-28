"""Check relay recovery with real binaries, loopback UDP and a temporary certificate."""
import socket
import subprocess
import tempfile
import threading
import time
from contextlib import ExitStack
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]


def start(stack, args):
    process = subprocess.Popen(args)

    def stop():
        if process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=3)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()

    stack.callback(stop)
    return process


def bind(stack):
    sock = stack.enter_context(socket.socket(socket.AF_INET, socket.SOCK_DGRAM))
    sock.bind(("127.0.0.1", 0))
    return sock


def address(sock):
    return "127.0.0.1:" + str(sock.getsockname()[1])


def wait_echo(sock, dst, payload, process, timeout):
    start_time = time.monotonic()
    sock.settimeout(0.25)
    while time.monotonic() - start_time < timeout:
        if process.poll() is not None:
            raise RuntimeError(f"client exited: {process.returncode}")
        sock.sendto(payload, dst)
        try:
            if sock.recv(65536) == payload:
                return time.monotonic() - start_time
        except (TimeoutError, ConnectionRefusedError):
            pass
    raise TimeoutError(f"no echo for {timeout}s")


def main():
    with ExitStack() as stack:
        temp = Path(stack.enter_context(tempfile.TemporaryDirectory()))
        cert, key = temp / "cert.pem", temp / "key.pem"
        subprocess.run(["openssl", "req", "-x509", "-newkey", "ed25519", "-nodes",
                        "-subj", "/CN=localhost", "-addext", "subjectAltName=DNS:localhost",
                        "-days", "1", "-keyout", key, "-out", cert], check=True)
        client, server = (temp / name for name in ("quic-relay-client", "quic-relay-server"))
        for binary in (client, server):
            subprocess.run(["go", "build", "-o", binary, "./cmd/" + binary.name], cwd=ROOT, check=True)
        path_file = temp / "path"
        path_file.write_text("/loopback-test\n")
        echo = bind(stack)
        echo.settimeout(0.2)
        stop_echo = threading.Event()

        def respond():
            while not stop_echo.is_set():
                try:
                    data, peer = echo.recvfrom(65536)
                except TimeoutError:
                    continue
                echo.sendto(data, peer)

        worker = threading.Thread(target=respond, daemon=True)
        worker.start()

        def stop_worker():
            stop_echo.set()
            worker.join()

        stack.callback(stop_worker)
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as reserve_server, socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as reserve_client:
            for sock in (reserve_server, reserve_client):
                sock.bind(("127.0.0.1", 0))
            server_addr, client_addr = address(reserve_server), address(reserve_client)
            client_peer = reserve_client.getsockname()
        server_args = [server, "-listen", server_addr, "-awg", address(echo),
                       "-cert", cert, "-key", key, "-path-file", path_file]
        s = start(stack, server_args)
        c = start(stack, [client, "-server", server_addr, "-server-name", "localhost",
                          "-ca", cert, "-path", "/loopback-test", "-listen", client_addr])
        probe = bind(stack)
        print(f"baseline echo: {wait_echo(probe, client_peer, b'before', c, 12):.2f}s", flush=True)
        # SIGTERM triggers quic-go's graceful shutdown with a bounded deadline.
        s.terminate()
        s.wait(timeout=10)
        try:
            wait_echo(probe, client_peer, b'during', c, 2)
        except TimeoutError:
            print("outage confirmed", flush=True)
        else:
            raise RuntimeError("traffic unexpectedly passed with the server stopped")
        start(stack, server_args)
        seconds = wait_echo(probe, client_peer, b'after', c, 100)
        print(f"echo restored in {seconds:.2f}s after server restart; same client PID {c.pid}", flush=True)


if __name__ == "__main__":
    main()
