"""دکمه‌های ربات کوییز."""
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder


def quiz_list_keyboard(quizzes: list[dict]) -> InlineKeyboardMarkup:
    """لیست کوییزها؛ هر دکمه یک کوییز."""
    builder = InlineKeyboardBuilder()
    for quiz in quizzes:
        builder.button(
            text=f"📝 {quiz['title']} ({len(quiz['questions'])} سؤال)",
            callback_data=f"quiz:{quiz['id']}",
        )
    builder.adjust(1)
    return builder.as_markup()


def question_keyboard(question: dict, q_index: int, quiz_id: str) -> InlineKeyboardMarkup:
    """گزینه‌های یک سؤال؛ callback_data شامل شماره سؤال و گزینه است."""
    builder = InlineKeyboardBuilder()
    for idx, option in enumerate(question["options"]):
        builder.button(
            text=option,
            callback_data=f"answer:{quiz_id}:{q_index}:{idx}",
        )
    builder.button(text="❌ انصراف", callback_data=f"cancel:{quiz_id}")
    builder.adjust(1)
    return builder.as_markup()


def result_keyboard(quiz_id: str) -> InlineKeyboardMarkup:
    """دکمه‌های بعد از پایان آزمون: رتبه‌بندی و بازگشت به لیست."""
    builder = InlineKeyboardBuilder()
    builder.button(text="🏆 جدول رتبه‌بندی", callback_data=f"board:{quiz_id}")
    builder.button(text="📝 آزمون‌های دیگر", callback_data="list")
    builder.adjust(1)
    return builder.as_markup()


def back_keyboard() -> InlineKeyboardMarkup:
    """دکمه بازگشت به لیست کوییزها."""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="📝 آزمون‌های دیگر", callback_data="list")]
        ]
    )
