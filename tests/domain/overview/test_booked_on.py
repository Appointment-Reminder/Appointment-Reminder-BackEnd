"""A booking counts in the period it was made, whenever the row was entered, read from the real database."""
from datetime import date, datetime

from app.adapters.sql_model_adapter.addon.adapters.sql_model_appointment_addon_repository_adapter import \
    SQLModelAppointmentAddonRepositoryAdapter
from app.adapters.sql_model_adapter.appointment.adapters.sql_model_appointment_repository_adapter import \
    SQLModelAppointmentRepositoryAdapter

from app.adapters.sql_model_adapter.overview.adapters.sql_model_overview_read_adapter import \
    SQLModelOverviewReadAdapter
from app.domain.overview.service.business_overview_service import BusinessOverviewService
from app.domain.user.models.user import User
from tests.services import business_guard


def test_an_appointment_booked_in_the_period_but_entered_and_held_outside_it_is_counted(db_session, world):
    world.booking(booked_on=date(2026, 3, 31), created_at=datetime(2026, 8, 1),
                  appointment_date=datetime(2026, 9, 1, 10))
    guard = business_guard(db_session)
    repo = SQLModelAppointmentRepositoryAdapter(db_session)
    service = BusinessOverviewService(
        read_repo=SQLModelOverviewReadAdapter(db_session, repo, SQLModelAppointmentAddonRepositoryAdapter(db_session)),
        business_member_repo=guard.business_member_repo, business_guard=guard,
        clock=lambda: datetime(2026, 10, 1))
    owner = User(id=world.owner.user_id, email="o@x.com", name="o", hashed_password="x")

    overview = service.overview(world.business.id, owner, date(2026, 3, 1), date(2026, 3, 31), group_by="month")

    figures = overview.business
    assert (figures.appointments_booked, figures.booked_revenue, figures.deposit_income) == (1, 200, 50)
    assert [line.count for line in figures.revenue_by_package] == [1]
    assert [point.deposit_income for point in overview.series] == [50]
