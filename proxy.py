# proxy.py
import argparse, socket, threading, json
cache = {}

from pydantic_core.core_schema import none_schema

def main():
    ap = argparse.ArgumentParser(description="Transparent TCP proxy (optional)")
    ap.add_argument("--listen-host", default="127.0.0.1")
    ap.add_argument("--listen-port", type=int, default=5554)
    ap.add_argument("--server-host", default="127.0.0.1")
    ap.add_argument("--server-port", type=int, default=5555)
    args = ap.parse_args()

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        s.bind((args.listen_host, args.listen_port))
        s.listen(16)
        print(f"[proxy] {args.listen_host}:{args.listen_port} -> {args.server_host}:{args.server_port}")
        while True:
            c, addr = s.accept()
            threading.Thread(target=handle, args=(c, args.server_host, args.server_port), daemon=True).start()

def handle(client_sock, server_host, server_port):
    with client_sock:
        while True:
            try:
                request = recv_json(client_sock)
            except Exception:
                break

            if request is None:
                break

            print("[proxy] got request", request)

            cache_key = json.dumps(request, sort_keys=True)

            # CACHE HIT
            if cache_key in cache:
                print("[proxy] cache hit")
                send_json(client_sock, cache[cache_key])
                continue

            print("[proxy] cache miss")
            print("[proxy] connecting to server...")

            # TRY contacting the real server
            try:
                server_sock = socket.create_connection((server_host, server_port))
                print("[proxy] connected to server. Sending request...")

                send_json(server_sock, request)

                server_response = recv_json(server_sock)
                print("[proxy] received response from server:", server_response)

                server_sock.close()

            except Exception as e:
                print("[proxy] FAILED to communicate with server:", e)


                if cache_key in cache:
                    print("[proxy] returning cached value (server DOWN)")
                    send_json(client_sock, cache[cache_key])
                    continue

                # no cached value → error
                error_response = {"ok": False, "error": "server unreachable"}
                send_json(client_sock, error_response)
                continue



            # save server response to cache
            cache[cache_key] = server_response

            # return real response to client
            send_json(client_sock, server_response)

def recv_json(sock):
    #reads one json line
    data = b""
    while True:
        chunk = sock.recv(4096)
        if not chunk:
            return None
        data+=chunk
        if b"\n" in chunk:
            break
    try:
        return json.loads(data.decode().strip())
    except Exception:
        return None

def send_json(sock, obj):
    message = json.dumps(obj) + "\n"
    sock.sendall(message.encode())

if __name__ == "__main__":
    main()
