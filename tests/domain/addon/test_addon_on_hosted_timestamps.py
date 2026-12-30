"""Add-on prices are read back timezone-aware from the hosted database; booking must still work."""
from app.domain.user.models.user import User
from tests.services import appointment_addon_service


def test_an_addon_can_be_booked_when_dates_are_stored_with_a_timezone(hosted_timestamps, db_session, world):
    addon = world.addon("Album", price=40)
    world.addon_commission(world.photographer, addon, 15)
    appointment = world.booking()
    owner = User(id=world.owner.user_id, email="o@x.com", name="o", hashed_password="x")

    updated = appointment_addon_service(db_session).add_addon(world.business.id, appointment.id, addon.id, 1, owner)

    assert [(l.price_total, l.commission_total) for l in updated.addons] == [(40, 15)]
