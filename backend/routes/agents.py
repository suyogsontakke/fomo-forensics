from __future__ import annotations

from fastapi import APIRouter, Depends

from ..deps import conn_dep, current_user, penv_dep
from ..errors import not_found
from ..passports import AGENT_ORDER, AGENTS, registry
from ..schemas import VerifyIn, VerifyOut

router = APIRouter(prefix="/agents", tags=["agents"])


@router.get("")
def list_agents(user=Depends(current_user), conn=Depends(conn_dep), penv=Depends(penv_dep)):
    out = []
    for a in AGENT_ORDER:
        p = registry.agent_passport(conn, penv, a)
        out.append({"agent_id": a, "name": AGENTS[a]["name"], "role": AGENTS[a]["role"],
                    "passport_id": AGENTS[a]["passport_id"], "capabilities": AGENTS[a]["capabilities"],
                    "responsibility": AGENTS[a]["responsibility"],
                    "revision": p and p["revision"], "status": p and p["status"], "expires_at": p and p["expires_at"],
                    "eligibility": p and p["eligibility"]})
    return out


@router.get("/{agent_id}/passport")
def agent_passport(agent_id: str, user=Depends(current_user), conn=Depends(conn_dep), penv=Depends(penv_dep)):
    if agent_id not in AGENTS:
        raise not_found("Agent")
    p = registry.agent_passport(conn, penv, agent_id)
    if p is None:
        raise not_found("Passport")
    return {"agent_id": agent_id, "name": AGENTS[agent_id]["name"], "role": AGENTS[agent_id]["role"],
            "responsibility": AGENTS[agent_id]["responsibility"], **p}


@router.post("/passports/verify", response_model=VerifyOut)
def verify(body: VerifyIn, user=Depends(current_user), conn=Depends(conn_dep), penv=Depends(penv_dep)):
    # Verification only: the browser can never issue credentials or authorize tool execution.
    return registry.verify(conn, penv, body.signed_jws)
