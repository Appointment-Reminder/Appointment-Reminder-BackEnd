from datetime import datetime
from typing import Dict, Iterable, List, Optional, Set

from sqlalchemy.orm import Session
from sqlmodel import select

from app.adapters.sql_model_adapter.addon.models.appointment_addon import AppointmentAddon as AppointmentAddonSQL, \
    _to_domain, _apply_sql, \
    to_sql as _to_sql
from app.adapters.sql_model_adapter.addon.models.unresolved_addon import UnresolvedAddon as UnresolvedAddonSQL, \
    _to_domain as unresolved_to_domain
from app.adapters.sql_model_adapter.appointment.models.appointment import Appointment as AppointmentSQL
from app.domain.appointment.models.appointment_model import Appointment as AppointmentEntity
from app.domain.appointment.models.appointment_state_machine import AppointmentStatus
from app.domain.addon.models.appointment_addon import AppointmentAddon as AppointmentAddonEntity
from app.domain.addon.models.unresolved_addon import UnresolvedAddon as UnresolvedAddonEntity
from app.domain.addon.port.appointment_addon_repository_port import AppointmentAddonRepositoryPort


class SQLModelAppointmentAddonRepositoryAdapter(AppointmentAddonRepositoryPort):

    def __init__(self, db: Session) -> None:
        self.db = db

    def add(self, line: AppointmentAddonEntity) -> AppointmentAddonEntity:
        sql_obj = _to_sql(line)
        self.db.add(sql_obj)
        self.db.commit()
        self.db.refresh(sql_obj)
        return _to_domain(sql_obj)

    def update(self, line: AppointmentAddonEntity) -> Optional[AppointmentAddonEntity]:
        existing = self.db.get(AppointmentAddonSQL, line.id)
        if not existing:
            return None
        _apply_sql(existing, line)
        self.db.commit()
        self.db.refresh(existing)
        return _to_domain(existing)

    def remove(self, appointment_addon_id: int) -> bool:
        existing = self.db.get(AppointmentAddonSQL, appointment_addon_id)
        if not existing:
            return False
        self.db.delete(existing)
        self.db.commit()
        return True

    def apply_changes(self, appointment: AppointmentEntity, removed_ids: List[int],
                      updated: List[AppointmentAddonEntity], added: List[AppointmentAddonEntity]) -> None:
        try:
            for line_id in removed_ids:
                row = self.db.get(AppointmentAddonSQL, line_id)
                if row:
                    self.db.delete(row)
            for line in updated:
                row = self.db.get(AppointmentAddonSQL, line.id)
                if row:
                    _apply_sql(row, line)
            self.db.add_all([_to_sql(line) for line in added])

            row = self.db.get(AppointmentSQL, appointment.id)
            row.package_id = appointment.package_id
            row.package_price_id = appointment.package_price_id
            row.member_id = appointment.member_id
            row.price_at_booking = appointment.price_at_booking
            row.deposit_amount = appointment.deposit_amount
            row.remaining_amount = appointment.remaining_amount
            row.commission_percent_at_booking = appointment.commission_percent_at_booking
            row.commision_amount_at_booking = appointment.commission_amount_at_booking
            row.appointment_duration = appointment.appointment_duration
            row.status = AppointmentStatus(appointment.status).value
            row.updated_at = datetime.now()
            self.db.commit()
        except Exception:
            self.db.rollback()
            raise

    def get(self, appointment_id: int, addon_id: int) -> Optional[AppointmentAddonEntity]:
        row = self.db.exec(
            select(AppointmentAddonSQL)
            .where(AppointmentAddonSQL.appointment_id == appointment_id)
            .where(AppointmentAddonSQL.addon_id == addon_id)
        ).first()
        return _to_domain(row) if row else None

    def list_for_appointment(self, appointment_id: int) -> List[AppointmentAddonEntity]:
        return self.list_for_appointments([appointment_id]).get(appointment_id, [])

    def list_for_appointments(self, appointment_ids: Iterable[int]) -> Dict[int, List[AppointmentAddonEntity]]:
        ids = list(appointment_ids)
        grouped: Dict[int, List[AppointmentAddonEntity]] = {}
        if not ids:
            return grouped
        rows = self.db.exec(
            select(AppointmentAddonSQL)
            .where(AppointmentAddonSQL.appointment_id.in_(ids))
            .order_by(AppointmentAddonSQL.id)
        ).all()
        for row in rows:
            grouped.setdefault(row.appointment_id, []).append(_to_domain(row))
        return grouped

    def exists_for_addon(self, addon_id: int) -> bool:
        return self.db.exec(
            select(AppointmentAddonSQL.id).where(AppointmentAddonSQL.addon_id == addon_id).limit(1)
        ).first() is not None

    def add_unresolved_addon(self, unresolved: UnresolvedAddonEntity) -> UnresolvedAddonEntity:
        sql_obj = UnresolvedAddonSQL(appointment_id=unresolved.appointment_id, raw_label=unresolved.raw_label)
        self.db.add(sql_obj)
        self.db.commit()
        self.db.refresh(sql_obj)
        return unresolved_to_domain(sql_obj)

    def get_unresolved_addon(self, unresolved_id: int) -> Optional[UnresolvedAddonEntity]:
        row = self.db.get(UnresolvedAddonSQL, unresolved_id)
        return unresolved_to_domain(row) if row else None

    def update_unresolved_addon(self, unresolved: UnresolvedAddonEntity) -> Optional[UnresolvedAddonEntity]:
        existing = self.db.get(UnresolvedAddonSQL, unresolved.id)
        if not existing:
            return None
        existing.resolved_addon_id = unresolved.resolved_addon_id
        existing.resolved_at = unresolved.resolved_at
        self.db.commit()
        self.db.refresh(existing)
        return unresolved_to_domain(existing)

    def list_unresolved_addons_for_appointments(
        self, appointment_ids: Iterable[int]
    ) -> Dict[int, List[UnresolvedAddonEntity]]:
        ids = list(appointment_ids)
        grouped: Dict[int, List[UnresolvedAddonEntity]] = {}
        if not ids:
            return grouped
        rows = self.db.exec(
            select(UnresolvedAddonSQL)
            .where(UnresolvedAddonSQL.appointment_id.in_(ids))
            .where(UnresolvedAddonSQL.resolved_at.is_(None))
            .order_by(UnresolvedAddonSQL.id)
        ).all()
        for row in rows:
            grouped.setdefault(row.appointment_id, []).append(unresolved_to_domain(row))
        return grouped

    def appointment_ids_with_unresolved_addons(self, business_id: int) -> Set[int]:
        rows = self.db.exec(
            select(UnresolvedAddonSQL.appointment_id)
            .join(AppointmentSQL, AppointmentSQL.id == UnresolvedAddonSQL.appointment_id)
            .where(AppointmentSQL.business_id == business_id)
            .where(UnresolvedAddonSQL.resolved_at.is_(None))
            .distinct()
        ).all()
        return set(rows)
