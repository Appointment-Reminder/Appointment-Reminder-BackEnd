"""Wiring for the one-off import script: there is no API endpoint, so no dishka provider."""
from datetime import datetime
from typing import Callable

from sqlmodel import Session

from app.adapters.sql_model_adapter.addon.adapters.sql_model_addon_price_repository_adapter import \
    SQLModelAddonPriceRepositoryAdapter
from app.adapters.sql_model_adapter.addon.adapters.sql_model_addon_repository_adapter import \
    SQLModelAddonRepositoryAdapter
from app.adapters.sql_model_adapter.appointment.adapters.sql_model_appointment_repository_adapter import \
    SQLModelAppointmentRepositoryAdapter
from app.adapters.sql_model_adapter.business.adapters.sql_model_business_member_repository_adapter import \
    SQLModelBusinessMemberRepositoryAdapter
from app.adapters.sql_model_adapter.package.adapters.sql_model_package_price_repository_adapter import \
    SQLModelPackagePriceRepositoryAdapter
from app.adapters.sql_model_adapter.package.adapters.sql_model_package_repository_adapter import \
    SQLModelPackageRepositoryAdapter
from app.domain.booking_import.service import BookingImportService


def booking_import_service(db: Session, clock: Callable[[], datetime] = datetime.now) -> BookingImportService:
    return BookingImportService(
        appointment_repo=SQLModelAppointmentRepositoryAdapter(db),
        business_member_repo=SQLModelBusinessMemberRepositoryAdapter(db),
        package_repo=SQLModelPackageRepositoryAdapter(db),
        package_price_repo=SQLModelPackagePriceRepositoryAdapter(db),
        addon_repo=SQLModelAddonRepositoryAdapter(db),
        addon_price_repo=SQLModelAddonPriceRepositoryAdapter(db),
        clock=clock)
