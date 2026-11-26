
from getpass import getpass

from database import (
    initialize_database,
    register_user,
    get_user_by_email
)

# Initialize the database
initialize_database()

print("===== NEST ADMIN ACCOUNT CREATION =====")

# Ask for Admin information
name = input("Enter Admin name: ").strip()
email = input("Enter Admin email: ").strip().lower()
password = getpass("Enter Admin password: ")
confirm_password = getpass("Confirm Admin password: ")

# Validate the information
if not name or not email or not password:
    print("Error: All fields are required.")

elif len(password) < 8:
    print("Error: Password must be at least 8 characters.")

elif password != confirm_password:
    print("Error: Passwords do not match.")

elif get_user_by_email(email):
    print("Error: This email is already registered.")

else:
    register_user(name, email, password, "Admin")

    print("\nAdmin account created successfully!")
    print("You can now log in using your Admin credentials.")
