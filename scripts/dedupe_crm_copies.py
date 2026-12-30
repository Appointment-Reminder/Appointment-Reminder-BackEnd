# scripts/dedupe_crm_copies.py
"""Remove the needs_assignment originals that import_crm_shares.py duplicated as completed copies.

A copy is a completed appointment; its original is the needs_assignment appointment of the same client
(normalised name) at most --max-days days away. The original's contact details move onto the copy
before the original is deleted. Dry run unless --commit is passed.

    python scripts/dedupe_crm_copies.py --business-id 7 [--max-days 3] [--commit]
"""
import argparse
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from sqlmodel import Session, delete, select

from import_crm_shares import Appointment, AppointmentAddon, UnresolvedAddon, engine, normalize_name

CARRIED_FIELDS = ("form_id", "client_email", "client_phone", "referral_source", "appointment_location",
                  "privacy_opt_out", "booked_on", "created_at")


def run(args) -> None:
    with Session(engine) as db:
        rows = db.exec(select(Appointment).where(Appointment.business_id == args.business_id)).all()
        by_name = defaultdict(list)
        for a in rows:
            by_name[normalize_name(f"{a.client_first_name or ''} {a.client_last_name or ''}")].append(a)

        deleted = 0
        for name, group in by_name.items():
            for copy in (a for a in group if a.status == "completed"):
                originals = [a for a in group if a.status == "needs_assignment"
                             and abs((a.appointment_date.date() - copy.appointment_date.date()).days) <= args.max_days]
                if len(originals) != 1:
                    if originals:
                        print(f"skipped {name}: {len(originals)} originals near {copy.appointment_date:%Y-%m-%d}")
                    continue
                original = originals[0]
                for field in CARRIED_FIELDS:
                    if getattr(original, field) is not None:
                        setattr(copy, field, getattr(original, field))
                if original.appointment_note and original.appointment_note not in (copy.appointment_note or ""):
                    copy.appointment_note = f"{original.appointment_note} | {copy.appointment_note}" if copy.appointment_note else original.appointment_note
                for unresolved in db.exec(select(UnresolvedAddon).where(UnresolvedAddon.appointment_id == original.id)).all():
                    unresolved.appointment_id = copy.id
                db.exec(delete(AppointmentAddon).where(AppointmentAddon.appointment_id == original.id))
                db.flush()
                db.delete(original)
                db.flush()
                print(f"{name}: deleted {original.id} ({original.appointment_date:%Y-%m-%d}), kept {copy.id} ({copy.appointment_date:%Y-%m-%d})")
                deleted += 1
        print(f"--- {deleted} deleted" + ("" if args.commit else " (dry run, nothing saved)"))
        db.commit() if args.commit else db.rollback()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--business-id", type=int, required=True)
    parser.add_argument("--max-days", type=int, default=3)
    parser.add_argument("--commit", action="store_true")
    run(parser.parse_args())
