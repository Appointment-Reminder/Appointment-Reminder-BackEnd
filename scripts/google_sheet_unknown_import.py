# scripts/import_appointments.py
import pandas as pd
from datetime import datetime
from sqlmodel import Session, select


from app.domain.core.paris_time import PARIS
from app.adapters.sql_model_adapter.business.models.business import Business
from app.adapters.sql_model_adapter.business.models.business_member import BusinessMember
from app.adapters.sql_model_adapter.business.models.member_commission import MemberCommission
from app.adapters.sql_model_adapter.user.models.user import User
from app.adapters.sql_model_adapter.package.models.package import Package
from app.adapters.sql_model_adapter.package.models.package_category import PackageCategory
from app.adapters.sql_model_adapter.package.models.package_price import PackagePrice
from app.adapters.sql_model_adapter.appointment.models.appointment import Appointment
from app.adapters.sql_model_adapter.jotform.models.jotform import JotformCredential, JotformForm, JotformFormAssignment
from app.adapters.sql_model_adapter.jotform.models.jotform_field_mapping import JotformFieldMapping


from app.adapters.session import engine
from app.adapters.sql_model_adapter.package.models.package import Package as PackageSQL
from app.adapters.sql_model_adapter.package.models.package_price import PackagePrice as PackagePriceSQL
from app.adapters.sql_model_adapter.appointment.models.appointment import Appointment as AppointmentSQL
from app.adapters.sql_model_adapter.addon.models.addon import Addon  # registers the addon table that unresolved_addon points to
from app.adapters.sql_model_adapter.addon.models.unresolved_addon import UnresolvedAddon as UnresolvedAddonSQL
from app.adapters.sql_model_adapter.addon.models.addon import Addon as AddonSQL
from app.adapters.sql_model_adapter.addon.models.appointment_addon import AppointmentAddon as AppointmentAddonSQL
from app.adapters.sql_model_adapter.addon.adapters.sql_model_addon_repository_adapter import SQLModelAddonRepositoryAdapter
from app.adapters.sql_model_adapter.addon.adapters.sql_model_addon_price_repository_adapter import SQLModelAddonPriceRepositoryAdapter
from app.adapters.sql_model_adapter.addon.adapters.sql_model_addon_commission_repository_adapter import SQLModelAddonCommissionRepositoryAdapter
from app.domain.addon.models.addon_alias import normalize_alias
from app.domain.addon.models.appointment_addon import with_quantity
from app.domain.addon.service.addon_booking import AddonBookingResolver
from app.domain.appointment.models.appointment_state_machine import AppointmentStatus

BUSINESS_ID = 7

# fill from business_members table (SELECT id, user_id FROM business_members WHERE business_id=1)
PHOTOGRAPHER_MEMBER_MAP = {
    "Gabby Sy": 7,
    "Jessica Malmenaide": 8,
    "Pinhas Cohen": 9,
    "Carolina Evanno": 10,
}

# photographers whose commission is the appointment's balance (price - deposit)
PAID_ON_BALANCE = {"Pinhas Cohen", "Carolina Evanno"}

def parse_date(raw):
    try:
        dt = pd.to_datetime(raw)
        if dt.year < 2000:
            return None  # garbage jotform export date (1/9/1900, 1970-01-01, etc.)
        return dt.to_pydatetime()
    except Exception:
        return None

def get_price_at_date(db: Session, package_id: int, at_date: datetime) -> PackagePriceSQL | None:
    return db.exec(
        select(PackagePriceSQL)
        .where(PackagePriceSQL.package_id == package_id)
        .where(PackagePriceSQL.effective_from <= at_date)
        .order_by(PackagePriceSQL.effective_from.desc())
        .limit(1)
    ).first()

def parse_addon_entries(raw) -> list[tuple[str, int]]:
    """(label, quantity) per entry of an Add-ons cell like 'None|0|0|1|false;;Privacy Opt Out Casual|80|40|1|true'.

    Only the first part (the name) is matched against the Add-on aliases; the quantity is the fourth part.
    """
    if raw is None or str(raw).strip() in ("", "nan"):
        return []
    entries = []
    for entry in str(raw).split(";;"):
        parts = entry.split("|")
        label = normalize_alias(parts[0])
        if not label:
            continue
        try:
            quantity = max(1, int(parts[3]))
        except (IndexError, ValueError):
            quantity = 1
        entries.append((label, quantity))
    return entries

def book_addons(db: Session, resolver: AddonBookingResolver, appointment: AppointmentSQL,
                category_id: int | None, entries: list[tuple[str, int]]) -> None:
    """Freeze each matching Add-on on the appointment and fold it into the totals; keep the rest as Unresolved."""
    quantities = {normalize_alias(label): quantity for label, quantity in entries}
    resolution = resolver.resolve(
        BUSINESS_ID, category_id, appointment.member_id, [label for label, _ in entries],
        appointment_date=appointment.appointment_date,
    )
    for line in resolution.lines:
        addon = db.get(AddonSQL, line.addon_id)
        quantity = quantities.get(normalize_alias(addon.jotform_alias), 1) if addon.has_quantity else 1
        if quantity != line.quantity:
            line = with_quantity(line, quantity)
        db.add(AppointmentAddonSQL(
            appointment_id=appointment.id, addon_id=line.addon_id, addon_price_id=line.addon_price_id,
            quantity=line.quantity, unit_price=line.unit_price, unit_duration=line.unit_duration,
            unit_commission_percent=line.unit_commission_percent,
            unit_commission_amount=line.unit_commission_amount,
            price_total=line.price_total, commission_total=line.commission_total,
            raw_label=addon.jotform_alias,
        ))
        appointment.price_at_booking += line.price_total
        appointment.remaining_amount += line.price_total
        appointment.appointment_duration += line.duration_total
        if line.commission_total is not None:
            appointment.commision_amount_at_booking = (appointment.commision_amount_at_booking or 0) + line.commission_total
    for label in resolution.unresolved_labels:
        db.add(UnresolvedAddonSQL(appointment_id=appointment.id, raw_label=label))

def main(path: str):
    df = pd.read_excel(path)

    with Session(engine) as db:
        packages_by_alias = {
            p.jotform_alias.strip(): p
            for p in db.exec(select(PackageSQL).where(PackageSQL.business_id == BUSINESS_ID)).all()
        }

        resolver = AddonBookingResolver(
            SQLModelAddonRepositoryAdapter(db),
            SQLModelAddonPriceRepositoryAdapter(db),
            SQLModelAddonCommissionRepositoryAdapter(db),
        )

        skipped = []
        imported = 0

        UNKNOWN_PHOTOGRAPHERS = {"Gabby Sy", "Jessica Malmenaide"}

        for _, row in df.iterrows():
            photographer_name = f"{row.iloc[5]} {row.iloc[6]}".strip()

            if photographer_name in UNKNOWN_PHOTOGRAPHERS:
                member_id = None
                needs_assignment = True
            else:
                member_id = PHOTOGRAPHER_MEMBER_MAP.get(photographer_name)
                needs_assignment = False

            package_name = normalize(str(row["Name"]))
            package = packages_by_alias.get(package_name)
            appt_date = parse_date(row["Appointment Date"])

            # member_id can legitimately be None now — only package/date failures get skipped
            if package is None or appt_date is None or (member_id is None and not needs_assignment):
                skipped.append((row.get("appointment ID"), photographer_name, package_name, appt_date))
                continue

            price_row = get_price_at_date(db, package.id, appt_date)

            price = float(row["Price"])
            deposit = float(row["depositAmount"])
            if photographer_name in PAID_ON_BALANCE:
                commission = price - deposit  # Pinhas and Carolina keep the whole balance
            else:
                commission = float(row["photographerShare"])  # photographer share is the commission
            # the owner's income (price - commission, deposit included) is derived, never stored


            sql_obj = AppointmentSQL(
                business_id=BUSINESS_ID,
                member_id=member_id,
                form_id=None,

                package_id=package.id,
                package_price_id=price_row.id if price_row else None,

                client_first_name=str(row.iloc[9]),
                client_last_name=str(row.iloc[10]),
                client_phone=str(row["phone"]),
                client_email=str(row["email"]),

                price_at_booking=price,
                deposit_amount=deposit,
                remaining_amount=price - deposit,
                commission_percent_at_booking=None,
                commision_amount_at_booking=commission,  # flat amount

                appointment_date=appt_date,
                appointment_location=None,
                appointment_duration=int(row["duration"]),
                appointment_note=None,
                number_of_persons=0,
                privacy_opt_out=None,

                status = AppointmentStatus.NEEDS_ASSIGNMENT if needs_assignment else AppointmentStatus.PENDING,
                booked_on=(parse_date(row["Submission Date"]) or datetime.now(PARIS)).date(),
                created_at=parse_date(row["Submission Date"]) or datetime.now(),
                updated_at=datetime.now(),
            )
            db.add(sql_obj)
            # the sheet's Add-ons column: "name|price|share|quantity|flag" entries joined by ";;"
            db.flush()
            book_addons(db, resolver, sql_obj, package.category_id, parse_addon_entries(row["Add-ons"]))
            imported += 1

        db.commit()
        print(f"Imported {imported}. Skipped {len(skipped)}:")

        # add near the top of main(), before the loop — rules out cause #2 immediately
        existing = db.exec(select(PackageSQL).where(PackageSQL.business_id == BUSINESS_ID)).all()
        print(f"Packages found for business {BUSINESS_ID}: {[(p.id, repr(p.jotform_alias)) for p in existing]}")
        if not existing:
            raise RuntimeError(
                "No packages seeded for this business_id — run seed_business.py first / check BUSINESS_ID")

        for s in skipped:
            print(s)

def normalize(s: str) -> str:
    return s.strip().replace("\u00a0", " ").strip()

if __name__ == "__main__":

    main("appointments.xlsx")