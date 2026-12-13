from shutil import which
from typing import Literal

from pydantic import BaseModel

from database.db import db

Helper = Literal["auto", "yay", "paru"]


class HelperSettings(BaseModel):
    helper: Helper = "auto"
    check_aur: bool = True


async def load_settings() -> HelperSettings:
    stored = await db.get_setting("aur_helper_settings")
    return HelperSettings.model_validate_json(stored) if stored else HelperSettings()


async def save_settings(settings: HelperSettings):
    await db.set_setting("aur_helper_settings", settings.model_dump_json())


def resolve_helper(settings: HelperSettings) -> str | None:
    if settings.helper == "auto":
        return next((helper for helper in ("yay", "paru") if which(helper)), None)
    if not which(settings.helper):
        raise ValueError(f"The selected AUR helper ({settings.helper}) is not installed.")
    return settings.helper
