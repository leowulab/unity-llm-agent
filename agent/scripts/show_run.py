import json
import sys
from pathlib import Path


def main() -> None:
    if len(sys.argv) < 3:
        sys.exit("usage: python scripts/show_run.py <experiment> <substring>   e.g. smoke TL_control")
    exp, pat = sys.argv[1], sys.argv[2]
    files = sorted((Path("runs") / exp).glob(f"*{pat}*.json"))
    if not files:
        sys.exit(f"no transcript in runs/{exp} matching '{pat}'")

    last = int(sys.argv[3]) if len(sys.argv) > 3 else None
    for f in files:
        data = json.loads(f.read_text(encoding="utf-8"))
        r = data["result"]
        print(f"\n===== {f.name} =====")
        print(f"{r['status']} | coins {r['coins']}/{r['best_coins']} | steps {r['steps_used']}/{r['max_steps']} "
              f"| bumps {r['wall_bumps']} revisits {r['revisits']}")
        turns = data["turns"][-last:] if last else data["turns"]
        for t in turns:
            print(f"[{t['turn']:>2}] {(t['thought'] or '(no text)')[:260]}")
            for c in t["tool_calls"]:
                lines = c["result"].splitlines()
                status = next((l for l in lines if l.startswith("Status:")), "")
                print(f"      {c['name']}({c['input'].get('direction', '')}) -> {lines[0][:50]} | {status}")


if __name__ == "__main__":
    main()