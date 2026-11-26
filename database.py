
import os
import sqlite3
from datetime import datetime
from pathlib import Path

from werkzeug.security import generate_password_hash, check_password_hash

# Railway mounts persistent storage at RAILWAY_VOLUME_MOUNT_PATH.
# Locally, keep the database beside this file as nest.db.
VOLUME_MOUNT_PATH = os.environ.get("RAILWAY_VOLUME_MOUNT_PATH")
DATA_DIRECTORY = (
    Path(VOLUME_MOUNT_PATH)
    if VOLUME_MOUNT_PATH
    else Path(__file__).resolve().parent
)
DATA_DIRECTORY.mkdir(parents=True, exist_ok=True)
DATABASE_NAME = str(DATA_DIRECTORY / "nest.db")

BOOKING_PURPOSE_CATEGORIES = (
    "Academic Activity",
    "Group Study",
    "Meeting",
    "Organization Activity",
    "Seminar / Workshop",
    "Examination",
    "Other",
)


def get_connection():
    connection = sqlite3.connect(DATABASE_NAME)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def initialize_database():
    connection = get_connection()
    cursor = connection.cursor()

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS users (
            user_id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT NOT NULL UNIQUE,
            password_hash TEXT NOT NULL,
            role TEXT NOT NULL
                CHECK (role IN ('Student', 'Faculty', 'Admin')),
            profile_picture TEXT,
            theme TEXT NOT NULL DEFAULT 'light'
                CHECK (theme IN ('light', 'dark'))
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS rooms (
            room_id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL UNIQUE,
            location TEXT NOT NULL,
            capacity INTEGER NOT NULL CHECK (capacity > 0),
            status TEXT NOT NULL DEFAULT 'Available'
                CHECK (status IN ('Available', 'In use', 'Maintenance')),
            amenities TEXT DEFAULT ''
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS bookings (
            booking_id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            room_id INTEGER NOT NULL,
            booking_date TEXT NOT NULL,
            start_time TEXT NOT NULL,
            end_time TEXT NOT NULL,
            purpose TEXT NOT NULL,
            purpose_category TEXT NOT NULL DEFAULT 'Other',
            reserved_for TEXT NOT NULL DEFAULT '',
            people_count INTEGER NOT NULL CHECK (people_count > 0),
            status TEXT NOT NULL DEFAULT 'Pending'
                CHECK (status IN ('Pending', 'Approved', 'Rejected', 'Canceled')),
            hidden_from_user INTEGER NOT NULL DEFAULT 0
                CHECK (hidden_from_user IN (0, 1)),
            FOREIGN KEY (user_id) REFERENCES users(user_id),
            FOREIGN KEY (room_id) REFERENCES rooms(room_id),
            CHECK (start_time < end_time)
        )
    """)

    cursor.execute("""
        CREATE INDEX IF NOT EXISTS idx_bookings_room_date
        ON bookings (room_id, booking_date)
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS room_issues (
            issue_id INTEGER PRIMARY KEY AUTOINCREMENT,
            room_id INTEGER NOT NULL,
            description TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'Open'
                CHECK (status IN ('Open', 'Resolved')),
            FOREIGN KEY (room_id) REFERENCES rooms(room_id)
        )
    """)

    # Safe migration: preserve existing bookings and add the column only
    # when upgrading an older Nest database.
    booking_columns = {
        row["name"]
        for row in cursor.execute("PRAGMA table_info(bookings)").fetchall()
    }
    if "hidden_from_user" not in booking_columns:
        cursor.execute("""
            ALTER TABLE bookings
            ADD COLUMN hidden_from_user INTEGER NOT NULL DEFAULT 0
        """)

    # Add the newer booking-purpose fields without deleting existing bookings.
    # Older reservations are classified as "Other" until users create new ones.
    if "purpose_category" not in booking_columns:
        cursor.execute("""
            ALTER TABLE bookings
            ADD COLUMN purpose_category TEXT NOT NULL DEFAULT 'Other'
        """)

    if "reserved_for" not in booking_columns:
        cursor.execute("""
            ALTER TABLE bookings
            ADD COLUMN reserved_for TEXT NOT NULL DEFAULT ''
        """)

    # Settings columns are also added safely for existing user accounts.
    user_columns = {
        row["name"]
        for row in cursor.execute("PRAGMA table_info(users)").fetchall()
    }
    if "profile_picture" not in user_columns:
        cursor.execute("ALTER TABLE users ADD COLUMN profile_picture TEXT")

    if "theme" not in user_columns:
        cursor.execute("""
            ALTER TABLE users
            ADD COLUMN theme TEXT NOT NULL DEFAULT 'light'
        """)

    connection.commit()
    connection.close()


def add_sample_rooms():
    sample_rooms = [
        ("ROOM401", "Floor 4", 25, "Available",
         "Projector, Acrylic Board, Air Conditioning"),
        ("ROOM402", "Floor 4", 25, "Available",
         "Projector, Acrylic Board, Air Conditioning"),
        ("ROOM403", "Floor 4", 25, "Available",
         "Acrylic Board, Air Conditioning"),
        ("Computer Laboratory 1", "Floor 4", 15, "Available",
         "Computers, Projector, Air Conditioning, Acrylic Board"),
        ("Room408", "Floor 4", 25, "Available",
         "Projector, Air Conditioning, Acrylic Board"),
        ("ROOM409", "Floor 4", 25, "Available",
         "Projector, Air Conditioning, Acrylic Board"),
        ("ROOM410", "Floor 4", 25, "Available",
         "Computers, Projector, Air Conditioning"),
        ("ROOM411", "Floor 4", 25, "Available",
         "Computers, Projector, Air Conditioning")
    ]

    connection = get_connection()

    connection.executemany("""
        INSERT OR IGNORE INTO rooms
        (name, location, capacity, status, amenities)
        VALUES (?, ?, ?, ?, ?)
    """, sample_rooms)

    connection.commit()
    connection.close()


def get_all_rooms():
    connection = get_connection()

    rooms = connection.execute("""
        SELECT * FROM rooms ORDER BY room_id
    """).fetchall()

    connection.close()
    return rooms


def get_room_issues(room_id):
    connection = get_connection()

    issues = connection.execute("""
        SELECT * FROM room_issues
        WHERE room_id = ?
        ORDER BY issue_id DESC
    """, (room_id,)).fetchall()

    connection.close()
    return issues


def add_room_issue(room_id, description):
    if not description or not description.strip():
        raise ValueError("Issue description cannot be empty.")

    connection = get_connection()

    connection.execute("""
        INSERT INTO room_issues (room_id, description)
        VALUES (?, ?)
    """, (room_id, description.strip()))

    connection.commit()
    connection.close()


def resolve_room_issue(issue_id):
    connection = get_connection()

    connection.execute("""
        UPDATE room_issues
        SET status = 'Resolved'
        WHERE issue_id = ?
    """, (issue_id,))

    connection.commit()
    connection.close()



def register_user(name, email, password, role):
    connection = get_connection()

    password_hash = generate_password_hash(password)

    connection.execute("""
        INSERT INTO users (name, email, password_hash, role)
        VALUES (?, ?, ?, ?)
    """, (name, email, password_hash, role))

    connection.commit()
    connection.close()


def get_user_by_email(email):
    connection = get_connection()

    user = connection.execute("""
        SELECT * FROM users
        WHERE email = ?
    """, (email,)).fetchone()

    connection.close()
    return user


def get_user_by_id(user_id):
    connection = get_connection()

    user = connection.execute("""
        SELECT * FROM users
        WHERE user_id = ?
    """, (user_id,)).fetchone()

    connection.close()
    return user


def update_profile_picture(user_id, filename):
    connection = get_connection()
    connection.execute("""
        UPDATE users
        SET profile_picture = ?
        WHERE user_id = ?
    """, (filename, user_id))
    connection.commit()
    connection.close()


def update_user_theme(user_id, theme):
    if theme not in ("light", "dark"):
        raise ValueError("Invalid appearance option.")

    connection = get_connection()
    connection.execute("""
        UPDATE users
        SET theme = ?
        WHERE user_id = ?
    """, (theme, user_id))
    connection.commit()
    connection.close()


def update_user_password(user_id, new_password):
    password_hash = generate_password_hash(new_password)
    connection = get_connection()
    connection.execute("""
        UPDATE users
        SET password_hash = ?
        WHERE user_id = ?
    """, (password_hash, user_id))
    connection.commit()
    connection.close()


def verify_user_password(password, password_hash):
    return check_password_hash(password_hash, password)


def _parse_time(value):
    for time_format in ("%H:%M", "%H:%M:%S"):
        try:
            return datetime.strptime(value, time_format).time()
        except (ValueError, TypeError):
            pass

    raise ValueError("Please enter a valid start and end time.")


def _validate_booking_window(booking_date, start_time, end_time):
    """Check the date/time input and return it in a normalized form
    (YYYY-MM-DD and HH:MM) so the string comparisons in the SQL
    overlap checks are always correct."""

    try:
        day = datetime.strptime(booking_date, "%Y-%m-%d").date()
    except (ValueError, TypeError):
        raise ValueError("Please enter a valid date.")

    start = _parse_time(start_time)
    end = _parse_time(end_time)

    if start >= end:
        raise ValueError("End time must be after start time.")

    now = datetime.now()

    if day < now.date():
        raise ValueError("You cannot book a date in the past.")

    if day == now.date() and start <= now.time():
        raise ValueError("That start time has already passed.")

    return day.isoformat(), start.strftime("%H:%M"), end.strftime("%H:%M")


def create_booking(user_id, room_id, booking_date, start_time,
                   end_time, purpose, people_count,
                   purpose_category="Other", reserved_for=""):

    booking_date, start_time, end_time = _validate_booking_window(
        booking_date, start_time, end_time
    )

    purpose = (purpose or "").strip()
    purpose_category = (purpose_category or "").strip()
    reserved_for = (reserved_for or "").strip()

    if not purpose:
        raise ValueError("Please describe the purpose of this reservation.")

    if purpose_category not in BOOKING_PURPOSE_CATEGORIES:
        raise ValueError("Please select a valid purpose category.")

    if len(purpose) > 500:
        raise ValueError("Purpose description must be 500 characters or fewer.")

    if len(reserved_for) > 120:
        raise ValueError("Reserved For must be 120 characters or fewer.")

    connection = get_connection()

    try:
        # Take the write lock before checking, so two simultaneous requests
        # can't both pass the overlap check and then both insert.
        connection.execute("BEGIN IMMEDIATE")

        room = connection.execute("""
            SELECT * FROM rooms WHERE room_id = ?
        """, (room_id,)).fetchone()

        if room is None:
            raise ValueError("Selected room does not exist.")

        if room["status"] == "Maintenance":
            raise ValueError("This room is under maintenance.")

        if people_count <= 0:
            raise ValueError("Number of people must be at least 1.")

        if people_count > room["capacity"]:
            raise ValueError(
                f"This room holds at most {room['capacity']} people."
            )

        # Check for overlapping reservations
        overlapping_booking = connection.execute("""
            SELECT booking_id FROM bookings
            WHERE room_id = ?
            AND booking_date = ?
            AND status IN ('Pending', 'Approved')
            AND start_time < ?
            AND end_time > ?
        """, (room_id, booking_date, end_time, start_time)).fetchone()

        if overlapping_booking:
            raise ValueError(
                "This room is already reserved during the selected time."
            )

        connection.execute("""
            INSERT INTO bookings (
                user_id, room_id, booking_date,
                start_time, end_time, purpose, purpose_category,
                reserved_for, people_count
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            user_id, room_id, booking_date,
            start_time, end_time, purpose, purpose_category,
            reserved_for, people_count
        ))

        connection.commit()

    finally:
        connection.close()


def get_bookings_for_date(booking_date):
    """Active (Pending/Approved) bookings on one date, for the availability view.
    Returns only times and status, never who booked."""
    connection = get_connection()

    try:
        return connection.execute("""
            SELECT room_id, start_time, end_time, status
            FROM bookings
            WHERE booking_date = ?
            AND status IN ('Pending', 'Approved')
            ORDER BY start_time
        """, (booking_date,)).fetchall()

    finally:
        connection.close()


def get_user_bookings(user_id):
    connection = get_connection()

    bookings = connection.execute("""
        SELECT
            bookings.*,
            rooms.name AS room_name
        FROM bookings
        JOIN rooms ON bookings.room_id = rooms.room_id
        WHERE bookings.user_id = ?
        AND bookings.hidden_from_user = 0
        ORDER BY bookings.booking_date DESC, bookings.start_time DESC
    """, (user_id,)).fetchall()

    connection.close()

    return bookings


def get_all_bookings():
    connection = get_connection()

    bookings = connection.execute("""
        SELECT
            bookings.*,
            users.name AS user_name,
            users.email AS user_email,
            rooms.name AS room_name
        FROM bookings
        JOIN users ON bookings.user_id = users.user_id
        JOIN rooms ON bookings.room_id = rooms.room_id
        ORDER BY
            CASE bookings.status
                WHEN 'Pending' THEN 1
                WHEN 'Approved' THEN 2
                ELSE 3
            END,
            bookings.booking_date ASC,
            bookings.start_time ASC
    """).fetchall()

    connection.close()
    return bookings



def update_booking_status(booking_id, new_status):

    if new_status not in ["Approved", "Rejected"]:
        raise ValueError("Invalid booking status.")

    connection = get_connection()

    try:
        connection.execute("BEGIN IMMEDIATE")

        # Get the booking being processed
        booking = connection.execute("""
            SELECT * FROM bookings
            WHERE booking_id = ?
            AND status = 'Pending'
        """, (booking_id,)).fetchone()

        if booking is None:
            raise ValueError(
                "Booking not found or already processed."
            )

        # Check room status before approval
        if new_status == "Approved":

            room = connection.execute("""
                SELECT status FROM rooms
                WHERE room_id = ?
            """, (booking["room_id"],)).fetchone()

            if room is None or room["status"] == "Maintenance":
                raise ValueError(
                    "This room is under maintenance and cannot be booked."
                )

            # Check for another approved booking at the same time
            conflict = connection.execute("""
                SELECT booking_id FROM bookings
                WHERE room_id = ?
                AND booking_date = ?
                AND booking_id != ?
                AND status = 'Approved'
                AND start_time < ?
                AND end_time > ?
            """, (
                booking["room_id"],
                booking["booking_date"],
                booking_id,
                booking["end_time"],
                booking["start_time"]
            )).fetchone()

            if conflict:
                raise ValueError(
                    "Cannot approve this booking. "
                    "Another approved booking already occupies this time."
                )

        # Update the booking status
        connection.execute("""
            UPDATE bookings
            SET status = ?
            WHERE booking_id = ?
            AND status = 'Pending'
        """, (new_status, booking_id))

        connection.commit()

    finally:
        connection.close()


def cancel_booking(booking_id, user_id):
    """Cancel a user's booking only before its scheduled start time."""
    connection = get_connection()

    try:
        connection.execute("BEGIN IMMEDIATE")

        booking = connection.execute("""
            SELECT booking_date, start_time, status
            FROM bookings
            WHERE booking_id = ?
            AND user_id = ?
            AND status IN ('Pending', 'Approved')
        """, (booking_id, user_id)).fetchone()

        if booking is None:
            raise ValueError(
                "This booking cannot be canceled or does not belong to you."
            )

        booking_day = datetime.strptime(
            booking["booking_date"], "%Y-%m-%d"
        ).date()
        booking_start = datetime.combine(
            booking_day, _parse_time(booking["start_time"])
        )

        if booking_start <= datetime.now():
            raise ValueError(
                "This booking has already started or passed, so it can no longer be canceled."
            )

        connection.execute("""
            UPDATE bookings
            SET status = 'Canceled'
            WHERE booking_id = ?
            AND user_id = ?
            AND status IN ('Pending', 'Approved')
        """, (booking_id, user_id))

        connection.commit()

    finally:
        connection.close()


def delete_booking(booking_id, user_id):
    """Hide one booking from the owning user's history without deleting it.

    Admin booking management continues to show the original database record.
    Upcoming or currently active approved bookings are protected.
    """
    connection = get_connection()

    try:
        connection.execute("BEGIN IMMEDIATE")

        booking = connection.execute("""
            SELECT booking_date, end_time, status, hidden_from_user
            FROM bookings
            WHERE booking_id = ? AND user_id = ?
        """, (booking_id, user_id)).fetchone()

        if booking is None or booking["hidden_from_user"]:
            raise ValueError("Booking not found or it does not belong to you.")

        if booking["status"] == "Approved":
            booking_day = datetime.strptime(
                booking["booking_date"], "%Y-%m-%d"
            ).date()
            booking_end = datetime.combine(
                booking_day, _parse_time(booking["end_time"])
            )

            if booking_end > datetime.now():
                raise ValueError(
                    "You cannot delete an upcoming or active approved booking. "
                    "Cancel it first if you no longer need it."
                )

        connection.execute("""
            UPDATE bookings
            SET hidden_from_user = 1
            WHERE booking_id = ? AND user_id = ?
        """, (booking_id, user_id))

        connection.commit()

    finally:
        connection.close()



if __name__ == "__main__":
    initialize_database()
    add_sample_rooms()

    connection = get_connection()

    connection.commit()
    connection.close()

    print("Nest database initialized successfully!")
    print("\nSample rooms:")

    for room in get_all_rooms():
        print(
            f"{room['name']} | "
            f"{room['location']} | "
            f"Capacity: {room['capacity']} | "
            f"Status: {room['status']}"
        )
