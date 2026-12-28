from typing import List, Optional

from dishka import FromDishka
from dishka.integrations.fastapi import DishkaRoute, DishkaSyncRoute
from fastapi import APIRouter, Depends

from app.api.models.Member.business_member_commissions import BusinessMemberCommissionsRead, \
    BusinessMemberCommissionsCreate, BusinessMemberCommissionsUpdate
from app.api.models.business_member_model import BusinessMemberInvite, BusinessMemberRead, BusinessMemberUpdate
from app.api.models.business_model import BusinessRead, BusinessCreate, BusinessUpdate
from app.api.models.package.package_category_model import PackageCategoryRead, PackageCategoryCreate, \
    PackageCategoryUpdate
from app.api.models.package.package_model import PackageRead, PackageCreate, PackageUpdate
from app.api.models.package.package_price_model import PackagePriceCreate, PackagePriceRead, PackagePriceUpdate
from app.domain.business.service.business_service import BusinessService
from app.domain.package.service.package_service import PackageService
from app.domain.user.models.user import User
from app.domain.user.service.user_service import oauth2_bearer

business_router = APIRouter(
    prefix="/business",
    route_class=DishkaSyncRoute,
    dependencies=[Depends(oauth2_bearer)]
)

@business_router.post("/", response_model=BusinessRead, status_code=201, tags=["business"])
def create_business(
        data: BusinessCreate,
        service: FromDishka[BusinessService],
        current_user: FromDishka[User]):
    """Create a new business"""
    return service.create(data=data, current_user=current_user)

@business_router.get("/me", response_model=List[BusinessRead], status_code=200, tags=["business"])
def get_all_my_businesses(
        service: FromDishka[BusinessService],
        current_user: FromDishka[User],
        is_active: Optional[bool] = None
):
    """Get all businesses the user is part of (owned or member)"""
    return service.get_for_user(current_user=current_user, is_active=is_active, business_id=None)

@business_router.put("/{business_id}", response_model=BusinessRead, status_code=200, tags=["business"])
def update_business(
        business_id: int,
        data: BusinessUpdate,
        service: FromDishka[BusinessService],
        current_user: FromDishka[User]):
    """Update a business (Owner or admin only)"""
    return service.update(business_id=business_id, data=data, current_user=current_user)

@business_router.delete("/{business_id}", status_code=200, tags=["business"])
def delete_business(
        business_id: int,
        service: FromDishka[BusinessService],
        current_user: FromDishka[User]
):
    """Delete a business (owner only)"""
    service.delete(business_id=business_id, current_user=current_user)
    return None

@business_router.get("/{business_id}/members", response_model= List[BusinessMemberRead], status_code=200, tags=["business - members"])
def get_business_member_for_business(
        business_id: int,
        service: FromDishka[BusinessService],
        current_user: FromDishka[User]
):
    """Get all members of a business"""
    return service.get_members(business_id=business_id, current_user=current_user)

@business_router.post("/{business_id}/invite", response_model=BusinessMemberRead, status_code=201, tags=["business - members"])
def invite_user_to_join_business(
        business_id: int,
        invite_data: BusinessMemberInvite,
        service: FromDishka[BusinessService],
        current_user: FromDishka[User]
):
    """Invite a user to join the business"""
    print('Receive invite member')
    return service.invite_member(business_id=business_id, invite_data=invite_data, current_user=current_user)


@business_router.patch("/{business_id}/members/{member_id}", response_model=BusinessMemberRead, status_code=200, tags=["business - members"])
def update_business_member_role_or_status(
        business_id: int,
        member_id: int,
        member_data: BusinessMemberUpdate,
        service: FromDishka[BusinessService],
        current_user: FromDishka[User]
):
    """Update a member's role or active status"""
    return service.update_member(data=member_data, member_id=member_id, business_id=business_id, current_user=current_user)

@business_router.delete("/{business_id}/members/{member_id}", status_code=204, tags=["business - members"])
def remove_a_member_from_business(
        business_id: int,
        member_id: int,
        service: FromDishka[BusinessService],
        current_user: FromDishka[User]
):
    """Remove a member from the business"""
    service.delete_member(business_id=business_id, member_id=member_id, current_user=current_user)
    return None



##Package
@business_router.post("/packages", response_model=PackageRead, status_code=201, tags=["business - package"])
def create_package(
        package: PackageCreate,
        service: FromDishka[PackageService],
        current_user: FromDishka[User]
):
    """Create a new package for business, owner and admin only"""
    return service.create(data=package, current_user=current_user)

@business_router.get("/{business_id}/packages", response_model=List[PackageRead], status_code=200, tags=["business - package"])
def get_packages_for_business(
        business_id: int,
        service: FromDishka[PackageService],
        current_user: FromDishka[User],
):
    """Get the list of all packages for business"""
    return service.list(business_id=business_id, current_user=current_user)

@business_router.get("/packages/{package_id}", response_model=PackageRead, status_code=200, tags=["business - package"])
def get_package(
        package_id: int,
        service: FromDishka[PackageService],
        current_user: FromDishka[User],
):
    """Get a package for business, for business_member_ only"""
    return service.get(package_id=package_id, current_user=current_user)

@business_router.put("/packages/{package_id}", response_model=PackageRead, tags=["business - package"])
def update_package(
        package_id: int,
        package: PackageUpdate,
        service: FromDishka[PackageService],
        current_user: FromDishka[User],
):
    """Update a package for business, for admin and owner only"""
    package.id = package_id
    return service.update(data=package, current_user=current_user)

@business_router.delete("/packages/{package_id}", status_code=200, tags=["business - package"])
def delete_package(
        package_id: int,
        service: FromDishka[PackageService],
        current_user: FromDishka[User]
):
    """Delete a package for business, for admin and owner only"""
    return service.delete(package_id=package_id, current_user=current_user)


##package price route
@business_router.post("/packages/prices", status_code=201, response_model=PackagePriceRead, tags=["business - package - price"])
def create_price(
        price: PackagePriceCreate,
        service: FromDishka[PackageService],
        current_user: FromDishka[User]
       ):
    """Create a new package for business and package, owner and admin only"""
    return service.create_price(data=price, current_user=current_user)



@business_router.put("/packages/prices/{price_id}", status_code=200, response_model=PackagePriceRead, tags=["business - package - price"])
def correct_price(
        price_id: int,
        data: PackagePriceUpdate,
        service: FromDishka[PackageService],
        current_user: FromDishka[User]
):
    """Fix a package price in place instead of adding a new dated one, owner and admin only. 409 if another version has that date."""
    return service.correct_price(price_id=price_id, current_user=current_user, **data.model_dump())


@business_router.delete("/packages/prices/{price_id}", status_code=204, tags=["business - package - price"])
def delete_price(
        price_id: int,
        service: FromDishka[PackageService],
        current_user: FromDishka[User]
):
    """Delete a package price no appointment uses, owner and admin only. 409 if an appointment is booked on it."""
    service.delete_price(price_id=price_id, current_user=current_user)


@business_router.get("/packages/{package_id}/prices", status_code=200, response_model=List[PackagePriceRead], tags=["business - package - price"])
def get_prices_history(
        package_id:int,
        service: FromDishka[PackageService],
        current_user: FromDishka[User]):
    """Get the history of package prices for business, owner and admin only"""
    return service.get_price(package_id=package_id, current_user=current_user, is_current=False)

@business_router.get("/packages/{package_id}/prices/current", response_model=PackagePriceRead, status_code=200, tags=["business - package - price"])
def get_current_price_of_package(
        package_id:int,
        service: FromDishka[PackageService],
        current_user: FromDishka[User]):
    """Get the current price of package, owner and admin only"""
    return service.get_price(package_id=package_id, current_user=current_user, is_current=True)

@business_router.get("/{business_id}/packages/prices/current", status_code=200,response_model=List[PackagePriceRead] , tags=["business - package - price"])
def get_current_price_of_business(
        business_id: int,
        service: FromDishka[PackageService],
        current_user: FromDishka[User]
):
    """Get the current price of business, owner and admin only"""
    return service.get_price_for_business(business_id=business_id, current_user=current_user, is_current=True)

##Category
@business_router.post("/categories", status_code=201, response_model=PackageCategoryRead, tags=["business - package - category"])
def create_package_category(
        package_category: PackageCategoryCreate,
        service: FromDishka[PackageService],
        current_user: FromDishka[User]):
    """Create a new package category for business owner and admin"""
    return service.create_category(data=package_category, current_user=current_user)

@business_router.get("/{business_id}/categories",response_model=List[PackageCategoryRead], status_code=200, tags=["business - package - category"])
def get_package_categories_for_business(
        business_id: int,
        service: FromDishka[PackageService],
        current_user: FromDishka[User]
):
    """Get the list of all package categories for business"""
    return service.get_category(business_id=business_id, category_id=None, current_user=current_user)

@business_router.patch("/categories", status_code=200, response_model=PackageCategoryRead, tags=["business - package - category"])
def update_package_category(
        data : PackageCategoryUpdate,
        service: FromDishka[PackageService],
        current_user: FromDishka[User]
):
    """Update a package category for business owner and admin"""
    return service.update_category(data=data, current_user=current_user)

@business_router.delete("/categories/{category_id}", status_code=204, tags=["business - package - category"])
def delete_package_category(
        category_id: int,
        service: FromDishka[PackageService],
        current_user: FromDishka[User]):
    """Delete a package category for business, owner and admin only"""
    return service.delete_category(category_id=category_id, current_user=current_user)


## BusinessMemberForm
'''
@business_router.post("/members/forms", status_code=201, response_model=BusinessMemberFormRead, tags=["business - member - form"])
def create_business_member_form(
        member: BusinessMemberFormCreate,
        service: FromDishka[PackageService],
        current_user: FromDishka[User]):
    """Create a new business member form for business, owner and admin only"""
    return service.create_member_form(data=member, current_user= current_user)

@business_router.get("/{business_id}/members/{member_id}/forms", status_code=200, response_model=List[BusinessMemberFormRead], tags=["business - member - form"])
def get_business_member_forms(business_id:int,
                              member_id:int,
                              service: FromDishka[PackageService],
                              current_user: FromDishka[User]):
    """Get the business member forms for business, owner and admin only"""
    return service.get_member_form(business_id=business_id, member_id=member_id, current_user=current_user)

@business_router.get("/{business_id}/members/forms", status_code=200, response_model=List[BusinessMemberFormRead], tags=["business - member - form"])
def get_all_members_forms(
        business_id: int,
        service: FromDishka[PackageService],
        current_user: FromDishka[User]
):
    """Get the business member forms for business, owner and admin only"""
    return service.get_member_form_for_business(business_id=business_id, current_user=current_user)



@business_router.patch("/members/forms", status_code=200, response_model=BusinessMemberFormRead, tags=["business - member - form"])
def update_business_member_form(
                                form: BusinessMemberFormUpdate,
                                service: FromDishka[PackageService],
                                current_user: FromDishka[User]):
    """Update a business member form for business, owner and admin only"""
    return service.update_member_form( data=form, current_user=current_user)

@business_router.delete("/members/forms/{form_id}", status_code=204, tags=["business - member - form"])
def delete_business_member_form(
                                form_id:int,
                                service: FromDishka[PackageService],
                                current_user: FromDishka[User]):
    """Delete a business member form for business, owner and admin only"""
    return service.delete_member_form( form_id=form_id, current_user=current_user)
'''
#member commission route

@business_router.post("/members/commissions", response_model=BusinessMemberCommissionsRead, status_code=201, tags=["business - member - commission"])
def create_member_commission(
        commissions:BusinessMemberCommissionsCreate,
        service: FromDishka[PackageService],
        current_user: FromDishka[User]
):
    """Create a new member commission for business, owner and admin only"""
    return service.create_member_commission(data=commissions, current_user=current_user)

@business_router.get("/members/{member_id}/{package_id}/commissions", response_model=BusinessMemberCommissionsRead, status_code=200, tags=["business - member - commission"])
def get_member_current_commission_on_package(
        member_id:int,
        package_id:int,
        service: FromDishka[PackageService],
        current_user: FromDishka[User]
):
    """Get the current commission for package, owner and admin only"""
    return service.get_member_commission(
        member_id=member_id,
        package_id=package_id,
        current_user=current_user)

@business_router.get("/{business_id}/commissions", response_model=List[BusinessMemberCommissionsRead], tags=["business - member - commission"])
def get_business_commissions(
        business_id: int,
        service: FromDishka[PackageService],
        current_user: FromDishka[User]
):
    """Get the list of all commissions for business, owner and admin only"""
    result = service.get_business_commission(business_id=business_id, current_user=current_user)
    print(result)
    return result

@business_router.patch("/members/commissions", response_model=BusinessMemberCommissionsRead, status_code=200, tags=["business - member - commission"])
def update_member_commission(
        data: BusinessMemberCommissionsUpdate,
        service: FromDishka[PackageService],
        current_user: FromDishka[User]
):
    """Update a member commission for business, owner and admin only"""
    return service.update_member_commission(data=data, current_user=current_user)

@business_router.delete("/members/commissions/{commission_id}", status_code=204, tags=["business - member - commission"])
def delete_member_commission(
        commission_id: int,
        service: FromDishka[PackageService],
        current_user: FromDishka[User]
):
    """Delete a member commission version, owner and admin only. Appointments keep their amounts."""
    service.delete_member_commission(commission_id=commission_id, current_user=current_user)
