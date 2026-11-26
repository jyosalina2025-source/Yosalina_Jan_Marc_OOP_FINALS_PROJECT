from datetime import date, datetime, timedelta
from functools import wraps
import os
from pathlib import Path
import shutil
from uuid import uuid4

from flask import (
    Flask,
    render_template,
    abort,
    redirect,
    request,
    url_for,
    flash,
    session,
    current_app
)

from werkzeug.utils import secure_filename

from database import (
    initialize_database,
    add_sample_rooms,
    get_all_rooms,
    get_room_issues,
    add_room_issue,
    resolve_room_issue,
    register_user,
    get_user_by_email,
    verify_user_password,
    get_user_by_id,
    update_profile_picture,
    update_user_theme,
    update_user_password,
    create_booking as save_booking,
    get_user_bookings,
    get_all_bookings,
    get_bookings_for_date,
    update_booking_status,
    cancel_booking,
    delete_booking,
    BOOKING_PURPOSE_CATEGORIES
)


app = Flask(__name__)
app.secret_key = os.environ.get("NEST_SECRET_KEY", "nest-development-secret-key")
app.config["MAX_CONTENT_LENGTH"] = 2 * 1024 * 1024  # 2 MB profile image limit


def configure_profile_picture_storage():
    """Keep profile pictures on Railway's persistent volume when deployed.

    Locally, continue using the existing static/uploads/profile_pictures folder.
    On Railway, save files under the mounted volume and expose them through
    Flask's existing /static/uploads/profile_pictures URL using a symlink.
    """
    static_picture_dir = (
        Path(app.static_folder) / "uploads" / "profile_pictures"
    )
    volume_mount = os.environ.get("RAILWAY_VOLUME_MOUNT_PATH")

    if not volume_mount:
        static_picture_dir.mkdir(parents=True, exist_ok=True)
        return static_picture_dir

    persistent_picture_dir = (
        Path(volume_mount) / "uploads" / "profile_pictures"
    )
    persistent_picture_dir.mkdir(parents=True, exist_ok=True)
    static_picture_dir.parent.mkdir(parents=True, exist_ok=True)

    # If old uploaded files are part of the deployed project, copy them into
    # the volume before replacing the directory with a symlink.
    if static_picture_dir.is_symlink():
        try:
            if static_picture_dir.resolve() != persistent_picture_dir.resolve():
                static_picture_dir.unlink()
        except OSError:
            static_picture_dir.unlink(missing_ok=True)
    elif static_picture_dir.exists():
        if static_picture_dir.is_dir():
            for old_file in static_picture_dir.iterdir():
                if old_file.is_file():
                    destination = persistent_picture_dir / old_file.name
                    if not destination.exists():
                        shutil.copy2(old_file, destination)
            shutil.rmtree(static_picture_dir)
        else:
            static_picture_dir.unlink()

    if not static_picture_dir.exists():
        static_picture_dir.symlink_to(
            persistent_picture_dir, target_is_directory=True
        )

    return persistent_picture_dir


app.config["PROFILE_PICTURE_FOLDER"] = str(
    configure_profile_picture_storage()
)
ALLOWED_PROFILE_EXTENSIONS = {"png", "jpg", "jpeg", "webp"}


def allowed_profile_picture(filename):
    return (
        "." in filename
        and filename.rsplit(".", 1)[1].lower() in ALLOWED_PROFILE_EXTENSIONS
    )


@app.context_processor
def inject_user_theme():
    return {"current_theme": session.get("theme", "light")}


# ==============================
# LOGIN REQUIRED
# ==============================

def login_required(function):
    @wraps(function)
    def wrapper(*args, **kwargs):

        if "user_id" not in session:
            flash("Please log in first.", "warning")
            return redirect(url_for("login"))

        return function(*args, **kwargs)

    return wrapper


# ==============================
# ADMIN REQUIRED
# ==============================

def admin_required(function):
    @wraps(function)
    def wrapper(*args, **kwargs):

        if "user_id" not in session:
            flash("Please log in first.", "warning")
            return redirect(url_for("login"))

        if session.get("role") != "Admin":
            flash("Only Admin accounts can perform this action.", "error")
            return redirect(url_for("home"))

        return function(*args, **kwargs)

    return wrapper


# ==============================
# FACULTY REQUIRED
# ==============================

def faculty_required(function):
    @wraps(function)
    def wrapper(*args, **kwargs):

        if "user_id" not in session:
            flash("Please log in first.", "warning")
            return redirect(url_for("login"))

        if session.get("role") != "Faculty":
            return redirect(url_for("home"))

        return function(*args, **kwargs)

    return wrapper


# ==============================
# DATABASE INITIALIZATION
# ==============================

initialize_database()
add_sample_rooms()


# ==============================
# REGISTER
# ==============================

@app.route("/register", methods=["GET", "POST"])
def register():

    if "user_id" in session:
        if session.get("role") == "Admin":
            return redirect(url_for("admin_dashboard"))
        return redirect(url_for("home"))

    if request.method == "POST":

        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        role = request.form.get("role", "")

        if not name or not email or not password:
            flash("Please complete all fields.", "error")
            return redirect(url_for("register"))

        if role not in ["Student", "Faculty"]:
            flash("Invalid account role.", "error")
            return redirect(url_for("register"))

        if len(password) < 8:
            flash("Password must be at least 8 characters.", "error")
            return redirect(url_for("register"))

        if get_user_by_email(email):
            flash("Email is already registered.", "error")
            return redirect(url_for("register"))

        register_user(name, email, password, role)

        flash("Account created! You can now log in.", "success")
        return redirect(url_for("login"))

    return render_template("register.html")


# ==============================
# LOGIN
# ==============================

@app.route("/login", methods=["GET", "POST"])
def login():

    if "user_id" in session:
        if session.get("role") == "Admin":
            return redirect(url_for("admin_dashboard"))

        return redirect(url_for("home"))

    if request.method == "POST":

        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        user = get_user_by_email(email)

        if user and verify_user_password(
            password,
            user["password_hash"]
        ):

            session["user_id"] = user["user_id"]
            session["name"] = user["name"]
            session["role"] = user["role"]
            session["theme"] = user["theme"] if "theme" in user.keys() else "light"
            session["profile_picture"] = user["profile_picture"] if "profile_picture" in user.keys() else None

            flash(f"Welcome back, {user['name']}!", "success")

            if user["role"] == "Admin":
                return redirect(url_for("admin_dashboard"))

            return redirect(url_for("home"))

        flash("Invalid email or password.", "error")
        return redirect(url_for("login"))

    return render_template("login.html")


# ==============================
# LOGOUT
# ==============================

@app.route("/logout")
def logout():

    session.clear()

    flash("You have been logged out. See you soon!", "info")
    return redirect(url_for("login"))



# ==============================
# ACCOUNT SETTINGS
# ==============================

@app.route("/settings")
@login_required
def settings():
    user = get_user_by_id(session["user_id"])
    if user is None:
        session.clear()
        flash("Please log in again.", "warning")
        return redirect(url_for("login"))

    role_prefix = {"Student": "STU", "Faculty": "FAC", "Admin": "ADM"}
    user_id_label = f"{role_prefix.get(user['role'], 'USR')}-{user['user_id']:04d}"
    return render_template(
        "settings.html",
        user=user,
        user_id_label=user_id_label
    )


@app.route("/settings/profile-picture", methods=["POST"])
@login_required
def update_profile_picture_route():
    image = request.files.get("profile_picture")
    if image is None or not image.filename:
        flash("Please choose an image first.", "warning")
        return redirect(url_for("settings"))
    if not allowed_profile_picture(image.filename):
        flash("Use a PNG, JPG, JPEG, or WEBP image.", "error")
        return redirect(url_for("settings"))

    safe_name = secure_filename(image.filename)
    extension = safe_name.rsplit(".", 1)[1].lower()
    filename = f"user_{session['user_id']}_{uuid4().hex}.{extension}"
    upload_folder = Path(current_app.config["PROFILE_PICTURE_FOLDER"])
    upload_folder.mkdir(parents=True, exist_ok=True)
    image.save(upload_folder / filename)
    update_profile_picture(session["user_id"], filename)
    session["profile_picture"] = filename
    flash("Profile picture updated.", "success")
    return redirect(url_for("settings"))


@app.route("/settings/password", methods=["POST"])
@login_required
def change_password():
    user = get_user_by_id(session["user_id"])
    current_password = request.form.get("current_password", "")
    new_password = request.form.get("new_password", "")
    confirm_password = request.form.get("confirm_password", "")

    if not verify_user_password(current_password, user["password_hash"]):
        flash("Your current password is incorrect.", "error")
    elif len(new_password) < 8:
        flash("Your new password must be at least 8 characters.", "error")
    elif new_password != confirm_password:
        flash("The new passwords do not match.", "error")
    elif current_password == new_password:
        flash("Choose a password different from your current password.", "warning")
    else:
        update_user_password(session["user_id"], new_password)
        flash("Your password has been changed successfully.", "success")

    return redirect(url_for("settings"))


@app.route("/settings/appearance", methods=["POST"])
@login_required
def save_appearance():
    theme = request.form.get("theme", "light")
    if theme not in ("light", "dark"):
        flash("Invalid appearance option.", "error")
    else:
        update_user_theme(session["user_id"], theme)
        session["theme"] = theme
        flash(f"{theme.title()} mode enabled.", "success")
    return redirect(url_for("settings"))



# ==============================
# DATE-BASED AVAILABILITY
# ==============================

def parse_selected_date(raw_date, notify=True):
    """Turn ?date=YYYY-MM-DD into a date. Missing, invalid or past dates
    fall back to today (past days can't be booked anyway)."""

    today = date.today()

    if not raw_date:
        return today

    try:
        chosen = date.fromisoformat(raw_date)
    except ValueError:
        if notify:
            flash("That date isn't valid. Showing today instead.", "warning")
        return today

    if chosen < today:
        if notify:
            flash("Past dates can't be booked. Showing today instead.", "info")
        return today

    return chosen


def date_context(selected_date):
    """Everything the date selector in index.html needs."""

    today = date.today()

    return {
        "selected_date": selected_date.isoformat(),
        "selected_label": selected_date.strftime("%a, %b %d, %Y"),
        "today": today.isoformat(),
        "is_today": selected_date == today,
        "prev_date": (selected_date - timedelta(days=1)).isoformat(),
        "next_date": (selected_date + timedelta(days=1)).isoformat()
    }


def build_availability(selected_date):
    """All rooms, each with a status worked out for the selected date
    and the time slots already taken that day."""

    rooms = get_all_rooms()

    now = datetime.now()
    is_today = selected_date == now.date()
    current_time = now.strftime("%H:%M")

    slots_by_room = {}

    for booking in get_bookings_for_date(selected_date.isoformat()):
        slots_by_room.setdefault(
            booking["room_id"], []
        ).append(dict(booking))

    availability = []

    for room in rooms:

        slots = slots_by_room.get(room["room_id"], [])

        in_use_now = is_today and any(
            slot["status"] == "Approved"
            and slot["start_time"] <= current_time < slot["end_time"]
            for slot in slots
        )

        if room["status"] == "Maintenance":
            state, label = "maintenance", "⚠ Maintenance"
        elif in_use_now:
            state, label = "in-use", "In use now"
        elif slots:
            state, label = "partial", "Partly booked"
        else:
            state, label = "available", "Available"

        item = dict(room)
        item["slots"] = slots
        item["state"] = state
        item["state_label"] = label

        availability.append(item)

    return availability


# ==============================
# STUDENT AND FACULTY DASHBOARD
# ==============================

@app.route("/")
@login_required
def home():

    selected_date = parse_selected_date(request.args.get("date"))
    rooms = build_availability(selected_date)

    # Load only the reservations belonging to the logged-in student/faculty member.
    bookings = []
    if session.get("role") in ["Student", "Faculty"]:
        bookings = get_user_bookings(session["user_id"])

    return render_template(
        "index.html",
        rooms=rooms,
        bookings=bookings,
        issues=[],
        is_admin=False,
        **date_context(selected_date)
    )


# ==============================
# ADMIN DASHBOARD
# ==============================

@app.route("/admin")
@admin_required
def admin_dashboard():

    selected_date = parse_selected_date(request.args.get("date"))
    rooms = build_availability(selected_date)
    bookings = get_all_bookings()
    all_issues = []

    for room in rooms:

        issues = get_room_issues(room["room_id"])

        for issue in issues:

            all_issues.append({
                "issue_id": issue["issue_id"],
                "room_name": room["name"],
                "description": issue["description"],
                "status": issue["status"]
            })

    summary = {
        "total_rooms": len(rooms),
        "available_rooms": sum(
            1 for room in rooms
            if room["state"] in ["available", "partial"]
        ),
        "pending_bookings": sum(
            1 for booking in bookings
            if booking["status"] == "Pending"
        ),
        "approved_bookings": sum(
            1 for booking in bookings
            if booking["status"] == "Approved"
        )
    }

    return render_template(
        "index.html",
        rooms=rooms,
        issues=all_issues,
        is_admin=True,
        summary=summary,
        **date_context(selected_date)
    )


# ==============================
# ADMIN BOOKING MANAGEMENT
# ==============================

@app.route("/admin/bookings")
@admin_required
def admin_bookings():

    bookings = get_all_bookings()

    return render_template(
        "admin_bookings.html",
        bookings=bookings
    )


# ==============================
# APPROVE OR REJECT BOOKING
# ==============================

@app.route("/admin/bookings/<int:booking_id>/<action>", methods=["POST"])
@admin_required
def process_booking(booking_id, action):

    if action not in ["approve", "reject"]:
        abort(404)

    new_status = "Approved" if action == "approve" else "Rejected"

    try:
        update_booking_status(booking_id, new_status)
        flash(
            f"Booking {new_status.lower()}.",
            "success" if action == "approve" else "info"
        )

    except ValueError as error:
        flash(str(error), "error")

    return redirect(url_for("admin_bookings"))


# ==============================
# MY BOOKINGS - STUDENT AND FACULTY
# ==============================

@app.route("/my-bookings")
@login_required
def my_bookings():

    if session.get("role") not in ["Student", "Faculty"]:
        flash("Only Students and Faculty can access bookings.", "error")
        return redirect(url_for("home"))

    rooms = get_all_rooms()
    user_bookings = get_user_bookings(session["user_id"])

    # A reservation can only be canceled before its scheduled start time.
    now = datetime.now()
    bookings = []

    for row in user_bookings:
        booking = dict(row)
        booking_start = datetime.strptime(
            f"{booking['booking_date']} {booking['start_time'][:5]}",
            "%Y-%m-%d %H:%M"
        )
        booking["can_cancel"] = (
            booking["status"] in ["Pending", "Approved"]
            and booking_start > now
        )
        bookings.append(booking)

    prefill_date = ""

    if request.args.get("date"):
        prefill_date = parse_selected_date(
            request.args.get("date"),
            notify=False
        ).isoformat()

    return render_template(
        "my_bookings.html",
        rooms=rooms,
        bookings=bookings,
        prefill_date=prefill_date
    )


# ==============================
# CANCEL BOOKING - STUDENT AND FACULTY
# ==============================

@app.route("/cancel-booking/<int:booking_id>", methods=["POST"])
@login_required
def cancel_user_booking(booking_id):

    if session.get("role") not in ["Student", "Faculty"]:
        flash("You are not allowed to cancel bookings.", "error")
        return redirect(url_for("home"))

    try:
        cancel_booking(
            booking_id,
            session["user_id"]
        )

        flash("Your booking was canceled.", "success")

    except ValueError as error:
        flash(str(error), "error")

    return redirect(url_for("my_bookings"))


# ==============================
# DELETE BOOKING HISTORY - STUDENT AND FACULTY
# ==============================

@app.route("/delete-booking/<int:booking_id>", methods=["POST"])
@login_required
def delete_user_booking(booking_id):

    if session.get("role") not in ["Student", "Faculty"]:
        flash("You are not allowed to delete booking history.", "error")
        return redirect(url_for("home"))

    try:
        delete_booking(booking_id, session["user_id"])
        flash("Booking hidden from your history. Admin records are unchanged.", "success")

    except ValueError as error:
        flash(str(error), "error")

    return redirect(url_for("my_bookings"))


# ==============================
# CREATE BOOKING - STUDENT AND FACULTY
# ==============================

@app.route("/create-booking", methods=["POST"])
@login_required
def create_booking():

    if session.get("role") not in ["Student", "Faculty"]:
        flash("You are not allowed to make reservations.", "error")
        return redirect(url_for("home"))

    try:
        try:
            room_id = int(request.form.get("room_id", ""))
            people_count = int(request.form.get("people_count", ""))
        except ValueError:
            raise ValueError(
                "Please select a room and enter a valid number of people."
            )

        booking_date = request.form.get("booking_date", "").strip()
        start_time = request.form.get("start_time", "").strip()
        end_time = request.form.get("end_time", "").strip()
        purpose_category = request.form.get("purpose_category", "").strip()
        purpose = request.form.get("purpose", "").strip()
        reserved_for = request.form.get("reserved_for", "").strip()

        if not all([
            booking_date,
            start_time,
            end_time,
            purpose_category,
            purpose
        ]):
            raise ValueError("Please complete all required booking fields.")

        if purpose_category not in BOOKING_PURPOSE_CATEGORIES:
            raise ValueError("Please select a valid purpose category.")

        save_booking(
            session["user_id"],
            room_id,
            booking_date,
            start_time,
            end_time,
            purpose,
            people_count,
            purpose_category,
            reserved_for
        )

        flash("Booking request submitted! An admin will review it shortly.", "success")

    except ValueError as error:
        flash(str(error), "error")

    return redirect(url_for("my_bookings"))


# ==============================
# DAILY ROOM SCHEDULE
# ==============================

@app.route("/schedule")
@login_required
def schedule():
    """Show Pending and Approved room bookings on a daily timeline."""

    selected_date = parse_selected_date(request.args.get("date"))
    rooms = build_availability(selected_date)

    # The schedule timeline runs from 7:00 AM to 10:00 PM.
    start_of_day = 7 * 60
    end_of_day = 22 * 60
    timeline_length = end_of_day - start_of_day
    hours = [f"{hour:02d}:00" for hour in range(7, 23)]

    for room in rooms:
        bars = []

        # build_availability already supplies this date's Pending and
        # Approved bookings. Hidden-from-user records remain included.
        for booking in room["slots"]:
            booking_start = datetime.strptime(
                booking["start_time"][:5], "%H:%M"
            )
            booking_end = datetime.strptime(
                booking["end_time"][:5], "%H:%M"
            )

            start_minutes = booking_start.hour * 60 + booking_start.minute
            end_minutes = booking_end.hour * 60 + booking_end.minute

            # Clip bookings to the visible timeline.
            visible_start = max(start_minutes, start_of_day)
            visible_end = min(end_minutes, end_of_day)

            if visible_end <= visible_start:
                continue

            left = ((visible_start - start_of_day) / timeline_length) * 100
            width = ((visible_end - visible_start) / timeline_length) * 100

            bars.append({
                "status": booking["status"],
                "start_time": booking["start_time"][:5],
                "end_time": booking["end_time"][:5],
                "left": round(left, 2),
                "width": round(width, 2),
            })

        room["bars"] = bars

    now_left = None
    now = datetime.now()
    if selected_date == now.date():
        now_minutes = now.hour * 60 + now.minute
        if start_of_day <= now_minutes <= end_of_day:
            now_left = round(
                ((now_minutes - start_of_day) / timeline_length) * 100, 2
            )

    return render_template(
        "schedule.html",
        rooms=rooms,
        hours=hours,
        now_left=now_left,
        **date_context(selected_date)
    )


# ==============================
# ROOM INFORMATION
# ==============================

@app.route("/room/<room_name>")
@login_required
def room_information(room_name):

    rooms = get_all_rooms()

    selected_room = next(
        (room for room in rooms if room["name"] == room_name),
        None
    )

    if selected_room is None:
        abort(404)

    issues = get_room_issues(selected_room["room_id"])

    return render_template(
        "room_info.html",
        room=selected_room,
        issues=issues
    )


# ==============================
# ADD ROOM ISSUE - ADMIN ONLY
# ==============================

@app.route("/add-issue/<int:room_id>", methods=["POST"])
@admin_required
def add_issue(room_id):

    # Look the room up first so a bad room_id 404s before anything is saved
    room_name = get_room_name(room_id)

    description = request.form.get(
        "description", ""
    ).strip()

    if description:
        add_room_issue(room_id, description)
        flash("Room issue reported.", "success")
    else:
        flash("Please enter an issue description.", "error")

    return redirect(
        url_for(
            "room_information",
            room_name=room_name
        )
    )


# ==============================
# RESOLVE ROOM ISSUE - ADMIN ONLY
# ==============================

@app.route("/resolve-issue/<int:issue_id>", methods=["POST"])
@admin_required
def resolve_issue(issue_id):

    resolve_room_issue(issue_id)

    flash("Room issue marked as resolved.", "success")

    return redirect(url_for("admin_dashboard"))


# ==============================
# GET ROOM NAME
# ==============================

def get_room_name(room_id):

    rooms = get_all_rooms()

    for room in rooms:
        if room["room_id"] == room_id:
            return room["name"]

    abort(404)


# ==============================
# RUN APPLICATION
# ==============================

if __name__ == "__main__":
    app.run(debug=False)
