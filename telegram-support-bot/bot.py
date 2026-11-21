# -*- coding: utf-8 -*-
"""ربات پشتیبانی تلگرام — تیکت‌گذاری با aiogram 3.

کاربر با ارسال پیام به ربات یک تیکت پشتیبانی باز می‌کند.
ادمین تیکت‌ها را می‌بیند، پاسخ می‌دهد و آن‌ها را می‌بندد یا باز می‌کند.
همهٔ تیکت‌ها و پیام‌ها در یک پایگاه‌دادهٔ SQLite محلی ذخیره می‌شوند.

اجرا:
    python bot.py
(قبل از آن، config.json را طبق config.example.json پر کنید.)
"""

import asyncio
import html
import logging
import sys

from aiogram import Bot, Dispatcher, F, Router
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import Command, CommandObject, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import CallbackQuery, Message

from config import ConfigError, load_config
from database import (
    STATUS_ANSWERED,
    STATUS_CLOSED,
    STATUS_LABELS_FA,
    STATUS_OPEN,
    Database,
)
from keyboards import (
    admin_ticket_keyboard,
    cancel_keyboard,
    new_ticket_notification_keyboard,
    ticket_list_keyboard,
    user_ticket_keyboard,
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
logger = logging.getLogger("support_bot")

router = Router()

# این‌ها در main مقداردهی می‌شوند تا همهٔ هندلرها به آن‌ها دسترسی داشته باشند.
db: Database | None = None
ADMIN_ID: int = 0


# ---------- وضعیت‌های گفت‌وگو (FSM) ----------

class AdminReply(StatesGroup):
    """ادمین در حال نوشتن پاسخ برای یک تیکت است."""
    waiting_for_reply = State()


class NewTicket(StatesGroup):
    """کاربر خواسته تیکت جدید باز کند (حتی اگر تیکت باز دارد)."""
    waiting_for_message = State()


# ---------- ابزارهای کمکی ----------

def is_admin(user_id: int) -> bool:
    return user_id == ADMIN_ID


def user_display_name(message: Message) -> str:
    """نام نمایشی کاربر از روی پروفایل تلگرامش."""
    name = message.from_user.full_name.strip()
    if message.from_user.username:
        name += f" (@{message.from_user.username})"
    return name


def extract_content(message: Message) -> tuple[str, str, str | None]:
    """نوع، متن و file_id پیام را برمی‌گرداند.

    خروجی: (msg_type, text, file_id)
    msg_type یکی از: text | photo | document | video | voice | sticker
    """
    if message.photo:
        return "photo", message.caption or "", message.photo[-1].file_id
    if message.document:
        return "document", message.caption or message.document.file_name or "", message.document.file_id
    if message.video:
        return "video", message.caption or "", message.video.file_id
    if message.voice:
        return "voice", "", message.voice.file_id
    if message.sticker:
        return "sticker", message.sticker.emoji or "", message.sticker.file_id
    return "text", message.text or "", None


async def send_stored_message(bot: Bot, chat_id: int, row) -> None:
    """یک پیام ذخیره‌شده در دیتابیس را دوباره برای چت موردنظر می‌فرستد."""
    sender = "👤 کاربر" if row["sender"] == "user" else "🛡 پشتیبانی"
    caption = f"{sender} — {row['created_at']}"
    text = row["text"] or ""
    file_id = row["file_id"]

    if row["msg_type"] == "text":
        await bot.send_message(chat_id, f"{caption}\n\n{html.escape(text)}", parse_mode="HTML")
    elif row["msg_type"] == "photo":
        await bot.send_photo(chat_id, file_id, caption=f"{caption}\n{text}" if text else caption)
    elif row["msg_type"] == "document":
        await bot.send_document(chat_id, file_id, caption=f"{caption}\n{text}" if text else caption)
    elif row["msg_type"] == "video":
        await bot.send_video(chat_id, file_id, caption=f"{caption}\n{text}" if text else caption)
    elif row["msg_type"] == "voice":
        await bot.send_voice(chat_id, file_id, caption=caption)
    elif row["msg_type"] == "sticker":
        await bot.send_sticker(chat_id, file_id)
        await bot.send_message(chat_id, caption)
    else:
        await bot.send_message(chat_id, f"{caption}\n\n{html.escape(text)}", parse_mode="HTML")


def ticket_summary(ticket) -> str:
    """خلاصهٔ متنی یک تیکت برای نمایش به ادمین یا کاربر."""
    status = STATUS_LABELS_FA.get(ticket["status"], ticket["status"])
    return (
        f"🎫 <b>تیکت #{ticket['id']}</b>\n"
        f"وضعیت: {status}\n"
        f"کاربر: {html.escape(ticket['user_name'])} (کد: <code>{ticket['user_id']}</code>)\n"
        f"ایجاد: {ticket['created_at']} | آخرین تغییر: {ticket['updated_at']}\n\n"
        f"اولین پیام:\n{html.escape(ticket['first_message'])}"
    )


async def notify_admin_new_ticket(bot: Bot, ticket_id: int, ticket, message: Message) -> None:
    """اعلان تیکت جدید برای ادمین + ارسال خود پیام کاربر."""
    text = (
        f"🆕 <b>تیکت جدید #{ticket_id}</b>\n"
        f"از: {html.escape(ticket['user_name'])} (کد: <code>{ticket['user_id']}</code>)"
    )
    await bot.send_message(
        ADMIN_ID,
        text,
        parse_mode="HTML",
        reply_markup=new_ticket_notification_keyboard(ticket_id),
    )
    # خود پیام کاربر (متن یا فایل) را بدون تغییر برای ادمین می‌فرستیم.
    await message.copy_to(ADMIN_ID)


async def notify_admin_new_message(bot: Bot, ticket_id: int, message: Message) -> None:
    """اعلان پیام جدید روی یک تیکت باز برای ادمین."""
    await bot.send_message(
        ADMIN_ID,
        f"💬 پیام جدید روی <b>تیکت #{ticket_id}</b>",
        parse_mode="HTML",
        reply_markup=admin_ticket_keyboard(ticket_id, STATUS_OPEN),
    )
    await message.copy_to(ADMIN_ID)


# ---------- دستورات عمومی ----------

@router.message(Command("start"))
async def cmd_start(message: Message):
    if is_admin(message.from_user.id):
        await message.answer(
            "سلام ادمین! 👋\n\n"
            "شما به پنل پشتیبانی دسترسی دارید:\n"
            "• /tickets — لیست تیکت‌های باز\n"
            "• /ticket <code>شماره</code> — مشاهدهٔ یک تیکت\n"
            "• /close <code>شماره</code> — بستن تیکت\n"
            "• /reopen <code>شماره</code> — باز کردن دوبارهٔ تیکت\n"
            "• /stats — آمار تیکت‌ها\n\n"
            "هر وقت کاربری پیام بدهد، تیکت جدید همین‌جا برایتان می‌آید.",
            parse_mode="HTML",
        )
    else:
        await message.answer(
            "سلام! 👋 به پشتیبانی خوش آمدید.\n\n"
            "برای باز کردن تیکت پشتیبانی، کافیست پیامتان را همین‌جا بنویسید "
            "(متن، عکس یا فایل). ما در اسرع وقت پاسخ می‌دهیم.\n\n"
            "دستورات:\n"
            "• /mytickets — مشاهدهٔ تیکت‌های من\n"
            "• /newticket — باز کردن یک تیکت جدید\n"
            "• /help — راهنما",
        )


@router.message(Command("help"))
async def cmd_help(message: Message):
    if is_admin(message.from_user.id):
        await message.answer(
            "📖 <b>راهنمای ادمین</b>\n\n"
            "• /tickets — تیکت‌های باز و پاسخ‌داده‌شده\n"
            "• /ticket <code>شماره</code> — مشاهدهٔ جزئیات تیکت\n"
            "• /close <code>شماره</code> — بستن تیکت\n"
            "• /reopen <code>شماره</code> — باز کردن دوبارهٔ تیکت\n"
            "• /stats — آمار تیکت‌ها\n"
            "• /cancel — لغو پاسخ در حال نوشتن\n\n"
            "برای پاسخ به تیکت، روی دکمهٔ «پاسخ دادن» بزنید و پیامتان را "
            "(متن یا فایل) بفرستید؛ مستقیم به کاربر می‌رسد.",
            parse_mode="HTML",
        )
    else:
        await message.answer(
            "📖 <b>راهنما</b>\n\n"
            "• برای باز کردن تیکت، فقط پیامتان را بفرستید.\n"
            "• اگر تیکت بازی داشته باشید، پیام جدیدتان به همان تیکت اضافه می‌شود.\n"
            "• /newticket — باز کردن یک تیکت جدید و جداگانه\n"
            "• /mytickets — مشاهدهٔ تیکت‌ها و وضعیت آن‌ها\n"
            "• پاسخ پشتیبانی همین‌جا برایتان ارسال می‌شود.",
        )


@router.message(Command("cancel"))
async def cmd_cancel(message: Message, state: FSMContext):
    if await state.get_state() is None:
        await message.answer("در حال حاضر کاری برای لغو کردن نیست.")
        return
    await state.clear()
    await message.answer("لغو شد. ✅")


# ---------- دستورات کاربر ----------

@router.message(Command("mytickets"))
async def cmd_mytickets(message: Message):
    tickets = db.get_user_tickets(message.from_user.id)
    if not tickets:
        await message.answer(
            "شما هنوز تیکتی ندارید. 🙂\n"
            "پیامتان را بفرستید تا اولین تیکتتان ساخته شود."
        )
        return
    await message.answer(
        "📋 <b>تیکت‌های شما:</b>\nروی هر تیکت بزنید تا جزئیاتش را ببینید.",
        parse_mode="HTML",
        reply_markup=ticket_list_keyboard(tickets, prefix="user_view"),
    )


@router.message(Command("newticket"))
async def cmd_newticket(message: Message, state: FSMContext):
    await state.set_state(NewTicket.waiting_for_message)
    await message.answer(
        "📝 پیام تیکت جدیدتان را بفرستید (متن، عکس یا فایل).\n"
        "برای لغو، /cancel را بفرستید."
    )


# ---------- دستورات ادمین ----------

@router.message(Command("tickets"))
async def cmd_tickets(message: Message):
    if not is_admin(message.from_user.id):
        await message.answer("این دستور فقط برای ادمین است. ⛔")
        return
    tickets = db.get_open_tickets()
    if not tickets:
        await message.answer("در حال حاضر تیکت بازی وجود ندارد. 🎉")
        return
    await message.answer(
        "📋 <b>تیکت‌های باز:</b>\nروی هر تیکت بزنید تا جزئیاتش را ببینید.",
        parse_mode="HTML",
        reply_markup=ticket_list_keyboard(tickets, prefix="admin_view"),
    )


@router.message(Command("ticket"))
async def cmd_ticket(message: Message, command: CommandObject):
    if not is_admin(message.from_user.id):
        await message.answer("این دستور فقط برای ادمین است. ⛔")
        return
    if not command.args or not command.args.strip().isdigit():
        await message.answer("شمارهٔ تیکت را هم بفرستید؛ مثلاً: <code>/ticket 3</code>", parse_mode="HTML")
        return
    ticket = db.get_ticket(int(command.args.strip()))
    if not ticket:
        await message.answer("تیکتی با این شماره پیدا نشد. ❌")
        return
    await message.answer(
        ticket_summary(ticket),
        parse_mode="HTML",
        reply_markup=admin_ticket_keyboard(ticket["id"], ticket["status"]),
    )


@router.message(Command("close"))
async def cmd_close(message: Message, command: CommandObject):
    if not is_admin(message.from_user.id):
        await message.answer("این دستور فقط برای ادمین است. ⛔")
        return
    if not command.args or not command.args.strip().isdigit():
        await message.answer("شمارهٔ تیکت را هم بفرستید؛ مثلاً: <code>/close 3</code>", parse_mode="HTML")
        return
    ticket_id = int(command.args.strip())
    ticket = db.get_ticket(ticket_id)
    if not ticket:
        await message.answer("تیکتی با این شماره پیدا نشد. ❌")
        return
    db.set_status(ticket_id, STATUS_CLOSED)
    await message.answer(f"تیکت #{ticket_id} بسته شد. 🔒")
    await _notify_user_status_change(message.bot, ticket, STATUS_CLOSED)


@router.message(Command("reopen"))
async def cmd_reopen(message: Message, command: CommandObject):
    if not is_admin(message.from_user.id):
        await message.answer("این دستور فقط برای ادمین است. ⛔")
        return
    if not command.args or not command.args.strip().isdigit():
        await message.answer("شمارهٔ تیکت را هم بفرستید؛ مثلاً: <code>/reopen 3</code>", parse_mode="HTML")
        return
    ticket_id = int(command.args.strip())
    ticket = db.get_ticket(ticket_id)
    if not ticket:
        await message.answer("تیکتی با این شماره پیدا نشد. ❌")
        return
    db.set_status(ticket_id, STATUS_OPEN)
    await message.answer(f"تیکت #{ticket_id} دوباره باز شد. 🔓")
    await _notify_user_status_change(message.bot, ticket, STATUS_OPEN)


@router.message(Command("stats"))
async def cmd_stats(message: Message):
    if not is_admin(message.from_user.id):
        await message.answer("این دستور فقط برای ادمین است. ⛔")
        return
    counts = db.count_by_status()
    await message.answer(
        "📊 <b>آمار تیکت‌ها</b>\n\n"
        f"🟢 باز: {counts[STATUS_OPEN]}\n"
        f"🟡 پاسخ داده شده: {counts[STATUS_ANSWERED]}\n"
        f"⚪ بسته: {counts[STATUS_CLOSED]}\n"
        f"📦 مجموع: {counts['total']}",
        parse_mode="HTML",
    )


async def _notify_user_status_change(bot: Bot, ticket, status: str) -> None:
    """کاربر را از تغییر وضعیت تیکتش باخبر می‌کند."""
    if status == STATUS_CLOSED:
        text = (
            f"تیکت #{ticket['id']} شما بسته شد. 🔒\n"
            "اگر سؤال دیگری دارید، پیام جدید بفرستید تا تیکت تازه‌ای باز شود."
        )
    else:
        text = f"تیکت #{ticket['id']} شما دوباره باز شد. 🔓"
    try:
        await bot.send_message(ticket["user_id"], text)
    except TelegramBadRequest:
        logger.warning("نتوانستم به کاربر %s پیام بدهم (شاید ربات را بلاک کرده).", ticket["user_id"])


# ---------- دکمه‌های اینلاین: ادمین ----------

@router.callback_query(F.data.startswith("admin_view:"))
async def cb_admin_view(callback: CallbackQuery):
    if not is_admin(callback.from_user.id):
        await callback.answer("فقط ادمین! ⛔", show_alert=True)
        return
    ticket_id = int(callback.data.split(":")[1])
    ticket = db.get_ticket(ticket_id)
    if not ticket:
        await callback.answer("تیکت پیدا نشد. ❌", show_alert=True)
        return
    await callback.message.edit_text(
        ticket_summary(ticket),
        parse_mode="HTML",
        reply_markup=admin_ticket_keyboard(ticket_id, ticket["status"]),
    )
    await callback.answer()


@router.callback_query(F.data == "admin_list")
async def cb_admin_list(callback: CallbackQuery):
    if not is_admin(callback.from_user.id):
        await callback.answer("فقط ادمین! ⛔", show_alert=True)
        return
    tickets = db.get_open_tickets()
    if not tickets:
        await callback.message.edit_text("در حال حاضر تیکت بازی وجود ندارد. 🎉")
    else:
        await callback.message.edit_text(
            "📋 <b>تیکت‌های باز:</b>",
            parse_mode="HTML",
            reply_markup=ticket_list_keyboard(tickets, prefix="admin_view"),
        )
    await callback.answer()


@router.callback_query(F.data.startswith("admin_reply:"))
async def cb_admin_reply(callback: CallbackQuery, state: FSMContext):
    if not is_admin(callback.from_user.id):
        await callback.answer("فقط ادمین! ⛔", show_alert=True)
        return
    ticket_id = int(callback.data.split(":")[1])
    ticket = db.get_ticket(ticket_id)
    if not ticket:
        await callback.answer("تیکت پیدا نشد. ❌", show_alert=True)
        return
    if ticket["status"] == STATUS_CLOSED:
        await callback.answer("این تیکت بسته است؛ اول آن را باز کنید.", show_alert=True)
        return
    await state.set_state(AdminReply.waiting_for_reply)
    await state.update_data(ticket_id=ticket_id)
    await callback.message.answer(
        f"✍️ پاسخ تیکت #{ticket_id} را بنویسید (متن، عکس یا فایل).\n"
        "پیام شما مستقیم به کاربر می‌رسد.",
        reply_markup=cancel_keyboard(),
    )
    await callback.answer()


@router.callback_query(F.data.startswith("admin_close:"))
async def cb_admin_close(callback: CallbackQuery):
    if not is_admin(callback.from_user.id):
        await callback.answer("فقط ادمین! ⛔", show_alert=True)
        return
    ticket_id = int(callback.data.split(":")[1])
    ticket = db.get_ticket(ticket_id)
    if not ticket:
        await callback.answer("تیکت پیدا نشد. ❌", show_alert=True)
        return
    db.set_status(ticket_id, STATUS_CLOSED)
    await callback.message.edit_text(
        ticket_summary(db.get_ticket(ticket_id)),
        parse_mode="HTML",
        reply_markup=admin_ticket_keyboard(ticket_id, STATUS_CLOSED),
    )
    await callback.answer("تیکت بسته شد. 🔒")
    await _notify_user_status_change(callback.bot, ticket, STATUS_CLOSED)


@router.callback_query(F.data.startswith("admin_reopen:"))
async def cb_admin_reopen(callback: CallbackQuery):
    if not is_admin(callback.from_user.id):
        await callback.answer("فقط ادمین! ⛔", show_alert=True)
        return
    ticket_id = int(callback.data.split(":")[1])
    ticket = db.get_ticket(ticket_id)
    if not ticket:
        await callback.answer("تیکت پیدا نشد. ❌", show_alert=True)
        return
    db.set_status(ticket_id, STATUS_OPEN)
    await callback.message.edit_text(
        ticket_summary(db.get_ticket(ticket_id)),
        parse_mode="HTML",
        reply_markup=admin_ticket_keyboard(ticket_id, STATUS_OPEN),
    )
    await callback.answer("تیکت دوباره باز شد. 🔓")
    await _notify_user_status_change(callback.bot, ticket, STATUS_OPEN)


@router.callback_query(F.data.startswith("admin_history:"))
async def cb_admin_history(callback: CallbackQuery):
    if not is_admin(callback.from_user.id):
        await callback.answer("فقط ادمین! ⛔", show_alert=True)
        return
    ticket_id = int(callback.data.split(":")[1])
    messages = db.get_messages(ticket_id)
    if not messages:
        await callback.answer("هنوز پیامی در این تیکت نیست.", show_alert=True)
        return
    await callback.answer("در حال ارسال پیام‌ها…")
    await callback.message.answer(f"📨 پیام‌های تیکت #{ticket_id}:")
    for row in messages:
        await send_stored_message(callback.bot, callback.message.chat.id, row)


@router.callback_query(F.data == "cancel")
async def cb_cancel(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    await callback.message.edit_text("لغو شد. ✅")
    await callback.answer()


# ---------- دکمه‌های اینلاین: کاربر ----------

@router.callback_query(F.data.startswith("user_view:"))
async def cb_user_view(callback: CallbackQuery):
    ticket_id = int(callback.data.split(":")[1])
    ticket = db.get_ticket(ticket_id)
    if not ticket or ticket["user_id"] != callback.from_user.id:
        await callback.answer("این تیکت متعلق به شما نیست. ⛔", show_alert=True)
        return
    status = STATUS_LABELS_FA.get(ticket["status"], ticket["status"])
    await callback.message.edit_text(
        f"🎫 <b>تیکت #{ticket['id']}</b>\n"
        f"وضعیت: {status}\n"
        f"ایجاد: {ticket['created_at']}\n\n"
        f"پیام شما:\n{html.escape(ticket['first_message'])}",
        parse_mode="HTML",
        reply_markup=user_ticket_keyboard(ticket_id),
    )
    await callback.answer()


@router.callback_query(F.data == "user_list")
async def cb_user_list(callback: CallbackQuery):
    tickets = db.get_user_tickets(callback.from_user.id)
    if not tickets:
        await callback.message.edit_text("شما هنوز تیکتی ندارید. 🙂")
    else:
        await callback.message.edit_text(
            "📋 <b>تیکت‌های شما:</b>",
            parse_mode="HTML",
            reply_markup=ticket_list_keyboard(tickets, prefix="user_view"),
        )
    await callback.answer()


@router.callback_query(F.data.startswith("user_history:"))
async def cb_user_history(callback: CallbackQuery):
    ticket_id = int(callback.data.split(":")[1])
    ticket = db.get_ticket(ticket_id)
    if not ticket or ticket["user_id"] != callback.from_user.id:
        await callback.answer("این تیکت متعلق به شما نیست. ⛔", show_alert=True)
        return
    messages = db.get_messages(ticket_id)
    if not messages:
        await callback.answer("هنوز پیامی در این تیکت نیست.", show_alert=True)
        return
    await callback.answer("در حال ارسال پیام‌ها…")
    await callback.message.answer(f"📨 پیام‌های تیکت #{ticket_id}:")
    for row in messages:
        await send_stored_message(callback.bot, callback.message.chat.id, row)


# ---------- پیام ادمین در حالت پاسخ ----------

@router.message(AdminReply.waiting_for_reply)
async def admin_reply_message(message: Message, state: FSMContext):
    """پیام ادمین را به کاربر صاحب تیکت می‌رساند و در تاریخچه ذخیره می‌کند."""
    data = await state.get_data()
    ticket_id = data.get("ticket_id")
    ticket = db.get_ticket(ticket_id) if ticket_id else None
    if not ticket:
        await state.clear()
        await message.answer("تیکت پیدا نشد. ❌")
        return

    msg_type, text, file_id = extract_content(message)
    db.add_message(ticket_id, sender="admin", msg_type=msg_type, text=text, file_id=file_id)
    db.set_status(ticket_id, STATUS_ANSWERED)

    # پاسخ را بدون تغییر به کاربر می‌فرستیم.
    try:
        await message.copy_to(ticket["user_id"])
    except TelegramBadRequest:
        await message.answer(
            f"⚠️ پاسخ در تیکت #{ticket_id} ذخیره شد، اما کاربر ربات را بلاک کرده "
            "و پیام به دستش نرسید."
        )
        await state.clear()
        return

    await state.clear()
    await message.answer(
        f"✅ پاسخ شما به تیکت #{ticket_id} ارسال شد.",
        reply_markup=admin_ticket_keyboard(ticket_id, STATUS_ANSWERED),
    )


# ---------- پیام‌های کاربران (ساخت تیکت / ادامهٔ تیکت) ----------

@router.message(StateFilter(None), F.chat.type == "private")
async def user_message(message: Message, state: FSMContext):
    """هر پیام کاربر: تیکت جدید می‌سازد یا به تیکت بازش اضافه می‌شود."""
    # پیام ادمین خارج از حالت پاسخ: راهنمایی کوتاه.
    if is_admin(message.from_user.id):
        await message.answer(
            "برای پاسخ به تیکت، اول از /tickets تیکت را باز کنید و روی "
            "«پاسخ دادن» بزنید."
        )
        return

    # پیام‌های بدون محتوای قابل ذخیره (مثلاً موقعیت مکانی) را نمی‌پذیریم.
    if not (message.text or message.photo or message.document
            or message.video or message.voice or message.sticker):
        await message.answer(
            "این نوع پیام پشتیبانی نمی‌شود. 🙏\n"
            "لطفاً متن، عکس یا فایل بفرستید."
        )
        return

    msg_type, text, file_id = extract_content(message)
    force_new = await state.get_state() == NewTicket.waiting_for_message
    await state.clear()

    existing = None if force_new else db.get_user_open_ticket(message.from_user.id)

    if existing is not None:
        # پیام جدید روی تیکت باز قبلی.
        ticket_id = existing["id"]
        db.add_message(ticket_id, sender="user", msg_type=msg_type, text=text, file_id=file_id)
        await message.answer(
            f"پیام شما به تیکت #{ticket_id} اضافه شد. ✅\n"
            "پشتیبانی به‌زودی پاسخ می‌دهد."
        )
        await notify_admin_new_message(message.bot, ticket_id, message)
        return

    # ساخت تیکت جدید.
    first_message = text if text else f"[{msg_type}]"
    ticket_id = db.create_ticket(
        user_id=message.from_user.id,
        user_name=user_display_name(message),
        first_message=first_message,
    )
    db.add_message(ticket_id, sender="user", msg_type=msg_type, text=text, file_id=file_id)

    await message.answer(
        f"✅ تیکت شما با شمارهٔ <b>#{ticket_id}</b> ثبت شد.\n"
        "پشتیبانی به‌زودی پاسخ می‌دهد. می‌توانید وضعیت آن را با /mytickets ببینید.",
        parse_mode="HTML",
    )
    ticket = db.get_ticket(ticket_id)
    await notify_admin_new_ticket(message.bot, ticket_id, ticket, message)


# ---------- نقطهٔ شروع ----------

async def main():
    global db, ADMIN_ID
    try:
        config = load_config()
    except ConfigError as err:
        print(err, file=sys.stderr)
        sys.exit(1)

    ADMIN_ID = config["admin_id"]
    db = Database(config["database_path"])

    bot = Bot(token=config["bot_token"])
    dp = Dispatcher(storage=MemoryStorage())
    dp.include_router(router)

    logger.info("ربات پشتیبانی شروع به کار کرد. در حال گوش دادن به پیام‌ها…")
    try:
        await dp.start_polling(bot)
    finally:
        await bot.session.close()
        db.close()


if __name__ == "__main__":
    asyncio.run(main())
