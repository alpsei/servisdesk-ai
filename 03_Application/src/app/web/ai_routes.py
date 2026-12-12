"""/ai-search: doğal dil donanım arama, karşılaştırma ve geçmiş analizi (ARCHITECTURE §6, §8)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Form, Request
from sqlalchemy.orm import Session

from app.ai.pipeline import AiAnswer, run_ai
from app.ai.readonly import read_only_session
from app.models import User
from app.security import get_db, require_role, verify_csrf
from app.services import catalog
from app.web.templating import render

router = APIRouter()
any_user = require_role("ADMIN", "TECHNICIAN", "CUSTOMER")
STATUS_BY_OUTCOME = {"OK": 200, "UNCERTAIN": 200, "NO_RESULT": 200}


def _page(request: Request, db: Session, user: User, *, form: dict, answer: AiAnswer | None):
    client = request.app.state.llm
    return render(
        request,
        "ai_search.html",
        user=user,
        answer=answer,
        devices=catalog.list_devices(db, user),
        form=form,
        ai_enabled=client.is_ai,
        provider=client.name,
    )


@router.get("/ai-search")
def ai_search_page(request: Request, user: User = Depends(any_user), db: Session = Depends(get_db)):
    return _page(request, db, user, form={"q": "", "device": ""}, answer=None)


@router.post("/ai-search", dependencies=[Depends(verify_csrf)])
async def ai_search_run(
    request: Request,
    q: str = Form(""),
    device: str = Form(""),
    user: User = Depends(any_user),
    db: Session = Depends(get_db),
):
    state = request.app.state
    with read_only_session(state.session_factory) as read_db:  # AI yolu yazamaz (FR-11, BR-14)
        answer = await run_ai(
            read_db,
            state.write_session_factory,
            user,
            q,
            device_code=device,
            client=state.llm,
            clock=state.clock,
            total_timeout_s=state.config.ai_total_timeout_s,
            known_names=(user.full_name,),
        )
    response = _page(request, db, user, form={"q": q, "device": device}, answer=answer)
    response.headers["Cache-Control"] = "no-store"
    return response
