from datetime import UTC, datetime

from fastapi import APIRouter

from app.config import get_config
from app.integrations.garmin import GarminClient
from app.integrations.garmin.errors import GarminError

router = APIRouter(prefix="/garmin", tags=["garmin"])


@router.get("/status")
def status():
    """Vérifie la clé et le token Garmin. N'expose jamais la clé ni le token."""
    cfg = get_config()
    key = cfg.garmin_key
    if key is None:
        return {"configured": False, "authenticated": False, "detail": "GARMIN_PERSONAL_API_KEY absente."}
    try:
        with GarminClient(key, cfg.garmin_api_base_url) as client:
            client.get_user_profile_settings()  # appel léger : prouve que token et hôte de données sont bons
            exp = client.token_expires_at
    except GarminError as e:
        return {"configured": True, "authenticated": False, "detail": str(e)}
    return {
        "configured": True,
        "authenticated": True,
        "token_expires_at": datetime.fromtimestamp(exp, UTC).isoformat() if exp else None,
    }
