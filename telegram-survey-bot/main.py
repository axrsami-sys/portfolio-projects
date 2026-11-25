"""
ربات نظرسنجی تلگرام (aiogram 3)
مدیر نظرسنجی می‌سازد (عنوان + چند سؤال چندگزینه‌ای)، کاربران با دکمه
پاسخ می‌دهند و مدیر با /results نتیجه را می‌بیند.
توکن از متغیر محیطی BOT_TOKEN خوانده می‌شود؛ هیچ توکنی در کد نیست.
داده‌ها در فایل data.json کنار اسکریپت ذخیره می‌شوند.
"""
import asyncio
import json
import os
from pathlib import Path

from aiogram import Bot, Dispatcher, F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
)

DATA_FILE = Path(__file__).with_name("data.json")

# --- ذخیره‌سازی ساده در JSON ---------------------------------------------

def load_data() -> dict:
    if DATA_FILE.exists():
        return json.loads(DATA_FILE.read_text(encoding="utf-8"))
    return {"surveys": {}, "counter": 0}


def save_data(data: dict) -> None:
    DATA_FILE.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


# --- وضعیت‌های ساخت نظرسنجی ----------------------------------------------

class CreateSurvey(StatesGroup):
    title = State()
    question = State()
    options = State()
    more_questions = State()


router = Router()


@router.message(Command("start"))
async def cmd_start(message: Message) -> None:
    await message.answer(
        "سلام! 👋\n"
        "این ربات نظرسنجی می‌سازد و جواب‌ها را جمع می‌کند.\n\n"
        "دستورها:\n"
        "/new — ساخت نظرسنجی جدید\n"
        "/list — لیست نظرسنجی‌های فعال\n"
        "/results — دیدن نتایج یک نظرسنجی\n"
        "/cancel — لغو ساخت نظرسنجی"
    )


@router.message(Command("cancel"))
async def cmd_cancel(message: Message, state: FSMContext) -> None:
    await state.clear()
    await message.answer("ساخت نظرسنجی لغو شد. ❌")


@router.message(Command("new"))
async def cmd_new(message: Message, state: FSMContext) -> None:
    await state.set_state(CreateSurvey.title)
    await state.update_data(questions=[])
    await message.answer("عنوان نظرسنجی را بفرستید:")


@router.message(CreateSurvey.title)
async def got_title(message: Message, state: FSMContext) -> None:
    title = (message.text or "").strip()
    if not title:
        await message.answer("عنوان نمی‌تواند خالی باشد. دوباره بفرستید:")
        return
    await state.update_data(title=title)
    await state.set_state(CreateSurvey.question)
    await message.answer("متن سؤال اول را بفرستید:")


@router.message(CreateSurvey.question)
async def got_question(message: Message, state: FSMContext) -> None:
    question = (message.text or "").strip()
    if not question:
        await message.answer("متن سؤال نمی‌تواند خالی باشد. دوباره بفرستید:")
        return
    await state.update_data(current_question=question)
    await state.set_state(CreateSurvey.options)
    await message.answer(
        "گزینه‌های این سؤال را در یک پیام بفرستید؛ هر گزینه در یک خط.\n"
        "مثال:\nخوب\nمتوسط\nبد"
    )


@router.message(CreateSurvey.options)
async def got_options(message: Message, state: FSMContext) -> None:
    options = [line.strip() for line in (message.text or "").splitlines() if line.strip()]
    if len(options) < 2:
        await message.answer("حداقل ۲ گزینه لازم است. گزینه‌ها را دوباره بفرستید:")
        return
    if len(options) > 8:
        await message.answer("حداکثر ۸ گزینه مجاز است. گزینه‌ها را دوباره بفرستید:")
        return
    data = await state.get_data()
    questions = data["questions"]
    questions.append({"text": data["current_question"], "options": options, "votes": [0] * len(options)})
    await state.update_data(questions=questions)
    await state.set_state(CreateSurvey.more_questions)
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="➕ سؤال بعدی", callback_data="add_question")],
        [InlineKeyboardButton(text="✅ تمام و انتشار", callback_data="finish_survey")],
    ])
    await message.answer(f"سؤال {len(questions)} ثبت شد. سؤال دیگری هم دارید؟", reply_markup=kb)


@router.callback_query(F.data == "add_question")
async def cb_add_question(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(CreateSurvey.question)
    await callback.message.answer("متن سؤال بعدی را بفرستید:")
    await callback.answer()


@router.callback_query(F.data == "finish_survey")
async def cb_finish_survey(callback: CallbackQuery, state: FSMContext) -> None:
    data = await state.get_data()
    store = load_data()
    store["counter"] += 1
    survey_id = store["counter"]
    store["surveys"][str(survey_id)] = {
        "id": survey_id,
        "title": data["title"],
        "questions": data["questions"],
        "creator": callback.from_user.id,
        "voters": {},
    }
    save_data(store)
    await state.clear()
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📝 شرکت در نظرسنجی", callback_data=f"take:{survey_id}")]
    ])
    await callback.message.answer(
        f"نظرسنجی «{data['title']}» ساخته شد! 🎉\n"
        f"کد نظرسنجی: {survey_id}\n"
        "این پیام را برای دیگران بفرستید تا شرکت کنند:",
        reply_markup=kb,
    )
    await callback.answer()


@router.message(Command("list"))
async def cmd_list(message: Message) -> None:
    store = load_data()
    if not store["surveys"]:
        await message.answer("هنوز نظرسنجی‌ای ساخته نشده است. با /new یکی بسازید.")
        return
    lines = ["📋 نظرسنجی‌های فعال:\n"]
    for survey in store["surveys"].values():
        total = sum(sum(q["votes"]) for q in survey["questions"])
        lines.append(f"• {survey['id']} — {survey['title']} ({len(survey['questions'])} سؤال، {total} رأی)")
    await message.answer("\n".join(lines))


def survey_keyboard(survey: dict, q_index: int) -> InlineKeyboardMarkup:
    question = survey["questions"][q_index]
    buttons = [
        [InlineKeyboardButton(text=opt, callback_data=f"vote:{survey['id']}:{q_index}:{i}")]
        for i, opt in enumerate(question["options"])
    ]
    return InlineKeyboardMarkup(inline_keyboard=buttons)


@router.callback_query(F.data.startswith("take:"))
async def cb_take(callback: CallbackQuery) -> None:
    survey_id = callback.data.split(":", 1)[1]
    store = load_data()
    survey = store["surveys"].get(survey_id)
    if not survey:
        await callback.answer("این نظرسنجی پیدا نشد.", show_alert=True)
        return
    user_key = str(callback.from_user.id)
    if user_key in survey["voters"]:
        await callback.answer("شما قبلاً در این نظرسنجی شرکت کرده‌اید. ✅", show_alert=True)
        return
    question = survey["questions"][0]
    await callback.message.answer(
        f"📝 {survey['title']}\n\nسؤال ۱ از {len(survey['questions'])}:\n{question['text']}",
        reply_markup=survey_keyboard(survey, 0),
    )
    await callback.answer()


@router.callback_query(F.data.startswith("vote:"))
async def cb_vote(callback: CallbackQuery) -> None:
    _, survey_id, q_index, opt_index = callback.data.split(":")
    q_index, opt_index = int(q_index), int(opt_index)
    store = load_data()
    survey = store["surveys"].get(survey_id)
    if not survey:
        await callback.answer("این نظرسنجی پیدا نشد.", show_alert=True)
        return
    user_key = str(callback.from_user.id)
    if user_key in survey["voters"]:
        await callback.answer("شما قبلاً رأی داده‌اید. ✅", show_alert=True)
        return
    survey["questions"][q_index]["votes"][opt_index] += 1
    if q_index + 1 < len(survey["questions"]):
        save_data(store)
        question = survey["questions"][q_index + 1]
        await callback.message.edit_text(
            f"📝 {survey['title']}\n\nسؤال {q_index + 2} از {len(survey['questions'])}:\n{question['text']}",
            reply_markup=survey_keyboard(survey, q_index + 1),
        )
    else:
        survey["voters"][user_key] = True
        save_data(store)
        await callback.message.edit_text("ممنون! پاسخ شما ثبت شد. 🙏")
    await callback.answer("ثبت شد ✅")


@router.message(Command("results"))
async def cmd_results(message: Message) -> None:
    parts = (message.text or "").split()
    store = load_data()
    if len(parts) < 2:
        if not store["surveys"]:
            await message.answer("هنوز نظرسنجی‌ای ساخته نشده است.")
            return
        ids = ", ".join(store["surveys"].keys())
        await message.answer(f"کد نظرسنجی را بفرستید: /results <کد>\nکدهای موجود: {ids}")
        return
    survey = store["surveys"].get(parts[1])
    if not survey:
        await message.answer("نظرسنجی با این کد پیدا نشد.")
        return
    if survey["creator"] != message.from_user.id:
        await message.answer("فقط سازنده نظرسنجی می‌تواند نتایج را ببیند.")
        return
    lines = [f"📊 نتایج «{survey['title']}» — {len(survey['voters'])} شرکت‌کننده\n"]
    for i, question in enumerate(survey["questions"], 1):
        total = sum(question["votes"]) or 1
        lines.append(f"سؤال {i}: {question['text']}")
        for opt, votes in zip(question["options"], question["votes"]):
            pct = votes * 100 // total
            bar = "█" * (pct // 10) + "░" * (10 - pct // 10)
            lines.append(f"  {opt}: {votes} رأی ({pct}٪) {bar}")
        lines.append("")
    await message.answer("\n".join(lines))


async def main() -> None:
    token = os.environ.get("BOT_TOKEN")
    if not token:
        raise SystemExit("متغیر محیطی BOT_TOKEN تنظیم نشده است. (config.example.json را ببینید)")
    bot = Bot(token=token)
    dp = Dispatcher()
    dp.include_router(router)
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
