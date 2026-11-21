# -*- coding: utf-8 -*-
"""کیبوردهای اینلاین ربات (دکمه‌های زیر پیام‌ها)."""

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder

from database import STATUS_LABELS_FA


def ticket_list_keyboard(tickets, prefix: str) -> InlineKeyboardMarkup:
    """لیست تیکت‌ها؛ هر دکمه یک تیکت است.

    prefix برای تمایز لیست ادمین و کاربر است:
    «admin_view» یا «user_view».
    """
    builder = InlineKeyboardBuilder()
    for ticket in tickets:
        label = (
            f"#{ticket['id']} | {STATUS_LABELS_FA.get(ticket['status'], ticket['status'])}"
            f" | {ticket['first_message'][:25]}"
        )
        builder.button(
            text=label,
            callback_data=f"{prefix}:{ticket['id']}",
        )
    builder.adjust(1)
    return builder.as_markup()


def admin_ticket_keyboard(ticket_id: int, status: str) -> InlineKeyboardMarkup:
    """دکمه‌های مدیریت تیکت برای ادمین: پاسخ، بستن/بازکردن، مشاهدهٔ پیام‌ها."""
    builder = InlineKeyboardBuilder()
    builder.button(text="💬 پاسخ دادن", callback_data=f"admin_reply:{ticket_id}")
    builder.button(text="📨 مشاهدهٔ پیام‌ها", callback_data=f"admin_history:{ticket_id}")
    if status == "closed":
        builder.button(text="🔓 باز کردن دوباره", callback_data=f"admin_reopen:{ticket_id}")
    else:
        builder.button(text="🔒 بستن تیکت", callback_data=f"admin_close:{ticket_id}")
    builder.button(text="📋 لیست تیکت‌ها", callback_data="admin_list")
    builder.adjust(1)
    return builder.as_markup()


def user_ticket_keyboard(ticket_id: int) -> InlineKeyboardMarkup:
    """دکمه‌های تیکت برای کاربر: مشاهدهٔ پیام‌ها و لیست تیکت‌های خودش."""
    builder = InlineKeyboardBuilder()
    builder.button(text="📨 مشاهدهٔ پیام‌ها", callback_data=f"user_history:{ticket_id}")
    builder.button(text="📋 تیکت‌های من", callback_data="user_list")
    builder.adjust(1)
    return builder.as_markup()


def new_ticket_notification_keyboard(ticket_id: int) -> InlineKeyboardMarkup:
    """دکمه‌های اعلان تیکت جدید برای ادمین."""
    builder = InlineKeyboardBuilder()
    builder.button(text="👁 مشاهدهٔ تیکت", callback_data=f"admin_view:{ticket_id}")
    builder.button(text="💬 پاسخ دادن", callback_data=f"admin_reply:{ticket_id}")
    builder.button(text="🔒 بستن تیکت", callback_data=f"admin_close:{ticket_id}")
    builder.adjust(1)
    return builder.as_markup()


def cancel_keyboard() -> InlineKeyboardMarkup:
    """دکمهٔ لغو برای زمانی که ادمین در حال نوشتن پاسخ است."""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="❌ لغو", callback_data="cancel")]
        ]
    )
