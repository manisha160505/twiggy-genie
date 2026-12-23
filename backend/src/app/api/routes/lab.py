from fastapi import APIRouter

from app.api.dependencies import CurrentUser, throttle
from app.services import attack_lab

router = APIRouter(prefix="/attack-lab", tags=["attack lab"])


@router.get("")
async def scenarios() -> list[dict]:
    return [{"id": k, "title": s.title, "attack": s.attack} for k, s in attack_lab.SCENARIOS.items()]


@router.post("/{scenario_id}/run")
async def run(user: CurrentUser, scenario_id: str) -> attack_lab.LabResult:
    throttle(f"lab:{user['_id']}", 40, 60)
    return await attack_lab.run(scenario_id)
