"""Upload finished videos to YouTube.

    python upload.py auth --manual                 # once: sign-in step 1 (prints a link)
    python upload.py auth --finish                 #        step 2 (after pasting the URL into auth_url.txt)
    python upload.py output/AAPL_2026-11-30        # upload as PRIVATE for review
    python upload.py output/AAPL_2026-11-30 --schedule auto              # goes public at next pre-market slot
    python upload.py output/AAPL_2026-11-30 --schedule "2026-12-01 08:45" # market's local time
    python upload.py output/AAPL_2026-11-30 --dry-run                     # show what would be sent
    python upload.py publish output/AAPL_2026-11-30   # make public + post the comment to pin
    python upload.py status  output/AAPL_2026-11-30   # privacy, processing, views
    python upload.py list                             # every video and its upload state
"""
import argparse
import json
import sys
from pathlib import Path

from stock_yt import upload as U


def list_all():
    rows = sorted(Path("output").glob("*/video.mp4"))
    if not rows:
        print("No videos in output/ yet.")
    for v in rows:
        st = U.get_state(v.parent) or {}
        print(f"{v.parent.name:38} {st.get('status', 'not uploaded'):12} {st.get('url', '')}")


def main():
    cmds = {"auth", "publish", "status", "list"}
    argv = sys.argv[1:]
    if argv and argv[0] not in cmds and not argv[0].startswith("-"):
        argv = ["upload"] + argv  # `upload.py <folder>` is the default action

    ap = argparse.ArgumentParser(description="YouTube uploader", epilog=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("auth", help="sign in once")
    a.add_argument("--manual", action="store_true", help="step 1 on a server without a browser: print the link")
    a.add_argument("--finish", nargs="?", const="", metavar="URL",
                   help="step 2: finish using auth_url.txt (or pass the URL here)")
    u = sub.add_parser("upload", help="upload a folder from output/")
    u.add_argument("folder")
    u.add_argument("--schedule", help='"auto" or "YYYY-MM-DD HH:MM" in the market\'s local time')
    u.add_argument("--playlist", help="playlist name (created if missing)")
    u.add_argument("--force", action="store_true", help="upload again even if already uploaded")
    u.add_argument("--dry-run", action="store_true", help="print the request, upload nothing")
    p = sub.add_parser("publish", help="make public and post the comment to pin")
    p.add_argument("folder")
    p.add_argument("--no-comment", action="store_true")
    s = sub.add_parser("status", help="show YouTube status and stats")
    s.add_argument("folder")
    sub.add_parser("list", help="list videos and upload state")
    args = ap.parse_args(argv)

    if args.cmd == "auth":
        if U.login(args.manual, args.finish is not None, args.finish or None):
            print(f"Channel: {U.channel_name(U.service())}")
    elif args.cmd == "upload":
        U.upload_folder(args.folder, args.schedule, args.playlist, args.force, args.dry_run)
    elif args.cmd == "publish":
        U.publish(args.folder, comment=not args.no_comment)
    elif args.cmd == "status":
        U.status(args.folder)
    elif args.cmd == "list":
        list_all()


if __name__ == "__main__":
    main()
