"""
FairShare TCP server.

Protocol: a request is one line of text. A response is one or more lines
followed by an empty line.
"""
import os
import socket
import threading
import uuid

from .logic import FairShareLogic

MAX_LINE = 1024
COMMANDS = {"REGISTER", "LOGIN", "LOGOUT", "WHOAMI", "USERS",
            "EXPENSE", "STATUS", "HELP"}


class FairShareServer:
    def __init__(self, host="127.0.0.1", port=12345, logic=None):
        self.host = host
        self.port = port
        self.logic = logic or FairShareLogic()
        self.server_socket = None
        self.running = False

    # =============================
    # CLIENT HANDLER
    # =============================
    def handle_client(self, conn, addr):
        print(f"Client connected from {addr}")
        session_id = None

        try:
            with conn.makefile("rb") as reader:
                while True:
                    line = reader.readline(MAX_LINE + 1)
                    if not line:
                        break
                    if len(line) > MAX_LINE:
                        conn.sendall(b"ERROR Command too long\n\n")
                        break

                    command = line.decode(errors="replace").strip()

                    # Log the command name only: arguments may hold passwords
                    name = command.split()[0].upper() if command else ""
                    print(f"{addr} -> {name if name in COMMANDS else 'UNKNOWN'}")

                    response, session_id = self.process_command(command, session_id)
                    conn.sendall((response.strip() + "\n\n").encode())

        except Exception as e:
            print(f"Error with client {addr}: {e}")

        finally:
            if session_id:
                self.logic.destroy_session(session_id)
            conn.close()
            print(f"Client {addr} disconnected")

    # =============================
    # COMMAND PROCESSOR
    # =============================
    def process_command(self, command, session_id):
        parts = command.split()
        if not parts:
            return "ERROR: Empty command", session_id

        cmd = parts[0].upper()

        try:
            # ========= REGISTER =========
            if cmd == "REGISTER":
                if len(parts) != 3:
                    return "ERROR Usage: REGISTER <username> <password>", session_id

                success, msg = self.logic.register_user(parts[1], parts[2])
                return (msg if success else f"ERROR {msg}"), session_id

            # ========= LOGIN =========
            elif cmd == "LOGIN":
                if len(parts) != 3:
                    return "ERROR Usage: LOGIN <username> <password>", session_id

                success, msg = self.logic.authenticate(parts[1], parts[2])
                if not success:
                    return f"ERROR {msg}", session_id

                self.logic.destroy_session(session_id)
                session_id = str(uuid.uuid4())
                self.logic.create_session(parts[1], session_id)
                return f"OK Logged in as {parts[1]}", session_id

            # ========= LOGOUT =========
            elif cmd == "LOGOUT":
                if session_id:
                    self.logic.destroy_session(session_id)
                    return "OK Logged out", None
                return "ERROR Not logged in", session_id

            # ========= WHOAMI =========
            elif cmd == "WHOAMI":
                user = self.logic.get_session_user(session_id)
                if not user:
                    return "ERROR Not logged in", session_id
                return f"Logged in as {user}", session_id

            # ========= USERS =========
            elif cmd == "USERS":
                users = ", ".join(self.logic.get_users())
                return users or "No users registered", session_id

            # ========= EXPENSE =========
            elif cmd == "EXPENSE":
                user = self.logic.get_session_user(session_id)
                if not user:
                    return "ERROR Please login first", session_id

                if len(parts) != 2:
                    return "ERROR Usage: EXPENSE <amount>", session_id

                success, msg = self.logic.add_expense(user, parts[1])
                if success:
                    return msg, session_id
                return f"ERROR {msg}", session_id

            # ========= STATUS =========
            elif cmd == "STATUS":
                return self.logic.get_status(), session_id

            # ========= HELP =========
            elif cmd == "HELP":
                return (
                    "Commands:\n"
                    "REGISTER <user> <pass>\n"
                    "LOGIN <user> <pass>\n"
                    "LOGOUT\n"
                    "WHOAMI\n"
                    "USERS\n"
                    "EXPENSE <amount>\n"
                    "STATUS\n"
                    "HELP"
                ), session_id

            else:
                return f"ERROR Unknown command '{cmd}'", session_id

        except Exception as e:
            print(f"Command failed: {type(e).__name__}: {e}")
            return "ERROR Server could not complete the command", session_id

    # =============================
    # SERVER START
    # =============================
    def bind(self):
        self.server_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        # On Windows SO_REUSEADDR would let a second server share the port
        if os.name != "nt":
            self.server_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)

        self.server_socket.bind((self.host, self.port))
        self.server_socket.listen(5)
        # Wake regularly so that stop() and Ctrl+C are noticed
        self.server_socket.settimeout(0.5)
        self.port = self.server_socket.getsockname()[1]
        self.running = True

    def serve(self):
        while self.running:
            try:
                conn, addr = self.server_socket.accept()
            except socket.timeout:
                continue
            except OSError:
                break  # socket closed by stop()
            conn.settimeout(None)
            threading.Thread(
                target=self.handle_client,
                args=(conn, addr),
                daemon=True
            ).start()

    def start(self):
        self.bind()
        print(f"\nFairShare Server running on {self.host}:{self.port}")
        print("Waiting for client connections...\n")
        self.serve()

    def stop(self):
        self.running = False
        if self.server_socket:
            self.server_socket.close()
        print("Server stopped")


def main():
    server = FairShareServer()
    try:
        server.start()
    except KeyboardInterrupt:
        print("\nShutting down server...")
        server.stop()


if __name__ == "__main__":
    main()
