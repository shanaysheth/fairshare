# FairShare

A shared-expense splitter written in Python with only the standard library. A TCP server keeps the accounts and expenses, and a Tkinter desktop app connects to it so that several people can record what they paid and see who owes whom.

![FairShare window after splitting 100 between three users](docs/screenshot.png)

## Problem

When a group shares costs, different people pay for different things. FairShare adds up what each person has paid, splits the total equally and shows how much each person should get back or still owes.

## How it works

```mermaid
flowchart LR
    GUI["gui.py<br>Tkinter window"] --> Client["client.py<br>TCP client"]
    Client <-->|"text commands on 127.0.0.1:12345"| Server["server.py<br>one thread per client"]
    Server --> Logic["logic.py<br>accounts, sessions, splitting"]
    Logic <--> Files[("users.json<br>expenses.json")]
```

- **Protocol:** each request is one line, such as `EXPENSE 250.50`. Each response ends with an empty line, so replies with several lines arrive whole.
- **Money:** amounts are stored as whole cents. If a total does not divide evenly, the leftover cents go into the shares of those who paid the most, so the balances always add up to zero.
- **Passwords:** stored as salted PBKDF2-HMAC-SHA256 hashes (600,000 iterations). The server logs command names only.
- **Concurrency:** a lock protects the shared data when several clients act at once. The window does its network calls on a background thread and updates itself on the main thread.

## Example

Three users are registered and one of them pays 100:

```
asha gets 66.66
ben owes 33.33
chen owes 33.33
```

## Tech stack

Python: `socket`, `threading`, `tkinter`, `hashlib`, `decimal`, `json` and `unittest`.

## How to run

You need Python 3 with Tkinter (included in the python.org installers for Windows and macOS). There is nothing else to install. It was tested on Windows with Python 3.12 and 3.14.

From the project folder, start the server:

```
python -m fairshare.server
```

In a second terminal, start the app:

```
python -m fairshare.gui
```

Then click **Connect**, **Register** and **Login**, add an expense, and click **Status** to see the balances. Open the app again to act as another user. `users.json` and `expenses.json` are created on the first run.

The command box also accepts `HELP`, `USERS`, `WHOAMI` and `LOGOUT`.

## Tests

```
python -m unittest
```

The 22 tests cover splitting (including uneven and equal payments), amount checks, saving and reloading, password storage, the client and server together, and two clients adding expenses at the same time.

## Project structure

```
fairshare/
  logic.py     accounts, sessions, expense splitting, storage
  server.py    TCP server and command handling
  client.py    TCP client
  gui.py       Tkinter app
tests/
  test_logic.py
  test_server.py
docs/
  screenshot.png
```

## Limitations

- Traffic is not encrypted, including passwords. It is meant for local use, and the server listens on `127.0.0.1` only by default.
- `STATUS` and `USERS` work without logging in, anyone who can reach the port can register, and failed logins are not limited.
- There is one group: every registered user shares every expense equally.
- Only running totals are kept. There is no expense history, description, editing, deleting or settling up, and no currency.
- Usernames and passwords cannot contain spaces.
- An amount must be above zero, have at most two decimal places and be no more than 1,000,000,000.
- Logins expire after 10 minutes without use.
- If the app loses the connection while adding an expense, the expense may still have been recorded. Check **Status** before adding it again.
- Data is kept in two JSON files meant for a single server process.

## Course context

Built individually for the Web System Development course in the B.Sc. (Hons) Computer Science programme at FLAME University, Pune. It was improved after grading: fixes to expense entry, amount checks, money handling, password storage, message framing and locking, plus the tests.
