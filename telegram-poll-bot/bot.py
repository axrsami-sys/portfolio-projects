"""ربات نظرسنجی تلگرام (aiogram 3).

ساخت نظرسنجی با دکمه‌های رای، نمایش نتایج زنده با درصد و نوار پیشرفت،
رای قابل تغییر، بستن نظرسنجی توسط سازنده یا مدیر.
نتایج در SQLite ذخیره می‌شود؛ بدون نیاز به دیتابیس خارجی.
"""

import asyncio
import json
import sqlite3
from datetime import datetime

from aiogram import Bot, Dispatcher, F, Router
from aiogram.filters import Command, CommandObject
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
)

CONFIG_PATH = "config.json"
DB_PATH = "polls.db"

with open(CONFIG_PATH, encoding="utf-8") as f:
    CONFIG = json.load(f)

router = Router()


class PollCreate(StatesGroup):
    question = State()
    options = State()


def db():
    conn = sqlite3.connect(DB_PATH)
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute(
        """CREATE TABLE IF NOT EXISTS polls (
               id INTEGER PRIMARY KEY AUTOINCREMENT,
               question TEXT NOT NULL,
               options TEXT NOT NULL,
               creator_id INTEGER NOT NULL,
               chat_id INTEGER NOT NULL,
               message_id INTEGER,
               is_open INTEGER NOT NULL DEFAULT 1,
               created_at TEXT NOT NULL
           )"""
    )
    conn.execute(
        """CREATE TABLE IF NOT EXISTS votes (
               poll_id INTEGER NOT NULL,
               user_id INTEGER NOT NULL,
               option_index INTEGER NOT NULL,
               PRIMARY KEY (poll_id, user_id),
               FOREIGN KEY (poll_id) REFERENCES polls(id)
           )"""
    )
    return conn


def fa_num(n: int) -> str:
    return str(n).translate(str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹"))


def poll_keyboard(poll_id: int, options: list[str]) -> InlineKeyboardMarkup:
    buttons = [
        [InlineKeyboardButton(text=opt, callback_data=f"vote:{poll_id}:{i}")]
        for i, opt in enumerate(options)
    ]
    buttons.append(
        [InlineKeyboardButton(text="📊 نتایج", callback_data=f"res:{poll_id}")]
    )
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def results_text(poll_id: int, question: str, options: list[str]) -> str:
    conn = db()
    try:
        rows = conn.execute(
            "SELECT option_index, COUNT(*) FROM votes WHERE poll_id=? GROUP BY option_index",
            (poll_id,),
        ).fetchall()
    finally:
        conn.close()
    counts = {idx: c for idx, c in rows}
    total = sum(counts.values())
    lines = [f"📊 <b>{question}</b>", ""]
    for i, opt in enumerate(options):
        c = counts.get(i, 0)
        pct = round(c * 100 / total) if total else 0
        bar = "█" * (pct // 10) + "░" * (10 - pct // 10)
        lines.append(f"{opt}\n{bar} {fa_num(pct)}٪ — {fa_num(c)} رای")
    lines.append("")
    lines.append(f"مجموع آرا: {fa_num(total)}")
    return "\n".join(lines)


def is_admin(user_id: int) -> bool:
    return user_id == CONFIG.get("admin_id", 0)


@router.message(Command("start"))
async def cmd_start(message: Message):
    await message.answer(
        "سلام! 👋\n"
        "ربات نظرسنجی هستم.\n\n"
        "• /new — ساخت نظرسنجی جدید\n"
        "• /polls — فهرست نظرسنجی‌های باز\n"
        "• /results — نمایش نتایج یک نظرسنجی\n"
        "• /close — بستن نظرسنجی (فقط سازنده یا مدیر)"
    )


@router.message(Command("new"))
async def cmd_new(message: Message, state: FSMContext):
    await state.set_state(PollCreate.question)
    await message.answer("❓ سوال نظرسنجی را بنویسید:")


@router.message(PollCreate.question)
async def got_question(message: Message, state: FSMContext):
    await state.update_data(question=message.text.strip())
    await state.set_state(PollCreate.options)
    await message.answer(
        "گزینه‌ها را بنویسید؛ هر گزینه در یک خط.\n"
        "حداقل ۲ و حداکثر ۸ گزینه.\n"
        "وقتی تمام شد /done را بفرستید."
    )


@router.message(PollCreate.options, Command("done"))
async def got_options(message: Message, state: FSMContext):
    await message.answer(
        "گزینه‌ها را در یک پیام بفرستید؛ هر گزینه در یک خط.\n"
        "همین که بفرستید، نظرسنجی ساخته می‌شود."
    )


@router.message(PollCreate.options)
async def collect_options(message: Message, state: FSMContext):
    options = [line.strip() for line in message.text.splitlines() if line.strip()]
    if len(options) < 2:
        await message.answer("حداقل ۲ گزینه لازم است. دوباره بفرستید:")
        return
    if len(options) > 8:
        await message.answer("حداکثر ۸ گزینه مجاز است. دوباره بفرستید:")
        return
    data = await state.get_data()
    question = data["question"]
    conn = db()
    try:
        cur = conn.execute(
            "INSERT INTO polls (question, options, creator_id, chat_id, created_at)"
            " VALUES (?, ?, ?, ?, ?)",
            (
                question,
                json.dumps(options, ensure_ascii=False),
                message.from_user.id,
                message.chat.id,
                datetime.now().isoformat(timespec="seconds"),
            ),
        )
        poll_id = cur.lastrowid
        conn.commit()
    finally:
        conn.close()
    await state.clear()
    sent = await message.answer(
        f"📋 <b>{question}</b>\n\nبرای رای دادن روی یک گزینه بزنید.",
        reply_markup=poll_keyboard(poll_id, options),
        parse_mode="HTML",
    )
    conn = db()
    try:
        conn.execute(
            "UPDATE polls SET message_id=? WHERE id=?", (sent.message_id, poll_id)
        )
        conn.commit()
    finally:
        conn.close()
    await message.answer(f"✅ نظرسنجی ساخته شد. شناسه: {fa_num(poll_id)}")


@router.callback_query(F.data.startswith("vote:"))
async def on_vote(callback: CallbackQuery):
    _, poll_id_s, opt_s = callback.data.split(":")
    poll_id, opt_idx = int(poll_id_s), int(opt_s)
    conn = db()
    try:
        row = conn.execute(
            "SELECT question, options, is_open FROM polls WHERE id=?", (poll_id,)
        ).fetchone()
        if row is None:
            await callback.answer("این نظرسنجی پیدا نشد.", show_alert=True)
            return
        question, options_json, is_open = row
        if not is_open:
            await callback.answer("این نظرسنجی بسته شده است.", show_alert=True)
            return
        options = json.loads(options_json)
        conn.execute(
            "INSERT INTO votes (poll_id, user_id, option_index) VALUES (?, ?, ?)"
            " ON CONFLICT(poll_id, user_id) DO UPDATE SET option_index=excluded.option_index",
            (poll_id, callback.from_user.id, opt_idx),
        )
        conn.commit()
    finally:
        conn.close()
    await callback.answer(f"رای شما ثبت شد: {options[opt_idx]}")
    try:
        await callback.message.edit_text(
            results_text(poll_id, question, options),
            reply_markup=poll_keyboard(poll_id, options),
            parse_mode="HTML",
        )
    except Exception:
        pass


@router.callback_query(F.data.startswith("res:"))
async def on_results(callback: CallbackQuery):
    poll_id = int(callback.data.split(":")[1])
    conn = db()
    try:
        row = conn.execute(
            "SELECT question, options FROM polls WHERE id=?", (poll_id,)
        ).fetchone()
    finally:
        conn.close()
    if row is None:
        await callback.answer("این نظرسنجی پیدا نشد.", show_alert=True)
        return
    question, options_json = row
    await callback.answer()
    await callback.message.answer(
        results_text(poll_id, question, json.loads(options_json)),
        parse_mode="HTML",
    )


@router.message(Command("polls"))
async def cmd_polls(message: Message):
    conn = db()
    try:
        rows = conn.execute(
            "SELECT id, question FROM polls WHERE is_open=1 ORDER BY id DESC LIMIT 20"
        ).fetchall()
    finally:
        conn.close()
    if not rows:
        await message.answer("فعلاً نظرسنجی بازی وجود ندارد. با /new یکی بسازید.")
        return
    lines = ["📋 نظرسنجی‌های باز:\n"]
    for pid, q in rows:
        lines.append(f"• {fa_num(pid)} — {q}")
    lines.append("\nبرای دیدن نتایج: /results <شناسه>")
    await message.answer("\n".join(lines))


@router.message(Command("results"))
async def cmd_results(message: Message, command: CommandObject):
    if not command.args or not command.args.strip().isdigit():
        await message.answer("شناسه را هم بفرستید: /results 3")
        return
    poll_id = int(command.args.strip())
    conn = db()
    try:
        row = conn.execute(
            "SELECT question, options FROM polls WHERE id=?", (poll_id,)
        ).fetchone()
    finally:
        conn.close()
    if row is None:
        await message.answer("نظرسنجی با این شناسه پیدا نشد.")
        return
    question, options_json = row
    await message.answer(
        results_text(poll_id, question, json.loads(options_json)),
        parse_mode="HTML",
    )


@router.message(Command("close"))
async def cmd_close(message: Message, command: CommandObject):
    if not command.args or not command.args.strip().isdigit():
        await message.answer("شناسه را هم بفرستید: /close 3")
        return
    poll_id = int(command.args.strip())
    conn = db()
    try:
        row = conn.execute(
            "SELECT creator_id, is_open FROM polls WHERE id=?", (poll_id,)
        ).fetchone()
        if row is None:
            await message.answer("نظرسنجی با این شناسه پیدا نشد.")
            return
        creator_id, is_open = row
        if message.from_user.id != creator_id and not is_admin(message.from_user.id):
            await message.answer("فقط سازنده نظرسنجی یا مدیر می‌تواند آن را ببندد.")
            return
        if not is_open:
            await message.answer("این نظرسنجی قبلاً بسته شده است.")
            return
        conn.execute("UPDATE polls SET is_open=0 WHERE id=?", (poll_id,))
        conn.commit()
    finally:
        conn.close()
    await message.answer(f"🔒 نظرسنجی {fa_num(poll_id)} بسته شد.")


async def main():
    bot = Bot(token=CONFIG["bot_token"])
    dp = Dispatcher()
    dp.include_router(router)
    print("ربات نظرسنجی شروع به کار کرد…")
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
