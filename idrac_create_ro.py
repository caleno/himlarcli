#!/usr/bin/env python3
"""CLI helper that provisions read-only iDRAC users."""

import argparse
import sys

from himlarcli import utils as himutils
from himlarcli.idrac import (
    DellIdracClient,
    HuaweiIdracClient,
    IdracError,
    SupermicroIdracClient,
)


CLIENTS = {
    "dell": DellIdracClient,
    "supermicro": SupermicroIdracClient,
    "huawei": HuaweiIdracClient,
}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Create/patch a read-only Redfish account on iDRAC"
    )
    parser.add_argument(
        "-c",
        "--config",
        default="/etc/himlarcli/config.ini",
        help="path to himlarcli config (default: %(default)s)",
    )
    parser.add_argument(
        "-d",
        "--debug",
        action="store_true",
        help="enable verbose logging",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="log requests without performing them",
    )
    parser.add_argument(
        "--vendor",
        choices=CLIENTS.keys(),
        required=True,
        help="hardware vendor to target",
    )
    parser.add_argument(
        "--slot",
        type=int,
        help="account slot (required for Dell when creating users)",
    )
    parser.add_argument(
        "idrac_ip",
        help="iDRAC management IP or hostname",
    )
    parser.add_argument(
        "new_username",
        help="username to create/update on the target iDRAC",
    )
    parser.add_argument(
        "new_password",
        help="password for the created/updated user",
    )
    return parser.parse_args()


def load_idrac_config(config) -> dict:
    if not config.has_section("idrac"):
        himutils.error("config file missing [idrac] section")
        sys.exit(1)
    username = himutils.get_config_entry(config, "idrac", "username")
    password = himutils.get_config_entry(config, "idrac", "password")
    proxy = config.get("idrac", "proxy", fallback="").strip()
    verify = config.getboolean("idrac", "verify", fallback=False)
    timeout = config.getint("idrac", "timeout", fallback=30)
    return {
        "username": username,
        "password": password,
        "proxy": proxy or None,
        "verify": verify,
        "timeout": timeout,
    }


def build_client(args, config, logger):
    vendor = args.vendor.lower()
    client_cls = CLIENTS[vendor]
    creds = load_idrac_config(config)
    client = client_cls(
        host=args.idrac_ip,
        auth_user=creds["username"],
        auth_password=creds["password"],
        proxy=creds["proxy"],
        verify=creds["verify"],
        timeout=creds["timeout"],
        logger=logger,
    )
    client.set_dry_run(args.dry_run)
    return client


def main():
    args = parse_args()
    config = himutils.get_config(args.config)
    logger = himutils.get_logger(__name__, config, args.debug)
    client = build_client(args, config, logger)
    if args.vendor == "dell" and args.slot is None:
        himutils.error("Dell workflow requires --slot when creating a user")
        sys.exit(1)
    try:
        result = client.create_user(
            args.new_username, args.new_password, slot=args.slot
        )
    except (IdracError, ValueError) as exc:
        himutils.error(str(exc))
        sys.exit(1)
    action = "DRY-RUN" if args.dry_run else "SUCCESS"
    logger.info(
        "%s: provisioned %s on %s (%s)",
        action,
        args.new_username,
        args.idrac_ip,
        args.vendor,
    )
    if result:
        logger.debug("=> response: %s", result)


if __name__ == "__main__":
    main()
