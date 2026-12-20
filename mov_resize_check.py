#!/usr/bin/env python3
"""Report which video files could shrink via a lossless (-c copy) remux.

Walks a directory tree for *.mp4, *.mkv and *.avi files. For each one it
builds a stream-copy plan (drop extra audio tracks, subtitles, data streams
and attached pictures; AVI -> MKV), runs it into a temp dir to measure the
real size, verifies the kept streams are bit-identical, and prints the
ffmpeg command to run manually. Original files are never modified.
"""
import argparse
import csv
import json
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor

EXTS = {".mp4", ".mkv", ".avi"}


def run(cmd):
    return subprocess.run(cmd, capture_output=True, text=True)


def probe(path):
    r = run(["ffprobe", "-v", "error", "-of", "json", "-show_format", "-show_streams", path])
    if r.returncode != 0:
        raise RuntimeError(r.stderr.strip() or "ffprobe failed")
    return json.loads(r.stdout)


def is_attached_pic(s):
    return s.get("disposition", {}).get("attached_pic") == 1


def describe(s):
    lang = s.get("tags", {}).get("language", "und")
    return f"#{s['index']} {s.get('codec_type')}/{s.get('codec_name')} ({lang})"


def choose_streams(streams):
    """Return (kept, dropped): all video, one audio track, nothing else."""
    kept, dropped = [], []
    audio = [s for s in streams if s.get("codec_type") == "audio"]
    keep_audio = next((a for a in audio if a.get("disposition", {}).get("default") == 1),
                      audio[0] if audio else None)
    for s in streams:
        t = s.get("codec_type")
        if t == "video" and not is_attached_pic(s):
            kept.append(s)
        elif t == "audio" and s is keep_audio:
            kept.append(s)
        else:
            dropped.append(s)
    return kept, dropped


def target_ext(path):
    ext = os.path.splitext(path)[1].lower()
    return ".mkv" if ext == ".avi" else ext


def build_args(kept):
    args = []
    for s in kept:
        args += ["-map", f"0:{s['index']}"]
    return args + ["-c", "copy"]


def stream_hashes(path, kept):
    cmd = ["ffmpeg", "-v", "error", "-i", path]
    cmd += build_args(kept) + ["-f", "streamhash", "-hash", "md5", "-"]
    r = run(cmd)
    if r.returncode != 0:
        raise RuntimeError(r.stderr.strip() or "hash failed")
    return [line.split(",", 2)[2] for line in r.stdout.splitlines() if line.count(",") >= 2]


def analyze(path, tmp_root):
    res = {"path": path, "container": os.path.splitext(path)[1].lower().lstrip("."),
           "orig": os.path.getsize(path), "new": None, "saving": 0, "pct": 0.0,
           "dropped": "", "verified": "", "command": "", "error": ""}
    try:
        info = probe(path)
        kept, dropped = choose_streams(info.get("streams", []))
        if not any(s.get("codec_type") == "video" for s in kept):
            raise RuntimeError("no video stream")
        res["dropped"] = "; ".join(describe(s) for s in dropped)

        ext = target_ext(path)
        out_path = f"{os.path.splitext(path)[0]}.optimized{ext}"
        extra = ["-movflags", "+faststart"] if ext == ".mp4" else []
        res["command"] = " ".join(
            ["ffmpeg", "-i", shlex.quote(path)] + [shlex.quote(a) for a in build_args(kept)]
            + extra + [shlex.quote(out_path)])

        with tempfile.TemporaryDirectory(dir=tmp_root) as td:
            tmp_out = os.path.join(td, "out" + ext)
            cmd = ["ffmpeg", "-v", "error", "-y", "-i", path] + build_args(kept) + extra
            r = run(cmd + [tmp_out])
            if r.returncode != 0:
                lines = r.stderr.strip().splitlines()
                raise RuntimeError("remux failed: " + (lines[-1] if lines else "unknown"))
            res["new"] = os.path.getsize(tmp_out)
            res["saving"] = res["orig"] - res["new"]
            res["pct"] = 100.0 * res["saving"] / res["orig"] if res["orig"] else 0.0

            if res["saving"] > 0:
                new_kept = [{"index": i} for i in range(len(kept))]
                same = stream_hashes(path, kept) == stream_hashes(tmp_out, new_kept)
                res["verified"] = "identical" if same else "MISMATCH"
    except Exception as e:  # keep scanning on per-file failures
        res["error"] = str(e)
    return res


def find_files(root):
    for dirpath, _, names in os.walk(root):
        for n in names:
            if os.path.splitext(n)[1].lower() in EXTS and ".optimized." not in n:
                yield os.path.join(dirpath, n)


def human(n):
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if abs(n) < 1024 or unit == "TB":
            return f"{n:.1f} {unit}"
        n /= 1024


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("root", help="directory to scan")
    ap.add_argument("--min-saving-pct", type=float, default=1.0)
    ap.add_argument("--min-saving-mb", type=float, default=5.0)
    ap.add_argument("--jobs", type=int, default=2, help="parallel files")
    ap.add_argument("--tmp-dir", default=None, help="where trial remuxes go")
    ap.add_argument("--csv", help="write results to this CSV file")
    args = ap.parse_args()

    for tool in ("ffmpeg", "ffprobe"):
        if not shutil.which(tool):
            sys.exit(f"{tool} not found on PATH")
    if not os.path.isdir(args.root):
        sys.exit(f"not a directory: {args.root}")

    files = sorted(find_files(args.root))
    print(f"Scanning {len(files)} file(s)...", file=sys.stderr)
    with ThreadPoolExecutor(max_workers=max(1, args.jobs)) as ex:
        results = list(ex.map(lambda p: analyze(p, args.tmp_dir), files))

    min_bytes = args.min_saving_mb * 1024 * 1024
    good = [r for r in results if not r["error"] and r["verified"] == "identical"
            and r["pct"] >= args.min_saving_pct and r["saving"] >= min_bytes]
    good.sort(key=lambda r: r["saving"], reverse=True)

    for r in good:
        print(f"\n{r['path']}\n  {r['container']}  {human(r['orig'])} -> {human(r['new'])}"
              f"  saves {human(r['saving'])} ({r['pct']:.1f}%)  streams: {r['verified']}")
        if r["dropped"]:
            print(f"  removes: {r['dropped']}")
        print(f"  {r['command']}")

    avi = [r for r in results if r["container"] == "avi" and not r["error"] and r["new"]]
    if avi:
        tot_o, tot_n = sum(r["orig"] for r in avi), sum(r["new"] for r in avi)
        print(f"\nAVI report: {len(avi)} file(s), {human(tot_o)} -> {human(tot_n)} as MKV, "
              f"saves {human(tot_o - tot_n)}")

    mism = [r for r in results if r["verified"] == "MISMATCH"]
    errs = [r for r in results if r["error"]]
    print(f"\nScanned {len(results)}; optimizable {len(good)}; "
          f"reclaimable {human(sum(r['saving'] for r in good))}; "
          f"hash mismatches {len(mism)}; errors {len(errs)}")
    for r in errs:
        print(f"  ERROR {r['path']}: {r['error']}", file=sys.stderr)

    if args.csv:
        fields = ["path", "container", "orig", "new", "saving", "pct", "dropped",
                  "verified", "command", "error"]
        with open(args.csv, "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=fields)
            w.writeheader()
            w.writerows(results)


if __name__ == "__main__":
    main()
