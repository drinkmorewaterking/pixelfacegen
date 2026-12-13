#!/usr/bin/env python3
"""
EHM auto faces: reads your newest UNCOMPRESSED EHM 1 save directly (no Editor)
and gives a face to every player who doesn't have one yet. Meant to run from
Steam's launch options right before the game starts (see "EHM Faces Launcher.bat").

How it reads the save (worked out from real saves, checked against the Editor):
  .sav  = int compressed(0) | int 22 | int count | count x {uint pos, uint size, char[260] name}
  database.zdb (inside the save) holds:
    first names  : int count, then {int id, int uid, int len, utf16[len], 7 bytes}
    second names : same layout, right after
    people       : 124-byte records; at the name field: int first_id, int second_id,
                   short day_of_year (0-based), short year, byte leap.
                   The int 28 bytes before the name field is negative for players.
Faces are the Hockey Nation Manager art, seeded from name + birth date, so a
player always gets the same face. Existing pictures (from any face pack) are never
touched: a player who already has a picture keeps it. Works with any database or
era, because everything comes from the save itself.
"""
import argparse
import datetime
import glob
import hashlib
import os
import random
import re
import struct
import subprocess
import sys
import time
import zipfile

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import facecore as fc  # noqa: E402

DOCS = os.path.join(os.path.expanduser("~"), "Documents", "Sports Interactive", "EHM")
DEFAULT_GAMES = os.path.join(DOCS, "games")
DEFAULT_PLAYERS = r"C:\Program Files (x86)\Steam\steamapps\common\Eastside Hockey Manager\data\pictures\players"
RECORD = 124
PLAYER_FLAG_OFF = -28


# ----------------------------------------------------------------- save file

def read_index(f):
    compressed, _flag, count = struct.unpack("<3i", f.read(12))
    if compressed != 0:
        return None
    index = {}
    for _ in range(count):
        pos, size = struct.unpack("<II", f.read(8))
        name = f.read(260).split(b"\0")[0].decode("latin1")
        index[name] = (pos, size)
    return index


def newest_uncompressed_save(folder):
    for path in sorted(glob.glob(os.path.join(folder, "*.sav")), key=os.path.getmtime, reverse=True):
        with open(path, "rb") as f:
            if struct.unpack("<i", f.read(4))[0] == 0:
                return path
    return None


def season_of(index):
    years = [int(m.group(1)) for n, (_, size) in index.items()
             if (m := re.match(r"fixtures_(\d{4})\.tmp$", n)) and size > 4]
    return max(years) if years else datetime.date.today().year


# ----------------------------------------------------------------- database

def _i32(buf, offs):
    b = buf
    return (b[offs].astype(np.int64) | (b[offs + 1].astype(np.int64) << 8) |
            (b[offs + 2].astype(np.int64) << 16) | (b[offs + 3].astype(np.int64) << 24)).astype(np.int32)


def name_tables(z):
    """The two long {id, uid, len, utf16, 7 bytes} tables: first names, then second names."""
    buf = np.frombuffer(z, dtype=np.uint8)
    n = len(z) - 64
    p = np.arange(0, n, dtype=np.int64)
    ids = _i32(buf, p)
    lens = _i32(buf, p + 8)
    ok = (ids == 0) & (lens > 0) & (lens < 40)
    tables = []
    for start in np.nonzero(ok)[0]:
        start = int(start)
        count = struct.unpack_from("<i", z, start - 4)[0]
        if not (500 < count < 500000):
            continue
        out, q = [], start
        try:
            for i in range(count):
                rid, _uid, ln = struct.unpack_from("<iii", z, q)
                if rid != i or not (0 <= ln < 100):
                    raise ValueError
                out.append(z[q + 12:q + 12 + 2 * ln].decode("utf-16-le").replace("\t", " ").strip())
                q += 12 + 2 * ln + 7
        except (ValueError, struct.error, UnicodeDecodeError):
            continue
        tables.append((start, out))
        if len(tables) == 2:
            break
    if len(tables) < 2:
        raise RuntimeError("couldn't find the name tables in this save")
    return tables[0][1], tables[1][1]


def people(z, first, second):
    """Every person: (first, last, day, month, year, is_player)."""
    buf = np.frombuffer(z, dtype=np.uint8)
    p = np.arange(64, len(z) - 16, dtype=np.int64)
    f = _i32(buf, p)
    s = _i32(buf, p + 4)
    day = buf[p + 8].astype(np.int32) | (buf[p + 9].astype(np.int32) << 8)
    year = buf[p + 10].astype(np.int32) | (buf[p + 11].astype(np.int32) << 8)
    m = (f >= 0) & (f < len(first)) & (s >= 0) & (s < len(second)) & (day < 366) & (year > 1900) & (year < 2100) & (buf[p + 12] <= 1)
    hits = p[m]
    # Record size: the most common spacing between hits (124 bytes in EHM 1 saves so far).
    gaps = np.diff(hits)
    gaps = gaps[(gaps >= 60) & (gaps <= 600)]
    stride = int(np.bincount(gaps).argmax()) if len(gaps) else RECORD
    # The people table: the biggest cluster of hits that sit on one 124-byte grid
    # (deleted people leave gaps, so stretches on the same grid are joined).
    phase = np.bincount((hits % stride).astype(np.int64), minlength=stride).argmax()
    grid = np.sort(hits[hits % stride == phase])
    if len(grid) < 1000:
        raise RuntimeError("couldn't find the people table in this save")
    cuts = np.nonzero(np.diff(grid) > 60 * stride)[0]
    bounds = np.concatenate(([0], cuts + 1, [len(grid)]))
    # Keep every real stretch of the table (stray lone matches elsewhere are dropped).
    segs = [(int(grid[bounds[i]]), int(grid[bounds[i + 1] - 1])) for i in range(len(bounds) - 1)
            if bounds[i + 1] - bounds[i] >= 20]
    first_rec, last_rec = min(a for a, _ in segs), max(b for _, b in segs)
    out = []
    for q in range(first_rec, last_rec + 1, stride):
        fi, si = struct.unpack_from("<ii", z, q)
        d, y = struct.unpack_from("<hh", z, q + 8)
        if not (0 <= fi < len(first) and 0 <= si < len(second) and 0 <= d < 366 and 1900 < y < 2100):
            continue
        flag = struct.unpack_from("<i", z, q + PLAYER_FLAG_OFF)[0]
        born = datetime.date(y, 1, 1) + datetime.timedelta(days=d)
        out.append((first[fi], second[si], born.day, born.month, born.year, flag < 0))
    # Sanity check on the player flag: if it doesn't look like a players/staff split
    # (other EHM versions may lay records out differently), give everyone a face.
    share = sum(1 for x in out if x[5]) / max(1, len(out))
    if not 0.3 < share < 0.97:
        out = [x[:5] + (True,) for x in out]
    return out


# ----------------------------------------------------------------- faces

def file_name(first, last, d, m, y):
    safe = re.sub(r"\s+", "_", f"{first} {last}".strip())
    safe = re.sub(r'[<>:"/\\|?*]', "", safe)
    return f"{safe}_{d}_{m}_{y}.png"


def make_face(first, last, d, m, y, season, wild):
    key = f"{first} {last}|{d}|{m}|{y}".encode("utf-8")
    seed = int.from_bytes(hashlib.sha256(key).digest()[:8], "big")
    gn = fc.random_genome(random.Random(seed), age=season - y, wild=wild)
    return fc.render_image(gn).quantize(colors=255, method=2, dither=0)


def players_folder(game):
    """data\\pictures\\players next to the game exe Steam launched (or the default install)."""
    if game:
        root = os.path.dirname(os.path.abspath(game))
        if os.path.isdir(os.path.join(root, "data")):
            return os.path.join(root, "data", "pictures", "players")
    return DEFAULT_PLAYERS


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--save", help="a specific .sav (default: newest uncompressed save)")
    ap.add_argument("--games", default=DEFAULT_GAMES)
    ap.add_argument("--game", help="the game exe Steam passes in (used to find the install)")
    ap.add_argument("--out", default=None)
    ap.add_argument("--wild", type=int, choices=[0, 1, 2], default=1)
    ap.add_argument("--list", action="store_true", help="just print the players found")
    ap.add_argument("--background", action="store_true", help=argparse.SUPPRESS)
    a = ap.parse_args()
    t0 = time.time()
    a.out = a.out or players_folder(a.game)
    os.makedirs(a.out, exist_ok=True)
    path = a.save or newest_uncompressed_save(a.games)
    if not path:
        print("No uncompressed save found (turn off 'Save Compressed' in EHM's preferences).")
        return
    with open(path, "rb") as f:
        index = read_index(f)
        if index is None or "database.zdb" not in index:
            print(f"{os.path.basename(path)} is compressed; skipping.")
            return
        pos, size = index["database.zdb"]
        f.seek(pos)
        z = f.read(size)
    season = season_of(index)
    first, second = name_tables(z)
    folks = people(z, first, second)
    players = [x for x in folks if x[5]]
    print(f"{os.path.basename(path)}: season {season}, {len(players)} players ({len(folks)} people)")
    if a.list:
        for x in players:
            print(file_name(*x[:5]))
        return
    have = set(os.listdir(a.out))
    todo, seen = [], set()
    for first_name, last_name, d, m, y, _ in players:
        fn = file_name(first_name, last_name, d, m, y)
        if fn not in have and fn not in seen:
            seen.add(fn)
            todo.append((fn, first_name, last_name, d, m, y))
    # A big first run (a new save or database) would hold up the game for minutes,
    # so it carries on in the background while the game starts.
    if len(todo) > 300 and not a.background:
        args = [sys.executable, os.path.abspath(__file__), "--background", "--out", a.out, "--save", path, "--wild", str(a.wild)]
        flags = 0x00000008 | 0x00000200 if os.name == "nt" else 0   # DETACHED_PROCESS | NEW_PROCESS_GROUP
        subprocess.Popen(args, creationflags=flags, close_fds=True)
        print(f"Drawing {len(todo)} faces in the background (a few minutes); they appear as they're made.")
        return
    for fn, first_name, last_name, d, m, y in todo:
        make_face(first_name, last_name, d, m, y, season, a.wild).save(os.path.join(a.out, fn))
    print(f"{len(todo)} new faces in {time.time() - t0:.1f}s")


if __name__ == "__main__":
    try:
        main()
    except Exception as e:  # never block the game from starting
        print(f"Face update skipped: {e}")
