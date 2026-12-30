import unicodedata
from dataclasses import dataclass, replace
from datetime import datetime
from typing import Any, Callable, Collection, Dict, List, Optional

from app.domain.addon.models.addon import Addon
from app.domain.addon.models.addon_alias import normalize_alias
from app.domain.addon.models.appointment_addon import AppointmentAddon
from app.domain.addon.models.effective import in_effect_or_earliest
from app.domain.addon.port.addon_price_repository_port import AddonPriceRepositoryPort
from app.domain.addon.port.addon_repository_port import AddonRepositoryPort
from app.domain.addon.service.appointment_totals import fold_in_addon
from app.domain.appointment.models.appointment_model import Appointment
from app.domain.appointment.models.appointment_state_machine import AppointmentStatus
from app.domain.appointment.port.appointment_repository_port import AppointmentRepositoryPort
from app.domain.booking_import.errors import ImportSetupError, RowRejected
from app.domain.booking_import.models import ImportReport, Rejection, SheetRow
from app.domain.business.models.business_member_model import MemberRole
from app.domain.business.port.business_member_repository_port import BusinessMemberRepositoryPort
from app.domain.core.paris_time import paris_wall_clock
from app.domain.package.models.package import Package
from app.domain.package.port.package_price_repository_port import PackagePriceRepositoryPort
from app.domain.package.port.package_repository_port import PackageRepositoryPort

_PLACEHOLDER_ADDONS = {"none", "to decide later"}
_SAME_BOOKING_DAYS = 3
_CONTACT_FIELDS = ("client_first_name", "client_last_name", "client_email", "client_phone")


def _name_key(name: str) -> str:
    return " ".join(normalize_alias(name).casefold().split())


def _person_key(first: Any, last: Any) -> str:
    """The client's name without case, accents or extra spaces."""
    decomposed = unicodedata.normalize("NFKD", f"{first or ''} {last or ''}")
    return _name_key("".join(c for c in decomposed if not unicodedata.combining(c)))


def _email_key(email: Any) -> str:
    return str(email or "").strip().casefold()


def _money(value: float) -> float:
    return round(value, 2)


def _amount(value: Any, label: str) -> float:
    try:
        amount = float(value)
    except (TypeError, ValueError):
        raise RowRejected(f"invalid {label}: {value!r}")
    if not 0 <= amount < float("inf"):
        raise RowRejected(f"invalid {label}: {value!r}")
    return amount


def _date(value: Any, label: str) -> datetime:
    # the Jotform export writes 1900 or 1970 where it has no date
    if not isinstance(value, datetime) or value.year < 2000:
        raise RowRejected(f"invalid {label}: {value!r}")
    return paris_wall_clock(value)


def _text(value: Any) -> Optional[str]:
    """The cell as text, None when empty. A number such as a phone loses its trailing '.0'."""
    if value is None:
        return None
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return str(value).strip() or None


@dataclass
class _Entry:
    """One paid Add-on as written in the sheet's Add-ons cell."""
    name: str
    unit_price: float
    unit_share: float
    quantity: int


def _paid_addons(cell: Any) -> List[_Entry]:
    """`name|unit price|unit photographer share|quantity|flag` entries separated by `;;`, placeholders left out."""
    entries = []
    for raw in str(cell or "").split(";;"):
        parts = raw.split("|")
        name = normalize_alias(parts[0])
        if not name or name.casefold() in _PLACEHOLDER_ADDONS:
            continue
        if len(parts) < 4:
            raise RowRejected(f"unreadable Add-on entry: {raw!r}")
        quantity = _amount(parts[3], "Add-on quantity")
        if quantity < 1 or not quantity.is_integer():
            raise RowRejected(f"invalid Add-on quantity: {parts[3]!r}")
        entries.append(_Entry(name, _amount(parts[1], "Add-on price"), _amount(parts[2], "Add-on share"),
                              int(quantity)))
    return entries


@dataclass
class _Catalogue:
    """What the run looks rows up in."""
    photographers: Dict[str, int]
    unassigned: set
    owners: set
    packages: Dict[str, List[Package]]
    addons: Dict[str, Addon]  # the sheet names linked by hand; others are matched on their Alias
    row_packages: Dict[Any, Package]  # by sheet ID, for a row whose name stands for another Package


class BookingImportService:
    """One-off import of the past bookings sheet: the sheet's amounts are kept, the catalogue is only linked."""

    def __init__(
        self,
        appointment_repo: AppointmentRepositoryPort,
        business_member_repo: BusinessMemberRepositoryPort,
        package_repo: PackageRepositoryPort,
        package_price_repo: PackagePriceRepositoryPort,
        addon_repo: AddonRepositoryPort,
        addon_price_repo: AddonPriceRepositoryPort,
        clock: Callable[[], datetime] = datetime.now,
    ):
        self.appointment_repo = appointment_repo
        self.business_member_repo = business_member_repo
        self.package_repo = package_repo
        self.package_price_repo = package_price_repo
        self.addon_repo = addon_repo
        self.addon_price_repo = addon_price_repo
        self.clock = clock

    def import_rows(self, business_id: int, photographers: Dict[str, int], rows: List[SheetRow],
                    commit: bool = False, unassigned: Collection[str] = (),
                    packages: Optional[Dict[str, int]] = None,
                    addons: Optional[Dict[str, int]] = None,
                    row_packages: Optional[Dict[int, int]] = None) -> ImportReport:
        """Create one appointment per row. Nothing is saved unless `commit` is True.

        A row matching an existing appointment only fills in that appointment's missing contact details, so the
        run can be repeated. `photographers` maps the photographer names of the sheet to business member ids.
        A row that cannot be placed is reported and does not stop the others.

        Rows of an `unassigned` photographer are kept as `needs_assignment`, with no member and no Commission.
        `packages` and `addons` link a sheet name to an id when it differs from the catalogue's Alias;
        `row_packages` links one row, by its sheet ID, to a Package.
        """
        catalogue = self._catalogue(business_id, photographers, unassigned, packages or {}, addons or {},
                                    row_packages or {})
        missing_rows = set(row_packages or {}) - {row.sheet_id for row in rows}
        if missing_rows:
            raise ImportSetupError(f"no row with sheet ID: {', '.join(map(str, sorted(missing_rows)))}")
        matches = self._match(rows, self.appointment_repo.find_by_business(business_id))
        report = ImportReport(committed=commit)
        for index, row in enumerate(rows):
            if index in matches:
                self._fill_in(matches[index], row, report)
                continue
            try:
                appointment = self._appointment(business_id, row, catalogue)
                if commit:
                    self.appointment_repo.create_with_addons(appointment, appointment.addons)
                report.created += 1
            except RowRejected as error:
                report.rejected.append(Rejection(row.sheet_id, str(error)))
        return report

    @staticmethod
    def _match(rows: List[SheetRow], appointments: List[Appointment]) -> Dict[int, Appointment]:
        """Row index -> the existing appointment it is: same client email or name, shoot date within 3 days.

        An appointment takes at most one row, the closest first, so a returning client keeps separate bookings.
        """
        candidates = []
        for index, row in enumerate(rows):
            if not isinstance(row.appointment_date, datetime):
                continue
            shoot = paris_wall_clock(row.appointment_date)
            email, name = _email_key(row.client_email), _person_key(row.client_first_name, row.client_last_name)
            for appointment in appointments:
                same_email = email and email == _email_key(appointment.client_email)
                same_name = name and name == _person_key(appointment.client_first_name, appointment.client_last_name)
                if not (same_email or same_name):
                    continue
                booked = paris_wall_clock(appointment.appointment_date)
                if abs((booked.date() - shoot.date()).days) <= _SAME_BOOKING_DAYS:
                    candidates.append((abs(booked - shoot), index, appointment.id, appointment))

        matches: Dict[int, Appointment] = {}
        taken = set()
        for _, index, appointment_id, appointment in sorted(candidates, key=lambda c: c[:3]):
            if index not in matches and appointment_id not in taken:
                matches[index] = appointment
                taken.add(appointment_id)
        return matches

    def _fill_in(self, appointment: Appointment, row: SheetRow, report: ImportReport) -> None:
        missing = {}
        for name in _CONTACT_FIELDS:
            value = _text(getattr(row, name))
            if value and not str(getattr(appointment, name) or "").strip():
                missing[name] = value
        if not missing:
            report.skipped += 1
            return
        if report.committed:
            self.appointment_repo.update(replace(appointment, **missing), appointment.id)
        report.filled += 1

    def _catalogue(self, business_id: int, photographers: Dict[str, int], unassigned: Collection[str],
                   package_ids: Dict[str, int], addon_ids: Dict[str, int],
                   row_package_ids: Dict[int, int]) -> _Catalogue:
        members = {m.id: m for m in self.business_member_repo.get_by_business_id(business_id)}
        unknown = [f"{name}={member_id}" for name, member_id in photographers.items() if member_id not in members]
        if unknown:
            raise ImportSetupError(f"not members of business {business_id}: {', '.join(unknown)}")

        assigned = {_name_key(name): member_id for name, member_id in photographers.items()}
        no_member = {_name_key(name) for name in unassigned}
        if no_member & set(assigned):
            raise ImportSetupError(f"both assigned and unassigned: {', '.join(sorted(no_member & set(assigned)))}")

        packages: Dict[str, List[Package]] = {}
        by_id: Dict[Optional[int], Package] = {}
        for package in self.package_repo.get_packages_by_business_id(business_id, is_active=False):
            packages.setdefault(_name_key(package.jotform_alias or ""), []).append(package)
            by_id[package.id] = package
        links = [*package_ids.items(), *((f"row {sheet_id}", i) for sheet_id, i in row_package_ids.items())]
        unknown = [f"{name}={package_id}" for name, package_id in links if package_id not in by_id]
        if unknown:
            raise ImportSetupError(f"not Packages of business {business_id}: {', '.join(unknown)}")
        for name, package_id in package_ids.items():
            packages[_name_key(name)] = [by_id[package_id]]

        addons: Dict[str, Addon] = {}
        for name, addon_id in addon_ids.items():
            addon = self.addon_repo.get_by_id(addon_id)
            if addon is None or addon.business_id != business_id:
                raise ImportSetupError(f"not an Add-on of business {business_id}: {name}={addon_id}")
            addons[_name_key(name)] = addon

        return _Catalogue(
            photographers=assigned, unassigned=no_member, addons=addons,
            row_packages={sheet_id: by_id[i] for sheet_id, i in row_package_ids.items()},
            owners={m.id for m in members.values() if m.role == MemberRole.OWNER},
            packages=packages)

    def _appointment(self, business_id: int, row: SheetRow, catalogue: _Catalogue) -> Appointment:
        submitted = _date(row.submission_date, "submission date")
        shoot = _date(row.appointment_date, "appointment date")

        photographer = _name_key(row.photographer)
        member_id = catalogue.photographers.get(photographer)
        if member_id is None and photographer not in catalogue.unassigned:
            raise RowRejected(f"unknown photographer: {row.photographer!r}")
        linked = catalogue.row_packages.get(row.sheet_id)
        matches = [linked] if linked else catalogue.packages.get(_name_key(row.package), [])
        if len(matches) != 1:
            raise RowRejected(f"{'ambiguous' if matches else 'unknown'} Package: {row.package!r}")
        package = matches[0]
        version = in_effect_or_earliest(self.package_price_repo.get_price_history(package.id), submitted)
        if version is None:
            raise RowRejected(f"Package {row.package!r} has no price version")

        price = _amount(row.price, "price")
        deposit = _amount(row.deposit, "deposit")
        # nobody's share is known until a member is picked, by an Appointment Correction
        commission = None if member_id is None else 0.0
        if member_id is not None and member_id not in catalogue.owners:
            commission = _amount(row.photographer_share, "photographer share")
            owner_share = _amount(row.owner_share, "owner share")
            if _money(commission + owner_share) != _money(price):
                raise RowRejected(f"shares do not add up to the price: {commission} + {owner_share} != {price}")

        lines = self._addon_lines(business_id, row.addons, submitted, member_id, catalogue)
        now = self.clock()
        if member_id is None:
            status = AppointmentStatus.NEEDS_ASSIGNMENT
        else:
            status = AppointmentStatus.COMPLETED if shoot < now else AppointmentStatus.PENDING
        appointment = Appointment(
            id=None, business_id=business_id, member_id=member_id, form_id=None,
            package_id=package.id, package_price_id=version.id,
            client_first_name=_text(row.client_first_name) or "", client_last_name=_text(row.client_last_name) or "",
            client_email=_text(row.client_email), client_phone=_text(row.client_phone),
            referral_source=_text(row.referral_source),
            price_at_booking=price, deposit_amount=deposit, remaining_amount=_money(price - deposit),
            commission_percent_at_booking=None, commission_amount_at_booking=commission,
            appointment_date=shoot, appointment_location=None,
            appointment_duration=int(_amount(row.duration, "duration")),
            appointment_note=None, number_of_persons=None, privacy_opt_out=None,
            status=status,
            booked_on=submitted.date(), created_at=submitted, updated_at=now,
        )
        for line in lines:
            fold_in_addon(appointment, line)
        appointment.addons = lines
        return appointment

    def _addon_lines(self, business_id: int, cell: Any, submitted: datetime, member_id: Optional[int],
                     catalogue: _Catalogue) -> List[AppointmentAddon]:
        lines: Dict[int, AppointmentAddon] = {}
        for entry in _paid_addons(cell):
            addon = catalogue.addons.get(_name_key(entry.name)) or self._addon(business_id, entry.name)
            version = in_effect_or_earliest(self.addon_price_repo.get_history(addon.id), submitted)
            if version is None:
                raise RowRejected(f"Add-on {entry.name!r} has no price version")

            share = None
            if member_id is not None:
                share = 0.0 if member_id in catalogue.owners else entry.unit_share
            quantity = entry.quantity
            listed = lines.get(addon.id)
            if listed is not None:
                if (listed.unit_price, listed.unit_commission_amount) != (entry.unit_price, share):
                    raise RowRejected(f"Add-on {entry.name!r} is listed twice with different amounts")
                quantity += listed.quantity
            lines[addon.id] = AppointmentAddon(
                addon_id=addon.id, addon_price_id=version.id, quantity=quantity, unit_price=entry.unit_price,
                unit_duration=(addon.duration_minutes or 0) if addon.has_duration else 0,
                unit_commission_percent=None, unit_commission_amount=share,
                price_total=_money(entry.unit_price * quantity),
                commission_total=None if share is None else _money(share * quantity),
                raw_label=entry.name)
        return list(lines.values())

    def _addon(self, business_id: int, name: str) -> Addon:
        matches = self.addon_repo.find_by_alias(business_id, name)
        matches = [a for a in matches if a.is_active] or matches
        if len(matches) != 1:
            raise RowRejected(f"{'ambiguous' if matches else 'unknown'} Add-on: {name!r}")
        return matches[0]
