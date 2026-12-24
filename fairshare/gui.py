import tkinter as tk
from concurrent.futures import ThreadPoolExecutor
from tkinter import messagebox, scrolledtext, simpledialog

from .client import FairShareClient


def mask_password(command):
    """Hide the password when echoing a typed REGISTER or LOGIN command"""
    parts = command.split()
    if len(parts) > 2 and parts[0].upper() in ("REGISTER", "LOGIN"):
        return f"{parts[0]} {parts[1]} ****"
    return command


class CredentialsDialog(simpledialog.Dialog):
    """Ask for a username and password in one window"""

    def body(self, master):
        tk.Label(master, text="Username:").grid(row=0, column=0, sticky='e', pady=2)
        self.name = tk.Entry(master)
        self.name.grid(row=0, column=1, padx=5, pady=2)

        tk.Label(master, text="Password:").grid(row=1, column=0, sticky='e', pady=2)
        self.password = tk.Entry(master, show="*")
        self.password.grid(row=1, column=1, padx=5, pady=2)
        return self.name  # gets the keyboard focus

    def validate(self):
        for field in (self.name, self.password):
            if not field.get():
                field.focus_set()
                return False
        return True

    def apply(self):
        self.result = (self.name.get().strip(), self.password.get())


class FairShareGUI:
    def __init__(self, root):
        self.root = root
        self.root.title("FairShare - Expense Sharing System")
        self.root.geometry("600x500")

        self.client = FairShareClient()
        # A single worker keeps network calls off the UI thread and in order
        self.worker = ThreadPoolExecutor(max_workers=1)

        self.setup_ui()

    # =========================
    # UI SETUP
    # =========================
    def setup_ui(self):

        conn = tk.Frame(self.root)
        conn.pack(fill='x', padx=10, pady=5)

        tk.Label(conn, text="Server:").pack(side='left')
        self.host = tk.Entry(conn, width=15)
        self.host.insert(0, "127.0.0.1")
        self.host.pack(side='left', padx=5)

        tk.Label(conn, text="Port:").pack(side='left')
        self.port = tk.Entry(conn, width=8)
        self.port.insert(0, "12345")
        self.port.pack(side='left', padx=5)

        self.connect_btn = tk.Button(conn, text="Connect", command=self.toggle_connection)
        self.connect_btn.pack(side='left', padx=5)

        self.status_label = tk.Label(conn, text="Disconnected", fg="red")
        self.status_label.pack(side='left', padx=10)

        cmd_frame = tk.Frame(self.root)
        cmd_frame.pack(fill='x', padx=10, pady=5)

        tk.Label(cmd_frame, text="Command:").pack(side='left')
        self.command = tk.Entry(cmd_frame)
        self.command.pack(side='left', fill='x', expand=True, padx=5)
        self.command.bind('<Return>', lambda e: self.send_command())

        tk.Button(cmd_frame, text="Send", command=self.send_command).pack(side='left')

        actions = tk.Frame(self.root)
        actions.pack(fill='x', padx=10, pady=5)

        tk.Button(actions, text="Login", command=self.login_dialog).pack(side='left', padx=2)
        tk.Button(actions, text="Register", command=self.register_dialog).pack(side='left', padx=2)
        tk.Button(actions, text="Add Expense", command=self.expense_dialog).pack(side='left', padx=2)
        tk.Button(actions, text="Status", command=self.show_status).pack(side='left', padx=2)
        tk.Button(actions, text="Clear", command=self.clear_output).pack(side='left', padx=2)

        tk.Label(self.root, text="Output:").pack(anchor='w', padx=10)

        self.output = scrolledtext.ScrolledText(self.root, height=20)
        self.output.pack(fill='both', expand=True, padx=10, pady=5)

    # =========================
    # BACKGROUND WORK
    # =========================
    def run_in_background(self, work, on_done):
        """Run work() on the worker thread, then on_done(result) on the UI thread"""
        future = self.worker.submit(work)

        def check():
            if future.done():
                on_done(future.result())
            else:
                self.root.after(50, check)

        check()

    def request(self, label, work):
        """Send a request to the server and show the response"""
        def done(response):
            self.add_output("> " + label)
            self.add_output(response)
            if not self.client.connected:
                self.update_status(False)
            if response.startswith("ERROR"):
                messagebox.showerror("Error", response)

        self.run_in_background(work, done)

    def require_connection(self):
        if not self.client.connected:
            messagebox.showwarning("Warning", "Connect first")
            return False
        return True

    # =========================
    # CONNECTION HANDLING
    # =========================
    def toggle_connection(self):
        if not self.client.connected:
            self.connect()
        else:
            self.disconnect()

    def connect(self):
        host = self.host.get().strip()
        try:
            port = int(self.port.get().strip())
            if not 0 < port < 65536:
                raise ValueError
        except ValueError:
            messagebox.showerror("Connection Failed", "Port must be a number from 1 to 65535.")
            return

        def done(ok):
            self.connect_btn.config(state='normal')
            self.update_status(ok)
            if ok:
                self.add_output("Connected to server")
            else:
                messagebox.showerror(
                    "Connection Failed",
                    "Unable to connect to server.\n\n"
                    "✔ Make sure server is running\n"
                    "✔ Check host & port\n"
                    "✔ Try again"
                )

        self.connect_btn.config(state='disabled')
        self.run_in_background(lambda: self.client.connect(host, port), done)

    def disconnect(self):
        def done(_):
            self.update_status(False)
            self.add_output("Disconnected")

        self.run_in_background(self.client.disconnect, done)

    def update_status(self, state):
        if state:
            self.connect_btn.config(text="Disconnect")
            self.status_label.config(text="Connected", fg="green")
        else:
            self.connect_btn.config(text="Connect")
            self.status_label.config(text="Disconnected", fg="red")

    # =========================
    # COMMAND SENDING
    # =========================
    def send_command(self):
        cmd = self.command.get().strip()
        if not cmd or not self.require_connection():
            return

        self.request(mask_password(cmd), lambda: self.client.send_command(cmd))
        self.command.delete(0, tk.END)

    # =========================
    # DIALOGS
    # =========================
    def register_dialog(self):
        if not self.require_connection():
            return

        entered = CredentialsDialog(self.root, "Register").result
        if entered:
            name, password = entered
            self.request("REGISTER " + name,
                         lambda: self.client.register(name, password))

    def login_dialog(self):
        if not self.require_connection():
            return

        entered = CredentialsDialog(self.root, "Login").result
        if entered:
            name, password = entered
            self.request("LOGIN " + name,
                         lambda: self.client.login(name, password))

    def expense_dialog(self):
        if not self.require_connection():
            return

        amount = simpledialog.askstring("Expense", "Amount:", parent=self.root)
        if amount:
            self.request("EXPENSE " + amount,
                         lambda: self.client.expense(amount))

    def show_status(self):
        if self.require_connection():
            self.request("STATUS", self.client.status)

    def clear_output(self):
        self.output.delete(1.0, tk.END)

    def add_output(self, text):
        self.output.insert(tk.END, text + "\n")
        self.output.see(tk.END)


def main():
    root = tk.Tk()
    FairShareGUI(root)
    root.mainloop()


if __name__ == "__main__":
    main()
