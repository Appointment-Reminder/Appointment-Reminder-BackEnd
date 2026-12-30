"""A small business saved in the real test database, for tests that go through the SQLModel adapters."""
from datetime import datetime

from sqlmodel import select

from app.adapters.sql_model_adapter.addon.models.addon import Addon
from app.adapters.sql_model_adapter.addon.models.addon_commission import AddonCommission
from app.adapters.sql_model_adapter.addon.models.addon_price import AddonPrice
from app.adapters.sql_model_adapter.appointment.models.appointment import Appointment
from app.adapters.sql_model_adapter.business.models.business import Business
from app.adapters.sql_model_adapter.business.models.business_member import BusinessMember
from app.adapters.sql_model_adapter.business.models.member_commission import MemberCommission
from app.adapters.sql_model_adapter.jotform.models.jotform import (
    JotformCredential, JotformForm, JotformFormAssignment)
from app.adapters.sql_model_adapter.package.models.package import Package
from app.adapters.sql_model_adapter.package.models.package_category import PackageCategory
from app.adapters.sql_model_adapter.package.models.package_price import PackagePrice
from app.adapters.sql_model_adapter.user.models.user import User

LONG_AGO = datetime(2026, 1, 1)


class World:
    def __init__(self, db):
        self.db = db
        owner_user = self._user("Olivia Owner")
        self.business = self.save(Business(name="Studio", owner_id=owner_user.id))
        self.category = self.save(PackageCategory(business_id=self.business.id, name="Sessions"))
        self.owner = self._join(owner_user, "owner")
        self.photographer = self.member("Paula Photo")

    def save(self, row):
        self.db.add(row)
        self.db.commit()
        self.db.refresh(row)
        return row

    def _user(self, name):
        return self.save(User(email=f"{name.replace(' ', '.').lower()}@x.com", name=name, hashed_password="x"))

    def _join(self, user, role):
        return self.save(BusinessMember(business_id=self.business.id, user_id=user.id, role=role))

    def member(self, name, role="photographer"):
        return self._join(self._user(name), role)

    def package(self, alias, price=None, deposit=50, duration=60, since=LONG_AGO, category=None):
        package = self.save(Package(
            business_id=self.business.id, category_id=(category or self.category).id, name=alias, description="",
            is_active=True, package_duration=duration, jotform_alias=alias))
        if price is not None:
            self.package_price(package, price, deposit, since)
        return package

    def package_price(self, package, price, deposit=50, since=LONG_AGO):
        return self.save(PackagePrice(
            package_id=package.id, total_price=price, deposit_amount=deposit, remaining_amount=price - deposit,
            effective_from=since))

    def commission(self, member, package, amount, percent=False, since=LONG_AGO):
        return self.save(MemberCommission(
            business_member_id=member.id, package_id=package.id, commission_amount=amount,
            commission_isPercentage=percent, effective_from=since))

    def addon(self, alias, price=None, since=LONG_AGO, **values):
        addon = self.save(Addon(business_id=self.business.id, name=alias, jotform_alias=alias, **values))
        if price is not None:
            self.addon_price(addon, price, since)
        return addon

    def addon_price(self, addon, price, since=LONG_AGO):
        return self.save(AddonPrice(addon_id=addon.id, price=price, effective_from=since))

    def addon_commission(self, member, addon, amount, percent=False, since=LONG_AGO):
        return self.save(AddonCommission(
            business_member_id=member.id, addon_id=addon.id, commission_amount=amount,
            commission_isPercentage=percent, effective_from=since))

    def appointment(self, **values):
        defaults = dict(
            business_id=self.business.id, member_id=self.photographer.id, form_id=None, package_id=None,
            package_price_id=None, client_first_name="Ada", client_last_name="Byron", price_at_booking=None,
            deposit_amount=None, remaining_amount=None, appointment_date=datetime(2026, 6, 1, 10),
            appointment_location=None, appointment_duration=None, appointment_note=None, privacy_opt_out=None,
            status="pending")
        defaults.update(values)
        return self.save(Appointment(**defaults))

    def booking(self, package=None, **values):
        """An appointment priced from its package's first price version."""
        package = package or self.package("Booked", price=200)
        price = self.db.exec(select(PackagePrice).where(PackagePrice.package_id == package.id)
                             .order_by(PackagePrice.effective_from)).first()
        defaults = dict(package_id=package.id, package_price_id=price.id, price_at_booking=price.total_price,
                        deposit_amount=price.deposit_amount, remaining_amount=price.remaining_amount,
                        appointment_duration=package.package_duration)
        defaults.update(values)
        return self.appointment(**defaults)

    def jotform_form(self, *assigned):
        """A booking form; `assigned` are the members who take its bookings in this category."""
        credential = self.save(JotformCredential(business_id=self.business.id, label="main", api_key="key"))
        form = self.save(JotformForm(credential_id=credential.id, form_id="ext-1", name="Booking", field_mapping=[]))
        for member in assigned:
            self.save(JotformFormAssignment(form_id=form.id, business_member_id=member.id,
                                            category_id=self.category.id))
        return form
