
from abc import ABC, abstractmethod
from datetime import datetime


class User(ABC):
    def __init__(self, user_id, name, email):
        self._user_id = user_id
        self._name = name
        self._email = email

    @property
    def name(self):
        return self._name

    @property
    def email(self):
        return self._email

    @abstractmethod
    def get_role(self):
        pass

    @abstractmethod
    def get_permissions(self):
        pass


class Student(User):
    def get_role(self):
        return "Student"

    def get_permissions(self):
        return ["view_rooms", "request_booking", "view_bookings",
                "cancel_booking"]


class Faculty(User):
    def get_role(self):
        return "Faculty"

    def get_permissions(self):
        return ["view_rooms", "request_booking", "view_bookings",
                "cancel_booking"]


class Admin(User):
    def get_role(self):
        return "Admin"

    def get_permissions(self):
        return ["view_rooms", "manage_rooms", "manage_issues",
                "approve_bookings", "reject_bookings"]


class Room:
    def __init__(self, room_id, name, location, capacity,
                 amenities=None):
        self._room_id = room_id
        self._name = name
        self._location = location
        self._capacity = capacity
        self._amenities = amenities or []
        self._status = "Available"
        self._issues = []

    @property
    def name(self):
        return self._name

    @property
    def capacity(self):
        return self._capacity

    @property
    def status(self):
        return self._status

    @property
    def issues(self):
        return self._issues.copy()

    def update_status(self, new_status):
        allowed_statuses = ["Available", "In use", "Maintenance"]

        if new_status not in allowed_statuses:
            raise ValueError("Invalid room status.")

        self._status = new_status

    def add_issue(self, issue):
        self._issues.append(issue)

    def can_accommodate(self, people_count):
        return 0 < people_count <= self._capacity


class Booking:
    def __init__(self, booking_id, user, room, date,
                 start_time, end_time, purpose, people_count):
        if not room.can_accommodate(people_count):
            raise ValueError("The number of people exceeds room capacity.")

        if start_time >= end_time:
            raise ValueError("End time must be after start time.")

        self._booking_id = booking_id
        self._user = user
        self._room = room
        self._date = date
        self._start_time = start_time
        self._end_time = end_time
        self._purpose = purpose
        self._people_count = people_count
        self._status = "Pending"

    @property
    def status(self):
        return self._status

    @property
    def room(self):
        return self._room

    @property
    def date(self):
        return self._date

    @property
    def start_time(self):
        return self._start_time

    @property
    def end_time(self):
        return self._end_time

    @property
    def user(self):
        return self._user

    @property
    def people_count(self):
        return self._people_count

    def approve(self):
        if self._status != "Pending":
            raise ValueError("Only pending bookings can be approved.")

        self._status = "Approved"

    def reject(self):
        if self._status != "Pending":
            raise ValueError("Only pending bookings can be rejected.")

        self._status = "Rejected"

    def cancel(self):
        if self._status not in ["Pending", "Approved"]:
            raise ValueError("This booking cannot be canceled.")

        self._status = "Canceled"


class RoomIssue:
    def __init__(self, issue_id, room, description):
        self._issue_id = issue_id
        self._room = room
        self._description = description
        self._status = "Open"

    @property
    def description(self):
        return self._description

    @property
    def status(self):
        return self._status

    def resolve(self):
        self._status = "Resolved"
