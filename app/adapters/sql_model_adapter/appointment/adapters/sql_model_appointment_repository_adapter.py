from dataclasses import replace
from datetime import datetime
from typing import List, Optional

from sqlalchemy.orm import selectinload
from sqlmodel import or_, select, Session

from app.adapters.sql_model_adapter.addon.models.appointment_addon import to_sql as addon_to_sql
from app.domain.addon.models.appointment_addon import AppointmentAddon
from app.domain.appointment.models.appointment_model import Appointment as AppointmentEntity
from app.domain.appointment.port.appointment_repository_port import AppointmentRepositoryPort

from app.adapters.sql_model_adapter.appointment.models.appointment import Appointment as AppointmentSQL
from app.adapters.sql_model_adapter.appointment.models.appointment import _to_domain, _apply_to_row


class SQLModelAppointmentRepositoryAdapter(AppointmentRepositoryPort):

    def __init__(self, db: Session) -> None:
        self.db = db

    def _base_query(self):
        return select(AppointmentSQL)

    def create(self, appointment: AppointmentEntity) -> AppointmentEntity:
        sql_appointment = self._to_row(appointment)
        self.db.add(sql_appointment)
        self.db.commit()
        self.db.refresh(sql_appointment)
        return _to_domain(sql_appointment)

    def create_with_addons(self, appointment: AppointmentEntity, lines: List[AppointmentAddon]) -> AppointmentEntity:
        try:
            sql_appointment = self._to_row(appointment)
            self.db.add(sql_appointment)
            self.db.flush()
            self.db.add_all([addon_to_sql(replace(line, appointment_id=sql_appointment.id)) for line in lines])
            self.db.commit()
        except Exception:
            self.db.rollback()
            raise
        self.db.refresh(sql_appointment)
        return _to_domain(sql_appointment)

    @staticmethod
    def _to_row(appointment: AppointmentEntity) -> AppointmentSQL:
        return AppointmentSQL(
            business_id=appointment.business_id,
            member_id=appointment.member_id,
            form_id=appointment.form_id,

            package_id=appointment.package_id,
            package_price_id=appointment.package_price_id,

            client_first_name=appointment.client_first_name,
            client_last_name=appointment.client_last_name,
            client_email=appointment.client_email,
            client_phone=appointment.client_phone,
            referral_source=appointment.referral_source,

            price_at_booking=appointment.price_at_booking,
            deposit_amount=appointment.deposit_amount,
            remaining_amount=appointment.remaining_amount,
            commission_percent_at_booking = appointment.commission_percent_at_booking,
            commision_amount_at_booking = appointment.commission_amount_at_booking,

            appointment_date = appointment.appointment_date,
            appointment_location = appointment.appointment_location,
            appointment_duration = appointment.appointment_duration,
            appointment_note = appointment.appointment_note,
            number_of_persons = appointment.number_of_persons,
            privacy_opt_out = appointment.privacy_opt_out,

            status = appointment.status,
            booked_on = appointment.booked_on,
            created_at = appointment.created_at,
            updated_at = appointment.updated_at,
        )

    def find_by_business(self, business_id: int, status: Optional[str] = None) -> Optional[AppointmentEntity]:
        query = self._base_query().where(AppointmentSQL.business_id == business_id)

        if status:
            query = query.where(AppointmentSQL.status == status)
        result = self.db.exec(query).all()
        return [ _to_domain(row) for row in result ] if result else []

    def find_booked_or_dated_between(self, business_id: int, start: datetime, end: datetime) -> List[AppointmentEntity]:
        rows = self.db.exec(
            self._base_query()
            .where(AppointmentSQL.business_id == business_id)
            .where(or_(AppointmentSQL.booked_on.between(start.date(), end.date()),
                       AppointmentSQL.appointment_date.between(start, end)))
        ).all()
        return [_to_domain(row) for row in rows]

    def get_appointment_by_photographer(self, member_id: int, business_id: Optional[int] = None,
                                        status: Optional[str] = None) -> Optional[AppointmentEntity]:
        query = self._base_query().where(AppointmentSQL.member_id == member_id)

        if business_id:
            query = query.where(AppointmentSQL.business_id == business_id)
        if status:
            query = query.where(AppointmentSQL.status == status)

        result = self.db.exec(query).all()
        return [_to_domain(item) for item in result] if result else None

    def get_appointment_by_id(self, appointment_id: int, member_id: Optional[int] = None, status: Optional[str] = None) -> \
    Optional[AppointmentEntity]:
        row = self.db.exec(
            self._base_query().where(AppointmentSQL.id == appointment_id)
        ).first()
        return _to_domain(row) if row else None

    def update(self, appointment: AppointmentEntity, appointment_id: int) -> AppointmentEntity:
        row = self.db.get(AppointmentSQL, appointment_id)
        if not row:
            return None
        _apply_to_row(row, appointment)
        row.updated_at = datetime.now()
        self.db.commit()
        self.db.refresh(row)
        return _to_domain(row)

    def update_status(self, appointment: AppointmentEntity) -> AppointmentEntity:
        row = self.db.get(AppointmentSQL, appointment.id)
        row.status = appointment.status.value
        row.updated_at = datetime.now()
        self.db.commit()
        self.db.refresh(row)
        return _to_domain(row)

    def update_totals(self, appointment: AppointmentEntity) -> AppointmentEntity:
        row = self.db.get(AppointmentSQL, appointment.id)
        row.price_at_booking = appointment.price_at_booking
        row.remaining_amount = appointment.remaining_amount
        row.commision_amount_at_booking = appointment.commission_amount_at_booking
        row.commission_percent_at_booking = appointment.commission_percent_at_booking
        row.appointment_duration = appointment.appointment_duration
        row.member_id = appointment.member_id
        row.updated_at = datetime.now()
        self.db.commit()
        self.db.refresh(row)
        return _to_domain(row)

    def delete(self, appointment_id: int) -> bool:
        appointment = self.db.get(AppointmentSQL, appointment_id)

        if not appointment:
            return False

        self.db.delete(appointment)
        self.db.commit()
        return True