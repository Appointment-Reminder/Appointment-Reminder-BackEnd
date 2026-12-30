from datetime import datetime

from app.adapters.sql_model_adapter.business.adapters.sql_model_business_member_repository_adapter import \
    SQLModelBusinessMemberRepositoryAdapter
from app.adapters.sql_model_adapter.business.models.business import Business
from app.adapters.sql_model_adapter.business.models.business_member import BusinessMember
from app.adapters.sql_model_adapter.business.models.member_commission import MemberCommission
from app.adapters.sql_model_adapter.package.models.package import Package
from app.adapters.sql_model_adapter.package.models.package_category import PackageCategory
from app.adapters.sql_model_adapter.user.models.user import User


def _add(session, row):
    session.add(row)
    session.flush()
    return row


def _business(session, name):
    user = _add(session, User(email=f"{name}@x.fr", hashed_password="x", name=name))
    business = _add(session, Business(name=name, owner_id=user.id))
    category = _add(session, PackageCategory(business_id=business.id, name="c"))
    package = _add(session, Package(business_id=business.id, category_id=category.id, name="p", description="d",
                                   is_active=True, jotform_alias="p"))
    return user, business, package


def _version(session, member, package, year):
    return _add(session, MemberCommission(business_member_id=member.id, package_id=package.id, commission_amount=1,
                                          commission_isPercentage=False, effective_from=datetime(year, 1, 1))).id


def test_every_version_of_the_active_members_newest_first(db_session):
    user, business, package = _business(db_session, "one")
    other_user, other_business, other_package = _business(db_session, "two")
    active = _add(db_session, BusinessMember(business_id=business.id, user_id=user.id, role="owner"))
    inactive = _add(db_session, BusinessMember(business_id=business.id, user_id=other_user.id, role="photographer",
                                               is_active=False))
    outsider = _add(db_session, BusinessMember(business_id=other_business.id, user_id=other_user.id, role="owner"))
    past = _version(db_session, active, package, 2020)
    future = _version(db_session, active, package, 2090)
    current = _version(db_session, active, package, 2025)
    _version(db_session, inactive, package, 2024)
    _version(db_session, outsider, other_package, 2024)

    result = SQLModelBusinessMemberRepositoryAdapter(db_session).get_business_commissions(business.id)

    assert [c.id for c in result] == [future, current, past]
