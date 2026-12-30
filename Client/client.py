import hashlib
import json
import os
import socket

UDP_PORT = 5000


def discover_server():
  print("[*] Listening for Ubuntu server broadcast on LAN...")
  udp_sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
  udp_sock.bind(("", UDP_PORT))
  data, addr = udp_sock.recvfrom(1024)
  info = json.loads(data.decode())
  udp_sock.close()
  print(f"[+] Found {info['server']} at {addr[0]}:{info['tcp_port']}")
  return addr[0], info["tcp_port"]


def sha256_file(filepath):
  h = hashlib.sha256()
  with open(filepath, "rb") as f:
    for chunk in iter(lambda: f.read(4096), b""):
      h.update(chunk)
  return h.hexdigest()


def main():
  server_ip, tcp_port = discover_server()
  sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
  sock.connect((server_ip, tcp_port))

  while True:
    cmd = (
        input("\nCLI [list | upload <file> | download <file> | quit]: ")
        .strip()
        .split()
    )
    if not cmd:
      continue

    action = cmd[0].lower()

    if action == "list":
      sock.sendall(json.dumps({"cmd": "LIST"}).encode())
      res = json.loads(sock.recv(4096).decode())
      print("Files on server:", res.get("files", []))

    elif action == "upload" and len(cmd) == 2:
      filepath = cmd[1]
      if not os.path.exists(filepath):
        print("Local file not found.")
        continue
      filesize = os.path.getsize(filepath)
      sock.sendall(
          json.dumps({
              "cmd": "UPLOAD",
              "filename": os.path.basename(filepath),
              "size": filesize,
          }).encode()
      )
      if sock.recv(1024) == b"READY":
        with open(filepath, "rb") as f:
          for chunk in iter(lambda: f.read(4096), b""):
            sock.sendall(chunk)
        res = json.loads(sock.recv(1024).decode())
        local_hash = sha256_file(filepath)
        print(
            f"Upload complete. Integrity match: {res['sha256'] == local_hash}"
        )

    elif action == "download" and len(cmd) == 2:
      filename = cmd[1]
      sock.sendall(
          json.dumps({"cmd": "DOWNLOAD", "filename": filename}).encode()
      )
      meta = json.loads(sock.recv(1024).decode())
      if "error" in meta:
        print("Error:", meta["error"])
        continue

      sock.sendall(b"READY")
      received = 0
      with open(filename, "wb") as f:
        while received < meta["size"]:
          chunk = sock.recv(min(4096, meta["size"] - received))
          if not chunk:
            break
          f.write(chunk)
          received += len(chunk)

      local_hash = sha256_file(filename)
      print(
          f"Downloaded {filename}. Integrity match:"
          f" {meta['sha256'] == local_hash}"
      )

    elif action == "quit":
      sock.sendall(json.dumps({"cmd": "QUIT"}).encode())
      break

  sock.close()


if __name__ == "__main__":
  main()