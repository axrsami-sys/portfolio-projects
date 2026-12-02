"""ربات جذب مشتری (لید) تلگرام — aiogram 3.

مشتری خدمت موردنظر، بودجه و توضیح کار را مرحله‌به‌مرحله وارد می‌کند؛
اطلاعات در SQLite ذخیره و برای مدیر ارسال می‌شود.
"""

import asyncio
import csv
import io
import json
import sqlite3
from datetime import datetime

from aiogram import Bot, Dispatcher, F, Router
from aiogram.filters import Command, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    BufferedInputFile,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
)

CONFIG_PATH = "config.json"

SERVICES = [
    ("🖋️", "تولید محتوا"),
    ("🌐", "ترجمه"),
    ("💻", "برنامه‌نویسی"),
    ("🎨", "طراحی گرافیک"),
    ("📣", "مدیریت شبکه‌های اجتماعی"),
    ("📊", "دستیار مجازی"),
    ("❓", "سایر"),
]

BUDGETS = [
    "زیر ۱ میلیون تومان",
    "۱ تا ۳ میلیون تومان",
    "۳ تا ۱۰ میلیون تومان",
    "بالای ۱۰ میلیون تومان",
    "هنوز نمی‌دانم",
]


class LeadForm(StatesGroup):
    service = State()
    budget = State()
    description = State()
    name = State()
    contact = State()


def load_config() -> dict:
    with open(CONFIG_PATH, encoding="utf-8") as f:
        return json.load(f)


def init_db(db_path: str) -> sqlite3.Connection:
    conn = sqlite3.connect(db_path)
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS leads (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            service TEXT NOT NULL,
            budget TEXT NOT NULL,
            description TEXT NOT NULL,
            name TEXT NOT NULL,
            contact TEXT NOT NULL,
            created_at TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'new'
        )
        """
    )
    conn.commit()
    return conn


def service_keyboard() -> InlineKeyboardMarkup:
    rows = [
        [InlineKeyboardButton(text=f"{icon} {name}", callback_data=f"svc:{name}")]
        for icon, name in SERVICES
    ]
    return InlineKeyboardMarkup(inline_keyboard=rows)


def budget_keyboard() -> InlineKeyboardMarkup:
    rows = [
        [InlineKeyboardButton(text=b, callback_data=f"bud:{b}")] for b in BUDGETS
    ]
    return InlineKeyboardMarkup(inline_keyboard=rows)


def lead_summary(data: dict) -> str:
    return (
        "🆕 لید جدید\n\n"
        f"👤 نام: {data['name']}\n"
        f"📞 تماس: {data['contact']}\n"
        f"🛠️ خدمت: {data['service']}\n"
        f"💰 بودجه: {data['budget']}\n"
        f"📝 توضیح: {data['description']}"
    )


router = Router()
db: sqlite3.Connection
config: dict


@router.message(Command("start"))
async def cmd_start(message: Message, state: FSMContext) -> None:
    await state.clear()
    await message.answer(
        "سلام! 👋\n\n"
        "می‌خواهید سفارش ثبت کنید؟ چند سؤال کوتاه می‌پرسم تا درخواست شما "
        "به مدیر برسد.\n\n"
        "اول: چه خدمتی نیاز دارید؟",
        reply_markup=service_keyboard(),
    )
    await state.set_state(LeadForm.service)


@router.callback_query(F.data.startswith("svc:"), StateFilter(LeadForm.service))
async def choose_service(callback, state: FSMContext) -> None:
    service = callback.data.split(":", 1)[1]
    await state.update_data(service=service)
    await callback.message.edit_text(
        f"خدمت انتخاب شد: {service}\n\n💰 بودجه تقریبی شما چقدر است؟",
        reply_markup=budget_keyboard(),
    )
    await state.set_state(LeadForm.budget)
    await callback.answer()


@router.callback_query(F.data.startswith("bud:"), StateFilter(LeadForm.budget))
async def choose_budget(callback, state: FSMContext) -> None:
    budget = callback.data.split(":", 1)[1]
    await state.update_data(budget=budget)
    await callback.message.edit_text(
        f"بودجه: {budget}\n\n📝 کار موردنظرتان را در چند جمله توضیح دهید:"
    )
    await state.set_state(LeadForm.description)
    await callback.answer()


@router.message(StateFilter(LeadForm.description))
async def get_description(message: Message, state: FSMContext) -> None:
    if len(message.text.strip()) < 5:
        await message.answer("لطفاً توضیح کامل‌تری بنویسید (حداقل چند کلمه).")
        return
    await state.update_data(description=message.text.strip())
    await message.answer("👤 نام شما چیست؟")
    await state.set_state(LeadForm.name)


@router.message(StateFilter(LeadForm.name))
async def get_name(message: Message, state: FSMContext) -> None:
    if len(message.text.strip()) < 2:
        await message.answer("نام معتبری وارد کنید.")
        return
    await state.update_data(name=message.text.strip())
    await message.answer(
        "📞 شماره موبایل یا آیدی تلگرام خود را بنویسید تا برای هماهنگی تماس بگیریم:"
    )
    await state.set_state(LeadForm.contact)


@router.message(StateFilter(LeadForm.contact))
async def get_contact(message: Message, state: FSMContext) -> None:
    data = await state.get_data()
    data["contact"] = message.text.strip()
    data["user_id"] = message.from_user.id
    data["created_at"] = datetime.now().strftime("%Y-%m-%d %H:%M")

    db.execute(
        "INSERT INTO leads (user_id, service, budget, description, name, contact, created_at)"
        " VALUES (?, ?, ?, ?, ?, ?, ?)",
        (
            data["user_id"],
            data["service"],
            data["budget"],
            data["description"],
            data["name"],
            data["contact"],
            data["created_at"],
        ),
    )
    db.commit()

    await message.answer(
        "✅ درخواست شما ثبت شد!\n\n"
        "به‌زودی برای هماهنگی با شما تماس می‌گیریم. "
        "اگر سؤال دیگری دارید همین‌جا بنویسید."
    )
    admin_id = config.get("admin_id")
    if admin_id:
        try:
            await message.bot.send_message(admin_id, lead_summary(data))
        except Exception:
            pass
    await state.clear()


@router.message(Command("cancel"))
async def cmd_cancel(message: Message, state: FSMContext) -> None:
    await state.clear()
    await message.answer("فرم لغو شد. برای شروع دوباره /start را بزنید.")


@router.message(Command("leads"))
async def cmd_leads(message: Message) -> None:
    if message.from_user.id != config.get("admin_id"):
        await message.answer("این دستور فقط برای مدیر است.")
        return
    rows = db.execute(
        "SELECT id, name, service, budget, status, created_at FROM leads"
        " ORDER BY id DESC LIMIT 20"
    ).fetchall()
    if not rows:
        await message.answer("هنوز لیدی ثبت نشده است.")
        return
    lines = ["📋 آخرین لیدها:\n"]
    for row in rows:
        lead_id, name, service, budget, status, created = row
        mark = "🆕" if status == "new" else "✔️"
        lines.append(
            f"{mark} #{lead_id} — {name} | {service} | {budget} | {created}"
        )
    lines.append("\nبرای جزئیات یک لید: /lead <شماره>")
    await message.answer("\n".join(lines))


@router.message(Command("lead"))
async def cmd_lead(message: Message) -> None:
    if message.from_user.id != config.get("admin_id"):
        await message.answer("این دستور فقط برای مدیر است.")
        return
    parts = message.text.split()
    if len(parts) != 2 or not parts[1].isdigit():
        await message.answer("مثال: /lead 3")
        return
    row = db.execute(
        "SELECT name, contact, service, budget, description, created_at, status"
        " FROM leads WHERE id = ?",
        (int(parts[1]),),
    ).fetchone()
    if not row:
        await message.answer("لیدی با این شماره پیدا نشد.")
        return
    name, contact, service, budget, description, created, status = row
    await message.answer(
        f"🆔 لید #{parts[1]} — وضعیت: {status}\n\n"
        f"👤 نام: {name}\n📞 تماس: {contact}\n"
        f"🛠️ خدمت: {service}\n💰 بودجه: {budget}\n"
        f"📝 توضیح: {description}\n🕐 ثبت: {created}"
    )


@router.message(Command("done"))
async def cmd_done(message: Message) -> None:
    if message.from_user.id != config.get("admin_id"):
        await message.answer("این دستور فقط برای مدیر است.")
        return
    parts = message.text.split()
    if len(parts) != 2 or not parts[1].isdigit():
        await message.answer("مثال: /done 3")
        return
    cur = db.execute(
        "UPDATE leads SET status = 'done' WHERE id = ?", (int(parts[1]),)
    )
    db.commit()
    if cur.rowcount:
        await message.answer(f"لید #{parts[1]} به‌عنوان رسیدگی‌شده علامت خورد. ✔️")
    else:
        await message.answer("لیدی با این شماره پیدا نشد.")


@router.message(Command("export"))
async def cmd_export(message: Message) -> None:
    if message.from_user.id != config.get("admin_id"):
        await message.answer("این دستور فقط برای مدیر است.")
        return
    rows = db.execute(
        "SELECT id, name, contact, service, budget, description, created_at, status"
        " FROM leads ORDER BY id"
    ).fetchall()
    if not rows:
        await message.answer("هنوز لیدی ثبت نشده است.")
        return
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        ["id", "name", "contact", "service", "budget", "description", "created_at", "status"]
    )
    writer.writerows(rows)
    file = BufferedInputFile(
        buf.getvalue().encode("utf-8-sig"), filename="leads.csv"
    )
    await message.answer_document(file, caption="📥 خروجی CSV همه لیدها")


async def main() -> None:
    global db, config
    config = load_config()
    db = init_db(config.get("db_path", "leads.db"))
    bot = Bot(token=config["bot_token"])
    dp = Dispatcher()
    dp.include_router(router)
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
