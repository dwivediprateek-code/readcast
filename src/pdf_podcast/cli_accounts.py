"""`readcast` account commands: add, list, disable, enable and remove people, set passwords and limits.

Each command prints one plain line and returns an exit code: 0 when it worked, 1 when it refused and
changed nothing. Passwords are typed at a hidden prompt and never appear in the arguments.
"""

from __future__ import annotations

import argparse
import getpass
import math
import re
import sys
from pathlib import Path

from pdf_podcast import store
from pdf_podcast.accounts import NO_OWNER, OWNER_NAME, AccountError, Accounts, normalize_username
from pdf_podcast.auth import PasswordError
from pdf_podcast.authfiles import auth_dir
from pdf_podcast.shares import Shares
from pdf_podcast.store_upkeep import count_episodes, folder_bytes

COMMANDS = ("set-password", "add-user", "list-users", "disable-user", "enable-user", "remove-user", "set-limits", "stop-sharing", "migrate")
UPGRADE_FIRST = "Start Readcast once to finish the upgrade."


def register(sub) -> None:
    """Add the account commands to an argparse sub-parser group."""
    sub.add_parser("set-password", help="Set a password (the owner's, or the named person's)").add_argument("username", nargs="?")
    for name, text in (
        ("add-user", "Make an account for someone"),
        ("disable-user", "Sign someone out and block their sign-in"),
        ("enable-user", "Let a disabled person sign in again"),
        ("remove-user", "Delete an account and all its episodes"),
        ("stop-sharing", "Stop every share link of an account"),
    ):
        sub.add_parser(name, help=text).add_argument("username")
    sub.add_parser("migrate", help="Put a one-person install back as it was before accounts").add_argument("--undo", action="store_true")
    sub.add_parser("list-users", help="List accounts, their episodes, shared episodes and disk use")
    limits = sub.add_parser("set-limits", help="Change a member's daily and storage limits")
    limits.add_argument("username")
    limits.add_argument("--scripts-per-day", metavar="N")
    limits.add_argument("--rewrites-per-day", metavar="N")
    limits.add_argument("--storage-gb", metavar="N")


def run_argv(argv: list[str], directory: Path | None = None, n: int | None = None) -> int:
    """Parse and run one command line (used by the tests). `n` is the scrypt cost, for tests only."""
    parser = argparse.ArgumentParser(prog="readcast")
    register(parser.add_subparsers(dest="cmd", required=True))
    return run(parser.parse_args(argv), directory, n)


def run(args: argparse.Namespace, directory: Path | None = None, n: int | None = None) -> int:
    directory = Path(directory) if directory else auth_dir()
    if args.cmd == "migrate":
        return _migrate(directory, args)
    if (directory / "password.json").exists() or (directory / "migration.json").exists():  # a finished upgrade leaves no password.json here
        return _refuse(UPGRADE_FIRST)
    accounts = Accounts(directory, n=n)
    try:
        return _COMMANDS[args.cmd](accounts, args)
    except (AccountError, PasswordError) as exc:
        return _refuse(str(exc))
    except (EOFError, KeyboardInterrupt):
        return _refuse("Cancelled. Nothing changed.")
    except OSError as exc:
        return _refuse(f"Could not finish: {exc.strerror or exc}")


def _migrate(directory: Path, args) -> int:
    from pdf_podcast.migrate import MigrationError
    from pdf_podcast.migrate_undo import undo

    if not args.undo:
        return _refuse("The upgrade runs by itself when Readcast starts. To go back, run: readcast migrate --undo")
    try:
        print(undo(directory))
        return 0
    except MigrationError as exc:
        return _refuse(str(exc))
    except OSError as exc:
        return _refuse(f"Could not finish: {exc.strerror or exc}")


def _refuse(message: str) -> int:
    print(message, file=sys.stderr)
    return 1


def _need_terminal(command: str, what: str = "the password") -> None:
    if not sys.stdin.isatty():
        raise AccountError(f"{command} needs a terminal, so {what} can be typed without showing.")


def _ask_password() -> str:
    first = getpass.getpass("New password: ")
    if first != getpass.getpass("Type it again: "):
        raise AccountError("The two entries don't match. Nothing changed.")
    return first


def _set_password(accounts: Accounts, args) -> int:
    _need_terminal("set-password")
    if args.username is not None:
        normalize_username(args.username)
        if accounts.owner() is None:
            raise AccountError(NO_OWNER)
        if accounts.by_username(args.username) is None:
            raise AccountError(f"There is no account named {normalize_username(args.username)}.")
    account, created = accounts.set_password(args.username, _ask_password())
    if created:
        print(f"Owner account created.\nUsername: {OWNER_NAME}")
    else:
        print(f"Password saved for {account['username']}. Their devices are signed out; they sign in again with the new password.")
    return 0


def _add_user(accounts: Accounts, args) -> int:
    _need_terminal("add-user")
    name = normalize_username(args.username)
    if accounts.owner() is None:
        raise AccountError(NO_OWNER)
    if accounts.by_username(name):
        raise AccountError("That username is taken.")
    accounts.add(name, _ask_password())
    print(f"Account {name} created. They can sign in now, on any device.")
    return 0


def _size(count: int) -> str:
    if count < 1_000_000:
        return f"{count / 1000:.0f} KB" if count >= 1000 else f"{count} B"
    return f"{count / 1_000_000:.0f} MB" if count < 1_000_000_000 else f"{count / 1_000_000_000:.1f} GB"


def _list_users(accounts: Accounts, args) -> int:
    rows = [("USERNAME", "ROLE", "ACTIVE", "EPISODES", "SHARED", "DISK")]
    shared = Shares(accounts.dir).counts()
    for account in accounts.all():
        root = store.account_root(account["id"])
        rows.append((account["username"], account["role"], "yes" if account["active"] else "no", str(count_episodes(root)), str(shared.get(account["id"], 0)), _size(folder_bytes(root))))
    widths = [max(len(row[i]) for row in rows) for i in range(6)]
    for row in rows:
        print("  ".join(cell.ljust(widths[i]) for i, cell in enumerate(row)).rstrip())
    return 0


def _disable_user(accounts: Accounts, args) -> int:
    account = accounts.set_active(args.username, False)
    print(f"{account['username']} is signed out everywhere and can't sign in. Their episodes stay on disk.")
    return 0


def _enable_user(accounts: Accounts, args) -> int:
    account = accounts.by_username(args.username)
    if account is not None and account["role"] == "owner":
        raise AccountError("The owner is always active.")
    account = accounts.set_active(args.username, True)
    print(f"{account['username']} can sign in again. Their feed link works as before.")
    return 0


def _remove_user(accounts: Accounts, args) -> int:
    _need_terminal("remove-user", "the name")
    name = normalize_username(args.username)
    account = accounts.by_username(name)
    if account is None:
        raise AccountError(f"There is no account named {name}.")
    if account["role"] == "owner":
        raise AccountError("The owner can't be removed.")
    root = store.account_root(account["id"])
    print(f"This deletes {name}'s account and all {count_episodes(root)} of their episodes ({_size(folder_bytes(root))}). It can't be undone.")
    if input("Type the username again to confirm: ").strip().lower() != name:
        raise AccountError("That didn't match. Nothing was removed.")
    accounts.remove(name)
    print(f"Removed {name}, their sessions, their feed link and their episodes.")
    return 0


def _stop_sharing(accounts: Accounts, args) -> int:
    name = normalize_username(args.username)
    account = accounts.by_username(name)
    if account is None:
        raise AccountError(f"There is no account named {name}.")
    count = Shares(accounts.dir).counts().get(account["id"], 0)
    if not count:
        print(f"{name} has no shared episodes.")
        return 0
    _need_terminal("stop-sharing", "the name")
    print(f"This stops {count} share link(s) of {name}. Anyone holding one gets a page saying it doesn't work any more.")
    if input("Type the username again to confirm: ").strip().lower() != name:
        raise AccountError("That didn't match. Nothing was changed.")
    stopped = Shares(accounts.dir).stop_all(account["id"])
    print(f"Stopped {stopped} share link(s) of {name}.")
    return 0


def _whole(text: str | None, label: str) -> int | None:
    if text is None:
        return None
    if not re.fullmatch(r"\d{1,5}", text.strip()):
        raise AccountError(f"{label} must be a whole number from 0 to 1,000.")
    return int(text)


def _set_limits(accounts: Accounts, args) -> int:
    scripts = _whole(args.scripts_per_day, "--scripts-per-day")
    rewrites = _whole(args.rewrites_per_day, "--rewrites-per-day")
    gb = None
    if args.storage_gb is not None:
        try:
            gb = float(args.storage_gb)
        except ValueError:
            gb = math.nan
        if not math.isfinite(gb):
            raise AccountError("--storage-gb must be a number from 0.1 to 1,000.")
    if scripts is None and rewrites is None and gb is None:
        raise AccountError("Name a limit to change: --scripts-per-day, --rewrites-per-day or --storage-gb.")
    account = accounts.set_limits(args.username, scripts, rewrites, gb)
    limits = account["limits"]
    print(
        f"{account['username']}: {limits['scripts']} AI scripts a day, {limits['rewrites']} section rewrites a day, "
        f"{limits['storage_bytes'] / 1_000_000_000:g} GB of episodes."
    )
    return 0


_COMMANDS = {
    "set-password": _set_password,
    "add-user": _add_user,
    "list-users": _list_users,
    "disable-user": _disable_user,
    "enable-user": _enable_user,
    "remove-user": _remove_user,
    "set-limits": _set_limits,
    "stop-sharing": _stop_sharing,
}
