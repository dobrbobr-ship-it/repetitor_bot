from aiogram.fsm.context import FSMContext
from states.booking import AdminSlotStates
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
from datetime import datetime

from aiogram.utils.keyboard import InlineKeyboardBuilder
from aiogram.types import CallbackQuery

import re

import asyncio

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from aiogram.fsm.context import FSMContext
from states.booking import BookingStates

from aiogram import Bot, Dispatcher, F
from aiogram.filters import CommandStart
from aiogram.filters import Command
from aiogram.types import (
    Message,
    ReplyKeyboardMarkup,
    KeyboardButton,
    CallbackQuery,
    InlineKeyboardMarkup,
    InlineKeyboardButton,
    ReplyKeyboardRemove
)

from config import BOT_TOKEN, ADMIN_ID



from database import (
    init_db,
    admin_cancel_booking,
    get_active_bookings,    
    cancel_booking,
    add_slot,
    get_schedule,
    get_free_slots,
    delete_free_slot,
    get_all_bookings,
    get_student_bookings,
    get_all_students,
    get_available_slots,
    add_user,
    create_booking,
    get_booking,
    get_slot_info,
    get_user_bookings,
    get_bookings_for_reminders,
    mark_reminder_sent,
    complete_booking,
    get_closed_slots,
    reopen_slot,
)

dp = Dispatcher()

async def check_reminders(bot):
    moscow = ZoneInfo("Europe/Moscow")
    now = datetime.now(moscow)

    bookings = get_bookings_for_reminders()

    for booking in bookings:
        (
            booking_id,
            telegram_id,
            student_name,
            date,
            time,
            reminder_24h_sent,
            reminder_1h_sent
        ) = booking

        lesson_time = datetime.strptime(
            f"{date} {time}",
            "%Y-%m-%d %H:%M"
        ).replace(tzinfo=moscow)

        time_left = lesson_time - now

        # Не отправляем напоминания после начала занятия
        if time_left <= timedelta(0):
            continue

        formatted_date = lesson_time.strftime("%d.%m.%Y")

        # Напоминание за 24 часа.
        # Если бот был выключен, отправляем его при следующем запуске,
        # пока до занятия осталось больше часа.
        if (
            timedelta(hours=1) < time_left <= timedelta(hours=24)
            and not reminder_24h_sent
        ):
            try:
                await bot.send_message(
                    telegram_id,
                    f"🔔 Напоминание!\n\n"
                    f"Скоро у тебя занятие по математике.\n"
                    f"📅 Дата: {formatted_date}\n"
                    f"🕒 Время: {time}"
                )

                mark_reminder_sent(booking_id, "24h")

            except Exception as error:
                print(f"Ошибка отправки напоминания: {error}")

        # Напоминание за 1 час.
        # Если бот был выключен, отправляем его при следующей проверке,
        # если занятие ещё не началось.
        elif (
            time_left <= timedelta(hours=1)
            and not reminder_1h_sent
        ):
            try:
                await bot.send_message(
                    telegram_id,
                    f"🔔 Напоминание!\n\n"
                    f"Скоро у тебя занятие по математике!\n"
                    f"📅 Дата: {formatted_date}\n"
                    f"🕒 Время: {time}"
                )

                mark_reminder_sent(booking_id, "1h")

            except Exception as error:
                print(f"Ошибка отправки напоминания: {error}")

async def reminder_loop(bot):
    while True:
        try:
            await check_reminders(bot)
        except Exception as error:
            print(f"Ошибка проверки напоминаний: {error}")

        await asyncio.sleep(60)


@dp.message(Command("cancel"))
async def cancel_handler(message: Message, state: FSMContext):
    current_state = await state.get_state()

    if current_state is None:
        await message.answer("Сейчас нет активного процесса для отмены.")
        return

    await state.clear()

    # Выбираем клавиатуру в зависимости от того, кто отменяет этап
    keyboard = admin_keyboard if message.from_user.id == ADMIN_ID else main_keyboard

    await message.answer(
        "❌ Текущий этап отменён.\n"
        "Ты вернулся в главное меню.",
        reply_markup=keyboard
    )

main_keyboard = ReplyKeyboardMarkup(
    keyboard=[
        [KeyboardButton(text="Записаться на занятие")],
        [KeyboardButton(text="Мои записи")],
        [
            KeyboardButton(text="О репетиторе"),
            KeyboardButton(text="Помощь")
        ],
        [KeyboardButton(text="Главное меню")]
    ],
    resize_keyboard=True
)

admin_keyboard = ReplyKeyboardMarkup(
    keyboard=[
        [KeyboardButton(text="Добавить свободное время")],
        [KeyboardButton(text="Расписание")],
        [KeyboardButton(text="Все записи")],
        [KeyboardButton(text="Ученики")],
        [KeyboardButton(text="Помощь")],
        [KeyboardButton(text="Главное меню")]
    ],
    resize_keyboard=True
)

@dp.message(F.text == "Главное меню")
async def main_menu_handler(message: Message, state: FSMContext):
    await state.clear()

    if message.from_user.id == ADMIN_ID:
        await message.answer(
            "🏠 Главное меню администратора.",
            reply_markup=admin_keyboard
        )
    else:
        await message.answer(
            "🏠 Главное меню.",
            reply_markup=main_keyboard
        )


@dp.message(CommandStart())
async def start_handler(message: Message):
    if message.from_user.id == ADMIN_ID:
        await message.answer(
            "Привет! Панель администратора.",
            reply_markup=admin_keyboard
        )
    else:
        await message.answer(
            "Здравствуйте! Рады вас видеть!",
            reply_markup=main_keyboard
        )




@dp.message(F.text == "Помощь")
async def help_handler(message: Message):
    await message.answer(
        "📖 Как пользоваться ботом?\n\n"

        "📅 Запись на занятие\n"
        "1. Нажми «Записаться на занятие».\n"
        "2. Выбери удобную дату и свободное время.\n"
        "3. Введи своё имя и фамилию.\n"
        "4. Отправь свой номер телефона через Telegram.\n"
        "5. После этого запись будет подтверждена.\n\n"

        "📋 Мои записи\n"
        "Здесь можно посмотреть свои предстоящие занятия "
        "и при необходимости отменить запись.\n\n"

        "❌ Отмена занятия\n"
        "Отменить запись самостоятельно можно не позднее "
        "чем за 12 часов до начала занятия.\n\n"

        "👨‍🏫 О репетиторе\n"
        "Здесь можно узнать информацию о преподавателе.\n\n"

        "Если возникли вопросы или проблемы с записью, "
        "обратись непосредственно к репетитору."
    )

@dp.message(Command("help"))
async def help_command_handler(message: Message):
    await help_handler(message)


@dp.message(F.text == "О репетиторе")
async def tutor_info_handler(message: Message):
    await message.answer(
        "👨‍🏫 О репетиторе\n\n"
        "📚 Предмет: математика\n"
        "💻 Формат: индивидуальные онлайн-занятия\n"
        "⏱ Продолжительность: 60 минут\n\n"
        "Главная цель занятий — не просто выучить "
        "формулы, а понять математику и научиться "
        "самостоятельно решать задачи.\n\n"
        "📖 На занятиях:\n"
        "• Разбираем сложные темы простым языком.\n"
        "• Решаем задачи и разбираем ошибки.\n"
        "• Закрепляем пройденный материал.\n"
        "• Двигаемся в удобном для ученика темпе.\n\n"
        "📅 Выбери свободное время в разделе "
        "«Записаться на занятие» и запишись на урок!"
    )





@dp.message(lambda message: message.text == "Записаться на занятие")
async def booking_handler(message: Message):
    slots = get_available_slots()

    if not slots:
        await message.answer("Сейчас нет свободных мест для записи.")
        return

    dates = sorted(set(slot[1] for slot in slots))

    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=datetime.strptime(date, "%Y-%m-%d").strftime("%d.%m.%Y"),
                    callback_data=f"booking_date:{date}"
                )
            ]
            for date in dates
        ]
    )

    await message.answer(
        "Выбери удобную дату занятия:",
        reply_markup=keyboard
    )


@dp.message(F.text == "Мои записи")
async def my_bookings_handler(message: Message):
    bookings = get_user_bookings(message.from_user.id)

    if not bookings:
        await message.answer("У тебя пока нет записей.")
        return

    text_parts = []
    keyboard_rows = []

    for booking in bookings:
        booking_id, date, time, status = booking

        formatted_date = datetime.strptime(
            date, "%Y-%m-%d"
        ).strftime("%d.%m.%Y")

        if status == "scheduled":
            status_text = "🟢 Запланировано"

            keyboard_rows.append([
                InlineKeyboardButton(
                    text=f"❌ Отменить {formatted_date} {time}",
                    callback_data=f"cancel_booking:{booking_id}"
                )
            ])

        elif status == "completed":
            status_text = "✅ Проведено"

        elif status == "cancelled":
            status_text = "❌ Отменено"

        else:
            status_text = "Неизвестный статус"

        text_parts.append(
            f"📅 {formatted_date}\n"
            f"🕒 {time}\n"
            f"Статус: {status_text}"
        )

    keyboard = None

    if keyboard_rows:
        keyboard = InlineKeyboardMarkup(
            inline_keyboard=keyboard_rows
        )

    await message.answer(
        "📋 Твои записи:\n\n" + "\n\n".join(text_parts),
        reply_markup=keyboard
    )


@dp.callback_query(lambda callback: callback.data.startswith("cancel_"))
async def cancel_booking_handler(callback: CallbackQuery):
    booking_id = int(callback.data.split(":")[1])
    telegram_id = callback.from_user.id

    # Получаем информацию о записи до отмены
    booking = get_booking(booking_id)

    result = cancel_booking(booking_id, telegram_id)

    if result == "success":
        # Уведомляем репетитора
        notification_sent = False

        if booking:
            date = booking[2]
            time = booking[3]

            try:
                await callback.bot.send_message(
                    ADMIN_ID,
                    "⚠️ Ученик отменил занятие!\n\n"
                    f"📅 Дата: {date}\n"
                    f"🕒 Время: {time}\n"
                    f"Telegram ID ученика: {telegram_id}"
                )
                notification_sent = True

            except Exception as error:
                print(f"Ошибка уведомления репетитора: {error}")

        if notification_sent:
            text = "Запись успешно отменена. Репетитор уведомлён."
        else:
            text = (
                "Запись успешно отменена.\n"
                "Не удалось уведомить репетитора. "
                "Проверь расписание."
            )

        await callback.message.edit_text(text)
        await callback.answer("Запись отменена")

    elif result == "not_your_booking":
        await callback.answer(
            "Это не твоя запись!",
            show_alert=True
        )

    elif result == "cancellation_too_late":
        await callback.answer(
            "Отменить занятие можно не позднее, чем за 12 часов.",
            show_alert=True
        )

    elif result == "booking_not_active":
        await callback.answer(
            "Эта запись уже не активна.",
            show_alert=True
        )

    elif result == "booking_not_found":
        await callback.answer(
            "Запись не найдена.",
            show_alert=True
        )

    else:
        await callback.answer(
            "Не удалось отменить запись.",
            show_alert=True
        )


@dp.message(lambda message: message.text == "Добавить свободное время")
async def add_slot_start(message: Message, state: FSMContext):
    if message.from_user.id != ADMIN_ID:
        await message.answer("У тебя нет доступа к этой функции.")
        return

    await state.set_state(AdminSlotStates.waiting_for_date)

    await message.answer(
        "Введи дату в формате ГГГГ-ММ-ДД.\n"
        "Например: 2026-12-20"
    )



@dp.message(AdminSlotStates.waiting_for_date)
async def add_slot_date(message: Message, state: FSMContext):
    if message.from_user.id != ADMIN_ID:
        await state.clear()
        return
    if not message.text:
        await message.answer("Пожалуйста, введи дату текстом.")
        return

    try:
        datetime.strptime(message.text, "%Y-%m-%d")
    except ValueError:
        await message.answer(
            "Неверный формат даты. Введи дату, например: 2026-12-20"
        )
        return

    await state.update_data(slot_date=message.text)

    await state.set_state(AdminSlotStates.waiting_for_times)

    await message.answer(
        "Дата принята! Теперь введи время начала занятий через запятую.\n"
        "Например: 10:00, 11:30, 14:00"
    )



@dp.message(AdminSlotStates.waiting_for_times)
async def add_slot_times(message: Message, state: FSMContext):
    if message.from_user.id != ADMIN_ID:
        await state.clear()
        return
    if not message.text:
        await message.answer(
            "Пожалуйста, введи время текстом, например: 10:00, 11:30"
        )
        return

    data = await state.get_data()
    slot_date = data["slot_date"]

    times = [time.strip() for time in message.text.split(",")]

    added = []
    errors = []

    for time in times:
        try:
            datetime.strptime(time, "%H:%M")
        except ValueError:
            errors.append(f"{time}: неверный формат времени")
            continue

        result = add_slot(slot_date, time)

        if result == "success":
            added.append(time)
        elif result == "already_exists":
            errors.append(f"{time}: это время уже добавлено")
        elif result == "invalid_time":
            errors.append(f"{time}: начало должно быть в 00 или 30 минут")
        elif result == "past_date":
            errors.append(f"{time}: дата уже прошла")
        elif result == "past_time":
            errors.append(f"{time}: это время уже прошло")
        elif result == "date_too_far":
            errors.append(f"{time}: можно добавлять время только на 30 дней вперёд")
        elif result == "time_conflict":
            errors.append(
                f"{time}: это время конфликтует с другим занятием "
                "или необходимым перерывом в 15 минут"
            )
        else:
            errors.append(f"{time}: не удалось добавить")

    await state.clear()

    response = ""

    if added:
        response += "Добавлены свободные часы:\n"
        response += "\n".join(added)

    if errors:
        response += "\n\nНе удалось добавить:\n"
        response += "\n".join(errors)

    await message.answer(response or "Не удалось добавить время.")



@dp.message(lambda message: message.text == "Расписание")
async def schedule_handler(message: Message):
    if message.from_user.id != ADMIN_ID:
        await message.answer("У тебя нет доступа.")
        return

    schedule = get_schedule()

    if not schedule:
        await message.answer("На ближайшие 30 дней слотов нет.")
        return

    response = "Расписание на ближайшие 30 дней:\n\n"
    current_date = None

    for slot in schedule:
        date, time, status, booking_id, name, phone, booking_status = slot

        if date != current_date:
            current_date = date
            formatted_date = datetime.strptime(
                date, "%Y-%m-%d"
            ).strftime("%d.%m.%Y")

            response += f"\n📅 {formatted_date}\n"

        if status == "closed":
            response += f"⚫ {time} — Закрыто\n"

        elif status == "unavailable":
            response += f"⚪ {time} — Недоступно\n"

        elif booking_id is None:
            response += f"🟢 {time} — Свободно\n"

        elif booking_status == "completed":
            response += (
                f"✅ {time} — Проведено\n"
                f"   Ученик: {name}\n"
            )

        else:
            response += (
                f"🔴 {time} — Занято\n"
                f"   Ученик: {name}\n"
            )

    
    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="🟢 Свободные слоты",
                    callback_data="show_free_slots"
                ),
                InlineKeyboardButton(
                    text="⚫ Закрытые слоты",
                    callback_data="show_closed_slots"
                )
            ]
        ]
    )


    await message.answer(
        response,
        reply_markup=keyboard
    )


@dp.callback_query(F.data == "show_free_slots")
async def show_free_slots_handler(callback: CallbackQuery):
    if callback.from_user.id != ADMIN_ID:
        await callback.answer("У тебя нет доступа.", show_alert=True)
        return

    slots = get_free_slots()

    if not slots:
        await callback.message.answer("Свободных слотов нет.")
        await callback.answer()
        return

    text = "🟢 Свободные слоты:\n\n"
    keyboard_rows = []

    for slot_id, date, time in slots:
        formatted_date = datetime.strptime(
            date, "%Y-%m-%d"
        ).strftime("%d.%m.%Y")

        text += f"📅 {formatted_date} — {time}\n"

        keyboard_rows.append([
            InlineKeyboardButton(
                text=f"🗑 Удалить {formatted_date} {time}",
                callback_data=f"delete_free_slot:{slot_id}"
            )
        ])

    keyboard = InlineKeyboardMarkup(
        inline_keyboard=keyboard_rows
    )

    await callback.message.answer(
        text,
        reply_markup=keyboard
    )

    await callback.answer()


@dp.callback_query(F.data.startswith("delete_free_slot:"))
async def confirm_delete_free_slot_handler(callback: CallbackQuery):
    if callback.from_user.id != ADMIN_ID:
        await callback.answer("У тебя нет доступа.", show_alert=True)
        return

    slot_id = int(callback.data.split(":")[1])

    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="Да, удалить",
                    callback_data=f"confirm_delete_slot:{slot_id}"
                ),
                InlineKeyboardButton(
                    text="Отмена",
                    callback_data="cancel_delete_slot"
                )
            ]
        ]
    )

    await callback.message.answer(
        "Ты действительно хочешь удалить этот свободный слот?",
        reply_markup=keyboard
    )

    await callback.answer()


@dp.callback_query(F.data == "cancel_delete_slot")
async def cancel_delete_slot_handler(callback: CallbackQuery):
    if callback.from_user.id != ADMIN_ID:
        await callback.answer("У тебя нет доступа.", show_alert=True)
        return

    await callback.message.edit_text("Удаление отменено.")
    await callback.answer()



@dp.callback_query(F.data.startswith("confirm_delete_slot:"))
async def confirm_delete_slot_handler(callback: CallbackQuery):
    if callback.from_user.id != ADMIN_ID:
        await callback.answer("У тебя нет доступа.", show_alert=True)
        return

    try:
        slot_id = int(callback.data.split(":")[1])
    except (ValueError, IndexError):
        await callback.answer("Некорректный ID слота.", show_alert=True)
        return

    result = delete_free_slot(slot_id)

    if result == "success":
        await callback.message.edit_text(
            "🗑 Свободный слот успешно удалён."
        )

    elif result == "not_found":
        await callback.message.edit_text(
            "Этот слот уже не найден."
        )

    elif result == "not_free":
        await callback.message.edit_text(
            "Этот слот больше не является свободным."
        )

    elif result == "has_booking":
        await callback.message.edit_text(
            "Нельзя удалить слот с активной или завершённой записью."
        )

    else:
        await callback.message.edit_text(
            "Не удалось удалить слот. Попробуй ещё раз."
        )

    await callback.answer()



@dp.callback_query(F.data == "show_closed_slots")
async def show_closed_slots_handler(callback: CallbackQuery):
    if callback.from_user.id != ADMIN_ID:
        await callback.answer("У тебя нет доступа.", show_alert=True)
        return

    slots = get_closed_slots()

    if not slots:
        await callback.message.answer("Закрытых слотов нет.")
        await callback.answer()
        return

    text = "⚫ Закрытые слоты:\n\n"
    keyboard_rows = []

    for slot_id, date, time in slots:
        formatted_date = datetime.strptime(
            date, "%Y-%m-%d"
        ).strftime("%d.%m.%Y")

        text += f"📅 {formatted_date} — {time}\n"

        keyboard_rows.append([
            InlineKeyboardButton(
                text=f"Открыть {formatted_date} {time}",
                callback_data=f"reopen_slot:{slot_id}"
            )
        ])

    keyboard = InlineKeyboardMarkup(
        inline_keyboard=keyboard_rows
    )

    await callback.message.answer(
        text,
        reply_markup=keyboard
    )

    await callback.answer()

@dp.callback_query(F.data.startswith("reopen_slot:"))
async def reopen_slot_handler(callback: CallbackQuery):
    if callback.from_user.id != ADMIN_ID:
        await callback.answer(
            "У тебя нет доступа.",
            show_alert=True
        )
        return

    try:
        slot_id = int(callback.data.split(":")[1])
    except (ValueError, IndexError):
        await callback.answer(
            "Некорректный ID слота.",
            show_alert=True
        )
        return

    result = reopen_slot(slot_id)

    if result == "past_time":
        await callback.answer(
            "Нельзя открыть слот на прошедшую дату или время.",
            show_alert=True
        )
        return

    if result == "time_conflict":
        await callback.answer(
            "Нельзя открыть слот: рядом уже есть другое занятие или слот. "
            "Между занятиями нужен перерыв 15 минут.",
            show_alert=True
        )
        return

    if result == "not_found":
        await callback.answer(
            "Слот не найден или уже открыт.",
            show_alert=True
        )
        return

    if result != "success":
        await callback.answer(
            "Не удалось открыть слот. Попробуй ещё раз.",
            show_alert=True
        )
        return

    slots = get_closed_slots()

    if not slots:
        await callback.message.edit_text(
            "✅ Слот снова открыт!\n\n"
            "Закрытых слотов больше нет.",
            reply_markup=None
        )
    else:
        text = "⚫ Закрытые слоты:\n\n"
        keyboard_rows = []

        for closed_slot_id, date, time in slots:
            formatted_date = datetime.strptime(
                date, "%Y-%m-%d"
            ).strftime("%d.%m.%Y")

            text += f"📅 {formatted_date} — {time}\n"

            keyboard_rows.append([
                InlineKeyboardButton(
                    text=f"Открыть {formatted_date} {time}",
                    callback_data=f"reopen_slot:{closed_slot_id}"
                )
            ])

        keyboard = InlineKeyboardMarkup(
            inline_keyboard=keyboard_rows
        )

        await callback.message.edit_text(
            "✅ Слот снова открыт!\n\n" + text,
            reply_markup=keyboard
        )

    await callback.answer("Слот снова открыт!")

def build_booking_card(bookings, index):
    booking_id, name, phone, date, time, status = bookings[index]

    formatted_date = datetime.strptime(
        date, "%Y-%m-%d"
    ).strftime("%d.%m.%Y")

    if status == "scheduled":
        status_text = "🟢 Запланировано"
    elif status == "completed":
        status_text = "✅ Проведено"
    elif status == "cancelled":
        status_text = "❌ Отменено"
    else:
        status_text = status

    text = (
        f"Запись №{booking_id}\n"
        f"Запись {index + 1} из {len(bookings)}\n\n"
        f"Ученик: {name}\n"
        f"Телефон: {phone}\n"
        f"Дата: {formatted_date}\n"
        f"Время: {time}\n"
        f"Статус: {status_text}"
    )

    keyboard_rows = []

    if status == "scheduled":
        keyboard_rows.append([
            InlineKeyboardButton(
                text="Отметить проведённым",
                callback_data=f"complete_booking:{booking_id}"
            )
        ])

        keyboard_rows.append([
            InlineKeyboardButton(
                text="Отменить занятие",
                callback_data=f"admin_cancel_booking:{booking_id}"
            )
        ])

    navigation = []

    if index > 0:
        navigation.append(
            InlineKeyboardButton(
                text="← Предыдущая",
                callback_data=f"admin_bookings_page:{index - 1}"
            )
        )

    if index < len(bookings) - 1:
        navigation.append(
            InlineKeyboardButton(
                text="Следующая →",
                callback_data=f"admin_bookings_page:{index + 1}"
            )
        )

    if navigation:
        keyboard_rows.append(navigation)
    
    if index > 0:
        keyboard_rows.append([
            InlineKeyboardButton(
                text="⏮ В начало",
                callback_data="admin_bookings_page:0"
            )
        ])

    keyboard = InlineKeyboardMarkup(
        inline_keyboard=keyboard_rows
    )

    return text, keyboard


@dp.message(lambda message: message.text == "Все записи")
async def all_bookings_handler(message: Message):
    if message.from_user.id != ADMIN_ID:
        await message.answer("У тебя нет доступа.")
        return

    bookings = get_all_bookings()

    if not bookings:
        await message.answer("Записей пока нет.")
        return

    text, keyboard = build_booking_card(bookings, 0)

    await message.answer(
        text,
        reply_markup=keyboard
    )


@dp.callback_query(
    F.data.startswith("admin_bookings_page:")
)
async def admin_bookings_page_handler(callback: CallbackQuery):
    if callback.from_user.id != ADMIN_ID:
        await callback.answer("У тебя нет доступа.", show_alert=True)
        return

    index = int(callback.data.split(":")[1])
    bookings = get_all_bookings()

    if not bookings:
        await callback.message.edit_text("Записей пока нет.")
        await callback.answer()
        return

    index = max(0, min(index, len(bookings) - 1))

    text, keyboard = build_booking_card(bookings, index)

    await callback.message.edit_text(
        text,
        reply_markup=keyboard
    )

    await callback.answer()
    
@dp.callback_query(F.data.startswith("admin_cancel_booking:"))
async def admin_cancel_booking_handler(callback: CallbackQuery):
    if callback.from_user.id != ADMIN_ID:
        await callback.answer("У тебя нет доступа.", show_alert=True)
        return

    booking_id = int(callback.data.split(":")[1])

    booking = admin_cancel_booking(booking_id)

    if booking is None:
        await callback.answer(
            "Запись уже отменена или не найдена.",
            show_alert=True
        )
        return

    telegram_id, student_name, date, time = booking

    formatted_date = datetime.strptime(
        date, "%Y-%m-%d"
    ).strftime("%d.%m.%Y")

    try:
        await callback.bot.send_message(
            chat_id=telegram_id,
            text=(
                "❗ Репетитор отменил занятие.\n\n"
                f"Дата: {formatted_date}\n"
                f"Время: {time}\n\n"
                "По вопросам свяжитесь с репетитором."
            )
        )
        notification_text = "Ученик получил уведомление."

    except Exception:
        notification_text = "Не удалось отправить уведомление ученику."

    bookings = get_all_bookings()

    index = next(
        (
            i for i, item in enumerate(bookings)
            if item[0] == booking_id
        ),
        None
    )

    if index is not None:
        text, keyboard = build_booking_card(bookings, index)

        await callback.message.edit_text(
            text + "\n\n" + notification_text,
            reply_markup=keyboard
        )

    await callback.answer("Занятие отменено")

@dp.message(lambda message: message.text == "Ученики")
async def students_handler(message: Message):
    if message.from_user.id != ADMIN_ID:
        await message.answer("У тебя нет доступа.")
        return

    students = get_all_students()

    if not students:
        await message.answer("Учеников пока нет.")
        return

    keyboard = []

    for student in students:
        student_id, telegram_id, name, phone, lessons_count = student

        button = InlineKeyboardButton(
            text=name,
            callback_data=f"student_history:{telegram_id}"
        )

        keyboard.append([button])

    markup = InlineKeyboardMarkup(inline_keyboard=keyboard)

    await message.answer(
        "Выбери ученика, чтобы посмотреть историю занятий:",
        reply_markup=markup
    )

@dp.callback_query(lambda callback: callback.data.startswith("student_history:"))
async def student_history_handler(callback: CallbackQuery):
    if callback.from_user.id != ADMIN_ID:
        await callback.answer("У тебя нет доступа.", show_alert=True)
        return

    telegram_id = int(callback.data.split(":")[1])

    bookings = get_student_bookings(telegram_id)

    if not bookings:
        await callback.message.answer("У этого ученика пока нет записей.")
        await callback.answer()
        return

    response = "История занятий:\n\n"

    for booking in bookings:
        booking_id, date, time, status = booking

        formatted_date = datetime.strptime(
            date, "%Y-%m-%d"
        ).strftime("%d.%m.%Y")

        if status == "scheduled":
            status_text = "Запланировано"
        elif status == "completed":
            status_text = "Проведено"
        elif status == "cancelled":
            status_text = "Отменено"
        else:
            status_text = status

        response += (
            f"Запись №{booking_id}\n"
            f"Дата: {formatted_date}\n"
            f"Время: {time}\n"
            f"Статус: {status_text}\n\n"
        )

    await callback.message.answer(response)
    await callback.answer()


@dp.callback_query(
    lambda callback: callback.data.startswith("complete_booking:")
)
async def complete_booking_handler(callback: CallbackQuery):
    if callback.from_user.id != ADMIN_ID:
        await callback.answer("У тебя нет доступа.", show_alert=True)
        return

    booking_id = int(callback.data.split(":")[1])

    success = complete_booking(booking_id)

    if success:
        bookings = get_all_bookings()

        index = next(
            (
                i for i, booking in enumerate(bookings)
                if booking[0] == booking_id
            ),
            None
        )

        if index is not None:
            text, keyboard = build_booking_card(bookings, index)

            await callback.message.edit_text(
                text,
                reply_markup=keyboard
            )

        await callback.answer("Занятие отмечено проведённым.")

    else:
        await callback.answer(
            "Не удалось изменить статус. Возможно, запись уже не запланирована.",
            show_alert=True
        )

@dp.callback_query(
    lambda callback: callback.data.startswith("booking_date:")
)
async def booking_date_handler(callback: CallbackQuery):
    date = callback.data.split(":")[1]

    slots = get_available_slots()

    available_slots = [
        slot for slot in slots
        if slot[1] == date
    ]

    if not available_slots:
        await callback.message.edit_text(
            "На эту дату свободного времени уже нет. Попробуй выбрать другую дату."
        )
        await callback.answer()
        return

    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=slot[2],
                    callback_data=f"booking_time:{slot[0]}"
                )
            ]
            for slot in available_slots
        ]
    )

    formatted_date = datetime.strptime(
        date, "%Y-%m-%d"
    ).strftime("%d.%m.%Y")

    await callback.message.edit_text(
        f"Свободное время на {formatted_date}:",
        reply_markup=keyboard
    )

    await callback.answer()


@dp.callback_query(
    lambda callback: callback.data.startswith("booking_time:")
)
async def booking_time_handler(
    callback: CallbackQuery,
    state: FSMContext
):
    slot_id = int(callback.data.split(":")[1])

    available_slots = get_available_slots()

    if not any(slot[0] == slot_id for slot in available_slots):
        await callback.message.edit_text(
            "К сожалению, это время уже недоступно. "
            "Вернись к выбору даты и выбери другое."
        )
        await callback.answer()
        return

    await state.update_data(slot_id=slot_id)
    await state.set_state(BookingStates.waiting_for_name)

    await callback.message.answer(
        "Отлично! Напиши своё имя и фамилию:"
    )

    await callback.answer()

@dp.message(BookingStates.waiting_for_name)
async def booking_name_handler(
    message: Message,
    state: FSMContext
):
    if not message.text:
        await message.answer("Пожалуйста, введи имя и фамилию текстом.")
        return

    name = " ".join(message.text.split())

    if len(name) > 100:
        await message.answer("Имя и фамилия слишком длинные. Попробуй ещё раз.")
        return

    parts = name.split()

    if len(parts) < 2:
        await message.answer("Пожалуйста, напиши имя и фамилию через пробел.")
        return

    name_pattern = re.compile(
        r"^[А-Яа-яЁёA-Za-z]+(?:[-'][А-Яа-яЁёA-Za-z]+)*$"
    )

    if not all(
        len(part) >= 2 and name_pattern.fullmatch(part)
        for part in parts
    ):
        await message.answer(
            "Имя и фамилия должны содержать только буквы.\n"
            "Можно использовать кириллицу, латиницу, дефис и апостроф.\n"
            "Попробуй ещё раз."
        )
        return

    await state.update_data(name=name)
    await state.set_state(BookingStates.waiting_for_phone)

    keyboard = ReplyKeyboardMarkup(
        keyboard=[
            [
                KeyboardButton(
                    text="Отправить номер телефона",
                    request_contact=True
                )
            ]
        ],
        resize_keyboard=True,
        one_time_keyboard=True
    )

    await message.answer(
        "Теперь отправь свой номер телефона кнопкой ниже.",
        reply_markup=keyboard
    )


@dp.message(BookingStates.waiting_for_phone)
async def booking_phone_handler(
    message: Message,
    state: FSMContext
):
    if not message.contact:
        await message.answer(
            "Пожалуйста, отправь номер через кнопку «Отправить номер телефона»."
        )
        return

    if message.contact.user_id != message.from_user.id:
        await message.answer(
            "Пожалуйста, отправь свой собственный номер телефона."
        )
        return

    phone = message.contact.phone_number

    data = await state.get_data()

    name = data["name"]
    slot_id = data["slot_id"]

    user_id = add_user(
        telegram_id=message.from_user.id,
        name=name,
        phone=phone
    )

    await state.update_data(phone=phone)

    slot = get_slot_info(slot_id)

    if slot is None:
        await message.answer("Это время больше недоступно. Выбери другое.")
        await state.clear()
        return

    
    result = create_booking(
        user_id=user_id,
        slot_id=slot_id,
        student_name=name,
        student_phone=phone
    )


    if result == "success":
        date, time = slot
        formatted_date = datetime.strptime(date, "%Y-%m-%d").strftime("%d.%m.%Y")

        try:
            await message.bot.send_message(
                ADMIN_ID,
                f"🔔 Новая запись на занятие!\n\n"
                f"👤 Ученик: {name}\n"
                f"📞 Телефон: {phone}\n"
                f"📅 Дата: {formatted_date}\n"
                f"🕒 Время: {time}"
            )
        

        except Exception as error:
            print(f"Не удалось уведомить репетитора: {error}")

        await message.answer(
            f"✅ Ты успешно записан на занятие!\n\n"
            f"📅 Дата: {formatted_date}\n"
            f"🕒 Время: {time}\n"
            f"👤 Ученик: {name}",
            reply_markup=main_keyboard
        )

    else:
        await message.answer(
            "К сожалению, это время уже недоступно. Попробуй выбрать другое.",
            reply_markup=main_keyboard
        )

    await state.clear()


async def main():
    init_db()
    bot = Bot(token=BOT_TOKEN)
    print("Бот запущен!")

    

    reminder_task = asyncio.create_task(reminder_loop(bot))

    try:
        await dp.start_polling(bot)
    finally:
        reminder_task.cancel()
        try:
            await reminder_task
        except asyncio.CancelledError:
            pass


if __name__ == "__main__":
    asyncio.run(main())


