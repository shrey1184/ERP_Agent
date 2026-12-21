import json
from functools import lru_cache

from .config import settings


@lru_cache
def get_template() -> dict:
    with open(settings.template_path, encoding="utf-8") as f:
        return json.load(f)
