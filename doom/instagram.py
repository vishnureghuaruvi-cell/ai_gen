"""Post the Road to Doomsday Shorts to Instagram as Reels.

    python instagram.py check                 # is Instagram connected? (shows setup steps if not)
    python instagram.py test 01-p1            # send the video to Instagram but don't publish (a safe test)
    python instagram.py list                  # every Reel in posting order, posted or pending
    python instagram.py prepare               # rewrite every instagram.txt caption (no posting)
    python instagram.py next --dry-run        # show the next Reel and its caption
    python instagram.py next                  # post the next pending Reel
    python instagram.py next --count 3        # post the next 3
    python instagram.py post 01               # post every part of episode 01 that isn't posted
    python instagram.py post 01-p2            # just part 2  (also: fact_01, or an output folder name)
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from doomyt import instagram as IG  # noqa: E402


def main():
    ap = argparse.ArgumentParser(description="Instagram Reels uploader", epilog=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["check", "list", "prepare", "next", "post", "refresh", "test"])
    ap.add_argument("target", nargs="?", help="for post: 01, 01-p2, fact_01 or an output folder")
    ap.add_argument("--count", type=int, default=1, help="next: how many Reels to post")
    ap.add_argument("--dry-run", action="store_true", help="show the caption, post nothing")
    ap.add_argument("--force", action="store_true", help="post again even if already posted")
    a = ap.parse_args()

    if a.cmd == "check":
        IG.check()
    elif a.cmd == "list":
        IG.list_all()
    elif a.cmd == "test":
        try:
            IG.test_upload((IG.find(a.target) if a.target else IG.reels())[0])
        except IG.Stop as e:
            raise SystemExit(f"Test failed: {e}")
    elif a.cmd == "refresh":
        IG.refresh(force=True)
    elif a.cmd == "prepare":
        for r in IG.reels():
            n = len(IG.caption(r))
            print(f"  {r['key']:9} {n:5} chars  {r['folder'].name}/instagram.txt")
    elif a.cmd == "next":
        todo = IG.pending()[:a.count]
        if not todo:
            print("Nothing left to post. See: python instagram.py list")
        IG.post_many(todo, a.dry_run)
    elif a.cmd == "post":
        if not a.target:
            raise SystemExit("Usage: python instagram.py post 01  (or 01-p2, fact_01)")
        IG.post_many(IG.find(a.target), a.dry_run, a.force)


if __name__ == "__main__":
    main()
