# scripts/import_crm_shares.py
"""Bring the CRM export (crmAppointment.json, crmAddOns.json) into the database.

Existing appointments get their photographer share, price and package price refreshed; missing
appointments, packages, package prices, add-ons and add-on prices are created.
Dry run by default (everything is rolled back); pass --commit to keep it.

    python scripts/import_crm_shares.py --business-id 7 [--commit]
"""
import argparse
import json
import re
import sys
import unicodedata
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from sqlmodel import Session, select

from app.adapters.session import engine
from app.adapters.sql_model_adapter.addon.models.addon import Addon
from app.adapters.sql_model_adapter.addon.models.unresolved_addon import UnresolvedAddon  # noqa: F401 (registers tables)
from app.adapters.sql_model_adapter.business.models.business import Business  # noqa: F401
from app.adapters.sql_model_adapter.user.models.user import User  # noqa: F401
from app.adapters.sql_model_adapter.jotform.models.jotform import JotformForm  # noqa: F401
from app.adapters.sql_model_adapter.addon.models.addon_price import AddonPrice
from app.adapters.sql_model_adapter.addon.models.appointment_addon import AppointmentAddon
from app.adapters.sql_model_adapter.appointment.models.appointment import Appointment
from app.adapters.sql_model_adapter.business.models.business_member import BusinessMember
from app.adapters.sql_model_adapter.package.models.package import Package
from app.adapters.sql_model_adapter.package.models.package_category import PackageCategory
from app.adapters.sql_model_adapter.package.models.package_price import PackagePrice
from app.domain.addon.models.addon_alias import normalize_alias
from app.domain.appointment.models.appointment_state_machine import AppointmentStatus

CRM_CATEGORY = "CRM"
OWNER = "gabby"  # the owner keeps everything on her own shoots: no photographer commission


def normalize_name(raw: str) -> str:
    text = unicodedata.normalize("NFKD", raw or "")
    text = "".join(c for c in text if not unicodedata.combining(c))
    return " ".join(text.replace(" ", " ").casefold().split())


def parse_duration(package_name: str) -> int | None:
    match = re.search(r"(\d+(?:\.\d+)?)\s*(MINS?|HRS?|HOURS?)\b", package_name.upper())
    if not match:
        return None
    return round(float(match.group(1)) * (1 if match.group(2).startswith("MIN") else 60))


def split_name(full_name: str) -> tuple[str, str]:
    first, _, last = full_name.strip().partition(" ")
    return first, last.strip()


def photographer_share(crm: dict) -> float:
    if crm["photographer"] == OWNER:
        return 0.0
    return crm["jessica_share"]


def tips_note(crm: dict) -> str:
    parts = [f"{who} {crm[f'{who}_tips']:.2f}" for who in ("gabby", "jessica") if crm[f"{who}_tips"]]
    return f"Tips: {', '.join(parts)}" if parts else ""


class Importer:
    def __init__(self, db: Session, business_id: int, members: dict[str, int]):
        self.db = db
        self.business_id = business_id
        self.members = members
        self.report = Counter()
        self.logs: list[str] = []
        self.category_id: int | None = None
        self.packages: dict[str, Package] = {}
        self.addons: dict[str, Addon] = {}
        self.appointments: dict[tuple[str, str], list[Appointment]] = defaultdict(list)
        self.by_crm_id: dict[int, Appointment] = {}
        self.base: dict[int, tuple[float, float, str]] = {}  # appointment id -> (package amount, share, photographer)
        self.new_ids: set[int] = set()

    def log(self, message: str) -> None:
        self.logs.append(message)

    # lookups -------------------------------------------------------------

    def load(self) -> None:
        db, bid = self.db, self.business_id
        for p in db.exec(select(Package).where(Package.business_id == bid)).all():
            self.packages[normalize_alias(p.jotform_alias or p.name).casefold()] = p
        for a in db.exec(select(Addon).where(Addon.business_id == bid)).all():
            self.addons[normalize_alias(a.jotform_alias).casefold()] = a
        for a in db.exec(select(Appointment).where(Appointment.business_id == bid)).all():
            self.appointments[normalize_name(f"{a.client_first_name or ''} {a.client_last_name or ''}")].append(a)

    @staticmethod
    def key(date: datetime | str, full_name: str) -> tuple[str, str]:
        day = date if isinstance(date, str) else date.date().isoformat()
        return day, normalize_name(full_name)

    def crm_category(self) -> int:
        if self.category_id is None:
            category = self.db.exec(select(PackageCategory).where(
                PackageCategory.business_id == self.business_id, PackageCategory.name == CRM_CATEGORY)).first()
            if category is None:
                category = PackageCategory(business_id=self.business_id, name=CRM_CATEGORY)
                self.db.add(category)
                self.db.flush()
                self.report["package_category created"] += 1
            self.category_id = category.id
        return self.category_id

    def package_for(self, name: str) -> Package:
        key = normalize_alias(name).casefold()
        package = self.packages.get(key)
        if package is None:
            package = Package(
                business_id=self.business_id, category_id=self.crm_category(), name=normalize_alias(name),
                description=normalize_alias(name), is_active=True,
                package_duration=parse_duration(name), jotform_alias=normalize_alias(name),
            )
            self.db.add(package)
            self.db.flush()
            self.packages[key] = package
            self.report["package created"] += 1
        return package

    def price_for(self, package: Package, amount: float, at: datetime) -> PackagePrice:
        price = self.db.exec(select(PackagePrice).where(
            PackagePrice.package_id == package.id, PackagePrice.effective_from <= at,
        ).order_by(PackagePrice.effective_from.desc()).limit(1)).first()
        total = int(round(amount))
        if price is None or price.total_price != total:
            price = PackagePrice(package_id=package.id, total_price=total, deposit_amount=0,
                                 remaining_amount=total, effective_from=at)
            self.db.add(price)
            self.db.flush()
            self.report["package_price created"] += 1
        return price

    def addon_for(self, name: str) -> Addon:
        key = normalize_alias(name).casefold()
        addon = self.addons.get(key)
        if addon is None:
            addon = Addon(business_id=self.business_id, name=normalize_alias(name), jotform_alias=normalize_alias(name))
            self.db.add(addon)
            self.db.flush()
            self.addons[key] = addon
            self.report["addon created"] += 1
        return addon

    def addon_price_for(self, addon: Addon, amount: float, at: datetime) -> AddonPrice:
        price = self.db.exec(select(AddonPrice).where(
            AddonPrice.addon_id == addon.id, AddonPrice.effective_from <= at,
        ).order_by(AddonPrice.effective_from.desc()).limit(1)).first()
        value = int(round(amount))
        if price is None or price.price != value:
            price = AddonPrice(addon_id=addon.id, price=value, effective_from=at)
            self.db.add(price)
            self.db.flush()
            self.report["addon_price created"] += 1
        return price

    # appointments --------------------------------------------------------

    def import_appointment(self, crm: dict, seen: set) -> None:
        full_name = crm["client"] or ""
        if not normalize_name(full_name):
            self.report["appointment skipped (no name)"] += 1
            self.log(f"skipped CRM appointment {crm['id']} on {crm['date']}: empty client name")
            return
        key = self.key(crm["date"], full_name)
        if key in seen:
            self.report["appointment skipped (duplicate)"] += 1
            self.log(f"duplicate CRM appointment: {full_name} on {crm['date']} (CRM id {crm['id']}) not imported")
            return
        seen.add(key)

        at = datetime.fromisoformat(crm["date"]).replace(hour=12)
        package = self.package_for(crm["package"])
        price = self.price_for(package, crm["amount"], at)
        share = photographer_share(crm)
        note = tips_note(crm)

        matches = self.appointments.get(normalize_name(full_name), [])
        if matches:
            # a client can come back: take the DB appointment closest to the CRM date
            appointment = min(matches, key=lambda a: abs(a.appointment_date - at))
            if len(matches) > 1:
                self.log(f"{len(matches)} DB appointments match {full_name}: used the one on {appointment.appointment_date:%Y-%m-%d} for CRM {crm['date']}")
            if appointment.member_id is None:
                appointment.member_id = self.members[crm["photographer"]]
            appointment.package_price_id = price.id
            self.report["appointment updated"] += 1
        else:
            first, last = split_name(full_name)
            appointment = Appointment(
                business_id=self.business_id, member_id=self.members[crm["photographer"]],
                form_id=None, package_id=package.id, package_price_id=price.id,
                client_first_name=first, client_last_name=last,
                price_at_booking=0, deposit_amount=0, remaining_amount=0,
                appointment_date=at, appointment_location=None, appointment_duration=package.package_duration,
                appointment_note=None, privacy_opt_out=None, number_of_persons=0,
                status=AppointmentStatus.COMPLETED.value,
            )
            self.db.add(appointment)
            self.appointments[normalize_name(full_name)].append(appointment)
            self.report["appointment created"] += 1
        # the add-on lines are folded in afterwards by finish_totals()
        if note and note not in (appointment.appointment_note or ""):
            appointment.appointment_note = f"{appointment.appointment_note} | {note}" if appointment.appointment_note else note
        appointment.updated_at = datetime.now()
        self.db.flush()
        self.by_crm_id[crm["id"]] = appointment
        self.base[appointment.id] = (crm["amount"], share, crm["photographer"])

    # add-ons -------------------------------------------------------------

    def import_addon(self, crm: dict) -> None:
        appointment = self.by_crm_id.get(crm["prestation_id"])
        if appointment is None:
            self.report["addon skipped (no appointment)"] += 1
            self.log(f"skipped add-on '{crm['name']}' (CRM prestation {crm['prestation_id']}): its appointment was not imported")
            return
        addon = self.addon_for(crm["name"])
        price = self.addon_price_for(addon, crm["price"], appointment.appointment_date)
        share = 0.0 if self.base[appointment.id][2] == OWNER else crm["j_share"]
        line = self.db.exec(select(AppointmentAddon).where(
            AppointmentAddon.appointment_id == appointment.id, AppointmentAddon.addon_id == addon.id)).first()
        created = line is None
        if created:
            line = AppointmentAddon(appointment_id=appointment.id, addon_id=addon.id, addon_price_id=price.id,
                                    unit_price=0, price_total=0)
            self.db.add(line)
        line.addon_price_id = price.id
        line.quantity = 1
        line.unit_price = crm["price"]
        line.price_total = crm["price"]
        line.unit_commission_percent = None
        line.unit_commission_amount = share
        line.commission_total = share
        line.raw_label = addon.jotform_alias
        self.db.flush()
        self.report["appointment_addon created" if created else "appointment_addon updated"] += 1

    def finish_totals(self) -> None:
        """price_at_booking and the commission include the add-on lines, as the booking flow stores them."""
        for appointment in self.by_crm_id.values():
            lines = self.db.exec(select(AppointmentAddon).where(AppointmentAddon.appointment_id == appointment.id)).all()
            base_price, base_commission, _ = self.base[appointment.id]
            appointment.price_at_booking = base_price + sum(l.price_total for l in lines)
            appointment.commision_amount_at_booking = base_commission + sum(l.commission_total or 0 for l in lines)
            appointment.commission_percent_at_booking = (
                round(appointment.commision_amount_at_booking / appointment.price_at_booking * 100, 2)
                if appointment.price_at_booking else 0)
            if appointment.id in self.new_ids:
                appointment.remaining_amount = appointment.price_at_booking - appointment.deposit_amount


def run(args) -> int:
    appointments = sorted(json.loads(Path(args.appointments).read_text(encoding="utf-8")),
                          key=lambda a: (a["date"], a["id"]))
    addons = json.loads(Path(args.addons).read_text(encoding="utf-8"))
    members = {"gabby": args.gabby_member_id, "jessica": args.jessica_member_id}

    with Session(engine) as db:
        for who, member_id in members.items():
            member = db.get(BusinessMember, member_id)
            if member is None or member.business_id != args.business_id:
                raise SystemExit(f"{who}: business member {member_id} not found in business {args.business_id}")
            print(f"{who}: business member {member_id} -> user {member.user_id}")

        importer = Importer(db, args.business_id, members)
        importer.load()
        existing_ids = {a.id for group in importer.appointments.values() for a in group}
        seen: set = set()
        for crm in appointments:
            importer.import_appointment(crm, seen)
        importer.new_ids = {a.id for a in importer.by_crm_id.values() if a.id not in existing_ids}
        for crm in addons:
            importer.import_addon(crm)
        importer.finish_totals()

        for line in importer.logs:
            print(line)
        print("--- report" + ("" if args.commit else " (dry run, nothing saved)"))
        for label, count in sorted(importer.report.items()):
            print(f"{label}: {count}")
        if args.commit:
            db.commit()
        else:
            db.rollback()
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--business-id", type=int, required=True)
    parser.add_argument("--gabby-member-id", type=int, default=7)
    parser.add_argument("--jessica-member-id", type=int, default=8)
    parser.add_argument("--appointments", default=str(ROOT / "scripts" / "crmAppointment.json"))
    parser.add_argument("--addons", default=str(ROOT / "scripts" / "crmAddOns.json"))
    parser.add_argument("--commit", action="store_true")
    sys.exit(run(parser.parse_args()))
