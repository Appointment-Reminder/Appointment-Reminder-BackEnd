from dataclasses import replace
from datetime import datetime
from typing import List, Optional

from app.domain.business.errors.business_errors import BusinessError
from app.domain.business.guard.business_guard import BusinessGuard
from app.domain.business.models.member_commission import MemberCommission, is_valid_commission
from app.domain.business.port.business_member_repository_port import BusinessMemberRepositoryPort
from app.domain.core.errors.errors import CommissionDateTaken, CommissionNotFound
from app.domain.core.paris_time import paris_wall_clock
from app.domain.package.errors.package_errors import PackageError, PackagePriceDateTaken, PackagePriceInUse
from app.domain.package.models.package_category_model import PackageCategory
from app.domain.package.models.package_price import PackagePrice
from app.domain.package.port.package_price_repository_port import PackagePriceRepositoryPort
from app.domain.package.port.package_repository_port import PackageRepositoryPort
from app.domain.package.guard.package_guard import PackageGuard

#DATA
from app.domain.package.models.package import Package
from app.domain.user.models.user import User


class PackageService:
    def __init__(
        self,
        package_repo: PackageRepositoryPort,
        price_repo: PackagePriceRepositoryPort,
        member_repo: BusinessMemberRepositoryPort,
        business_guard: BusinessGuard,
        packages_guard: PackageGuard
    ):
        self.package_repo = package_repo
        self.price_repo = price_repo
        self.member_repo = member_repo
        self.business_guard = business_guard
        self.packages_guard = packages_guard

    def create(self,  data: Package, current_user: User) -> Package:
        self.business_guard.ensure_exists(business_id=data.business_id)
        self.business_guard.ensure_admin_or_owner(data.business_id, current_user.id)
        self.packages_guard.ensure_category_exist(package_category_id=data.category_id)

        package = Package(
            business_id=data.business_id,
            category_id=data.category_id,
            name=data.name,
            description = data.description,
            is_active = True,
            jotform_alias = "None"
        )
        return self.package_repo.create_package(package=package)


    def list(self, business_id: int, current_user: User) -> List[Package]:
        self.business_guard.ensure_exists(business_id=business_id)
        self.business_guard.ensure_admin_or_owner(business_id, current_user.id)
        self.business_guard.ensure_exists(business_id)

        return self.package_repo.get_packages_by_business_id(business_id)

    def get(self, package_id: int, current_user: User) -> Package:
        package = self.packages_guard.ensure_package_exist(package_id)
        self.business_guard.ensure_admin_or_owner(package.business_id, current_user.id)
        return package

    def get_by_alias(self, business_id: int, category_id: int, alias_raw_value:str) -> List[Package]:
        self.packages_guard.ensure_category_exist(category_id)

        return self.package_repo.find_package_by_alias(business_id, category_id, alias_raw_value)

    def update(self, data: Package, current_user: User) -> Package:
        print("Update package")
        package = self.packages_guard.ensure_package_exist(data.id)
        self.business_guard.ensure_admin_or_owner(package.business_id, current_user.id)


        normalized = Package(
            id=data.id,
            business_id=package.business_id,
            category_id=package.category_id,
            name=data.name,
            description=data.description,
            is_active=package.is_active,
            jotform_alias=data.jotform_alias.strip().replace("\u00a0",
                                                             " ") if data.jotform_alias else data.jotform_alias,
        )
        return self.package_repo.update_package(normalized)

    def delete(self, package_id: int, current_user: User) -> Package:
        package = self.packages_guard.ensure_package_exist(package_id)
        self.business_guard.ensure_admin_or_owner(business_id=package.business_id, user_id=current_user.id)

        self.package_repo.delete_package(package_id)
    ##CATEGORY
    def create_category(self, data: PackageCategory, current_user: User) -> PackageCategory:
        print(f"Create oacjage category {data.business_id} {data.name}")
        self.business_guard.ensure_exists(business_id=data.business_id)
        self.business_guard.ensure_admin_or_owner(data.business_id, current_user.id)

        category = PackageCategory(
            name=data.name,
            business_id=data.business_id,
        )
        return self.package_repo.create_package_category(category)

    def get_category(self, business_id: int, category_id: Optional[int], current_user: User) -> List[PackageCategory]:
        self.business_guard.ensure_admin_or_owner(business_id, current_user.id)

        if category_id is not None:
            return self.package_repo.get_category_by_id(category_id)
        return self.package_repo.get_categories_by_business(business_id)

    def update_category(self, data: PackageCategory, current_user: User) -> PackageCategory:
        category = self.packages_guard.ensure_category_exist(package_category_id=data.id)
        self.business_guard.ensure_exists(business_id=category.business_id)
        self.business_guard.ensure_admin_or_owner(category.business_id, current_user.id)
        return self.package_repo.update_package_category(data)

    def delete_category(self, category_id: int, current_user: User) -> bool:
        category = self.packages_guard.ensure_category_exist(category_id)
        self.business_guard.ensure_admin_or_owner(category.business_id, current_user.id)

        return self.package_repo.delete_package_category(category_id)

    #PRICE
    def create_price(self, data: PackagePrice, current_user: User) -> PackagePrice:
        package = self.packages_guard.ensure_package_exist(data.package_id)
        self.business_guard.ensure_admin_or_owner(package.business_id, current_user.id)

        packagePrice = PackagePrice(
            package_id=data.package_id,
            total_price=data.total_price,
            deposit_amount=data.deposit_amount,
            remaining_amount=data.remaining_amount,
            effective_from=data.effective_from,
        )
        return self.price_repo.create(package_price=packagePrice)

    def correct_price(self, price_id: int, total_price: int, deposit_amount: int, remaining_amount: int,
                      effective_from: datetime, current_user: User) -> PackagePrice:
        """Fix a price version in place (Price Correction). Appointments booked on it follow the fix."""
        stored = self.packages_guard.ensure_package_price_exist(price_id)
        package = self.packages_guard.ensure_package_exist(stored.package_id)
        self.business_guard.ensure_admin_or_owner(package.business_id, current_user.id)

        if min(total_price, deposit_amount, remaining_amount) < 0 or deposit_amount + remaining_amount != total_price:
            raise PackageError()
        if any(p.id != price_id and p.effective_from == effective_from
               for p in self.price_repo.get_price_history(stored.package_id)):
            raise PackagePriceDateTaken()

        corrected = replace(stored, total_price=total_price, deposit_amount=deposit_amount,
                            remaining_amount=remaining_amount, effective_from=effective_from)
        return self.price_repo.update(corrected, price_id)

    def delete_price(self, price_id: int, current_user: User) -> bool:
        package_price = self.packages_guard.ensure_package_price_exist(price_id)
        package = self.packages_guard.ensure_package_exist(package_price.package_id)
        self.business_guard.ensure_exists(package.business_id)
        self.business_guard.ensure_admin_or_owner(package.business_id, current_user.id)
        if self.price_repo.is_used_by_appointment(price_id):
            raise PackagePriceInUse()

        self.price_repo.delete(price_id)
        return True

    def get_price(self, package_id:int, current_user: User, is_current: Optional[bool]) -> List[PackagePrice]:
        package = self.packages_guard.ensure_package_exist(package_id)
        business = self.business_guard.ensure_admin_or_owner(package.business_id, current_user.id)

        if is_current is not None and is_current:
            return self.price_repo.get_current_price(package_id)

        return self.price_repo.get_price_history(package_id=package_id)

    def get_price_for_business(self, business_id:int, current_user: User, is_current: Optional[bool]) -> List[PackagePrice]:
        business = self.business_guard.ensure_admin_or_owner(business_id, current_user.id)
        packages = self.list(business_id, current_user=current_user)

        prices = []
        for package in packages:
            price = self.get_price(package.id, current_user=current_user, is_current=is_current)
            if price is not None:
                prices.append(price)

        return prices

    def create_member_commission(self, data: MemberCommission, current_user: User) -> MemberCommission:
        package = self.packages_guard.ensure_package_exist(data.package_id)
        self.business_guard.ensure_exists(business_id=package.business_id)
        member = self.business_guard.ensure_member_exist(member_id=data.business_member_id)
        self.business_guard.ensure_admin_or_owner(business_id=package.business_id, user_id=current_user.id)
        self.business_guard.ensure_is_a_member(business_id=package.business_id, user_id= member.user_id)
        self._ensure_commission_valid(data.commission_amount, data.commission_isPercentage)

        effective_from = paris_wall_clock(data.effective_from)
        history = self.member_repo.get_commission_history(member_id=data.business_member_id, package_id=package.id)
        if any(version.effective_from == effective_from for version in history):
            raise CommissionDateTaken("A commission of this member on this package already starts on that date")

        commission = MemberCommission(
            business_member_id=data.business_member_id,
            package_id=package.id,
            commission_amount = data.commission_amount,
            commission_isPercentage = data.commission_isPercentage,
            effective_from=effective_from,
        )
        return self.member_repo.set_commission(commission)

    def get_member_commission(self, member_id: int, package_id: int, current_user: User) -> MemberCommission:
        """The version in effect now."""
        package = self.packages_guard.ensure_package_exist(package_id)
        self.business_guard.ensure_admin_or_owner(business_id=package.business_id, user_id=current_user.id)
        member = self.business_guard.ensure_member_exist(member_id=member_id)
        if member.business_id != package.business_id:
            raise BusinessError()

        commission = self.member_repo.get_commission_at_date(member_id, package_id, datetime.now())
        if commission is None:
            raise CommissionNotFound("No commission is in effect for this member on this package")
        return commission

    def get_business_commission(self, business_id: int, current_user: User) -> List[MemberCommission]:
        self.business_guard.ensure_exists(business_id=business_id)
        self.business_guard.ensure_admin_or_owner(business_id=business_id, user_id=current_user.id)

        return self.member_repo.get_business_commissions(business_id=business_id)

    def update_member_commission(self, data: MemberCommission, current_user: User) -> MemberCommission:
        """Fix the amount and kind of a version in place (Commission Correction). Appointments keep their amounts."""
        commission = self.business_guard.ensure_commission_Exist(data.id)
        member = self.business_guard.ensure_member_exist(member_id=commission.business_member_id)
        self.business_guard.ensure_exists(business_id=member.business_id)
        self.business_guard.ensure_admin_or_owner(business_id=member.business_id, user_id=current_user.id)
        self._ensure_commission_valid(data.commission_amount, data.commission_isPercentage)

        return self.member_repo.update_commission(replace(
            commission, commission_amount=data.commission_amount,
            commission_isPercentage=data.commission_isPercentage))

    def delete_member_commission(self, commission_id: int, current_user: User) -> None:
        """Delete a version. Appointments keep their amounts."""
        commission = self.member_repo.get_commission_by_id(commission_id)
        if commission is None:
            raise CommissionNotFound(f"Member commission {commission_id} does not exist")
        # the Package gives the business: the member may since have been deactivated
        package = self.packages_guard.ensure_package_exist(commission.package_id)
        self.business_guard.ensure_admin_or_owner(business_id=package.business_id, user_id=current_user.id)
        self.member_repo.delete_commission(commission_id)

    @staticmethod
    def _ensure_commission_valid(amount: int, is_percentage: bool) -> None:
        if not is_valid_commission(amount, is_percentage):
            raise PackageError("A commission cannot be negative, and a percentage cannot exceed 100")
