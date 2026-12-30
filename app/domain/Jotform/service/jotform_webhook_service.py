# app/domain/Jotform/service/jotform_webhook_service.py
from datetime import datetime
from typing import Optional

from app.domain.Jotform.guard.jotform_guard import JotformGuard
from app.domain.Jotform.service.jotform_webhook_parser import parse_jotform_raw_request
from app.domain.Jotform.service.jotform_submission_assembler import resolve_booking_context
from app.domain.Jotform.service.jotform_service import JotformService
from app.domain.addon.models.unresolved_addon import UnresolvedAddon
from app.domain.addon.port.appointment_addon_repository_port import AppointmentAddonRepositoryPort
from app.domain.addon.service.addon_booking import AddonBookingResolver
from app.domain.appointment.models.appointment_model import Appointment
from app.domain.appointment.models.appointment_state_machine import AppointmentStatus, AppointmentEvent
from app.domain.appointment.port.appointment_repository_port import AppointmentRepositoryPort
from app.domain.business.guard.business_guard import BusinessGuard
from app.domain.business.port.business_member_repository_port import BusinessMemberRepositoryPort
from app.domain.core.paris_time import paris_today
from app.domain.package.guard.package_guard import PackageGuard
from app.domain.package.port.package_price_repository_port import PackagePriceRepositoryPort


def _whole_number(answer) -> Optional[int]:
    """The answer as a number, None when it is missing or not one."""
    try:
        return int(str(answer).strip())
    except ValueError:
        return None


def _parsed_datetime(answer) -> Optional[datetime]:
    """The answer as a date and time, None when it is missing or not one."""
    try:
        return datetime.fromisoformat(str(answer).strip())
    except ValueError:
        return None


class JotformWebhookService:
    def __init__(
        self,
        jotform_guard: JotformGuard,
        jotform_service: JotformService,
        package_guard: PackageGuard,
        business_guard: BusinessGuard,
        member_repo: BusinessMemberRepositoryPort,
        price_repo: PackagePriceRepositoryPort,
        appointment_repo: AppointmentRepositoryPort,
        addon_resolver: AddonBookingResolver,
        appointment_addon_repo: AppointmentAddonRepositoryPort,
    ):
        self.jotform_guard = jotform_guard
        self.jotform_service = jotform_service
        self.package_guard = package_guard
        self.business_guard = business_guard
        self.member_repo = member_repo
        self.price_repo = price_repo
        self.appointment_repo = appointment_repo
        self.addon_resolver = addon_resolver
        self.appointment_addon_repo = appointment_addon_repo

    def process_submission(self, webhook_token: str, raw_request: dict) -> Appointment:
        form = self.jotform_guard.ensure_webhook_token_valid(webhook_token)
        credential = self.jotform_guard.ensure_credential_exists(form.credential_id)
        business_id = credential.business_id


        parsed_answers = parse_jotform_raw_request(raw_request)
        resolved = self.jotform_service.resolve_submission(form=form, raw_answers=parsed_answers)
        booking = resolve_booking_context(
            business_id=business_id,
            form_id=form.id,
            package_alias_raw=resolved.get("package") or "",
            package_guard=self.package_guard,
            jotform_guard=self.jotform_guard,
            member_repo=self.member_repo,
            price_repo=self.price_repo,
            addon_labels=resolved.get("add_ons"),
            addon_resolver=self.addon_resolver,
            appointment_date=_parsed_datetime(resolved.get("appointment_date")),
        )

        appointment = Appointment(
            id = None,
            business_id = business_id,
            member_id= booking.member_id,
            form_id = form.id,

            package_id= booking.package_id,
            package_price_id=booking.package_price_id,

            client_first_name=resolved.get("client_first_name") or "",
            client_last_name=resolved.get("client_last_name") or "",
            client_phone=  (resolved.get("client_country_phone") or "") + (resolved.get("client_phone") or ""),
            client_email=resolved.get("client_email") or "",
            referral_source=resolved.get("referral_source") or "",

            price_at_booking=booking.price_at_booking,
            deposit_amount=booking.deposit_amount,
            remaining_amount=booking.remaining_amount,
            commission_percent_at_booking=booking.commission_percent_at_booking,
            commission_amount_at_booking=booking.commission_amount_at_booking,

            appointment_date=resolved.get("appointment_date") or "",
            appointment_location=resolved.get("appointment_location") or "",
            appointment_duration=booking.appointment_duration,
            appointment_note=resolved.get("appointment_note") or "",
            number_of_persons=_whole_number(resolved.get("guest_count")),
            privacy_opt_out = resolved.get("privacy_opt_out") or "",

            status=AppointmentStatus.NEW,
            booked_on=paris_today(),
            created_at=datetime.now(),
            updated_at=datetime.now(),
        )

        appointment.handle(AppointmentEvent.CREATE)
        if booking.fully_resolved:
            appointment.handle(AppointmentEvent.ASSIGN)

        created = self.appointment_repo.create(appointment)
        created.addons = []
        for line in booking.addons:
            line.appointment_id = created.id
            created.addons.append(self.appointment_addon_repo.add(line))
        created.unresolved_addons = [
            self.appointment_addon_repo.add_unresolved_addon(UnresolvedAddon(appointment_id=created.id, raw_label=label))
            for label in booking.unresolved_addon_labels
        ]
        return created