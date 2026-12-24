import hashlib
import hmac
import json
import os
import threading
from datetime import datetime, timedelta
from decimal import Decimal, InvalidOperation
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parent.parent
PBKDF2_ITERATIONS = 600_000
SESSION_TIMEOUT = timedelta(minutes=10)
MAX_AMOUNT = Decimal("1000000000")


def parse_amount(text):
    """Turn user input into a whole number of cents, or raise ValueError"""
    try:
        amount = Decimal(str(text))
    except InvalidOperation:
        raise ValueError("Invalid amount") from None

    if not amount.is_finite():
        raise ValueError("Invalid amount")
    if amount <= 0:
        raise ValueError("Amount must be positive")
    if amount > MAX_AMOUNT:
        raise ValueError("Amount is too large")

    cents = amount * 100
    if cents != cents.to_integral_value():
        raise ValueError("Amount can have at most two decimal places")
    return int(cents)


def format_money(cents):
    """Format a non-negative number of cents, e.g. 3334 -> '33.34'"""
    return f"{cents // 100}.{cents % 100:02d}"


def split_balances(paid):
    """
    Split the total equally and return each user's balance in cents.
    Positive means the user gets money back, negative means they owe.

    When the total does not divide evenly, the leftover cents are added to the
    shares of those who paid the most, so the balances always sum to zero.
    """
    if not paid:
        return {}

    share, leftover = divmod(sum(paid.values()), len(paid))
    by_amount = sorted(paid, key=paid.get, reverse=True)  # ties keep join order
    shares = {user: share + (i < leftover) for i, user in enumerate(by_amount)}
    return {user: paid[user] - shares[user] for user in paid}


class FairShareLogic:
    """Core business logic for FairShare expense tracking system"""

    def __init__(self, expenses_file=DATA_DIR / "expenses.json",
                 users_file=DATA_DIR / "users.json",
                 iterations=PBKDF2_ITERATIONS):
        self.expenses_file = Path(expenses_file)
        self.users_file = Path(users_file)
        self.iterations = iterations
        self.lock = threading.RLock()  # guards users, expenses and sessions
        self.expenses = self._load(self.expenses_file)  # username -> cents paid
        self.users = self._load(self.users_file)
        self.sessions = {}  # Track active sessions

        if not all(type(v) is int for v in self.expenses.values()):
            raise ValueError(f"{self.expenses_file} must store whole cents")

    def _load(self, path):
        """Load a JSON file, creating it on first run"""
        try:
            with open(path) as f:
                return json.load(f)
        except FileNotFoundError:
            self._save(path, {})
            return {}

    def _save(self, path, data):
        """Write to a temporary file first so a crash cannot truncate the data"""
        temp = path.with_name(path.name + ".tmp")
        with open(temp, "w") as f:
            json.dump(data, f)
        os.replace(temp, path)

    def hash_password(self, password, salt, iterations):
        """Salted, deliberately slow hash (PBKDF2-HMAC-SHA256)"""
        return hashlib.pbkdf2_hmac(
            "sha256", password.encode(), salt, iterations
        ).hex()

    def register_user(self, username, password):
        """Register a new user"""
        salt = os.urandom(16)
        # Hash outside the lock so other clients are not kept waiting
        hashed = self.hash_password(password, salt, self.iterations)

        with self.lock:
            if username in self.users:
                return False, "User already exists"

            self.users[username] = {
                "salt": salt.hex(),
                "password": hashed,
                "iterations": self.iterations,
                "created": datetime.now().isoformat()
            }
            self._save(self.users_file, self.users)

            # Initialize expense entry for new user
            if username not in self.expenses:
                self.expenses[username] = 0
                self._save(self.expenses_file, self.expenses)

        return True, "User registered"

    def authenticate(self, username, password):
        """Authenticate user credentials"""
        with self.lock:
            record = self.users.get(username)
        if record is None:
            return False, "User does not exist"

        hashed = self.hash_password(
            password, bytes.fromhex(record["salt"]), record["iterations"]
        )
        if not hmac.compare_digest(hashed, record["password"]):
            return False, "Invalid credentials"

        return True, "Authentication successful"

    def create_session(self, username, session_id):
        """Create a new session for authenticated user"""
        with self.lock:
            self.sessions[session_id] = {
                "username": username,
                "last_activity": datetime.now()
            }

    def get_session_user(self, session_id):
        """Get username from session ID, expiring idle sessions"""
        with self.lock:
            session = self.sessions.get(session_id)
            if session is None:
                return None

            if datetime.now() - session["last_activity"] > SESSION_TIMEOUT:
                del self.sessions[session_id]
                return None

            session["last_activity"] = datetime.now()
            return session["username"]

    def destroy_session(self, session_id):
        """Destroy a session"""
        with self.lock:
            self.sessions.pop(session_id, None)

    def add_expense(self, username, amount):
        """Add expense for a user"""
        try:
            cents = parse_amount(amount)
        except ValueError as e:
            return False, str(e)

        with self.lock:
            self.expenses[username] = self.expenses.get(username, 0) + cents
            self._save(self.expenses_file, self.expenses)
        return True, f"Expense recorded: {username} spent {format_money(cents)}"

    def get_status(self):
        """Calculate and return expense status"""
        with self.lock:
            balances = split_balances(self.expenses)
        if not balances:
            return "No users registered"

        status_lines = []
        for user, diff in balances.items():
            if diff > 0:
                status_lines.append(f"{user} gets {format_money(diff)}")
            elif diff < 0:
                status_lines.append(f"{user} owes {format_money(-diff)}")
            else:
                status_lines.append(f"{user} settled")

        return "\n".join(status_lines)

    def get_users(self):
        """Get list of all registered users"""
        with self.lock:
            return list(self.users)
