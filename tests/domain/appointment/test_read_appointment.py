"""Reading appointments saved in the real database through the service and the API response model."""
from app.api.models.appointment_model import AppointmentRead
from app.domain.user.models.user import User
from tests.services import appointment_service


def _as_read(appointment):
    return AppointmentRead.model_validate(appointment)


def _owner(world):
    return User(id=world.owner.user_id, email="o@x.com", name="o", hashed_password="x")


def test_single_and_list_reads_return_a_text_referral_source(db_session, world):
    saved = world.booking(referral_source="Facebook group")
    service = appointment_service(db_session)

    single = service.get_single_appointment(world.business.id, saved.id, _owner(world))
    listed = service.get_appointments_by_business(world.business.id, _owner(world))

    assert _as_read(single).referral_source == "Facebook group"
    assert [_as_read(a).referral_source for a in listed] == ["Facebook group"]


def test_an_appointment_without_a_referral_source_still_loads(db_session, world):
    saved = world.booking(referral_source=None)
    service = appointment_service(db_session)

    single = service.get_single_appointment(world.business.id, saved.id, _owner(world))

    assert _as_read(single).referral_source is None
