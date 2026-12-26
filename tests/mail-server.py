#!/usr/bin/env python3
"""Minimal SMTP server for tests: 465 with TLS, 587 with STARTTLS, 25 without TLS."""
import base64
import pathlib
import socket
import ssl
import sys
import threading

cert, key, folder = sys.argv[1], sys.argv[2], pathlib.Path(sys.argv[3])
folder.mkdir(exist_ok=True)
context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
context.load_cert_chain(cert, key)
lock = threading.Lock()
count = 0


def note(name, line):
    with lock, open(folder / name, "a") as file:
        file.write(line + "\n")


def session(connection, mode):
    global count
    encrypted = mode == "tls"
    if encrypted:
        connection = context.wrap_socket(connection, server_side=True)
    stream = connection.makefile("rwb")
    recipients = []

    def reply(text):
        stream.write(text.encode() + b"\r\n")
        stream.flush()

    reply("220 test")
    while True:
        line = stream.readline().decode().strip()
        if not line:
            return
        if not encrypted:
            note("plain-commands", line)
        command = line.split()[0].upper()
        if command == "EHLO":
            if encrypted:
                reply("250-test\r\n250 AUTH PLAIN")
            else:
                reply("250-test\r\n250 STARTTLS" if mode == "starttls" else "250-test\r\n250 AUTH PLAIN")
        elif command == "STARTTLS" and mode == "starttls":
            reply("220 go")
            connection = context.wrap_socket(connection, server_side=True)
            stream = connection.makefile("rwb")
            encrypted = True
        elif command == "AUTH":
            parts = line.split()
            if len(parts) < 3:
                reply("334 ")
                parts.append(stream.readline().decode().strip())
            _, user, password = base64.b64decode(parts[2]).decode().split("\0")
            note("auth", f"login {user} {password}")
            reply("235 ok")
        elif command == "RCPT":
            recipients.append(line.split("<")[1].split(">")[0])
            reply("250 ok")
        elif command == "DATA":
            reply("354 go")
            data = b""
            while not data.endswith(b"\r\n.\r\n"):
                data += stream.readline()
            note("auth", "rcpt " + " ".join(recipients))
            with lock:
                count += 1
                (folder / f"mail-{count}").write_bytes(data[:-3])
            reply("250 ok")
        elif command == "QUIT":
            reply("221 bye")
            return
        else:
            reply("250 ok" if command == "MAIL" else "502 no")


def guarded(connection, mode):
    try:
        session(connection, mode)
    except (OSError, ssl.SSLError):
        pass
    finally:
        connection.close()


def listen(port, mode):
    server = socket.create_server(("127.0.0.1", port))
    while True:
        connection, _ = server.accept()
        threading.Thread(target=guarded, args=(connection, mode), daemon=True).start()


threads = [threading.Thread(target=listen, args=args) for args in ((465, "tls"), (587, "starttls"), (25, "plain"))]
for thread in threads:
    thread.start()
(folder / "ready").touch()
