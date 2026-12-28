"""The domain services wired on the real SQLModel adapters, on the test database session."""
from app.adapters.sql_model_adapter.addon.adapters.sql_model_addon_commission_repository_adapter import \
    SQLModelAddonCommissionRepositoryAdapter
from app.adapters.sql_model_adapter.addon.adapters.sql_model_addon_price_repository_adapter import \
    SQLModelAddonPriceRepositoryAdapter
from app.adapters.sql_model_adapter.addon.adapters.sql_model_addon_repository_adapter import \
    SQLModelAddonRepositoryAdapter
from app.adapters.sql_model_adapter.addon.adapters.sql_model_appointment_addon_repository_adapter import \
    SQLModelAppointmentAddonRepositoryAdapter
from app.adapters.sql_model_adapter.appointment.adapters.sql_model_appointment_repository_adapter import \
    SQLModelAppointmentRepositoryAdapter
from app.adapters.sql_model_adapter.business.adapters.sql_model_business_member_repository_adapter import \
    SQLModelBusinessMemberRepositoryAdapter
from app.adapters.sql_model_adapter.business.adapters.sql_model_business_repository_adapter import \
    SQLModelBusinessRepositoryAdapter
from app.adapters.sql_model_adapter.package.adapters.sql_model_package_price_repository_adapter import \
    SQLModelPackagePriceRepositoryAdapter
from app.adapters.sql_model_adapter.package.adapters.sql_model_package_repository_adapter import \
    SQLModelPackageRepositoryAdapter
from app.domain.addon.guard.addon_guard import AddonGuard
from app.domain.addon.service.appointment_addon_service import AppointmentAddonService
from app.domain.appointment.service.appointment_service import AppointmentService
from app.domain.business.guard.business_guard import BusinessGuard


def business_guard(db):
    return BusinessGuard(business_repo=SQLModelBusinessRepositoryAdapter(db),
                         business_member_repo=SQLModelBusinessMemberRepositoryAdapter(db))


def appointment_addon_service(db):
    addon_repo = SQLModelAddonRepositoryAdapter(db)
    return AppointmentAddonService(
        appointment_repo=SQLModelAppointmentRepositoryAdapter(db),
        appointment_addon_repo=SQLModelAppointmentAddonRepositoryAdapter(db),
        addon_repo=addon_repo, package_repo=SQLModelPackageRepositoryAdapter(db),
        price_repo=SQLModelAddonPriceRepositoryAdapter(db),
        commission_repo=SQLModelAddonCommissionRepositoryAdapter(db),
        business_guard=business_guard(db), addon_guard=AddonGuard(addon_repo=addon_repo))


def appointment_service(db):
    return AppointmentService(
        appointment_repo=SQLModelAppointmentRepositoryAdapter(db),
        business_member_repo=SQLModelBusinessMemberRepositoryAdapter(db),
        business_guard=business_guard(db),
        appointment_addon_repo=SQLModelAppointmentAddonRepositoryAdapter(db),
        appointment_addon_service=appointment_addon_service(db))
