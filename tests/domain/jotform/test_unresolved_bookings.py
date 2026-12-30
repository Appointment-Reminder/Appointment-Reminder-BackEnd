"""A Submission that cannot be fully resolved is still saved, checked against the real database."""
from unittest.mock import Mock

from app.api.models.appointment_model import AppointmentRead
from app.domain.core.paris_time import paris_today
from app.domain.user.models.user import User
from tests.services import appointment_addon_service, appointment_service, webhook_service


def _submit(db, world, form, **answers):
    jotform_service = Mock()
    jotform_service.resolve_submission.return_value = {
        "client_first_name": "Ada", "client_last_name": "Byron", "client_email": "ada@x.com",
        "appointment_date": "2027-03-01 11:00:00", "referral_source": "Instagram", **answers}
    created = webhook_service(db, jotform_service).process_submission(form.webhook_token, {})

    owner = User(id=world.owner.user_id, email="o@x.com", name="o", hashed_password="x")
    return appointment_service(db).get_single_appointment(world.business.id, created.id, owner)


def test_an_unknown_package_alias_is_saved_without_package_or_amounts(db_session, world):
    form = world.jotform_form(world.photographer)

    saved = _submit(db_session, world, form, package="No such package")

    assert saved.status == "needs_assignment"
    assert (saved.package_id, saved.package_price_id, saved.price_at_booking, saved.deposit_amount,
            saved.remaining_amount) == (None, None, None, None, None)
    assert (saved.client_first_name, saved.client_email, saved.referral_source) == ("Ada", "ada@x.com", "Instagram")
    AppointmentRead.model_validate(saved)


def test_a_form_with_no_assigned_member_keeps_the_package_and_amounts(db_session, world):
    package = world.package("Gold", price=300, deposit=60)
    form = world.jotform_form()

    saved = _submit(db_session, world, form, package="Gold")

    assert saved.status == "needs_assignment"
    assert saved.member_id is None
    assert saved.package_id == package.id and saved.package_price_id is not None
    assert (saved.price_at_booking, saved.deposit_amount, saved.remaining_amount) == (300, 60, 240)
    assert saved.commission_amount_at_booking is None and saved.commission_percent_at_booking is None


def test_a_missing_member_still_books_the_addons_without_commission(db_session, world):
    world.package("Gold", price=300, deposit=60)
    world.addon("Album", price=40)
    form = world.jotform_form()

    saved = _submit(db_session, world, form, package="Gold", add_ons=["Album"])

    assert saved.price_at_booking == 340 and saved.commission_amount_at_booking is None
    assert [line.price_total for line in saved.addons] == [40]


def test_a_package_with_no_price_is_saved_with_its_member(db_session, world):
    package = world.package("Gold")
    form = world.jotform_form(world.photographer)

    saved = _submit(db_session, world, form, package="Gold", add_ons=["Album"])

    assert saved.status == "needs_assignment"
    assert saved.member_id == world.photographer.id and saved.package_id == package.id
    assert saved.price_at_booking is None and saved.package_price_id is None
    assert [u.raw_label for u in saved.unresolved_addons] == ["Album"]


def test_an_unpriced_appointment_can_be_given_a_member_and_listed(db_session, world):
    saved = _submit(db_session, world, world.jotform_form(), package="No such package")
    owner = User(id=world.owner.user_id, email="o@x.com", name="o", hashed_password="x")
    service = appointment_service(db_session)

    update = Mock(member_id=world.photographer.id, client_first_name="Augusta", client_last_name=None,
                  client_email=None, client_phone=None, appointment_date=None, appointment_location=None,
                  appointment_duration=None, appointment_note=None, number_of_persons=None, privacy_opt_out=None,
                  booked_on=None)
    updated = service.update_single_appointment(world.business.id, saved.id, update, owner)

    assert updated.member_id == world.photographer.id and updated.client_first_name == "Augusta"
    assert updated.price_at_booking is None and updated.commission_amount_at_booking is None
    assert [a.id for a in service.get_appointments_by_business(world.business.id, owner)] == [saved.id]


def test_an_addon_cannot_be_added_to_an_unpriced_appointment(db_session, world):
    from app.domain.addon.errors.addon_errors import AppointmentNotPriced
    import pytest

    addon = world.addon("Album", price=40)
    saved = _submit(db_session, world, world.jotform_form(), package="No such package")
    owner = User(id=world.owner.user_id, email="o@x.com", name="o", hashed_password="x")

    with pytest.raises(AppointmentNotPriced):
        appointment_addon_service(db_session).add_addon(world.business.id, saved.id, addon.id, 1, owner)


def test_a_submission_is_booked_on_the_day_it_arrives(db_session, world):
    saved = _submit(db_session, world, world.jotform_form(), package="No such package")

    assert AppointmentRead.model_validate(saved).booked_on == paris_today()
