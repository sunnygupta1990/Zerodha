from __future__ import annotations

import argparse
import getpass
from pathlib import Path
import sys
from typing import Optional

from instaloader import exceptions as ie
from .core import (
    create_instaloader,
    login_if_provided,
    download_profile_images,
    download_hashtag_images,
    download_post_images,
    load_session,
    save_session,
)


def _positive_int(value: str) -> int:
    ivalue = int(value)
    if ivalue <= 0:
        raise argparse.ArgumentTypeError("must be a positive integer")
    return ivalue


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="instagram-scraper",
        description="Download images from Instagram profiles, hashtags, or individual posts.",
    )

    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("downloads"),
        help="Directory where images will be saved (default: downloads)",
    )
    parser.add_argument(
        "--username",
        type=str,
        default=None,
        help="Instagram username to authenticate (optional).",
    )
    parser.add_argument(
        "--password",
        type=str,
        default=None,
        help="Instagram password. If omitted but username is provided, you will be prompted.",
    )
    parser.add_argument(
        "--session",
        type=Path,
        default=None,
        help="Path to a session file for authenticated requests (recommended).",
    )
    parser.add_argument(
        "--quiet",
        action="store_true",
        help="Reduce console output.",
    )

    subparsers = parser.add_subparsers(dest="command", required=True)

    prof = subparsers.add_parser(
        "profile", help="Download images from a public profile"
    )
    prof.add_argument("profile", type=str, help="Instagram profile username")
    prof.add_argument(
        "--max-count",
        type=_positive_int,
        default=None,
        help="Max number of recent posts to download",
    )

    tag = subparsers.add_parser(
        "hashtag", help="Download images from a hashtag feed"
    )
    tag.add_argument("tag", type=str, help="Hashtag name without #")
    tag.add_argument(
        "--max-count",
        type=_positive_int,
        default=None,
        help="Max number of recent posts to download",
    )

    post = subparsers.add_parser(
        "post", help="Download images from a single Instagram post URL"
    )
    post.add_argument("url", type=str, help="Instagram post URL")

    return parser


def _parse_args(parser: argparse.ArgumentParser) -> argparse.Namespace:
    # Allow global flags to appear before or after subcommand if supported
    parse_intermixed = getattr(parser, "parse_intermixed_args", None)
    if callable(parse_intermixed):
        return parse_intermixed()
    return parser.parse_args()


def main() -> None:
    parser = build_parser()
    args = _parse_args(parser)

    output_dir: Path = args.output_dir
    output_dir.mkdir(parents=True, exist_ok=True)

    loader = create_instaloader(output_dir=output_dir, quiet=bool(args.quiet))

    username: Optional[str] = args.username
    password: Optional[str] = args.password
    session_file: Optional[Path] = args.session

    # Try to load session first if provided
    if username and load_session(loader, username=username, session_file=session_file):
        pass
    else:
        if username and password is None:
            # Prompt only if username supplied but no password provided
            try:
                password = getpass.getpass("Instagram password: ")
            except Exception:
                password = None
        # Attempt login if we have credentials
        try:
            login_if_provided(loader, username=username, password=password)
        except ie.TwoFactorAuthRequiredException:
            # Prompt for 2FA if required
            try:
                two_factor_code = getpass.getpass("Two-factor code: ")
            except Exception:
                two_factor_code = None
            if not two_factor_code:
                parser.error("Two-factor authentication required but no code provided.")
            login_if_provided(
                loader,
                username=username,
                password=password,
                two_factor_code=two_factor_code,
            )
        # Save session for reuse if authenticated
        if username and password:
            save_session(loader, session_file=session_file)

    try:
        if args.command == "profile":
            downloaded = download_profile_images(
                loader,
                profile_username=args.profile,
                max_count=args.max_count,
            )
            if not args.quiet:
                print(f"Downloaded {downloaded} posts from profile '{args.profile}'.")

        elif args.command == "hashtag":
            downloaded = download_hashtag_images(
                loader,
                hashtag=args.tag,
                max_count=args.max_count,
            )
            if not args.quiet:
                print(f"Downloaded {downloaded} posts from hashtag '#{args.tag}'.")

        elif args.command == "post":
            downloaded = download_post_images(loader, post_url=args.url)
            if not args.quiet:
                print(f"Downloaded images from post: {args.url} ({downloaded} file(s)).")
    except ie.TooManyRequestsException:
        parser.error(
            "Instagram rate limit reached. Try again later, use --session with a logged-in session, or slower requests."
        )
    except ie.ConnectionException as exc:
        msg = str(exc)
        if "Please wait a few minutes" in msg:
            parser.error(
                "Instagram is temporarily throttling requests. Please wait and try again, or authenticate with --username/--session."
            )
        parser.error(msg)
    except Exception as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
