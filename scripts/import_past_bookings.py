# scripts/import_past_bookings.py
"""Import the past bookings spreadsheet into the database. See docs/import-past-bookings.md.

Dry run by default: nothing is saved without --commit.

    python scripts/import_past_bookings.py --sheet bookings.xlsx --business-id 7 \
        --photographer "Pinhas Cohen=9" --unassigned "Gabby Sy" [--names names.json] [--commit]
"""
import argparse
import json
import sys
import warnings
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import openpyxl
from sqlmodel import Session, create_engine

# every table must be registered before the first query, for the foreign keys and relationships to resolve
from app.adapters.sql_model_adapter.addon.models.addon import Addon  # noqa: F401
from app.adapters.sql_model_adapter.addon.models.addon_price import AddonPrice  # noqa: F401
from app.adapters.sql_model_adapter.addon.models.appointment_addon import AppointmentAddon  # noqa: F401
from app.adapters.sql_model_adapter.addon.models.unresolved_addon import UnresolvedAddon  # noqa: F401
from app.adapters.sql_model_adapter.appointment.models.appointment import Appointment  # noqa: F401
from app.adapters.sql_model_adapter.business.models.business import Business  # noqa: F401
from app.adapters.sql_model_adapter.business.models.business_member import BusinessMember  # noqa: F401
from app.adapters.sql_model_adapter.jotform.models.jotform import JotformForm  # noqa: F401
from app.adapters.sql_model_adapter.package.models.package import Package  # noqa: F401
from app.adapters.sql_model_adapter.user.models.user import User  # noqa: F401
from app.Dependency.booking_import import booking_import_service
from app.domain.booking_import.errors import ImportSetupError
from app.domain.booking_import.models import SheetRow
from app.domain.core.config import config
from app.domain.core.paris_time import PARIS, paris_wall_clock

# the sheet repeats firstName and lastName: the photographer's come first, then the client's
COLUMNS = (
    "appointment ID", "Submission Date", "Appointment Date", "receivedFormId", "Add-ons", "firstName", "lastName",
    "formID", "isIntern", "firstName", "lastName", "phone", "email", "facebook", "instagram", "Name", "Price",
    "photographerShare", "businessOwnerShare", "duration", "numberOfEditedPhoto", "depositAmount",
    "Where did you find us")


def read_rows(path: Path, sheet_name: str | None) -> list[SheetRow]:
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")  # openpyxl warns about cells this import does not read
        book = openpyxl.load_workbook(path, read_only=True, data_only=True)
        if sheet_name is None:
            sheet_name = "Submissions" if "Submissions" in book.sheetnames else book.sheetnames[0]
        if sheet_name not in book.sheetnames:
            raise SystemExit(f"no sheet {sheet_name!r} in {path.name}: it has {', '.join(book.sheetnames)}")
        lines = list(book[sheet_name].iter_rows(values_only=True))

    header = tuple(str(cell or "").strip() for cell in (lines[0] if lines else ()))[:len(COLUMNS)]
    if header != COLUMNS:
        raise SystemExit(f"unexpected columns in sheet {sheet_name!r}: {header}\nexpected: {COLUMNS}")

    rows = []
    for cells in lines[1:]:
        cells = (tuple(cells) + (None,) * len(COLUMNS))[:len(COLUMNS)]
        if all(cell is None for cell in cells):
            continue
        (sheet_id, submitted, shoot, _, addons, photographer_first, photographer_last, _, _, first, last, phone,
         email, _, _, package, price, photographer_share, owner_share, duration, _, deposit, referral) = cells
        rows.append(SheetRow(
            sheet_id=int(sheet_id) if isinstance(sheet_id, float) else sheet_id,
            submission_date=submitted, appointment_date=shoot, addons=addons,
            photographer=f"{photographer_first or ''} {photographer_last or ''}".strip(),
            client_first_name=first, client_last_name=last, client_email=email, client_phone=phone,
            package=str(package or ""), price=price, photographer_share=photographer_share,
            owner_share=owner_share, duration=duration, deposit=deposit, referral_source=referral))
    return rows


def photographer(value: str) -> tuple[str, int]:
    name, _, member_id = value.rpartition("=")
    if not name.strip() or not member_id.strip().isdigit():
        raise argparse.ArgumentTypeError(f'expected "Name=member id", got {value!r}')
    return name.strip(), int(member_id)


def read_names(path: Path | None) -> dict:
    """{"packages": {sheet name: id}, "addons": {sheet name: id}, "row_packages": {sheet ID: Package id}}."""
    if path is None:
        return {}
    names = json.loads(path.read_text(encoding="utf-8-sig"))
    if not set(names) <= {"packages", "addons", "row_packages"}:
        raise SystemExit(f"{path.name}: only \"packages\", \"addons\" and \"row_packages\" are expected")
    if "row_packages" in names:  # JSON keys are text
        names["row_packages"] = {int(sheet_id): i for sheet_id, i in names["row_packages"].items()}
    return names


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--sheet", type=Path, required=True, help="the .xlsx file")
    parser.add_argument("--sheet-name", help="default: Submissions, else the first sheet")
    parser.add_argument("--business-id", type=int, required=True)
    parser.add_argument("--photographer", type=photographer, action="append", required=True,
                        metavar="NAME=MEMBER_ID", help="repeat for each photographer of the sheet")
    parser.add_argument("--unassigned", action="append", default=[], metavar="NAME",
                        help="a photographer whose rows are saved as needs_assignment; repeat for each")
    parser.add_argument("--names", type=Path, help="JSON file linking sheet names to Package and Add-on ids")
    parser.add_argument("--commit", action="store_true", help="save (without it, nothing is written)")
    args = parser.parse_args()

    rows = read_rows(args.sheet, args.sheet_name)
    # the sheet's times are Paris times: the session time zone decides how timestamptz columns store them
    engine = create_engine(config.db_url, connect_args={"options": "-c TimeZone=Europe/Paris"})
    print(f"{len(rows)} rows read; database {config.DB_NAME} on {config.DB_HOST}")
    with Session(engine) as db:
        service = booking_import_service(db, clock=lambda: paris_wall_clock(datetime.now(PARIS)))
        try:
            report = service.import_rows(args.business_id, dict(args.photographer), rows, commit=args.commit,
                                         unassigned=args.unassigned, **read_names(args.names))
        except ImportSetupError as error:
            print(f"Nothing imported: {error}", file=sys.stderr)
            return 1

    for rejection in report.rejected:
        print(f"rejected row {rejection.sheet_id}: {rejection.reason}")
    print("--- report" + ("" if report.committed else " (dry run, nothing saved)"))
    print(f"created: {report.created}")
    print(f"filled in: {report.filled}")
    print(f"skipped: {report.skipped}")
    print(f"rejected: {len(report.rejected)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
