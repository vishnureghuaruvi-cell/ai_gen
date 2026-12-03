"""Upload the Road to Doomsday long videos (not Shorts) to YouTube.

    python upload.py auth                      # once: sign in (or: auth --manual, then auth --finish)
    python upload.py list                      # every episode and its upload state
    python upload.py 01 --dry-run              # show what would be sent
    python upload.py 01                        # upload episode 01 as PRIVATE for review
    python upload.py 01 --schedule auto        # goes public at the next free day, 18:00 IST
    python upload.py 01 --schedule "2026-12-05 18:00"   # IST
    python upload.py all --schedule auto       # all pending videos, one per day at 18:00 IST
    python upload.py all --publish             # upload all pending videos and make them public now
    python upload.py publish 01                # make public
    python upload.py publish all               # make every uploaded video public
    python upload.py status 01                 # privacy, processing, views
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from doomyt import youtube as U  # noqa: E402


def main():
    cmds = {"auth", "publish", "status", "list", "upload"}
    argv = sys.argv[1:]
    if argv and argv[0] not in cmds and not argv[0].startswith("-"):
        argv = ["upload"] + argv  # `upload.py 03` / `upload.py all` is the default action

    ap = argparse.ArgumentParser(description="YouTube uploader (long videos)", epilog=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("auth", help="sign in once")
    a.add_argument("--manual", action="store_true", help="step 1 on a server without a browser: print the link")
    a.add_argument("--finish", nargs="?", const="", metavar="URL",
                   help="step 2: finish using auth_url.txt (or pass the URL here)")
    u = sub.add_parser("upload", help="upload an episode (01, 1 or slug), or 'all'")
    u.add_argument("episode")
    u.add_argument("--schedule", help='"auto" (next free day 18:00 IST) or "YYYY-MM-DD HH:MM" in IST')
    u.add_argument("--playlist", help="playlist name (created if missing)")
    u.add_argument("--force", action="store_true", help="upload again even if already uploaded")
    u.add_argument("--dry-run", action="store_true", help="print the request, upload nothing")
    u.add_argument("--publish", action="store_true", help="make public right after uploading")
    pb = sub.add_parser("publish", help="make an episode public")
    pb.add_argument("episode", help="episode, or 'all'")
    s = sub.add_parser("status", help="show YouTube status and stats")
    s.add_argument("episode")
    sub.add_parser("list", help="list episodes and upload state")
    args = ap.parse_args(argv)

    if args.cmd == "auth":
        if U.login(args.manual, args.finish is not None, args.finish or None):
            print(f"Channel: {U.channel_name(U.service())}")
    elif args.cmd == "upload":
        if args.publish and args.schedule:
            raise SystemExit("Use either --publish or --schedule, not both.")
        if args.episode == "all":
            U.upload_all(args.schedule, args.playlist, args.dry_run, args.publish)
        else:
            ep = U.find(args.episode)
            try:
                st = U.upload_episode(ep, args.schedule, args.playlist, args.force, args.dry_run)
            except U.QuotaStop as e:
                raise SystemExit(str(e))
            if args.publish and st and not args.dry_run:
                U.publish(ep)
    elif args.cmd == "publish":
        U.publish_all() if args.episode == "all" else U.publish(U.find(args.episode))
    elif args.cmd == "status":
        U.status(U.find(args.episode))
    elif args.cmd == "list":
        U.list_all()


if __name__ == "__main__":
    main()
