"""oknte-axis: 基于 OpenCV 的攻略视频/实机录屏抽帧与后摇测时工具 (借鉴 okww-axis/scripts/video_tool.py).

用法:
  python video_probe.py info <video.mp4>
  python video_probe.py frame <video.mp4> --time 12.5 --out frame.jpg
  python video_probe.py sheet <video.mp4> --start 10.0 --end 20.0 --step 0.5 --cols 4 --out sheet.jpg
"""

import argparse
import math
import sys
from pathlib import Path

import cv2
import numpy as np


def open_cap(path: str):
    cap = cv2.VideoCapture(path)
    if not cap.isOpened():
        print(f"ERROR: 无法打开视频: {path}")
        sys.exit(1)
    return cap


def cmd_info(args):
    cap = open_cap(args.video)
    fps = cap.get(cv2.CAP_PROP_FPS) or 0.0
    frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
    w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 0)
    h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0)
    dur = frames / fps if fps > 0 else 0.0
    cap.release()
    print(f"Video: {args.video}")
    print(f"  Resolution: {w}x{h} | FPS: {fps:.3f} | Frames: {frames} | Duration: {dur:.2f}s")


def read_at(cap, sec: float):
    cap.set(cv2.CAP_PROP_POS_MSEC, max(0.0, sec) * 1000.0)
    ok, img = cap.read()
    return img if ok else None


def stamp(img, text: str):
    out = img.copy()
    cv2.rectangle(out, (8, 8), (220, 46), (0, 0, 0), -1)
    cv2.putText(out, text, (16, 36), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (0, 255, 255), 2, cv2.LINE_AA)
    return out


def cmd_frame(args):
    cap = open_cap(args.video)
    img = read_at(cap, args.time)
    cap.release()
    if img is None:
        print(f"ERROR: 读取时刻 {args.time}s 失败")
        sys.exit(1)
    img = stamp(img, f"{args.time:.2f}s")
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    cv2.imencode(".jpg", img, [int(cv2.IMWRITE_JPEG_QUALITY), 92])[1].tofile(args.out)
    print(f"Saved frame -> {args.out}")


def cmd_sheet(args):
    cap = open_cap(args.video)
    times = []
    t = args.start
    while t <= args.end + 1e-6:
        times.append(round(t, 3))
        t += args.step
    tiles = []
    tw, th = args.tile_width, int(args.tile_width * 9 / 16)
    for sec in times:
        img = read_at(cap, sec)
        if img is None:
            continue
        resized = cv2.resize(img, (tw, th), interpolation=cv2.INTER_AREA)
        tiles.append(stamp(resized, f"{sec:.2f}s"))
    cap.release()
    if not tiles:
        print("ERROR: 未抽取到任何帧")
        sys.exit(1)
    cols = max(1, args.cols)
    rows = math.ceil(len(tiles) / cols)
    canvas = np.zeros((rows * th, cols * tw, 3), dtype=np.uint8)
    for idx, tile in enumerate(tiles):
        r, c = divmod(idx, cols)
        canvas[r * th:(r + 1) * th, c * tw:(c + 1) * tw] = tile
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    cv2.imencode(".jpg", canvas, [int(cv2.IMWRITE_JPEG_QUALITY), 88])[1].tofile(args.out)
    print(f"Saved sheet ({len(tiles)} frames, {cols}x{rows}) -> {args.out}")


def main():
    ap = argparse.ArgumentParser(description="oknte-axis 视频抽帧与后摇测时工具")
    sp = ap.add_subparsers(dest="cmd", required=True)
    p_i = sp.add_parser("info")
    p_i.add_argument("video")
    p_i.set_defaults(func=cmd_info)

    p_f = sp.add_parser("frame")
    p_f.add_argument("video")
    p_f.add_argument("--time", type=float, required=True)
    p_f.add_argument("--out", required=True)
    p_f.set_defaults(func=cmd_frame)

    p_s = sp.add_parser("sheet")
    p_s.add_argument("video")
    p_s.add_argument("--start", type=float, required=True)
    p_s.add_argument("--end", type=float, required=True)
    p_s.add_argument("--step", type=float, default=0.5)
    p_s.add_argument("--cols", type=int, default=4)
    p_s.add_argument("--tile-width", type=int, default=480)
    p_s.add_argument("--out", required=True)
    p_s.set_defaults(func=cmd_sheet)

    args = ap.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
