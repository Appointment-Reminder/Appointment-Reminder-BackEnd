from fastapi import FastAPI, Request
from sqlalchemy.orm import configure_mappers
from starlette.responses import JSONResponse

from app.domain.business.errors.business_errors import BusinessError
from app.domain.core.errors.errors import ConflictError, DomainError, NotFoundError
from app.domain.package.errors.package_errors import PackagePriceConflict
from app.domain.user.errors.user_errors import UserError


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(DomainError)
    async def handle_service_error(
            request: Request,
            exc: DomainError):
        return JSONResponse(
            status_code=400,
            content={"detail": str(exc)},
        )

    @app.exception_handler(NotFoundError)
    async def handle_not_found(
            request: Request,
            exc: NotFoundError):
        return JSONResponse(
            status_code=404,
            content={"detail": str(exc)},
        )

    @app.exception_handler(ConflictError)
    async def handle_conflict(
            request: Request,
            exc: ConflictError):
        return JSONResponse(
            status_code=409,
            content={"detail": str(exc)},
        )

    @app.exception_handler(PackagePriceConflict)
    async def handle_package_price_conflict(
            request: Request,
            exc: PackagePriceConflict):
        return JSONResponse(
            status_code=409,
            content={"detail": str(exc) or exc.__class__.__name__},
        )

    @app.exception_handler(UserError)
    async def handle_user_not_found(
            request: Request,
            exc: UserError,
    ):
        return JSONResponse(
            status_code=404,
            content={"detail": str(exc)},
        )

    @app.exception_handler(BusinessError)
    async def handle_invalid_business_authorization(
            request: Request,
            exc: BusinessError,
    ):
        return JSONResponse(
            status_code=400,
            content={"detail": str(exc)},
        )


    @app.exception_handler(UserError)
    async def handle_user_already_member_of_business(
            request: Request,
            exc: UserError,
    ):
        return JSONResponse(
            status_code=400,
            content={"detail": str(exc)},
        )




