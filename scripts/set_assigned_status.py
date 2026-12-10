# scripts/set_assigned_status.py
"""Set the status of assigned appointments: completed once their day has passed, pending from today on.

Only appointments with a member are touched; canceled and refunded ones are left alone.
Dry run unless --commit is passed.

    python scripts/set_assigned_status.py --business-id 7 [--commit]
"""
import argparse
import sys
from collections import Counter
from datetime import date, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from sqlmodel import Session, select

from import_crm_shares import Appointment, AppointmentStatus, engine

UNTOUCHED = {AppointmentStatus.CANCELED.value, AppointmentStatus.REFUNDED.value}


def run(args) -> None:
    today = date.today()
    changes = Counter()
    with Session(engine) as db:
        rows = db.exec(select(Appointment).where(
            Appointment.business_id == args.business_id, Appointment.member_id.is_not(None))).all()
        for a in rows:
            if a.status in UNTOUCHED:
                continue
            target = (AppointmentStatus.COMPLETED if a.appointment_date.date() < today else AppointmentStatus.PENDING).value
            if a.status != target:
                changes[(a.status, target)] += 1
                a.status = target
                a.updated_at = datetime.now()
        for (old, new), count in sorted(changes.items()):
            print(f"{old} -> {new}: {count}")
        print(f"--- {sum(changes.values())} of {len(rows)} assigned appointments changed"
              + ("" if args.commit else " (dry run, nothing saved)"))
        db.commit() if args.commit else db.rollback()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--business-id", type=int, required=True)
    parser.add_argument("--commit", action="store_true")
    run(parser.parse_args())
