"""Fail before private material can enter a source distribution. No upload operations."""
from pathlib import Path
import argparse
import json
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"src"))
from mathagent_kit.release_guard import check, inspect_zip

if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    group=parser.add_mutually_exclusive_group()
    group.add_argument("--archive", type=Path, help="After checks, write and verify a new local source ZIP.")
    group.add_argument("--inspect", type=Path, help="Only inspect a previously built source ZIP.")
    args=parser.parse_args()
    try:
        result={"ok":True,"checked":inspect_zip(args.inspect)} if args.inspect else check(ROOT,args.archive)
        print(json.dumps(result))
    except (OSError,ValueError,RuntimeError,zipfile.BadZipFile) as exc:
        print(json.dumps({"ok":False,"error":str(exc)}))
        sys.exit(1)
