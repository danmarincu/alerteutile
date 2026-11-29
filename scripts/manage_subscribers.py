"""CLI helper to add, list, or deactivate subscribers in the DynamoDB SubscribersTable."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import boto3
from botocore.exceptions import ClientError

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from shared.db import SubscribersRepository  # noqa: E402
from shared.models import Subscriber  # noqa: E402


def add_subscriber(
    repo: SubscribersRepository,
    *,
    email: str,
    name: str,
    sectors: list[str],
    project_types: list[str],
    keywords: list[str],
    active: bool,
) -> Subscriber:
    subscriber = Subscriber(
        email=email.strip().lower(),
        name=name.strip(),
        active=active,
        sectors=sectors or ["ALL"],
        project_types=project_types or ["ALL"],
        keywords=keywords,
    )
    repo.upsert_subscriber(subscriber)
    return subscriber


def main() -> int:
    parser = argparse.ArgumentParser(description="Manage Urbanism Bucuresti email subscribers.")
    parser.add_argument("--table", required=True, help="DynamoDB SubscribersTable name.")
    parser.add_argument("--region", default="eu-central-1", help="AWS region (default: eu-central-1).")

    sub = parser.add_subparsers(dest="command", required=True)

    add_p = sub.add_parser("add", help="Add or update a subscriber.")
    add_p.add_argument("--email", required=True)
    add_p.add_argument("--name", default="")
    add_p.add_argument(
        "--sectors",
        nargs="+",
        default=["ALL"],
        help='Sectors to monitor, e.g. "Sector 1" "Sector 2" "PMB" or ALL.',
    )
    add_p.add_argument(
        "--types",
        nargs="+",
        default=["ALL"],
        help='Project types: PUD PUZ PUG Autorizatie "Hotarare CGMB" or ALL.',
    )
    add_p.add_argument("--keywords", nargs="*", default=[])
    add_p.add_argument("--inactive", action="store_true")

    sub.add_parser("list", help="List active subscribers.")

    args = parser.parse_args()
    session = boto3.Session(region_name=args.region)
    repo = SubscribersRepository(args.table, dynamodb_resource=session.resource("dynamodb"))

    try:
        if args.command == "add":
            subscriber = add_subscriber(
                repo,
                email=args.email,
                name=args.name,
                sectors=args.sectors,
                project_types=args.types,
                keywords=args.keywords,
                active=not args.inactive,
            )
            print(json.dumps(subscriber.to_dynamo_item(), ensure_ascii=False, indent=2))
        elif args.command == "list":
            subscribers = repo.list_active_subscribers()
            print(
                json.dumps(
                    [s.to_dynamo_item() for s in subscribers],
                    ensure_ascii=False,
                    indent=2,
                )
            )
        return 0
    except ClientError as exc:
        print(f"AWS error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
