"""System endpoints: health aggregate, hardware, capabilities and registries."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from ...api.deps import db_session, policy
from ...context import get_registries, get_settings
from ...services.models.client import ModelGatewayClient
from ...services.security.policy import Action, PolicyEnforcer
from ...services.system.hardware import as_dict
from ...worker import worker_health

router = APIRouter(tags=["system"], prefix="/system")


@router.get("/health")
def system_health(request: Request, session: Session = Depends(db_session)) -> dict[str, object]:
    from .health import health

    return health(request, session)


@router.get("/hardware")
def hardware(request: Request) -> dict[str, object]:
    profile = request.app.state.hardware
    return {
        "profile": as_dict(profile),
        "note": "Collected at startup. Values that cannot be detected are reported as null.",
    }


@router.get("/capabilities")
def capabilities(
    session: Session = Depends(db_session),
    enforcer: PolicyEnforcer = Depends(policy),
) -> dict[str, object]:
    enforcer.enforce(Action.SETTINGS_READ)
    registries = get_registries()
    gateway = ModelGatewayClient(get_settings()).status()
    worker = worker_health(session)
    return {
        "build": {"phase": "11", "version": get_settings().app_version},
        "runtime": {
            "database": "available",
            "worker": worker["status"],
            "model_gateway": gateway.status,
            "inference": "available" if gateway.status == "ok" else "unavailable",
        },
        "features": [
            {
                "id": feature.id,
                "label": feature.label,
                "phase": feature.phase,
                "status": feature.status,
                "description": feature.description,
            }
            for feature in registries.features.values()
        ],
    }


@router.get("/registries")
def registries(enforcer: PolicyEnforcer = Depends(policy)) -> dict[str, object]:
    enforcer.enforce(Action.SETTINGS_READ)
    loaded = get_registries()
    return {
        "routes": [
            {
                "id": route.id,
                "path": route.path,
                "label": route.label,
                "phase": route.phase,
                "status": route.status,
                "description": route.description,
            }
            for route in loaded.routes.values()
        ],
        "actions": [
            {
                "id": action.id,
                "label": action.label,
                "effect_class": action.effect_class,
                "requires_confirmation": action.requires_confirmation,
                "phase": action.phase,
                "status": action.status,
                "description": action.description,
            }
            for action in loaded.actions.values()
        ],
        "features": [
            {
                "id": feature.id,
                "label": feature.label,
                "phase": feature.phase,
                "status": feature.status,
                "description": feature.description,
            }
            for feature in loaded.features.values()
        ],
    }
