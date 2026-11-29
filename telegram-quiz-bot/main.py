"""ربات آزمون و کوییز تلگرام — aiogram 3.

کاربر یک کوییز را از لیست انتخاب می‌کند، به سؤال‌ها یکی‌یکی با دکمه
جواب می‌دهد و در پایان امتیازش ثبت و در جدول رتبه‌بندی نمایش داده می‌شود.
هر سؤال مهلت زمانی دارد (time_limit_seconds در quizzes.json)؛ اگر دیر
جواب داده شود، آن سؤال نادرست حساب می‌شود.
"""
import asyncio
import json
import logging
import os
import random
import time

from aiogram import Bot, Dispatcher, F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, Message

import database
import keyboards
from config import ADMIN_ID, BOT_TOKEN, QUESTIONS_SHUFFLE

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

router = Router()

QUIZZES_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "quizzes.json")


class QuizStates(StatesGroup):
    answering = State()


def load_quizzes() -> list[dict]:
    with open(QUIZZES_PATH, encoding="utf-8") as f:
        return json.load(f)["quizzes"]


def get_quiz(quiz_id: str) -> dict | None:
    for quiz in load_quizzes():
        if quiz["id"] == quiz_id:
            return quiz
    return None


def render_question(quiz: dict, q_index: int) -> str:
    question = quiz["questions"][q_index]
    limit = quiz.get("time_limit_seconds", 0)
    lines = [
        f"📝 <b>{quiz['title']}</b> — سؤال {q_index + 1} از {len(quiz['questions'])}",
        "",
        question["text"],
    ]
    if limit:
        lines.append(f"\n⏱ مهلت پاسخ: {limit} ثانیه")
    return "\n".join(lines)


async def send_question(message_or_query, quiz: dict, q_index: int, state: FSMContext) -> None:
    """سؤال q_index را می‌فرستد و زمان شروع را در وضعیت ذخیره می‌کند."""
    text = render_question(quiz, q_index)
    markup = keyboards.question_keyboard(quiz["questions"][q_index], q_index, quiz["id"])
    await state.update_data(question_started_at=time.time())
    if isinstance(message_or_query, Message):
        await message_or_query.answer(text, reply_markup=markup)
    else:
        await message_or_query.message.edit_text(text, reply_markup=markup)


@router.message(Command("start"))
async def cmd_start(message: Message, state: FSMContext) -> None:
    await state.clear()
    quizzes = load_quizzes()
    await message.answer(
        "👋 به ربات آزمون خوش آمدید!\n\n"
        "یک آزمون را انتخاب کنید، به سؤال‌ها جواب بدهید و امتیاز بگیرید. "
        "بهترین نتیجه شما در جدول رتبه‌بندی ثبت می‌شود.",
        reply_markup=keyboards.quiz_list_keyboard(quizzes),
    )


@router.message(Command("quizzes"))
async def cmd_quizzes(message: Message, state: FSMContext) -> None:
    await state.clear()
    await message.answer(
        "📝 آزمون‌های موجود:",
        reply_markup=keyboards.quiz_list_keyboard(load_quizzes()),
    )


@router.message(Command("leaderboard"))
async def cmd_leaderboard(message: Message) -> None:
    quizzes = load_quizzes()
    lines = ["🏆 <b>جدول رتبه‌بندی</b>"]
    for quiz in quizzes:
        rows = database.leaderboard(quiz["id"])
        lines.append(f"\n<b>{quiz['title']}</b>")
        if not rows:
            lines.append("هنوز کسی شرکت نکرده است.")
            continue
        for rank, (name, score, total) in enumerate(rows, start=1):
            lines.append(f"{rank}. {name} — {score} از {total}")
    await message.answer("\n".join(lines))


@router.callback_query(F.data == "list")
async def cb_list(query: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await query.message.edit_text(
        "📝 آزمون‌های موجود:",
        reply_markup=keyboards.quiz_list_keyboard(load_quizzes()),
    )
    await query.answer()


@router.callback_query(F.data.startswith("quiz:"))
async def cb_start_quiz(query: CallbackQuery, state: FSMContext) -> None:
    quiz_id = query.data.split(":", 1)[1]
    quiz = get_quiz(quiz_id)
    if quiz is None:
        await query.answer("این آزمون پیدا نشد.", show_alert=True)
        return
    questions = list(quiz["questions"])
    if QUESTIONS_SHUFFLE:
        random.shuffle(questions)
    await state.set_state(QuizStates.answering)
    await state.update_data(quiz_id=quiz_id, questions=questions, q_index=0, score=0)
    intro = (
        f"📝 <b>{quiz['title']}</b>\n{quiz.get('description', '')}\n\n"
        f"تعداد سؤال‌ها: {len(questions)}"
    )
    await query.message.edit_text(intro)
    await asyncio.sleep(1)
    await send_question(query, {**quiz, "questions": questions}, 0, state)
    await query.answer()


@router.callback_query(F.data.startswith("answer:"))
async def cb_answer(query: CallbackQuery, state: FSMContext) -> None:
    data = await state.get_data()
    if not data or "quiz_id" not in data:
        await query.answer("آزمون فعالی ندارید؛ از /start شروع کنید.", show_alert=True)
        return
    _, quiz_id, q_index_s, option_s = query.data.split(":")
    q_index = int(q_index_s)
    option = int(option_s)
    if q_index != data["q_index"]:
        await query.answer("این سؤال قبلاً پاسخ داده شده است.", show_alert=True)
        return

    quiz = get_quiz(quiz_id)
    if quiz is None:
        await state.clear()
        await query.answer("این آزمون دیگر در دسترس نیست.", show_alert=True)
        return
    questions = data["questions"]
    question = questions[q_index]
    limit = quiz.get("time_limit_seconds", 0) if quiz else 0
    started_at = data.get("question_started_at", time.time())
    elapsed = time.time() - started_at

    score = data["score"]
    if limit and elapsed > limit:
        verdict = f"⏰ وقت تمام شد! ({elapsed:.0f} ثانیه طول کشید)"
    elif option == question["correct"]:
        score += 1
        verdict = "✅ درست!"
    else:
        verdict = f"❌ نادرست! جواب درست: {question['options'][question['correct']]}"

    await query.answer(verdict, show_alert=False)
    await state.update_data(score=score, q_index=q_index + 1)

    if q_index + 1 >= len(questions):
        await finish_quiz(query, state, quiz_id, score, len(questions))
        return
    await send_question(query, {**quiz, "questions": questions}, q_index + 1, state)


async def finish_quiz(query: CallbackQuery, state: FSMContext, quiz_id: str, score: int, total: int) -> None:
    """پایان آزمون: ذخیره نتیجه و نمایش امتیاز."""
    quiz = get_quiz(quiz_id)
    user = query.from_user
    database.save_result(user.id, user.username or user.full_name, quiz_id, score, total)
    best = database.user_best(user.id, quiz_id)
    percent = round(score / total * 100) if total else 0
    if percent >= 80:
        praise = "🌟 عالی! شما یک استاد واقعی هستید."
    elif percent >= 60:
        praise = "👏 خوب بود! کمی دیگر تمرین کنید."
    elif percent >= 40:
        praise = "🙂 بد نیست؛ دوباره تلاش کنید."
    else:
        praise = "💪 اشکالی ندارد؛ با تمرین بهتر می‌شوید."

    text = (
        f"🎉 <b>پایان آزمون «{quiz['title'] if quiz else quiz_id}»</b>\n\n"
        f"امتیاز شما: <b>{score} از {total}</b> ({percent}٪)\n"
        f"{praise}\n"
    )
    if best and best[0] > score:
        text += f"\nبهترین نتیجه شما در این آزمون: {best[0]} از {best[1]}"
    await state.clear()
    await query.message.edit_text(text, reply_markup=keyboards.result_keyboard(quiz_id))


@router.callback_query(F.data.startswith("board:"))
async def cb_board(query: CallbackQuery) -> None:
    quiz_id = query.data.split(":", 1)[1]
    quiz = get_quiz(quiz_id)
    rows = database.leaderboard(quiz_id)
    title = quiz["title"] if quiz else quiz_id
    if not rows:
        text = f"🏆 <b>{title}</b>\n\nهنوز کسی شرکت نکرده است."
    else:
        lines = [f"🏆 <b>رتبه‌بندی «{title}»</b>", ""]
        for rank, (name, score, total) in enumerate(rows, start=1):
            medal = {1: "🥇", 2: "🥈", 3: "🥉"}.get(rank, f"{rank}.")
            lines.append(f"{medal} {name} — {score} از {total}")
        text = "\n".join(lines)
    await query.message.edit_text(text, reply_markup=keyboards.back_keyboard())
    await query.answer()


@router.callback_query(F.data.startswith("cancel:"))
async def cb_cancel(query: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await query.message.edit_text(
        "آزمون لغو شد. برای شروع دوباره /start را بزنید.",
        reply_markup=keyboards.back_keyboard(),
    )
    await query.answer()


async def main() -> None:
    bot = Bot(token=BOT_TOKEN)
    dp = Dispatcher()
    dp.include_router(router)
    logger.info("ربات آزمون شروع به کار کرد.")
    if ADMIN_ID:
        try:
            await bot.send_message(ADMIN_ID, "🤖 ربات آزمون روشن شد.")
        except Exception as exc:  # مدیر ممکن است ربات را بلاک کرده باشد
            logger.warning("ارسال پیام به مدیر ناموفق بود: %s", exc)
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
