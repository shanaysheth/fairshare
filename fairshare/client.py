import socket
import threading


class FairShareClient:
    def __init__(self):
        self.sock = None
        self.connected = False
        self.lock = threading.Lock()  # one request and response at a time
        self.buffer = b""

    # =========================
    # CONNECTION
    # =========================
    def connect(self, host="127.0.0.1", port=12345):
        """Connect to FairShare server"""
        self.disconnect()
        try:
            self.sock = socket.create_connection((host, port), timeout=5)
            self.connected = True
            return True
        except OSError:
            return False

    def disconnect(self):
        """Disconnect from server"""
        if self.sock:
            try:
                self.sock.close()
            except OSError:
                pass
        self.sock = None
        self.connected = False
        self.buffer = b""

    # =========================
    # SEND COMMAND
    # =========================
    def send_command(self, command):
        """Send command to server and receive response"""
        if "\n" in command or "\r" in command:
            return "ERROR: A command must be a single line"

        with self.lock:
            if not self.connected or not self.sock:
                return "ERROR: Not connected to server"

            try:
                self.sock.sendall((command + "\n").encode())
                return self._read_response()
            except OSError:
                self.disconnect()
                return "ERROR: Connection lost"

    def _read_response(self):
        """Read up to the empty line that ends every response"""
        while b"\n\n" not in self.buffer:
            chunk = self.sock.recv(4096)
            if not chunk:
                raise ConnectionError("server closed the connection")
            self.buffer += chunk
        response, self.buffer = self.buffer.split(b"\n\n", 1)
        return response.decode()

    # =========================
    # HELPER METHODS
    # =========================
    def register(self, username, password):
        return self.send_command(f"REGISTER {username} {password}")

    def login(self, username, password):
        return self.send_command(f"LOGIN {username} {password}")

    def expense(self, amount):
        return self.send_command(f"EXPENSE {amount}")

    def status(self):
        return self.send_command("STATUS")

    def help(self):
        return self.send_command("HELP")
