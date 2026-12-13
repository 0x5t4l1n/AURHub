from fastapi import APIRouter, Depends

from api.request_guard import require_write_access
from api.routes.native import require_native
from services.helper_settings import HelperSettings, load_settings, save_settings

router = APIRouter(prefix="/api/settings", tags=["settings"])


@router.get("/aur", dependencies=[Depends(require_native)])
async def get_aur_settings() -> HelperSettings:
    return await load_settings()


@router.put("/aur", dependencies=[Depends(require_write_access)])
async def set_aur_settings(settings: HelperSettings) -> HelperSettings:
    await save_settings(settings)
    return settings
