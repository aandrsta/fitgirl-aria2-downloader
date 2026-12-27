"""Save your links in links.txt, then open run.cmd."""
from __future__ import annotations

import argparse
from collections import defaultdict
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys
import tempfile
from urllib.parse import unquote, quote

import downloader

ROOT = Path(__file__).resolve().parent
LIBRARY = ROOT / "lists"
INBOX = ROOT / "links.txt"
DEFAULT_ROOT = Path(r"D:\Games")
LINK = re.compile(r"https://fuckingfast\.co/([a-z0-9]+)/?#", re.I)
ARCHIVE = re.compile(r"(.+?)(?:\.part(\d{1,6}))?\.rar$|(.+?)\.(7z|zip)(?:\.(\d{1,6}))?$", re.I)
MUSIC = re.compile(r"(?:^|[^a-z0-9])(?:sound[ _.-]*tracks?|ost|music[ _.-]*pack)(?:[^a-z0-9]|$)", re.I)
CREDIT = re.compile(r"[_ .-]*fitgirl-repacks\.site[_ .-]*", re.I)


def reserved_name(name):
    """Check one Windows filename, including on Python versions before 3.13."""
    if re.search(r'[\x00-\x1f<>:"/\\|?*\x7f]', name):
        return True
    if hasattr(os.path, "isreserved"):
        return os.path.isreserved(name)
    if name.endswith((" ", ".")) and name not in (".", ".."):
        return True
    device = name.partition(".")[0].rstrip(" ").upper()
    return bool(re.fullmatch(r"CON|PRN|AUX|NUL|CONIN\$|CONOUT\$|(?:COM|LPT)[1-9\u00b9\u00b2\u00b3]", device))


def safe_name(name):
    if (not name or name in {".", ".."} or name != name.strip() or
            reserved_name(name) or len(name) > 190):
        raise ValueError("Windows can't use this name - " + repr(name[:100]))
    return name


def volume(name):
    # Each language file gets its own pick in the pack menu.
    if name.lower().endswith(".bin") and len(name) > 4:
        return name[:-4], "bin", None
    match = ARCHIVE.fullmatch(name)
    if not match:
        raise ValueError("Unknown file type - " + name)
    stem = match[1] or match[3]
    number = match[2] or match[5]
    kind = (match[4] or "rar").lower()
    if number and int(number) == 0:
        raise ValueError("Part numbers start at 1 - " + name)
    return stem, kind, int(number) if number else None


def parse(text):
    """Pick out links from plain text, bullet lists, or Markdown."""
    groups = defaultdict(dict)
    names, urls, notes = {}, {}, []
    duplicates = skipped = 0
    for line_no, line in enumerate(text.lstrip("\ufeff").splitlines(), 1):
        matches = list(LINK.finditer(line))
        if not matches:
            if re.search(r"https?://", line, re.I):
                notes.append(f"Skipped line {line_no}. Use a link like https://fuckingfast.co/ID#Game.rar")
            continue
        for i, m in enumerate(matches):
            end = matches[i + 1].start() if i + 1 < len(matches) else len(line)
            tail = line[m.end():end]
            result = re.match(r'([^<>"\r\n]+?\.(?:bin|rar|(?:zip|7z)(?:\.\d{1,6})?))(?=$|[\s)\]>,;"\x27])', tail, re.I)
            if not result:
                notes.append(f"Skipped line {line_no}. Check the filename and file type.")
                continue
            name = safe_name(unquote(result[1], errors="strict"))
            if MUSIC.search(name):
                skipped += 1
                continue
            page = "https://fuckingfast.co/" + m[1]
            key = name.casefold()
            if key in names or page in urls:
                if names.get(key) == page:
                    duplicates += 1
                    continue
                raise ValueError(f"Line {line_no} reuses a link or filename with different details - {name}")
            stem, kind, part = volume(name)
            group = (stem.casefold(), kind, part is not None)
            if part in groups[group]:
                raise ValueError(f"Line {line_no} repeats a part number - {name}")
            groups[group][part] = (name, page)
            names[key] = page
            urls[page] = key
    if duplicates:
        notes.append(f"Skipped duplicate links ({duplicates}).")
    if skipped:
        notes.append(f"Skipped soundtrack files ({skipped}).")
    if not groups:
        raise ValueError("No usable links. Keep the filename after #, like https://fuckingfast.co/ID#Game.part01.rar")
    ordered = []
    for entries in groups.values():
        parts = sorted(entries)
        label = entries[parts[0]][0]
        if parts[0] is not None:
            gaps, expected = [], 1
            for n in parts:
                if n != expected:
                    gaps.append(str(expected) if n == expected+1 else f"{expected}-{n-1}")
                expected = n+1
            if gaps:
                notes.append(f"{label} | missing parts - " + ", ".join(gaps[:12]))
        ordered.append([entries[n] for n in parts])
    return ordered, notes


def title_hint(groups):
    main = next((g for g in groups if CREDIT.search(g[0][0])), max(groups, key=len))
    stem = volume(main[0][0])[0]
    title = CREDIT.sub(" ", stem).replace("_", " ")
    title = " ".join(title.split()).strip(" .-")[:80].rstrip(" .")
    return title if title and not reserved_name(title) else "Archive"


def read_text(path):
    if not path.is_file() or path.suffix.lower() != ".txt":
        raise ValueError("Pick an existing .txt file.")
    if path.stat().st_size > 8 * 1024**2:
        raise ValueError("That list is too big. Keep it at 8 MiB or less.")
    raw = path.read_bytes()
    return raw.decode("utf-16" if raw.startswith((b"\xff\xfe", b"\xfe\xff")) else "utf-8-sig")


def read_inbox():
    text = read_text(INBOX)
    if not text.strip():
        raise ValueError("links.txt is empty. Paste your links there and save the file.")
    return parse(text)


def is_junction(path):
    if hasattr(path, "is_junction"):
        return path.is_junction()
    # Older Python versions expose the junction tag through lstat().
    try:
        return path.lstat().st_reparse_tag == stat.IO_REPARSE_TAG_MOUNT_POINT
    except FileNotFoundError:
        return False


def within(folder, name):
    path = folder / safe_name(name)
    if path.is_symlink() or is_junction(path) or path.resolve().parent != folder.resolve():
        raise ValueError(f"Can't use this path safely - {path}")
    return path


def default_root():
    if DEFAULT_ROOT.is_dir():
        return DEFAULT_ROOT
    return Path.home() / "Downloads"


def saved_root(title=None):
    """Remember each game's location, even after another game uses a different drive."""
    if title:
        record = within(LIBRARY, title + ".path")
        if record.is_file():
            return Path(record.read_text(encoding="utf-8").strip())
        # Lists made before the folder prompt didn't store a path.
        if within(LIBRARY, title + ".txt").is_file():
            for root in (DEFAULT_ROOT, DEFAULT_ROOT / "FitGirl", Path(r"D:\FG-Downloader")):
                if (root / title).is_dir():
                    return root
    recent = max((p for p in LIBRARY.glob("*.path") if p.is_file() and not p.is_symlink()),
                 key=lambda p: p.stat().st_mtime_ns, default=None)
    if recent:
        root = Path(recent.read_text(encoding="utf-8").strip())
        if root.is_absolute() and root.is_dir():
            return root
    return default_root()


def choose_folder(title, items):
    default = saved_root(title)
    print(f"\nEnter a parent folder. We'll add {title} for you.")
    while True:
        text = input(f"Download path [Enter = {default}] > ").strip()
        try:
            if text:
                raw = os.path.expandvars(text.strip('"'))
                root = Path(raw).expanduser()
            else:
                root = default
            if not root.is_absolute() or str(root).startswith(("\\\\?\\", "\\\\.\\")):
                raise ValueError(r"Use a full folder path, like E:\Games.")
            if any(reserved_name(part) for part in root.parts[1:]):
                raise ValueError("That path contains a name Windows can't use.")
            root = root.resolve()
            folder = within(root, title)
            # Check the right drive even when the requested folder doesn't exist yet.
            existing = next((p for p in (folder, *folder.parents) if p.exists()), None)
            if existing is None:
                raise ValueError("Can't find that drive. Check the path and try again.")
            if not existing.is_dir():
                raise ValueError(f"That's a file, not a folder - {existing}")
            free = shutil.disk_usage(existing).free
            pending = remaining(folder, items)
        except (ValueError, OSError) as exc:
            print(f"Can't use that folder. {exc}")
            continue
        if root != default and (default / title).is_dir():
            print(f"Your old files will stay in {default / title}. Nothing will be moved.")
        return folder, pending, free


def flatten(groups):
    return [pair for group in groups for pair in group]


def show(groups, notes):
    count = len(flatten(groups))
    files = "file" if count == 1 else "files"
    packs = "pack" if len(groups) == 1 else "packs"
    print(f"\n{count} {files}  |  {len(groups)} {packs}")
    for index, group in enumerate(groups, 1):
        stem, kind, _ = volume(group[0][0])
        label = CREDIT.sub(" ", stem).strip(" ._-") or stem
        print(f" {index:>3}. {label}  |  {len(group)} x {kind.upper()}")
    for detail in notes[:10]:
        print("  !", detail)
    if len(notes) > 10:
        print(f"  ! {len(notes) - 10} more warnings. Check your list.")


def select(groups, choice):
    if not choice or choice.lower() == "all":
        return flatten(groups)
    tokens = re.split(r"[\s,]+", choice.strip())
    if not all(token.isdecimal() and 1 <= int(token) <= len(groups) for token in tokens):
        raise ValueError("Pick pack numbers from the list, like 1,3 or type all.")
    chosen = set(map(int, tokens))
    return flatten([g for i, g in enumerate(groups, 1) if i in chosen])


def save(title, groups):
    """Save the page links so we can get fresh download links later."""
    target = within(LIBRARY, title + ".txt")
    items = flatten(groups)
    if target.exists():
        old, _ = parse(read_text(target))
        if set(flatten(old)) != set(items):
            raise ValueError("That name already belongs to another list. Try adding the game version.")
        return
    body = "".join(page + "#" + quote(name, safe="._-()") + "\n" for name, page in items)
    with target.open("x", encoding="utf-8") as f:
        f.write(body)


def last_selection(title, groups):
    file = within(LIBRARY, title + ".selection")
    if not file.is_file():
        return "all"
    saved = set(file.read_text(encoding="utf-8").splitlines())
    indexes = [str(i) for i, group in enumerate(groups, 1) if group[0][0] in saved]
    return ",".join(indexes) if 0 < len(indexes) < len(groups) else "all"


def remaining(folder, items):
    pending = []
    for name, url in items:
        path = within(folder, name)
        if len(str(path) + ".partial.aria2") >= 255:
            raise ValueError("That path is too long. Try a shorter folder name.")
        for suffix in (".partial", ".partial.aria2", ".aria2"):
            extra = within(folder, name + suffix)
            if extra.exists() and not extra.is_file():
                raise ValueError(f"Expected a file here - {extra}")
        if not path.exists():
            pending.append((name, url))
        elif not downloader.valid_file(path, name) or Path(str(path) + ".aria2").exists():
            raise RuntimeError(f"This file looks incomplete or invalid. Left it alone - {path}")
    return pending


def matching_title(groups):
    """Reuse a custom folder name when links.txt matches a saved list."""
    hint = title_hint(groups)
    items = set(flatten(groups))
    for file in sorted(LIBRARY.glob("*.txt"), key=lambda p: p.stat().st_mtime, reverse=True):
        try:
            old, _ = parse(read_text(within(LIBRARY, file.name)))
        except (OSError, ValueError):
            continue
        if set(flatten(old)) == items:
            return file.stem
    return hint


def prepare(groups, notes):
    show(groups, notes)
    hint = matching_title(groups)
    title = input(f"\nGame folder [Enter = {hint}] > ").strip() or hint
    title = safe_name(title)
    answer = ""
    if len(groups) > 1:
        default = last_selection(title, groups)
        answer = input(f"Pick packs (e.g. 1,3 or all) [Enter = {default}] > ").strip() or default
    items = select(groups, answer)
    folder, pending, free = choose_folder(title, items)
    print(f"\nSaving to {folder}")
    print(f"{len(items) - len(pending)} already here  |  {len(pending)} left  |  {free / downloader.GIB:.1f} GiB free")
    if not pending:
        print("You've already got all the files you picked.")
        return 0
    print("1/2/3 = parts at once  |  T = test a link  |  S = save only  |  0 = cancel")
    action = input("Your pick [Enter = 3] > ").strip().lower() or "3"
    if action == "0":
        return 0
    if action not in ("1", "2", "3", "t", "s"):
        raise ValueError("Pick 1, 2, 3, T, S or 0.")
    try:
        folder.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryFile(dir=folder):
            pass
    except OSError as exc:
        raise RuntimeError(f"Can't write to {folder}. Pick a different folder and try again.") from exc
    save(title, groups)
    within(LIBRARY, title + ".path").write_text(str(folder.parent), encoding="utf-8")
    selected = set(items)
    within(LIBRARY, title + ".selection").write_text(
        "".join(group[0][0] + "\n" for group in groups if group[0] in selected), encoding="utf-8")
    print(f"Saved {title}. Keep the same links.txt to resume later.")
    if action == "s":
        return 0
    if not downloader.ARIA.is_file():
        raise FileNotFoundError(f"Couldn't find aria2c at {downloader.ARIA}")
    print("Keep the Chrome tab open. If you see a verification prompt, follow it.")
    with downloader.browser() as tab:
        # Another queue may have finished some of these while we waited.
        pending = remaining(folder, items)
        if not pending:
            print("You've already got all the files you picked.")
            return 0
        if action == "t":
            tab.test = True
            tab.resolve(pending[0][1])
            print("Link works. This was a test, so nothing was downloaded.")
            return 0
        return downloader.transfer(tab, pending, int(action), folder)


def menu():
    while True:
        print("\n FitGirl FuckingFast Downloader")
        print("  1. Start or resume from links.txt")
        print("  2. Edit links.txt in Notepad")
        print("  3. Open saved lists")
        print("  4. Open the last download folder")
        print("  0. Quit")
        choice = input("\nPick an option [Enter = 1] > ").strip() or "1"
        if choice == "0":
            return 0
        if choice == "1":
            try:
                groups, notes = read_inbox()
            except (ValueError, OSError) as exc:
                print(f"{exc}\nPick 2 to edit links.txt, then save it and try again.")
                continue
            return prepare(groups, notes)
        if choice == "2":
            if not INBOX.exists():
                INBOX.touch()
            subprocess.Popen(["notepad.exe", str(INBOX)])
            continue
        if choice == "3":
            print("To resume an older game, copy its list into links.txt and pick 1.")
            os.startfile(LIBRARY)
            continue
        if choice == "4":
            root = saved_root()
            if root.is_dir():
                os.startfile(root)
            else:
                print("No download folder yet. Start a download first.")
            continue
        print("Pick a number from the menu.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="check links.txt offline")
    args = parser.parse_args()
    if not INBOX.exists():
        INBOX.touch()
    if args.check:
        show(*read_inbox())
        return 0
    LIBRARY.mkdir(exist_ok=True)
    return menu()


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (EOFError, KeyboardInterrupt):
        print("\nStopped. Open run.cmd with the same links.txt to resume.")
        sys.exit(130)
    except Exception as exc:
        print(f"\nCouldn't finish. {exc}")
        sys.exit(1)
