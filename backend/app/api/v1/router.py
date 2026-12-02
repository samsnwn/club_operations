"""Complete list of everything served under `/api/v1/`."""

from fastapi import APIRouter

from app.api.v1 import events, health, invoices
from app.auth import routes as auth
from app.auth import user_routes

api_v1_router = APIRouter()
api_v1_router.include_router(health.router)
api_v1_router.include_router(auth.router)
api_v1_router.include_router(user_routes.router)
api_v1_router.include_router(events.router)
# Every invoice route requires the `invoices.review` permission and forwards
# the signed-in reviewer's identity to the invoice service.
api_v1_router.include_router(invoices.router)
