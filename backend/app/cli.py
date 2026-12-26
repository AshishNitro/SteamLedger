"""Commands: python -m app.cli --help"""

import argparse
import json
import sys
from pathlib import Path

from alembic import command
from alembic.config import Config

from app.config import get_settings
from app.db.session import new_session
from app.jobs.queue import run_worker
from app.main import app
from app.services.accounts import AccountProblem, add_user, reset_password
from app.services.demo import add_miniplant_column, add_simulated_column

BACKEND = Path(__file__).parents[1]


def migrate() -> None:
    command.upgrade(Config(BACKEND / "alembic.ini"), "head")


def setup() -> None:
    migrate()
    if get_settings().demo_mode:
        add_simulated_column()


def worker() -> None:
    run_worker(wait=True)


def openapi() -> None:
    json.dump(app.openapi(), sys.stdout, indent=2)


def show_new_user(organization: str, site: str, email: str, name: str) -> None:
    with new_session() as db:
        password = add_user(db, organization, site, email, name)
    print(f"{email} can use the site {site}.")
    if password:
        print(f"Password: {password}")


def show_new_password(email: str) -> None:
    with new_session() as db:
        print(f"Password: {reset_password(db, email)}")


def _filled(text: str) -> str:
    if not text.strip():
        raise argparse.ArgumentTypeError("must not be empty")
    return text.strip()


# Name: (function, help text, options)
COMMANDS = {
    "setup": (setup, "Create or update the tables. In demo mode, also add the demo data."),
    "migrate": (migrate, "Create or update the tables."),
    "seed": (add_simulated_column, "Add the demo user and the simulated column. Safe to repeat."),
    "seed-miniplant": (add_miniplant_column, "Download real mini-plant data and add it as a second column."),
    "worker": (worker, "Run background jobs until stopped."),
    "openapi": (openapi, "Print the API schema."),
    "add-user": (
        show_new_user,
        "Add a user, or give a known user access to one more site. Creates the organization and the site.",
        "organization",
        "site",
        "email",
        "name",
    ),
    "reset-password": (show_new_password, "Set a new password and end all sessions of a user.", "email"),
}


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m app.cli")
    commands = parser.add_subparsers(dest="command", required=True)
    for name, (_, help, *options) in COMMANDS.items():
        options_of = commands.add_parser(name, help=help)
        for option in options:
            options_of.add_argument(f"--{option}", required=True, type=_filled)
    values = vars(parser.parse_args())
    run = COMMANDS[values.pop("command")][0]
    try:
        run(**values)
    except AccountProblem as problem:
        sys.exit(str(problem))


if __name__ == "__main__":
    main()
