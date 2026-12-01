"""科研样区场地勘察 API：检索、社区联系、预约申请、回执签发与核验。

前缀：/api/site-survey
必须在 resource 的动态路由 /api/{module} 之前注册。
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException

from app.schemas import ActionResult
from app.services import site_survey

router = APIRouter(prefix="/api/site-survey", tags=["场地勘察"])


def _require(entry: dict[str, Any] | None, message: str) -> dict[str, Any]:
    if entry is None:
        raise HTTPException(status_code=400, detail=message)
    return entry


@router.get("/plots")
def search_plots(
    project_id: int,
    location: str = "",
    date_from: str | None = None,
    date_to: str | None = None,
    searcher: str | None = None,
) -> dict[str, Any]:
    """按拟调查地点和项目日期检索可预约样区，并留存本次检索条件。"""
    result, message = site_survey.search_plots(
        project_id, location, date_from, date_to, searcher)
    return {"ok": result is not None, "message": message, "result": result}


@router.get("/searches")
def list_searches(project_id: int | None = None) -> dict[str, Any]:
    """项目组留存的历史检索条件，用于续查候补时段。"""
    return {"ok": True, "searches": site_survey.list_searches(project_id)}


@router.get("/searches/{search_id}/candidates")
def search_candidates(search_id: int) -> dict[str, Any]:
    """按原检索条件续查仍有空位的候补时段。"""
    result, message = site_survey.search_candidates(search_id)
    if result is None:
        raise HTTPException(status_code=404, detail=message)
    return {"ok": True, "message": message, "result": result}


@router.post("/contacts", response_model=ActionResult)
def submit_contact(payload: dict[str, Any]) -> ActionResult:
    """项目组登记与社区联络员的沟通（向导、材料、时间）。"""
    contact, message = site_survey.submit_contact(
        int(payload.get("project_id") or 0),
        int(payload.get("plot_id") or 0),
        str(payload.get("summary") or ""),
        contact_person=payload.get("contact_person"),
        guide_confirmed=bool(payload.get("guide_confirmed")),
        contact_time=payload.get("contact_time"),
        submitted_by=payload.get("submitted_by"),
    )
    return ActionResult(ok=contact is not None, message=message, entry=contact)


@router.get("/applications")
def list_applications(
    project_id: int | None = None,
    status: str | None = None,
) -> dict[str, Any]:
    """社区联络员的事项列表：待签发、已签发、时段冲突等勘察事项。"""
    rows = site_survey._applications()
    if project_id is not None:
        rows = [row for row in rows if int(row.get("项目ID", 0)) == project_id]
    if status:
        rows = [row for row in rows if row.get("status") == status]
    rows = sorted(rows, key=lambda row: (row.get("勘察日期", ""), row.get("勘察时段", "")))
    return {
        "ok": True,
        "items": [site_survey._application_snapshot(row) for row in rows],
        "total": len(rows),
    }


@router.post("/applications", response_model=ActionResult)
def submit_application(payload: dict[str, Any]) -> ActionResult:
    """项目组从搜索结果向社区共管提交独占勘察时段申请。"""
    application, message = site_survey.submit_application(
        int(payload.get("project_id") or 0),
        int(payload.get("plot_id") or 0),
        str(payload.get("survey_date") or ""),
        str(payload.get("period") or ""),
        search_id=payload.get("search_id"),
        contact_id=payload.get("contact_id"),
        applicant=payload.get("applicant"),
        materials_complete=bool(payload.get("materials_complete")),
        guide_confirmed=bool(payload.get("guide_confirmed")),
        summary=str(payload.get("summary") or ""),
        contact_summary=str(payload.get("contact_summary") or ""),
    )
    return ActionResult(
        ok=application is not None,
        message=message,
        entry=site_survey._application_snapshot(application) if application else None,
    )


@router.get("/applications/{application_id}")
def application_detail(application_id: int) -> dict[str, Any]:
    """回执回看：搜索条件快照、原社区联系、签发/核验/结果、计划调整。"""
    detail, message = site_survey.application_detail(application_id)
    if detail is None:
        raise HTTPException(status_code=404, detail=message)
    return {"ok": True, "message": message, **detail}


@router.post("/applications/{application_id}/sign", response_model=ActionResult)
def sign_application(application_id: int, payload: dict[str, Any]) -> ActionResult:
    """社区联络员签发场地勘察回执；同一时段只能签发一张。"""
    application, message = site_survey.sign_application(
        application_id,
        signer=payload.get("signer"),
        remark=str(payload.get("remark") or ""),
    )
    return ActionResult(
        ok=application is not None,
        message=message,
        entry=site_survey._application_snapshot(application) if application else None,
    )


@router.post("/applications/{application_id}/cancel", response_model=ActionResult)
def cancel_application(application_id: int, payload: dict[str, Any]) -> ActionResult:
    """项目组撤回尚未签发的申请。"""
    application, message = site_survey.cancel_application(
        application_id, actor=payload.get("actor"), reason=str(payload.get("reason") or ""))
    return ActionResult(
        ok=application is not None,
        message=message,
        entry=site_survey._application_snapshot(application) if application else None,
    )


@router.post("/applications/{application_id}/verify", response_model=ActionResult)
def verify_application(application_id: int, payload: dict[str, Any]) -> ActionResult:
    """社区联络员凭回执核验进场，只认可回执上确认的日期。"""
    application, message = site_survey.verify_application(
        application_id,
        verifier=payload.get("verifier"),
        actual_date=payload.get("actual_date"),
        result=str(payload.get("result") or ""),
    )
    return ActionResult(
        ok=application is not None,
        message=message,
        entry=site_survey._application_snapshot(application) if application else None,
    )


@router.post("/applications/{application_id}/result", response_model=ActionResult)
def record_survey_result(application_id: int, payload: dict[str, Any]) -> ActionResult:
    """登记现场勘察结果。"""
    application, message = site_survey.record_survey_result(
        application_id, str(payload.get("findings") or ""), actor=payload.get("actor"))
    return ActionResult(
        ok=application is not None,
        message=message,
        entry=site_survey._application_snapshot(application) if application else None,
    )


@router.post("/applications/{application_id}/adjust-plan", response_model=ActionResult)
def adjust_research_plan(application_id: int, payload: dict[str, Any]) -> ActionResult:
    """项目负责人依据签发与实际勘察结果调整本项目野外安排。"""
    row, message = site_survey.adjust_research_plan(
        application_id,
        str(payload.get("actor") or ""),
        int(payload.get("project_id") or 0),
        str(payload.get("adjustment") or ""),
        survey_date=payload.get("survey_date"),
    )
    return ActionResult(ok=row is not None, message=message, entry=row)


@router.get("/receipts/{receipt_no}")
def receipt_detail(receipt_no: str) -> dict[str, Any]:
    """社区凭回执编号核验进场，项目组也可据此回看。"""
    detail, message = site_survey.find_receipt(receipt_no)
    if detail is None:
        raise HTTPException(status_code=404, detail=message)
    return {"ok": True, "message": message, **detail}
