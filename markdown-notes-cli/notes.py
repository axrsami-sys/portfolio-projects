#!/usr/bin/env python3
"""مدیریت یادداشت‌های مارکداون از خط فرمان (فقط کتابخانه استاندارد پایتون)

یادداشت‌ها در یک فایل JSON کنار اسکریپت (notes.json) ذخیره می‌شوند؛
با دستور export می‌توان همه یا بخشی از آن‌ها را به یک فایل .md تمیز خروجی گرفت.

دستورها:
    notes.py add "عنوان" --body "متن..." --tags کار،ایده
    notes.py list [--tag X] [--search کلمه] [--limit N]
    notes.py show <شماره>
    notes.py edit <شماره> [--title ...] [--body ...] [--tags ...]
    notes.py done <شماره>        علامت انجام‌شده
    notes.py delete <شماره> [--yes]
    notes.py export [--out یادداشت‌ها.md] [--tag X]
    notes.py stats
"""

import argparse
import json
import os
import re
import sys
from datetime import datetime

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "notes.json")

FA_DIGITS = str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹")


def fa(n) -> str:
    return str(n).translate(FA_DIGITS)


def load_notes() -> list:
    if not os.path.exists(DB_PATH):
        return []
    with open(DB_PATH, encoding="utf-8") as f:
        return json.load(f)


def save_notes(notes: list) -> None:
    tmp = DB_PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(notes, f, ensure_ascii=False, indent=2)
    os.replace(tmp, DB_PATH)


def next_id(notes: list) -> int:
    return max((n["id"] for n in notes), default=0) + 1


def parse_tags(raw: str | None) -> list:
    if not raw:
        return []
    return [t.strip() for t in re.split(r"[،,]", raw) if t.strip()]


def find_note(notes: list, note_id: int) -> dict | None:
    for n in notes:
        if n["id"] == note_id:
            return n
    return None


def cmd_add(args) -> int:
    notes = load_notes()
    note = {
        "id": next_id(notes),
        "title": args.title,
        "body": args.body or "",
        "tags": parse_tags(args.tags),
        "done": False,
        "created": datetime.now().isoformat(timespec="seconds"),
    }
    notes.append(note)
    save_notes(notes)
    print(f"✅ یادداشت #{fa(note['id'])} ثبت شد: {note['title']}")
    return 0


def cmd_list(args) -> int:
    notes = load_notes()
    if args.tag:
        notes = [n for n in notes if args.tag in n["tags"]]
    if args.search:
        q = args.search
        notes = [n for n in notes if q in n["title"] or q in n["body"]]
    if args.hide_done:
        notes = [n for n in notes if not n["done"]]
    notes = sorted(notes, key=lambda n: n["id"], reverse=True)[: args.limit]
    if not notes:
        print("یادداشتی پیدا نشد.")
        return 0
    for n in notes:
        mark = "✓" if n["done"] else "○"
        tags = " ".join(f"#{t}" for t in n["tags"])
        print(f"{mark} #{fa(n['id'])} {n['title']}  {tags}  ({n['created'][:10]})")
    return 0


def cmd_show(args) -> int:
    note = find_note(load_notes(), args.id)
    if not note:
        print(f"یادداشت #{fa(args.id)} پیدا نشد.", file=sys.stderr)
        return 1
    print(f"# {note['title']}")
    print(f"شماره: {fa(note['id'])} | وضعیت: {'انجام‌شده' if note['done'] else 'باز'}")
    print(f"برچسب‌ها: {', '.join(note['tags']) or '—'}")
    print(f"تاریخ: {note['created']}")
    print()
    print(note["body"] or "(بدون متن)")
    return 0


def cmd_edit(args) -> int:
    notes = load_notes()
    note = find_note(notes, args.id)
    if not note:
        print(f"یادداشت #{fa(args.id)} پیدا نشد.", file=sys.stderr)
        return 1
    if args.title:
        note["title"] = args.title
    if args.body is not None:
        note["body"] = args.body
    if args.tags is not None:
        note["tags"] = parse_tags(args.tags)
    note["updated"] = datetime.now().isoformat(timespec="seconds")
    save_notes(notes)
    print(f"✅ یادداشت #{fa(note['id'])} ویرایش شد.")
    return 0


def cmd_done(args) -> int:
    notes = load_notes()
    note = find_note(notes, args.id)
    if not note:
        print(f"یادداشت #{fa(args.id)} پیدا نشد.", file=sys.stderr)
        return 1
    note["done"] = True
    save_notes(notes)
    print(f"✅ یادداشت #{fa(note['id'])} انجام‌شده علامت خورد.")
    return 0


def cmd_delete(args) -> int:
    notes = load_notes()
    note = find_note(notes, args.id)
    if not note:
        print(f"یادداشت #{fa(args.id)} پیدا نشد.", file=sys.stderr)
        return 1
    if not args.yes:
        ans = input(f"یادداشت «{note['title']}» حذف شود؟ (y/n) ").strip().lower()
        if ans not in ("y", "yes", "بله"):
            print("لغو شد.")
            return 0
    notes = [n for n in notes if n["id"] != args.id]
    save_notes(notes)
    print(f"🗑 یادداشت #{fa(args.id)} حذف شد.")
    return 0


def cmd_export(args) -> int:
    notes = load_notes()
    if args.tag:
        notes = [n for n in notes if args.tag in n["tags"]]
    notes = sorted(notes, key=lambda n: n["id"])
    out = args.out or os.path.join(BASE_DIR, "notes-export.md")
    lines = ["# یادداشت‌ها\n"]
    for n in notes:
        mark = "✅" if n["done"] else "⬜"
        lines.append(f"## {mark} {n['title']}\n")
        if n["tags"]:
            lines.append(" ".join(f"`{t}`" for t in n["tags"]) + "\n")
        if n["body"]:
            lines.append(n["body"] + "\n")
        lines.append(f"*#{n['id']} — {n['created'][:10]}*\n")
    with open(out, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    print(f"✅ {fa(len(notes))} یادداشت در «{out}» ذخیره شد.")
    return 0


def cmd_stats(args) -> int:
    notes = load_notes()
    done = sum(1 for n in notes if n["done"])
    tags: dict[str, int] = {}
    for n in notes:
        for t in n["tags"]:
            tags[t] = tags.get(t, 0) + 1
    print(f"همه یادداشت‌ها: {fa(len(notes))}")
    print(f"انجام‌شده: {fa(done)} | باز: {fa(len(notes) - done)}")
    if tags:
        print("برچسب‌ها:")
        for t, c in sorted(tags.items(), key=lambda kv: -kv[1]):
            print(f"  #{t}: {fa(c)}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="مدیریت یادداشت‌های مارکداون")
    sub = p.add_subparsers(dest="command", required=True)

    a = sub.add_parser("add", help="افزودن یادداشت")
    a.add_argument("title")
    a.add_argument("--body", default="")
    a.add_argument("--tags", default="")
    a.set_defaults(func=cmd_add)

    l = sub.add_parser("list", help="فهرست یادداشت‌ها")
    l.add_argument("--tag", default="")
    l.add_argument("--search", default="")
    l.add_argument("--limit", type=int, default=20)
    l.add_argument("--hide-done", action="store_true")
    l.set_defaults(func=cmd_list)

    s = sub.add_parser("show", help="نمایش یک یادداشت")
    s.add_argument("id", type=int)
    s.set_defaults(func=cmd_show)

    e = sub.add_parser("edit", help="ویرایش یادداشت")
    e.add_argument("id", type=int)
    e.add_argument("--title")
    e.add_argument("--body")
    e.add_argument("--tags")
    e.set_defaults(func=cmd_edit)

    d = sub.add_parser("done", help="علامت انجام‌شده")
    d.add_argument("id", type=int)
    d.set_defaults(func=cmd_done)

    x = sub.add_parser("delete", help="حذف یادداشت")
    x.add_argument("id", type=int)
    x.add_argument("--yes", action="store_true")
    x.set_defaults(func=cmd_delete)

    ex = sub.add_parser("export", help="خروجی مارکداون")
    ex.add_argument("--out", default="")
    ex.add_argument("--tag", default="")
    ex.set_defaults(func=cmd_export)

    st = sub.add_parser("stats", help="آمار یادداشت‌ها")
    st.set_defaults(func=cmd_stats)

    return p


def main(argv=None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
