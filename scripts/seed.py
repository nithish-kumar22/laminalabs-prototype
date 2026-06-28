"""Populate the database with demo data.

    python -m scripts.seed
"""

from __future__ import annotations

from api.database import SessionLocal, init_db
from api.services.mockdata import seed


def main() -> None:
    init_db()
    db = SessionLocal()
    try:
        result = seed(db, reset=True)
        print(
            "Seeded demo data: "
            f"{result['videos']} videos, "
            f"{result['sessions']} viewer sessions, "
            f"{result['attempts']} quiz attempts."
        )
        print("Open the dashboard at http://localhost:8000/dashboard/")
    finally:
        db.close()


if __name__ == "__main__":
    main()
