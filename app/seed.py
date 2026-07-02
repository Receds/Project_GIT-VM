"""Create the database and seed one user per role.

Run once:  python -m app.seed
Change these passwords before anyone real uses this.
"""
from . import db, security

SEED = [
    ("admin",   "Admin User",   "admin123",   "admin"),
    ("teacher", "Teacher User", "teacher123", "teacher"),
    ("student", "Student User", "student123", "student"),
]


def main():
    db.init_db()
    for username, full_name, password, role in SEED:
        if db.get_user_by_username(username):
            print(f"· {username} already exists, skipping")
            continue
        db.create_user(username, full_name, security.hash_password(password), role)
        print(f"✓ created {username} ({role})  password: {password}")
    print("\nDone. Start the app with:  uvicorn app.main:app --reload --port 8000")


if __name__ == "__main__":
    main()
