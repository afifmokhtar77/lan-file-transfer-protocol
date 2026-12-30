import hashlib
import json
import multiprocessing
import os
import socket
import time

STORAGE_DIR = "./shared_files"
TCP_PORT = 5001
UDP_PORT = 5000
os.makedirs(STORAGE_DIR, exist_ok=True)


def broadcast_presence():
  """Periodically broadcasts server presence on the LAN using UDP."""
  udp_sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
  udp_sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
  while True:
    message = json.dumps({"server": "ITT440-LAN-FTP", "tcp_port": TCP_PORT})
    udp_sock.sendto(message.encode(), ("<broadcast>", UDP_PORT))
    time.sleep(3)


def sha256_file(filepath):
  h = hashlib.sha256()
  with open(filepath, "rb") as f:
    for chunk in iter(lambda: f.read(4096), b""):
      h.update(chunk)
  return h.hexdigest()

def handle_client(conn, addr):
  print(f"[+] Connected: {addr}")
  try:
    while True:
      header_raw = conn.recv(1024).decode().strip()
      if not header_raw:
        break

      req = json.loads(header_raw)
      cmd = req.get("cmd")

      if cmd == "LIST":
        files = os.listdir(STORAGE_DIR)
        conn.sendall(json.dumps({"files": files}).encode())

      elif cmd == "UPLOAD":
        filename = os.path.basename(req["filename"])
        filesize = req["size"]
        filepath = os.path.join(STORAGE_DIR, filename)

        conn.sendall(b"READY")
        received = 0
        with open(filepath, "wb") as f:
          while received < filesize:
            chunk = conn.recv(min(4096, filesize - received))
            if not chunk:
              break
            f.write(chunk)
            received += len(chunk)

        checksum = sha256_file(filepath)
        conn.sendall(
            json.dumps({"status": "OK", "sha256": checksum}).encode()
        )
        print(f"[↑] Received {filename} from {addr}")


      elif cmd == "DOWNLOAD":
        filename = os.path.basename(req["filename"])
        filepath = os.path.join(STORAGE_DIR, filename)
        if not os.path.exists(filepath):
          conn.sendall(json.dumps({"error": "File not found"}).encode())
          continue

        filesize = os.path.getsize(filepath)
        checksum = sha256_file(filepath)
        conn.sendall(
            json.dumps({"size": filesize, "sha256": checksum}).encode()
        )

        if conn.recv(1024) == b"READY":
          with open(filepath, "rb") as f:
            for chunk in iter(lambda: f.read(4096), b""):
              conn.sendall(chunk)
          print(f"[↓] Sent {filename} to {addr}")

      elif cmd == "QUIT":
        break
  finally:
    conn.close()
    print(f"[-] Disconnected: {addr}")


if __name__ == "__main__":
  # Start UDP discovery broadcaster
  b_proc = multiprocessing.Process(target=broadcast_presence, daemon=True)
  b_proc.start()

  server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
  server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
  server.bind(("0.0.0.0", TCP_PORT))
  server.listen(5)
  print(f"[*] Ubuntu Host listening on TCP:{TCP_PORT} (UDP:{UDP_PORT} broadcast)")

  while True:
    conn, addr = server.accept()
    p = multiprocessing.Process(target=handle_client, args=(conn, addr))
    p.start()
