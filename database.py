
import sqlite3
import os
from datetime import datetime, timezone, timedelta
from zoneinfo import ZoneInfo

DB_PATH = os.path.join(
    os.path.dirname(os.path.abspath(__file__)),
    "tutor.db"
)

def connect_db():
    connection = sqlite3.connect(DB_PATH)
    connection.execute("PRAGMA foreign_keys = ON")
    return connection

def init_db():
    connection = connect_db()

    cursor = connection.cursor()

    # Таблица пользователей
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            telegram_id INTEGER UNIQUE NOT NULL,
            name TEXT,
            phone TEXT,
            created_at TEXT
        )
    """)

    # Таблица свободного времени
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS slots (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            date TEXT NOT NULL,
            time TEXT NOT NULL,
            status TEXT DEFAULT 'open',
            UNIQUE(date, time)
        )
    """)

    # Таблица записей
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS bookings (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL,
        slot_id INTEGER NOT NULL,
        student_name TEXT,
        student_phone TEXT,
        status TEXT DEFAULT 'scheduled',
        created_at TEXT,
        reminder_24h_sent INTEGER DEFAULT 0,
        reminder_1h_sent INTEGER DEFAULT 0,
        FOREIGN KEY (user_id) REFERENCES users(id),
        FOREIGN KEY (slot_id) REFERENCES slots(id)
    )
""")

    # Проверяем наличие новых столбцов
    cursor.execute("PRAGMA table_info(bookings)")
    columns = [column[1] for column in cursor.fetchall()]

    if "student_name" not in columns:
        cursor.execute(
            "ALTER TABLE bookings ADD COLUMN student_name TEXT"
        )

    if "student_phone" not in columns:
        cursor.execute(
            "ALTER TABLE bookings ADD COLUMN student_phone TEXT"
        )
    
    if "reminder_24h_sent" not in columns:
        cursor.execute(
            "ALTER TABLE bookings ADD COLUMN reminder_24h_sent INTEGER DEFAULT 0"
    )

    if "reminder_1h_sent" not in columns:
        cursor.execute(
            "ALTER TABLE bookings ADD COLUMN reminder_1h_sent INTEGER DEFAULT 0"
    )

    # Таблица профиля репетитора
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS tutor_profile (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            description TEXT,
            photo TEXT,
            price INTEGER
        )
    """)

    # Запрещаем две активные записи на один слот
    cursor.execute("""
        CREATE UNIQUE INDEX IF NOT EXISTS
        unique_active_booking
        ON bookings(slot_id)
        WHERE status = 'scheduled'
    """)

    connection.commit()


    connection.close()

    

def add_user(telegram_id, name, phone):
    connection = connect_db()
    cursor = connection.cursor()

    created_at = datetime.now(timezone.utc).isoformat()

    cursor.execute("""
        INSERT INTO users (telegram_id, name, phone, created_at)
        VALUES (?, ?, ?, ?)
        ON CONFLICT(telegram_id) DO UPDATE SET
            name = excluded.name,
            phone = excluded.phone
    """, (telegram_id, name, phone, created_at))

    connection.commit()

    cursor.execute(
        "SELECT id FROM users WHERE telegram_id = ?",
        (telegram_id,)
    )

    user_id = cursor.fetchone()[0]

    connection.close()

    return user_id

def get_user(telegram_id):
    connection = connect_db()
    cursor = connection.cursor()

    cursor.execute(
        "SELECT * FROM users WHERE telegram_id = ?",
        (telegram_id,)
    )

    user = cursor.fetchone()

    connection.close()

    return user



def add_slot(date, time):
    slot_time = datetime.strptime(time, "%H:%M")

    if slot_time.minute not in (0, 30):
        return "invalid_time"

    moscow_tz = ZoneInfo("Europe/Moscow")
    now = datetime.now(moscow_tz)
    today = now.date()

    slot_date = datetime.strptime(date, "%Y-%m-%d").date()

    if slot_date < today:
        return "past_date"

    if slot_date > today + timedelta(days=30):
        return "date_too_far"

    if slot_date == today and slot_time.time() <= now.time():
        return "past_time"

    connection = connect_db()

    try:
        cursor = connection.cursor()
        cursor.execute("BEGIN IMMEDIATE")

        # Проверяем другие открытые слоты
        cursor.execute(
            """
            SELECT time
            FROM slots
            WHERE date = ?
            AND status = 'open'
            """,
            (date,)
        )

        existing_slots = cursor.fetchall()

        new_start = slot_time

        for slot in existing_slots:
            existing_start = datetime.strptime(
                slot[0], "%H:%M"
            )

            if new_start == existing_start:
                continue

            difference = abs(
                (new_start - existing_start).total_seconds()
            ) / 60

            if difference < 75:
                connection.rollback()
                return "time_conflict"

        # Проверяем существующие занятия
        cursor.execute(
            """
            SELECT booked_slot.time
            FROM bookings AS booked
            JOIN slots AS booked_slot
                ON booked.slot_id = booked_slot.id
            WHERE booked_slot.date = ?
            AND booked.status IN ('scheduled', 'completed')
            """,
            (date,)
        )

        existing_bookings = cursor.fetchall()

        for booking in existing_bookings:
            booked_start = datetime.strptime(
                booking[0], "%H:%M"
            )

            difference = abs(
                (new_start - booked_start).total_seconds()
            ) / 60

            if difference < 75:
                connection.rollback()
                return "time_conflict"

                # Проверяем, существует ли слот на эту дату и время
        cursor.execute(
            """
            SELECT id, status
            FROM slots
            WHERE date = ? AND time = ?
            """,
            (date, time)
        )

        existing_slot = cursor.fetchone()

        if existing_slot:
            slot_id, status = existing_slot

            if status == "deleted":
                # Восстанавливаем ранее удалённый слот
                cursor.execute(
                    """
                    UPDATE slots
                    SET status = 'open'
                    WHERE id = ? AND status = 'deleted'
                    """,
                    (slot_id,)
                )

                if cursor.rowcount != 1:
                    connection.rollback()
                    return "already_exists"

                connection.commit()
                return "success"

            connection.rollback()
            return "already_exists"

        # Если такого слота нет — создаём новый
        cursor.execute(
            """
            INSERT INTO slots (date, time)
            VALUES (?, ?)
            """,
            (date, time)
        )

        connection.commit()
        return "success"

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()


def get_available_slots():
    moscow_tz = ZoneInfo("Europe/Moscow")
    now = datetime.now(moscow_tz)

    today = now.date()
    current_time = now.strftime("%H:%M")
    end_date = today + timedelta(days=30)

    connection = connect_db()
    cursor = connection.cursor()

    cursor.execute(
        """
        SELECT *
        FROM slots
        WHERE status = 'open'
        AND date BETWEEN ? AND ?

        AND (
            date > ?
            OR (date = ? AND time > ?)
        )

        AND NOT EXISTS (
            SELECT 1
            FROM bookings
            WHERE bookings.slot_id = slots.id
            AND bookings.status IN ('scheduled', 'completed')
        )

        AND NOT EXISTS (
            SELECT 1
            FROM bookings
            JOIN slots AS booked_slot
                ON bookings.slot_id = booked_slot.id
            WHERE bookings.status IN ('scheduled', 'completed')
            AND booked_slot.date = slots.date
            AND ABS(
                (
                    julianday(slots.date || ' ' || slots.time)
                    -
                    julianday(booked_slot.date || ' ' || booked_slot.time)
                ) * 1440
            ) < 75
        )

        AND NOT EXISTS (
            SELECT 1
            FROM slots AS other_slot
            WHERE other_slot.date = slots.date
            AND other_slot.id != slots.id
            AND other_slot.status = 'open'
            AND other_slot.time < slots.time

            AND (
                slots.date > ?
                OR other_slot.time > ?
            )

            AND NOT EXISTS (
                SELECT 1
                FROM bookings AS other_booking
                WHERE other_booking.slot_id = other_slot.id
                AND other_booking.status IN ('scheduled', 'completed')
            )

            AND NOT EXISTS (
                SELECT 1
                FROM bookings AS booked
                JOIN slots AS booked_slot
                    ON booked.slot_id = booked_slot.id
                WHERE booked.status IN ('scheduled', 'completed')
                AND booked_slot.date = other_slot.date
                AND ABS(
                    (
                        julianday(other_slot.date || ' ' || other_slot.time)
                        -
                        julianday(booked_slot.date || ' ' || booked_slot.time)
                    ) * 1440
                ) < 75
            )

            AND ABS(
                (
                    julianday(slots.date || ' ' || slots.time)
                    -
                    julianday(other_slot.date || ' ' || other_slot.time)
                ) * 1440
            ) < 75
        )

        ORDER BY date, time
        """,
        (
            today.isoformat(),
            end_date.isoformat(),
            today.isoformat(),
            today.isoformat(),
            current_time,
            today.isoformat(),
            current_time
        )
    )

    slots = cursor.fetchall()
    connection.close()

    return slots


def get_schedule():
    moscow_tz = ZoneInfo("Europe/Moscow")

    now = datetime.now(moscow_tz)
    today = now.date()
    current_time = now.strftime("%H:%M")
    end_date = today + timedelta(days=30)

    connection = connect_db()
    cursor = connection.cursor()

    try:
        cursor.execute(
            """
            SELECT
                slots.date,
                slots.time,
                CASE
                    WHEN slots.status = 'open'
                    AND bookings.id IS NULL
                    AND (
                        EXISTS (
                            SELECT 1
                            FROM bookings AS nearby_booking
                            JOIN slots AS booked_slot
                                ON nearby_booking.slot_id = booked_slot.id
                            WHERE nearby_booking.status IN ('scheduled', 'completed')
                            AND booked_slot.date = slots.date
                            AND ABS(
                                (
                                    julianday(slots.date || ' ' || slots.time)
                                    -
                                    julianday(booked_slot.date || ' ' || booked_slot.time)
                                ) * 1440
                            ) < 75
                        )

                        OR EXISTS (
                            SELECT 1
                            FROM slots AS other_slot
                            WHERE other_slot.date = slots.date
                            AND other_slot.id != slots.id
                            AND other_slot.status = 'open'
                            AND other_slot.time < slots.time

                            AND (
                                slots.date > ?
                                OR other_slot.time > ?
                            )

                            AND NOT EXISTS (
                                SELECT 1
                                FROM bookings AS other_booking
                                WHERE other_booking.slot_id = other_slot.id
                                AND other_booking.status IN ('scheduled', 'completed')
                            )

                            AND NOT EXISTS (
                                SELECT 1
                                FROM bookings AS booked
                                JOIN slots AS booked_slot
                                    ON booked.slot_id = booked_slot.id
                                WHERE booked.status IN ('scheduled', 'completed')
                                AND booked_slot.date = other_slot.date
                                AND ABS(
                                    (
                                        julianday(other_slot.date || ' ' || other_slot.time)
                                        -
                                        julianday(booked_slot.date || ' ' || booked_slot.time)
                                    ) * 1440
                                ) < 75
                            )

                            AND ABS(
                                (
                                    julianday(slots.date || ' ' || slots.time)
                                    -
                                    julianday(other_slot.date || ' ' || other_slot.time)
                                ) * 1440
                            ) < 75
                        )
                    )
                    THEN 'unavailable'
                    ELSE slots.status
                END AS status,
                bookings.id,
                bookings.student_name,
                bookings.student_phone,
                bookings.status AS booking_status
            FROM slots
            LEFT JOIN bookings
                ON bookings.slot_id = slots.id
                AND bookings.status IN ('scheduled', 'completed')
            WHERE slots.date BETWEEN ? AND ?
            AND slots.status != 'deleted'
            AND (
                slots.date > ?
                OR (slots.date = ? AND slots.time > ?)
            )
            ORDER BY slots.date, slots.time
            """,
            (
                today.isoformat(),
                current_time,
                today.isoformat(),
                end_date.isoformat(),
                today.isoformat(),
                today.isoformat(),
                current_time
            )
        )

        schedule = cursor.fetchall()
        return schedule

    finally:
        connection.close()


def create_booking(user_id, slot_id, student_name, student_phone):
    connection = connect_db()
    cursor = connection.cursor()

    def reject(reason):
        connection.rollback()
        return reason

    try:
        # Блокируем параллельные операции записи до завершения бронирования
        connection.execute("BEGIN IMMEDIATE")

        cursor.execute(
            "SELECT status, date, time FROM slots WHERE id = ?",
            (slot_id,)
        )
        slot = cursor.fetchone()

        if slot is None:
            return reject("slot_not_found")

        if slot[0] != "open":
            return reject("slot_closed")

        moscow_tz = ZoneInfo("Europe/Moscow")
        now = datetime.now(moscow_tz)

        today = now.date()
        slot_date = datetime.strptime(slot[1], "%Y-%m-%d").date()
        slot_time = datetime.strptime(slot[2], "%H:%M").time()

        if slot_date < today:
            return reject("past_date")

        if slot_date == today and slot_time <= now.time():
            return reject("past_time")

        if slot_date > today + timedelta(days=30):
            return reject("date_too_far")

        # Проверяем, не занято ли именно это время
        cursor.execute(
            """
            SELECT id FROM bookings
            WHERE slot_id = ?
            AND status IN ('scheduled', 'completed')
            """,
            (slot_id,)
        )

        if cursor.fetchone() is not None:
            return reject("slot_booked")

        # Получаем все занятия в этот день
        cursor.execute(
            """
            SELECT slots.time
            FROM bookings
            JOIN slots ON bookings.slot_id = slots.id
            WHERE bookings.status IN ('scheduled', 'completed')
            AND slots.date = ?
            """,
            (slot[1],)
        )

        existing_slots = cursor.fetchall()

        new_start = datetime.strptime(slot[2], "%H:%M")
        new_end = new_start + timedelta(minutes=60)

        # Проверяем пересечение с другими занятиями
        for existing_slot in existing_slots:
            existing_start = datetime.strptime(
                existing_slot[0], "%H:%M"
            )
            existing_end = existing_start + timedelta(minutes=60)

            if (
                new_start < existing_end + timedelta(minutes=15)
                and new_end + timedelta(minutes=15) > existing_start
            ):
                return reject("time_conflict")

        # Создаём запись
        cursor.execute(
            """
            INSERT INTO bookings (
                user_id,
                slot_id,
                student_name,
                student_phone,
                status,
                created_at
            )
            VALUES (?, ?, ?, ?, 'scheduled', CURRENT_TIMESTAMP)
            """,
            (user_id, slot_id, student_name, student_phone)
        )

        connection.commit()
        return "success"

    except sqlite3.IntegrityError:
        connection.rollback()
        return "slot_booked"

    finally:
        connection.close()




def get_slot_info(slot_id):
    connection = connect_db()
    cursor = connection.cursor()

    cursor.execute(
        """
        SELECT date, time
        FROM slots
        WHERE id = ?
        """,
        (slot_id,)
    )

    slot = cursor.fetchone()
    connection.close()

    return slot


def get_booking(booking_id):
    connection = connect_db()
    cursor = connection.cursor()

    cursor.execute(
        """
        SELECT bookings.id, bookings.user_id,
               slots.date, slots.time, bookings.status
        FROM bookings
        JOIN slots ON bookings.slot_id = slots.id
        WHERE bookings.id = ?
        """,
        (booking_id,)
    )

    booking = cursor.fetchone()
    connection.close()

    return booking  



def get_user_bookings(telegram_id):
    moscow_tz = ZoneInfo("Europe/Moscow")
    now = datetime.now(moscow_tz)

    today = now.strftime("%Y-%m-%d")
    current_time = now.strftime("%H:%M")

    connection = connect_db()
    cursor = connection.cursor()

    cursor.execute(
        """
        SELECT bookings.id, slots.date, slots.time, bookings.status
        FROM bookings
        JOIN users ON bookings.user_id = users.id
        JOIN slots ON bookings.slot_id = slots.id
        WHERE users.telegram_id = ?
        AND bookings.status = 'scheduled'
        AND (
            slots.date > ?
            OR (slots.date = ? AND slots.time > ?)
        )
        ORDER BY slots.date, slots.time
        """,
        (telegram_id, today, today, current_time)
    )

    bookings = cursor.fetchall()
    connection.close()

    return bookings


def get_active_bookings(telegram_id):
    connection = connect_db()
    cursor = connection.cursor()

    cursor.execute(
        """
        SELECT bookings.id, slots.date, slots.time, bookings.status
        FROM bookings
        JOIN users ON bookings.user_id = users.id
        JOIN slots ON bookings.slot_id = slots.id
        WHERE users.telegram_id = ?
        AND bookings.status = 'scheduled'
        ORDER BY slots.date, slots.time
        """,
        (telegram_id,)
    )

    bookings = cursor.fetchall()
    connection.close()

    return bookings




def cancel_booking(booking_id, telegram_id):
    connection = connect_db()

    try:
        cursor = connection.cursor()
        cursor.execute("BEGIN IMMEDIATE")

        cursor.execute(
            """
            SELECT
                bookings.id,
                users.telegram_id,
                slots.date,
                slots.time,
                bookings.status
            FROM bookings
            JOIN users ON bookings.user_id = users.id
            JOIN slots ON bookings.slot_id = slots.id
            WHERE bookings.id = ?
            """,
            (booking_id,)
        )

        booking = cursor.fetchone()

        if booking is None:
            connection.rollback()
            return "booking_not_found"

        if booking[1] != telegram_id:
            connection.rollback()
            return "not_your_booking"

        if booking[4] != "scheduled":
            connection.rollback()
            return "booking_not_active"

        moscow_tz = ZoneInfo("Europe/Moscow")
        now = datetime.now(moscow_tz)

        booking_datetime = datetime.strptime(
            f"{booking[2]} {booking[3]}",
            "%Y-%m-%d %H:%M"
        ).replace(tzinfo=moscow_tz)

        time_until_booking = booking_datetime - now

        if time_until_booking < timedelta(hours=12):
            connection.rollback()
            return "cancellation_too_late"

        cursor.execute(
            """
            UPDATE bookings
            SET status = 'cancelled'
            WHERE id = ?
            AND status = 'scheduled'
            """,
            (booking_id,)
        )

        if cursor.rowcount == 0:
            connection.rollback()
            return "booking_not_active"

        connection.commit()
        return "success"

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()

def get_all_bookings():
    connection = connect_db()
    cursor = connection.cursor()

    cursor.execute(
        """
        SELECT
            bookings.id,
            bookings.student_name,
            bookings.student_phone,
            slots.date,
            slots.time,
            bookings.status
        FROM bookings
        JOIN slots ON bookings.slot_id = slots.id
        ORDER BY slots.date DESC, slots.time DESC
        """
    )

    bookings = cursor.fetchall()
    connection.close()

    return bookings

def get_all_students():
    connection = connect_db()
    cursor = connection.cursor()

    cursor.execute(
        """
        SELECT
            users.id,
            users.telegram_id,
            users.name,
            users.phone,
            COUNT(bookings.id) AS lessons_count
        FROM users
        LEFT JOIN bookings
            ON bookings.user_id = users.id
        GROUP BY users.id
        ORDER BY users.name
        """
    )

    students = cursor.fetchall()
    connection.close()

    return students


def get_student_bookings(telegram_id):
    connection = connect_db()
    cursor = connection.cursor()

    cursor.execute(
        """
        SELECT
            bookings.id,
            slots.date,
            slots.time,
            bookings.status
        FROM bookings
        JOIN users
            ON bookings.user_id = users.id
        JOIN slots
            ON bookings.slot_id = slots.id
        WHERE users.telegram_id = ?
        ORDER BY slots.date DESC, slots.time DESC
        """,
        (telegram_id,)
    )
    bookings = cursor.fetchall()
    connection.close()

    return bookings


def complete_booking(booking_id):
    connection = connect_db()
    cursor = connection.cursor()

    cursor.execute(
        """
        UPDATE bookings
        SET status = 'completed'
        WHERE id = ? AND status = 'scheduled'
        """,
        (booking_id,)
    )

    connection.commit()

    updated = cursor.rowcount

    connection.close()

    return updated > 0



def admin_cancel_booking(booking_id):
    connection = connect_db()

    try:
        cursor = connection.cursor()
        cursor.execute("BEGIN IMMEDIATE")

        cursor.execute("""
            SELECT
                users.telegram_id,
                bookings.student_name,
                slots.date,
                slots.time,
                slots.id
            FROM bookings
            JOIN users ON bookings.user_id = users.id
            JOIN slots ON bookings.slot_id = slots.id
            WHERE bookings.id = ?
            AND bookings.status = 'scheduled'
        """, (booking_id,))

        booking = cursor.fetchone()

        if booking is None:
            connection.rollback()
            return None

        cursor.execute("""
            UPDATE bookings
            SET status = 'cancelled'
            WHERE id = ?
            AND status = 'scheduled'
        """, (booking_id,))

        if cursor.rowcount == 0:
            connection.rollback()
            return None

        cursor.execute("""
            UPDATE slots
            SET status = 'closed'
            WHERE id = ?
        """, (booking[4],))

        connection.commit()
        return booking[:4]

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()


def reopen_slot(slot_id):
    moscow_tz = ZoneInfo("Europe/Moscow")
    now = datetime.now(moscow_tz)

    connection = connect_db()

    try:
        cursor = connection.cursor()
        cursor.execute("BEGIN IMMEDIATE")

        cursor.execute("""
            SELECT date, time, status
            FROM slots
            WHERE id = ?
        """, (slot_id,))

        slot = cursor.fetchone()

        if slot is None or slot[2] != "closed":
            connection.rollback()
            return "not_found"

        slot_date = datetime.strptime(
            slot[0], "%Y-%m-%d"
        ).date()

        slot_time = datetime.strptime(
            slot[1], "%H:%M"
        ).time()

        if slot_date < now.date():
            connection.rollback()
            return "past_time"

        if slot_date == now.date() and slot_time <= now.time():
            connection.rollback()
            return "past_time"

        # Проверяем существующие занятия
        cursor.execute("""
            SELECT 1
            FROM bookings
            JOIN slots ON bookings.slot_id = slots.id
            WHERE bookings.status IN ('scheduled', 'completed')
            AND slots.date = ?
            AND ABS(
                (
                    julianday(slots.date || ' ' || slots.time)
                    -
                    julianday(? || ' ' || ?)
                ) * 1440
            ) < 75
            LIMIT 1
        """, (slot[0], slot[0], slot[1]))

        if cursor.fetchone() is not None:
            connection.rollback()
            return "time_conflict"

        # Проверяем другие открытые слоты
        cursor.execute("""
            SELECT time
            FROM slots
            WHERE date = ?
            AND status = 'open'
            AND id != ?
        """, (slot[0], slot_id))

        existing_slots = cursor.fetchall()

        new_start = datetime.strptime(slot[1], "%H:%M")

        for existing_slot in existing_slots:
            existing_start = datetime.strptime(
                existing_slot[0], "%H:%M"
            )

            difference = abs(
                (new_start - existing_start).total_seconds()
            ) / 60

            if difference < 75:
                connection.rollback()
                return "time_conflict"

        # Открываем слот
        cursor.execute("""
            UPDATE slots
            SET status = 'open'
            WHERE id = ? AND status = 'closed'
        """, (slot_id,))

        if cursor.rowcount == 0:
            connection.rollback()
            return "not_found"

        connection.commit()
        return "success"

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()


def get_closed_slots():
    moscow_tz = ZoneInfo("Europe/Moscow")
    now = datetime.now(moscow_tz)

    today = now.strftime("%Y-%m-%d")
    current_time = now.strftime("%H:%M")
    end_date = (now.date() + timedelta(days=30)).isoformat()

    connection = connect_db()
    cursor = connection.cursor()

    cursor.execute("""
        SELECT id, date, time
        FROM slots
        WHERE status = 'closed'
        AND date BETWEEN ? AND ?
        AND (
            date > ?
            OR (date = ? AND time > ?)
        )
        ORDER BY date, time
    """, (today, end_date, today, today, current_time))

    slots = cursor.fetchall()
    connection.close()

    return slots

def get_bookings_for_reminders():
    connection = connect_db()
    cursor = connection.cursor()

    cursor.execute(
        """
        SELECT
            bookings.id,
            users.telegram_id,
            bookings.student_name,
            slots.date,
            slots.time,
            bookings.reminder_24h_sent,
            bookings.reminder_1h_sent
        FROM bookings
        JOIN users ON bookings.user_id = users.id
        JOIN slots ON bookings.slot_id = slots.id
        WHERE bookings.status = 'scheduled'
        ORDER BY slots.date, slots.time
        """
    )

    bookings = cursor.fetchall()
    connection.close()

    return bookings


def mark_reminder_sent(booking_id, reminder_type):
    connection = connect_db()
    cursor = connection.cursor()

    columns = {
        "24h": "reminder_24h_sent",
        "1h": "reminder_1h_sent"
    }

    column = columns.get(reminder_type)

    if column is None:
        connection.close()
        return False

    cursor.execute(
        f"""
        UPDATE bookings
        SET {column} = 1
        WHERE id = ?
        AND status = 'scheduled'
        AND {column} = 0
        """,
        (booking_id,)
    )

    connection.commit()
    success = cursor.rowcount > 0
    connection.close()

    return success



def get_free_slots():
    slots = get_available_slots()

    return [
        (slot[0], slot[1], slot[2])
        for slot in slots
    ]



def delete_free_slot(slot_id):
    connection = connect_db()
    cursor = connection.cursor()

    try:
        cursor.execute("BEGIN IMMEDIATE")

        cursor.execute("""
            SELECT status
            FROM slots
            WHERE id = ?
        """, (slot_id,))

        slot = cursor.fetchone()

        if not slot:
            connection.rollback()
            return "not_found"

        if slot[0] != "open":
            connection.rollback()
            return "not_free"

        cursor.execute("""
            SELECT id
            FROM bookings
            WHERE slot_id = ?
            AND status IN ('scheduled', 'completed')
        """, (slot_id,))

        if cursor.fetchone():
            connection.rollback()
            return "has_booking"

        cursor.execute("""
            UPDATE slots
            SET status = 'deleted'
            WHERE id = ?
            AND status = 'open'
        """, (slot_id,))

        if cursor.rowcount != 1:
            connection.rollback()
            return "error"

        connection.commit()
        return "success"

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()
