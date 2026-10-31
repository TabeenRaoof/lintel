"""
Seed data for the demo: two invented agencies with their settings, and caseworkers.

    SEED_CASEWORKER_PASSWORD=... uv run python -m lintel.app.seed

Passwords come from the environment (guardrail 7), never from the code. Running it twice is safe:
existing rows are left alone. Agency names are invented (guardrail 6).
"""

import os
import sys

from sqlalchemy import select

from lintel.app import models
from lintel.app.config import get_settings
from lintel.app.db import Base, make_engine, make_session_factory
from lintel.app.security import hash_password

AGENCIES = [
    # name, province, settings
    ("Northbrook Housing Office", "ON", {"block_on_fail": False}),
    ("Prairie Gate Housing Services", "AB", {"block_on_fail": False}),
]

CASEWORKERS = [
    # username, display name, agency name
    ("casey.ontario", "Casey M.", "Northbrook Housing Office"),
    ("jordan.ontario", "Jordan P.", "Northbrook Housing Office"),
    ("riley.alberta", "Riley K.", "Prairie Gate Housing Services"),
]


def seed(session_factory, password: str) -> None:
    with session_factory() as db:
        for name, province, settings in AGENCIES:
            agency = db.scalar(select(models.Agency).where(models.Agency.name == name))
            if agency is None:
                agency = models.Agency(name=name, province=province)
                db.add(agency)
                db.flush()
                db.add(models.AgencySettings(agency_id=agency.id, **settings))

        db.flush()
        for username, display_name, agency_name in CASEWORKERS:
            exists = db.scalar(
                select(models.Caseworker).where(models.Caseworker.username == username)
            )
            if exists is None:
                agency = db.scalar(select(models.Agency).where(models.Agency.name == agency_name))
                db.add(
                    models.Caseworker(
                        agency_id=agency.id,
                        username=username,
                        display_name=display_name,
                        password_hash=hash_password(password),
                    )
                )
        db.commit()


def main() -> int:
    password = os.environ.get("SEED_CASEWORKER_PASSWORD")
    if not password or len(password) < 10:
        print("Set SEED_CASEWORKER_PASSWORD (10+ characters) to seed caseworkers.", file=sys.stderr)
        return 1
    settings = get_settings()
    engine = make_engine(settings.database_url)
    if settings.database_url.startswith("sqlite"):
        Base.metadata.create_all(engine)
    seed(make_session_factory(engine), password)
    print("Seeded agencies and caseworkers.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
