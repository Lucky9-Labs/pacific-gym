"""Summarize an endurance or speed-support pair using only Python's standard library."""
import argparse
import json
from bisect import bisect_left
from pathlib import Path


def score(folder, trial, start):
    prefix = f"{trial}-{start}-3840"
    rows = json.loads((folder / (prefix + ".json")).read_bytes())
    frames = json.loads((folder / (prefix + "-frames.json")).read_bytes())
    times = [f["t"] for f in frames]
    cutoff = min(
        [rows[-1][0]]
        + [r[0] for r in rows if r[5] >= 18]
        + [(item[0] + 1) / 3840 for f in frames
           for key in ("ground_violations", "self_impulses") for item in f[key]]
    )
    events = [e for e in frames[-1]["exchanges"] if e[1] < cutoff]

    def position(t):
        j = bisect_left(times, t)
        a, b = frames[j - 1:j + 1]
        w = (t - a["t"]) / (b["t"] - a["t"])
        def xyz(f):
            return f["left_marker_x_mm"], f["right_marker_x_mm"], 1000 * f["pelvis"][0]
        return [(1 - w) * x + w * y for x, y in zip(xyz(a), xyz(b))]

    right = [t for side, t in events if side == "R"]
    cycles = []
    streak = best = 0
    for a, b in zip(right, right[1:]):
        if sum(side == "L" and a < t < b for side, t in events) != 1:
            streak = 0
            continue
        delta = [round(y - x, 4) for x, y in zip(position(a), position(b))]
        cycles.append(delta)
        streak = streak + 1 if min(delta) > 0 else 0
        best = max(streak, best)
    return dict(initial_lateral_velocity_mm_s=start, events=events, cutoff_s=cutoff,
                cycles_L_R_pelvis_mm=cycles, longest_consecutive_forward_cycles=best)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trial", choices=["ski-yield-long", "ski-speed-support"])
    parser.add_argument("folder", type=Path, nargs="?", default=Path.cwd())
    args = parser.parse_args()
    print(json.dumps([score(args.folder, args.trial, s) for s in (0, 1)], indent=2))
