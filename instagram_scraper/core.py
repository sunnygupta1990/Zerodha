from __future__ import annotations

import re
from pathlib import Path
from typing import Optional

from instaloader import Instaloader, Profile, Hashtag, Post
from instaloader import exceptions as ie


SHORTCODE_RE = re.compile(r"https?://(www\.)?instagram\.com/(p|reel|tv)/([\w-]+)/?", re.IGNORECASE)


def create_instaloader(output_dir: Path, quiet: bool = False) -> Instaloader:
    loader = Instaloader(
        dirname_pattern=str(output_dir / "{target}"),
        download_videos=False,
        download_video_thumbnails=False,
        download_comments=False,
        save_metadata=False,
        post_metadata_txt_pattern="",
        compress_json=False,
        max_connection_attempts=3,
        request_timeout=30.0,
        quiet=quiet,
    )
    return loader


def load_session(loader: Instaloader, username: str, session_file: Optional[Path]) -> bool:
    """Attempt to load a saved session for given username.

    Returns True if session loaded successfully, False otherwise.
    """
    try:
        if session_file and session_file.exists():
            loader.load_session_from_file(username, str(session_file))
            return True
        # Try default session location if no explicit file provided
        loader.load_session_from_file(username)
        return True
    except Exception:
        return False


def save_session(loader: Instaloader, session_file: Optional[Path]) -> None:
    if session_file:
        loader.save_session_to_file(str(session_file))
    else:
        loader.save_session_to_file()


def login_if_provided(
    loader: Instaloader,
    username: Optional[str],
    password: Optional[str],
    *,
    two_factor_code: Optional[str] = None,
) -> None:
    if not username:
        return
    if not password:
        # Anonymous access; many endpoints may be limited or blocked.
        return
    try:
        loader.login(username, password)
    except ie.TwoFactorAuthRequiredException:
        if not two_factor_code:
            # Let caller handle interactive prompt
            raise
        loader.two_factor_login(two_factor_code)


def _download_posts_sequence(loader: Instaloader, posts_iter, target: str, max_count: Optional[int]) -> int:
    downloaded = 0
    for index, post in enumerate(posts_iter, start=1):
        if max_count is not None and index > max_count:
            break
        if post.is_video:
            # Skip pure video posts since we only want images
            # Sidecars are handled below
            if post.typename != "GraphSidecar":
                continue
        if post.typename == "GraphSidecar":
            # Download the sidecar album; Instaloader will only fetch images with the flags set
            loader.download_post(post, target=target)
            downloaded += 1
        else:
            loader.download_post(post, target=target)
            downloaded += 1
    return downloaded


def download_profile_images(
    loader: Instaloader,
    profile_username: str,
    max_count: Optional[int] = None,
) -> int:
    profile = Profile.from_username(loader.context, profile_username)
    target = profile.username
    return _download_posts_sequence(loader, profile.get_posts(), target=target, max_count=max_count)


def download_hashtag_images(
    loader: Instaloader,
    hashtag: str,
    max_count: Optional[int] = None,
) -> int:
    tag = Hashtag.from_name(loader.context, hashtag)
    target = f"hashtag-{tag.name}"
    return _download_posts_sequence(loader, tag.get_posts(), target=target, max_count=max_count)


def _extract_shortcode_from_url(url: str) -> Optional[str]:
    m = SHORTCODE_RE.match(url)
    if not m:
        return None
    return m.group(3)


def download_post_images(loader: Instaloader, post_url: str) -> int:
    shortcode = _extract_shortcode_from_url(post_url)
    if not shortcode:
        raise ValueError("Could not parse Instagram post URL. Expected /p/, /reel/ or /tv/.")
    post = Post.from_shortcode(loader.context, shortcode)
    target = f"post-{shortcode}"
    # This will fetch images only due to loader settings
    loader.download_post(post, target=target)
    return 1
