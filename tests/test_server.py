import contextlib
import io
import socket
import threading
import time
import unittest

from fairshare.client import FairShareClient
from fairshare.gui import mask_password
from fairshare.server import FairShareServer

from .test_logic import LogicTestCase


class ServerTests(LogicTestCase):
    def setUp(self):
        super().setUp()
        self.log = io.StringIO()
        redirect = contextlib.redirect_stdout(self.log)
        redirect.__enter__()
        self.addCleanup(redirect.__exit__, None, None, None)
        self.addCleanup(self.wait_for_handlers)  # cleanups run last-first

        self.server = FairShareServer(port=0, logic=self.make_logic())
        self.server.bind()
        thread = threading.Thread(target=self.server.serve, daemon=True)
        thread.start()
        self.addCleanup(thread.join, 2)
        self.addCleanup(self.server.stop)

    def wait_for_handlers(self):
        """Let server threads finish logging before output is restored"""
        deadline = time.monotonic() + 2
        while time.monotonic() < deadline:
            log = self.log.getvalue()
            if log.count("connected from") == log.count(" disconnected"):
                break
            time.sleep(0.01)

    def client(self, name=None):
        client = FairShareClient()
        self.assertTrue(client.connect("127.0.0.1", self.server.port))
        self.addCleanup(client.disconnect)
        if name:
            client.register(name, "test-pass")
            client.login(name, "test-pass")
        return client

    def test_default_host_is_local(self):
        self.assertEqual(self.server.host, "127.0.0.1")

    def test_round_trip(self):
        asha, ben = self.client("asha"), self.client("ben")
        self.assertEqual(asha.expense("300"),
                         "Expense recorded: asha spent 300.00")
        self.assertEqual(ben.status(), "asha gets 150.00\nben owes 150.00")

    def test_expense_needs_login(self):
        self.assertEqual(self.client().expense("5"), "ERROR Please login first")

    def test_two_clients_adding_at_once(self):
        clients = [self.client("asha"), self.client("ben")]
        replies = []

        def add(client):
            for _ in range(50):
                replies.append(client.expense("1.01"))

        threads = [threading.Thread(target=add, args=(c,)) for c in clients]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(30)

        self.assertEqual(len(replies), 100)
        self.assertTrue(all(r.startswith("Expense recorded") for r in replies))
        self.assertEqual(self.server.logic.expenses,
                         {"asha": 5050, "ben": 5050})
        self.assertEqual(self.make_logic().expenses,
                         {"asha": 5050, "ben": 5050})

    def test_commands_sent_together_or_in_pieces(self):
        with socket.create_connection(("127.0.0.1", self.server.port), 5) as s:
            s.sendall(b"USERS\nSTA")
            s.sendall(b"TUS\n")
            data = b""
            while data.count(b"\n\n") < 2:
                data += s.recv(1024)
        self.assertEqual(data, b"No users registered\n\nNo users registered\n\n")

    def test_multi_line_response_is_read_whole(self):
        client = self.client()
        self.assertTrue(client.help().endswith("HELP"))
        self.assertEqual(client.status(), "No users registered")

    def test_passwords_are_not_logged(self):
        client = self.client()
        client.register("asha", "s3cret-value")
        client.login("asha", "s3cret-value")
        client.send_command("s3cret-value")
        self.assertIn("LOGIN", self.log.getvalue())
        self.assertNotIn("s3cret", self.log.getvalue().lower())

    def test_typed_password_is_masked_in_gui(self):
        self.assertEqual(mask_password("LOGIN asha s3cret"), "LOGIN asha ****")
        self.assertEqual(mask_password("STATUS"), "STATUS")


if __name__ == "__main__":
    unittest.main()
