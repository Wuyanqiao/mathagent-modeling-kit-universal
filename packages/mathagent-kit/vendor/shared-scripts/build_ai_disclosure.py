"""Local drafting bridge. Preserve old manifests as evidence, never infer use from them."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import sys


def main() -> int:
    ap=argparse.ArgumentParser(description="按当前已确认的赛事和实际记录整理草稿，人工核对后再放入论文。")
    ap.add_argument("--workspace",type=Path,default=Path.cwd())
    ap.add_argument("--check-only",action="store_true")
    ap.add_argument("--manifest",type=Path,help="只检查旧版清单中待核对的条目数。不会覆盖或导入个人材料。")
    ap.add_argument("--paper-source",help=argparse.SUPPRESS)
    ap.add_argument("--output",help=argparse.SUPPRESS)
    args=ap.parse_args()
    root=args.workspace.resolve()
    kit=Path(os.getenv("MATHAGENT_KIT_ROOT") or Path(__file__).resolve().parents[2])
    if (kit/"src/mathagent_kit/ai_usage.py").is_file():
        sys.path.insert(0,str(kit/"src"))
    try:
        if args.manifest or args.paper_source or args.output:
            src=(root/(args.manifest or ".mh/ai_disclosure.json")).resolve()
            if not src.is_relative_to(root) or not src.is_file():
                raise ValueError("请提供本地已保存的历史记录。")
            data=json.loads(src.read_text(encoding="utf-8-sig"))
            entries=data.get("records")
            if not isinstance(entries,list):
                raise ValueError("旧版记录无法解析，请由队员核实。")
            print(f"保留旧清单 {len(entries)} 条。请用 mma evidence ai_usage 的 record 补齐当届各工具和实际使用，逐项确认后起草。")
            return 2
        from mathagent_kit import evidence
        result=evidence.run(root,"ai_usage",{"op":"status" if args.check_only else "draft"})
        print(json.dumps(result,ensure_ascii=False,indent=2))
        return 0 if result["ok"] and (result.get("team_attested") or not args.check_only) else 1
    except (ValueError,ImportError,AttributeError,OSError) as exc:
        print(type(exc).__name__+" 请从套件入口运行 mma evidence ai_usage，并核实原有记录。",file=sys.stderr)
        return 1


if __name__=="__main__":
    raise SystemExit(main())
