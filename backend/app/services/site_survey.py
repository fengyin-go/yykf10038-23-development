"""科研样区场地勘察领域服务。

业务链路：
1. 科研合作按「拟调查地点 + 项目日期」检索可预约样区；
2. 项目组从检索结果向样区所属社区共管提交独占勘察时段申请；
3. 社区联络员在勘察事项列表核对可签事项，签发《场地勘察回执》；
4. 同一时段只能签发一张回执，先签发者获得许可，其余申请标记时段冲突；
5. 社区凭回执核验进场，项目组回填勘察结果并据此调整野外安排；
6. 未取得许可的项目组保留原检索条件（地区 + 研究期）继续查找候补时段。

回执同时固化「搜索条件」和「原社区联系」快照，便于事后回看；
样区许可只对回执上确认的项目与日期生效，不能被其他负责人或旧许可挪用。
"""
from __future__ import annotations

import calendar
import re
from datetime import date, datetime
from typing import Any

from app.store import store

PERIODS = ("上午", "下午")
ACTIVE_RECEIPT_STATUSES = ("已签发", "已核验", "已完成")
APPLICATION_PENDING = "待签发"

PROJECT_PERIOD_PATTERN = re.compile(
    r"\s*(\d{4})[.\-/](\d{1,2})\s*[-—~至]+\s*(\d{4})[.\-/](\d{1,2})"
)


# ---------------------------------------------------------------------------
# 通用工具
# ---------------------------------------------------------------------------
def _now() -> str:
    return datetime.now().isoformat(sep=" ", timespec="seconds")


def _next_id(rows: list[dict[str, Any]]) -> int:
    return max((int(row.get("id", 0)) for row in rows), default=0) + 1


def _plots() -> list[dict[str, Any]]:
    return store.rows("_plots")


def _applications() -> list[dict[str, Any]]:
    """勘察申请与回执共用一张表：申请提交后即成为「待签发」的回执记录。"""
    return store.rows("_site_survey")


def _search_records() -> list[dict[str, Any]]:
    return store.rows("_survey_searches")


def _contacts() -> list[dict[str, Any]]:
    return store.rows("_survey_contacts")


def _adjustments() -> list[dict[str, Any]]:
    return store.rows("_research_plan_adjustments")


def _next_sequence(rows: list[dict[str, Any]], field: str, prefix: str) -> str:
    """按已有编号的最大后缀生成下一个业务编号，删除/作废后也不会重号。"""
    highest = 0
    for row in rows:
        value = str(row.get(field) or "")
        if value.startswith(prefix):
            suffix = value[len(prefix):]
            if suffix.isdigit():
                highest = max(highest, int(suffix))
    return f"{prefix}{highest + 1:04d}"


def _find_plot(plot_id: int) -> dict[str, Any] | None:
    return next((p for p in _plots() if int(p.get("id", 0)) == plot_id), None)


def _project_period(project: dict[str, Any]) -> tuple[date, date] | None:
    match = PROJECT_PERIOD_PATTERN.search(str(project.get("起止时间", "")))
    if not match:
        return None
    y1, m1, y2, m2 = (int(part) for part in match.groups())
    if not 1 <= m1 <= 12 or not 1 <= m2 <= 12:
        return None
    start = date(y1, m1, 1)
    end = date(y2, m2, calendar.monthrange(y2, m2)[1])
    return start, end


def _parse_date(value: str | None, label: str) -> tuple[date | None, str | None]:
    if not value:
        return None, None
    try:
        return date.fromisoformat(value.strip()), None
    except ValueError:
        return None, f"{label}「{value}」不是有效日期，请使用 YYYY-MM-DD"


def _slot_key(plot_id: Any, survey_date: Any, period: Any) -> tuple[int, str, str]:
    return int(plot_id), str(survey_date), str(period)


def _active_slot_map() -> dict[tuple[int, str, str], dict[str, Any]]:
    return {
        _slot_key(row.get("样区ID"), row.get("勘察日期"), row.get("勘察时段")): row
        for row in _applications()
        if row.get("status") in ACTIVE_RECEIPT_STATUSES
    }


def _slot_has_booking(plot_id: int, survey_date: str, period: str) -> dict[str, Any] | None:
    return _active_slot_map().get(_slot_key(plot_id, survey_date, period))


def _own_pending(
    project_id: int, plot_id: int, survey_date: str, period: str,
    *, exclude_id: int | None = None,
) -> dict[str, Any] | None:
    for row in _applications():
        if exclude_id is not None and int(row.get("id", 0)) == exclude_id:
            continue
        if (
            int(row.get("项目ID", 0)) == project_id
            and _slot_key(row.get("样区ID"), row.get("勘察日期"), row.get("勘察时段"))
            == _slot_key(plot_id, survey_date, period)
            and row.get("status") in (APPLICATION_PENDING, *ACTIVE_RECEIPT_STATUSES)
        ):
            return row
    return None


def _slot_status(plot_id: int, survey_date: str, period: str, project_id: int) -> dict[str, Any]:
    booking = _slot_has_booking(plot_id, survey_date, period)
    if booking:
        return {
            "状态": "已占用",
            "占用项目": booking.get("项目名称"),
            "回执编号": booking.get("回执编号"),
        }
    own = _own_pending(project_id, plot_id, survey_date, period)
    if own:
        return {"状态": "本项目已申请", "占用项目": own.get("项目名称"), "回执编号": ""}
    return {"状态": "可预约", "占用项目": "", "回执编号": ""}


def _plot_payload(plot: dict[str, Any], project_id: int, *, free_only: bool = False) -> dict[str, Any]:
    slots: list[dict[str, Any]] = []
    for slot in plot.get("可预约时段", []):
        status = _slot_status(plot["id"], slot["日期"], slot["时段"], project_id)
        if free_only and status["状态"] != "可预约":
            continue
        slots.append({**slot, **status})
    return {
        "样区ID": plot["id"],
        "样区编号": plot.get("样区编号"),
        "样区名称": plot.get("样区名称"),
        "拟调查地点": plot.get("拟调查地点"),
        "所属区域": plot.get("所属区域"),
        "面积": plot.get("面积"),
        "主要植被": plot.get("主要植被"),
        "社区共管ID": plot.get("社区共管ID"),
        "社区名称": plot.get("社区名称"),
        "社区联系人": plot.get("社区联系人"),
        "联系方式": plot.get("联系方式"),
        "向导": plot.get("向导"),
        "备注": plot.get("备注"),
        "可约时段": slots,
        "可预约数": sum(1 for item in slots if item["状态"] == "可预约"),
        "已占用数": sum(1 for item in slots if item["状态"] == "已占用"),
    }


def _criteria_snapshot(search: dict[str, Any]) -> dict[str, Any]:
    return {
        "搜索ID": search.get("id"),
        "项目ID": search.get("项目ID"),
        "项目名称": search.get("项目名称"),
        "拟调查地点": search.get("拟调查地点"),
        "项目日期起": search.get("项目日期起"),
        "项目日期止": search.get("项目日期止"),
        "研究期": search.get("研究期"),
        "检索时间": search.get("检索时间"),
        "检索人": search.get("检索人"),
    }


def _contact_snapshot(contact: dict[str, Any]) -> dict[str, Any]:
    return {
        "社区联系ID": contact.get("id"),
        "社区共管ID": contact.get("社区共管ID"),
        "社区名称": contact.get("社区名称"),
        "社区联络员": contact.get("社区联络员"),
        "联系方式": contact.get("联系方式"),
        "向导": contact.get("向导"),
        "向导确认": contact.get("向导确认"),
        "联系内容": contact.get("联系内容"),
        "联系时间": contact.get("联系时间"),
        "提交人": contact.get("提交人"),
    }


def _application_snapshot(application: dict[str, Any]) -> dict[str, Any]:
    return {
        "申请ID": application.get("id"),
        "申请编号": application.get("申请编号"),
        "回执编号": application.get("回执编号"),
        "状态": application.get("status"),
        "项目ID": application.get("项目ID"),
        "项目名称": application.get("项目名称"),
        "项目负责人": application.get("项目负责人"),
        "样区ID": application.get("样区ID"),
        "样区编号": application.get("样区编号"),
        "样区名称": application.get("样区名称"),
        "拟调查地点": application.get("拟调查地点"),
        "勘察日期": application.get("勘察日期"),
        "勘察时段": application.get("勘察时段"),
        "社区名称": application.get("社区名称"),
        "社区联系人": application.get("社区联系人"),
        "材料状态": application.get("材料状态"),
        "向导状态": application.get("向导状态"),
        "签发人": application.get("签发人"),
        "签发时间": application.get("签发时间"),
        "核验人": application.get("核验人"),
        "核验时间": application.get("核验时间"),
        "勘察结果": application.get("勘察结果"),
        "搜索条件": application.get("搜索条件快照") or {},
        "社区联系": application.get("社区联系快照") or {},
    }


# ---------------------------------------------------------------------------
# 1. 检索可预约样区
# ---------------------------------------------------------------------------
def search_plots(
    project_id: int,
    location: str,
    date_from: str | None = None,
    date_to: str | None = None,
    searcher: str | None = None,
) -> tuple[dict[str, Any] | None, str]:
    project = store.find("research", project_id)
    if project is None:
        return None, f"科研项目 {project_id} 不存在"
    location = (location or "").strip()
    if not location:
        return None, "请填写拟调查地点后再检索可预约样区"

    period = _project_period(project)
    if period is None:
        return None, f"项目「{project.get('项目名称')}」的研究期「{project.get('起止时间')}」无法解析"
    project_start, project_end = period

    start_date, error = _parse_date(date_from, "项目日期起")
    if error:
        return None, error
    end_date, error = _parse_date(date_to, "项目日期止")
    if error:
        return None, error
    start_date = max(start_date, project_start) if start_date else project_start
    end_date = min(end_date, project_end) if end_date else project_end
    if start_date > end_date:
        return None, "项目日期区间与研究期没有交集，请调整日期后重试"

    matched: list[dict[str, Any]] = []
    for plot in _plots():
        haystack = " ".join(
            str(plot.get(field, "")) for field in ("拟调查地点", "所属区域", "样区名称", "主要植被")
        ).casefold()
        if location.casefold() not in haystack:
            continue
        slots = [
            slot for slot in plot.get("可预约时段", [])
            if start_date <= date.fromisoformat(slot["日期"]) <= end_date
        ]
        if not slots:
            continue
        payload = _plot_payload({**plot, "可预约时段": slots}, project_id)
        if payload["可约时段"]:
            matched.append(payload)

    search = {
        "id": _next_id(_search_records()),
        "项目ID": project_id,
        "项目名称": project.get("项目名称"),
        "项目负责人": project.get("项目负责人"),
        "拟调查地点": location,
        "项目日期起": start_date.isoformat(),
        "项目日期止": end_date.isoformat(),
        "研究期": project.get("起止时间"),
        "检索时间": _now(),
        "检索人": searcher or project.get("项目负责人") or "项目组",
        "结果样区数": len(matched),
    }
    _search_records().append(search)

    return {
        "搜索ID": search["id"],
        "检索条件": _criteria_snapshot(search),
        "样区": matched,
        "候选时段数": sum(item["可预约数"] for item in matched),
    }, (
        f"按拟调查地点「{location}」在 {start_date.isoformat()} 至 {end_date.isoformat()} "
        f"检索到 {len(matched)} 块样区"
    )


def list_searches(project_id: int | None = None) -> list[dict[str, Any]]:
    rows = _search_records()
    if project_id is not None:
        rows = [row for row in rows if int(row.get("项目ID", 0)) == project_id]
    return [_criteria_snapshot(row) for row in sorted(rows, key=lambda r: r["id"], reverse=True)]


def search_candidates(search_id: int) -> tuple[dict[str, Any] | None, str]:
    """按留存的原检索条件续查候补时段：地区、研究期和项目日期都不丢。"""
    search = next((row for row in _search_records() if int(row.get("id", 0)) == search_id), None)
    if search is None:
        return None, f"检索记录 {search_id} 不存在"

    matched: list[dict[str, Any]] = []
    candidate_slots: list[dict[str, Any]] = []
    for plot in _plots():
        haystack = " ".join(
            str(plot.get(field, "")) for field in ("拟调查地点", "所属区域", "样区名称", "主要植被")
        ).casefold()
        if str(search["拟调查地点"]).casefold() not in haystack:
            continue
        slots = [
            slot for slot in plot.get("可预约时段", [])
            if search["项目日期起"] <= slot["日期"] <= search["项目日期止"]
        ]
        if not slots:
            continue
        payload = _plot_payload({**plot, "可预约时段": slots}, int(search["项目ID"]), free_only=True)
        if not payload["可约时段"]:
            continue
        for slot in payload["可约时段"]:
            candidate_slots.append({
                "样区ID": payload["样区ID"],
                "样区编号": payload["样区编号"],
                "样区名称": payload["样区名称"],
                "社区名称": payload["社区名称"],
                "社区联系人": payload["社区联系人"],
                **slot,
            })
        matched.append(payload)

    candidate_slots.sort(key=lambda item: (item["日期"], PERIODS.index(item["时段"])))
    return {
        "搜索ID": search_id,
        "检索条件": _criteria_snapshot(search),
        "候选时段": candidate_slots,
        "样区": matched,
    }, f"按原检索条件续查到 {len(candidate_slots)} 个候补时段"


# ---------------------------------------------------------------------------
# 2. 社区联系
# ---------------------------------------------------------------------------
def submit_contact(
    project_id: int,
    plot_id: int,
    summary: str,
    *,
    contact_person: str | None = None,
    guide_confirmed: bool = False,
    contact_time: str | None = None,
    submitted_by: str | None = None,
) -> tuple[dict[str, Any] | None, str]:
    project = store.find("research", project_id)
    if project is None:
        return None, f"科研项目 {project_id} 不存在"
    plot = _find_plot(plot_id)
    if plot is None:
        return None, f"样区 {plot_id} 不存在"
    community = store.find("community", int(plot.get("社区共管ID", 0)))
    if community is None:
        return None, f"样区「{plot.get('样区名称')}」没有对应的社区共管记录"
    summary = (summary or "").strip()
    if not summary:
        return None, "请填写与社区的沟通内容"

    contact = {
        "id": _next_id(_contacts()),
        "项目ID": project_id,
        "项目名称": project.get("项目名称"),
        "项目负责人": project.get("项目负责人"),
        "样区ID": plot["id"],
        "样区编号": plot.get("样区编号"),
        "社区共管ID": community["id"],
        "社区名称": community.get("社区名称"),
        "社区联络员": plot.get("社区联系人"),
        "联系方式": plot.get("联系方式"),
        "向导": plot.get("向导"),
        "向导确认": bool(guide_confirmed),
        "联系内容": summary,
        "联系时间": contact_time or _now(),
        "提交人": submitted_by or contact_person or project.get("项目负责人") or "项目组",
    }
    _contacts().append(contact)
    return contact, (
        f"已登记与「{community.get('社区名称')}」的社区联系"
        + ("（向导已确认）" if guide_confirmed else "")
    )


# ---------------------------------------------------------------------------
# 3. 提交独占时段申请
# ---------------------------------------------------------------------------
def submit_application(
    project_id: int,
    plot_id: int,
    survey_date: str,
    period: str,
    *,
    search_id: int | None = None,
    contact_id: int | None = None,
    applicant: str | None = None,
    materials_complete: bool = False,
    guide_confirmed: bool = False,
    summary: str = "",
    contact_summary: str = "",
) -> tuple[dict[str, Any] | None, str]:
    project = store.find("research", project_id)
    if project is None:
        return None, f"科研项目 {project_id} 不存在"
    if project.get("status") == "已结题":
        return None, f"项目「{project.get('项目名称')}」已结题，不能申请场地勘察"
    plot = _find_plot(plot_id)
    if plot is None:
        return None, f"样区 {plot_id} 不存在"
    if period not in PERIODS:
        return None, f"勘察时段只能是{'或'.join(PERIODS)}"

    project_range = _project_period(project)
    if project_range is None:
        return None, f"项目「{project.get('项目名称')}」的研究期无法解析"
    survey_day = date.fromisoformat(survey_date)
    if not project_range[0] <= survey_day <= project_range[1]:
        return None, (
            f"勘察日期 {survey_date} 超出项目研究期 "
            f"{project_range[0].isoformat()} 至 {project_range[1].isoformat()}"
        )

    slot = next(
        (item for item in plot.get("可预约时段", [])
         if item["日期"] == survey_date and item["时段"] == period),
        None,
    )
    if slot is None:
        return None, f"样区「{plot.get('样区名称')}」在 {survey_date} {period} 没有开放可预约时段"

    booking = _slot_has_booking(plot_id, survey_date, period)
    if booking:
        return None, (
            f"{survey_date} {period} 已由「{booking.get('项目名称')}」取得回执 "
            f"{booking.get('回执编号')}，请按原检索条件续查候补时段"
        )
    if _own_pending(project_id, plot_id, survey_date, period):
        return None, f"本项目已在 {survey_date} {period} 提交过勘察申请，请勿重复提交"

    search: dict[str, Any] | None = None
    if search_id is not None:
        search = next((row for row in _search_records() if int(row.get("id", 0)) == search_id), None)
        if search is None:
            return None, f"检索记录 {search_id} 不存在"
        if int(search.get("项目ID", 0)) != project_id:
            return None, "检索条件不属于当前项目，不能用于本项目的勘察申请"

    community = store.find("community", int(plot.get("社区共管ID", 0)))
    if community is None:
        return None, f"样区「{plot.get('样区名称')}」没有对应的社区共管记录"

    guide_from_contact = False
    contact: dict[str, Any] | None = None
    if contact_id is not None:
        contact = next((row for row in _contacts() if int(row.get("id", 0)) == contact_id), None)
        if contact is None:
            return None, f"社区联系记录 {contact_id} 不存在"
        if int(contact.get("项目ID", 0)) != project_id:
            return None, "社区联系记录不属于当前项目"
        if int(contact.get("社区共管ID", 0)) != int(community["id"]):
            return None, "社区联系记录与样区所属社区不一致"
        guide_from_contact = bool(contact.get("向导确认"))
    elif guide_confirmed or contact_summary.strip():
        contact, message = submit_contact(
            project_id, plot_id, contact_summary.strip() or summary.strip() or "申请前社区沟通",
            guide_confirmed=guide_confirmed, submitted_by=applicant,
        )
        if contact is None:
            return None, message

    search_snapshot = _criteria_snapshot(search) if search else {
        "搜索ID": None,
        "项目ID": project_id,
        "项目名称": project.get("项目名称"),
        "拟调查地点": plot.get("拟调查地点"),
        "项目日期起": project_range[0].isoformat(),
        "项目日期止": project_range[1].isoformat(),
        "研究期": project.get("起止时间"),
        "检索时间": _now(),
        "检索人": applicant or project.get("项目负责人") or "项目组",
    }
    contact_snapshot = _contact_snapshot(contact) if contact else {
        "社区联系ID": None,
        "社区共管ID": community["id"],
        "社区名称": community.get("社区名称"),
        "社区联络员": plot.get("社区联系人"),
        "联系方式": plot.get("联系方式"),
        "向导": plot.get("向导"),
        "向导确认": bool(guide_confirmed),
        "联系内容": "申请时尚未登记社区联系",
        "联系时间": "",
        "提交人": applicant or project.get("项目负责人") or "项目组",
    }
    # 向导是申请人的实质条件，既可以在本次申请里勾选，也可以由已登记的社区联系确认。
    guide_confirmed = bool(guide_confirmed or guide_from_contact)

    applications = _applications()
    application_no = _next_sequence(applications, "申请编号", "SQ-2026-")
    application = {
        "id": _next_id(applications),
        "status": APPLICATION_PENDING,
        "pending": True,
        "abnormal": False,
        "申请编号": application_no,
        "回执编号": "",
        "项目ID": project_id,
        "项目名称": project.get("项目名称"),
        "项目负责人": project.get("项目负责人"),
        "合作单位": project.get("合作单位"),
        "研究期": project.get("起止时间"),
        "样区ID": plot["id"],
        "样区编号": plot.get("样区编号"),
        "样区名称": plot.get("样区名称"),
        "拟调查地点": plot.get("拟调查地点"),
        "所属区域": plot.get("所属区域"),
        "勘察日期": survey_date,
        "勘察时段": period,
        "社区共管ID": community["id"],
        "社区名称": community.get("社区名称"),
        "社区联系人": plot.get("社区联系人"),
        "联系方式": plot.get("联系方式"),
        "向导": plot.get("向导"),
        "申请人": applicant or project.get("项目负责人") or "项目组",
        "申请时间": _now(),
        "材料状态": "已交齐" if materials_complete else "待补齐",
        "向导状态": "已约定" if guide_confirmed else "未约定",
        "搜索ID": search["id"] if search else None,
        "搜索条件快照": search_snapshot,
        "社区联系ID": contact["id"] if contact else None,
        "社区联系快照": contact_snapshot,
        "申请说明": summary,
        "签发人": "",
        "签发时间": "",
        "核验人": "",
        "核验时间": "",
        "实际进场日期": "",
        "勘察结果": "",
        "冲突说明": "",
        "备注说明": summary,
    }
    applications.append(application)
    return application, (
        f"已提交 {application['申请编号']}：{plot.get('样区名称')} "
        f"{survey_date} {period}，等待社区联络员签发回执"
    )


# ---------------------------------------------------------------------------
# 4. 社区联络员签发回执
# ---------------------------------------------------------------------------
def _eligible(application: dict[str, Any]) -> bool:
    return (
        application.get("材料状态") == "已交齐"
        or application.get("向导状态") == "已约定"
    )


def sign_application(
    application_id: int,
    signer: str | None = None,
    remark: str = "",
) -> tuple[dict[str, Any] | None, str]:
    application = store.find("_site_survey", application_id)
    if application is None:
        return None, f"勘察申请 {application_id} 不存在"
    if application.get("status") != APPLICATION_PENDING:
        if application.get("status") == "时段冲突":
            return None, (
                f"{application.get('勘察日期')} {application.get('勘察时段')} 已签发回执，"
                "同一时段只能签发一张场地勘察回执；"
                f"申请 {application.get('申请编号')} 未获许可，可按原检索条件续查候补时段"
            )
        return None, (
            f"申请 {application.get('申请编号')} 当前状态为「{application.get('status')}」，"
            "只有待签发的申请可以签发回执"
        )
    if not _eligible(application):
        return None, (
            f"申请 {application.get('申请编号')} 的预约材料尚未交齐，也未与社区向导约定，"
            "暂不符合签发条件"
        )

    plot = _find_plot(int(application.get("样区ID", 0)))
    if plot is None:
        return None, "申请关联的样区已不存在，无法签发回执"
    liaison = str(plot.get("社区联系人") or "社区联络员")
    signer = (signer or liaison).strip()
    if signer not in (liaison, "社区联络员") and "社区联络员" not in signer:
        return None, f"只有样区所属社区的联络员（{liaison}）可以签发场地勘察回执"

    existing = _slot_has_booking(
        int(application["样区ID"]), str(application["勘察日期"]), str(application["勘察时段"])
    )
    if existing is not None:
        # 同一时段的另一份申请已先签发：本次申请落为时段冲突，提示续查候补。
        application["status"] = "时段冲突"
        application["pending"] = False
        application["abnormal"] = True
        application["冲突说明"] = (
            f"该时段已由「{existing.get('项目名称')}」取得回执 "
            f"{existing.get('回执编号')}，本申请未获许可"
        )
        return None, (
            f"{application['勘察日期']} {application['勘察时段']} 已由"
            f"「{existing.get('项目名称')}」取得回执 {existing.get('回执编号')}，"
            "同一时段只能签发一张场地勘察回执；本项目可按原检索条件续查候补时段"
        )

    receipts = _applications()
    application["回执编号"] = _next_sequence(receipts, "回执编号", "KC-2026-")
    application["status"] = "已签发"
    application["pending"] = False
    application["abnormal"] = False
    application["签发人"] = signer
    application["签发时间"] = _now()
    application["备注说明"] = remark or application.get("备注说明", "")

    for other in receipts:
        if (
            int(other.get("id", 0)) != application_id
            and other.get("status") == APPLICATION_PENDING
            and _slot_key(other.get("样区ID"), other.get("勘察日期"), other.get("勘察时段"))
            == _slot_key(application["样区ID"], application["勘察日期"], application["勘察时段"])
        ):
            other["status"] = "时段冲突"
            other["pending"] = False
            other["abnormal"] = True
            other["冲突说明"] = (
                f"该时段已由「{application.get('项目名称')}」取得回执 "
                f"{application['回执编号']}，本申请未获许可"
            )

    return application, (
        f"已签发场地勘察回执 {application['回执编号']}："
        f"「{application.get('项目名称')}」{application['勘察日期']} "
        f"{application['勘察时段']} {application.get('样区名称')}"
    )


def cancel_application(
    application_id: int,
    actor: str | None = None,
    reason: str = "",
) -> tuple[dict[str, Any] | None, str]:
    application = store.find("_site_survey", application_id)
    if application is None:
        return None, f"勘察申请 {application_id} 不存在"
    if application.get("status") in ACTIVE_RECEIPT_STATUSES:
        return None, f"回执 {application.get('回执编号')} 已签发，不能直接作废"
    if application.get("status") == "已作废":
        return None, f"申请 {application.get('申请编号')} 已经作废"
    application["status"] = "已作废"
    application["pending"] = False
    application["备注说明"] = reason or application.get("备注说明", "")
    return application, f"已作废勘察申请 {application.get('申请编号')}"


# ---------------------------------------------------------------------------
# 5. 凭回执核验进场 / 登记勘察结果
# ---------------------------------------------------------------------------
def verify_application(
    application_id: int,
    verifier: str | None = None,
    actual_date: str | None = None,
    result: str = "",
) -> tuple[dict[str, Any] | None, str]:
    application = store.find("_site_survey", application_id)
    if application is None:
        return None, f"场地勘察回执 {application_id} 不存在"
    if application.get("status") != "已签发":
        return None, (
            f"回执 {application.get('回执编号') or application.get('申请编号')} "
            f"当前状态为「{application.get('status')}」，只有已签发的回执可以核验进场"
        )
    plot = _find_plot(int(application.get("样区ID", 0)))
    liaison = str((plot or {}).get("社区联系人") or "社区联络员")
    verifier = (verifier or liaison).strip()
    if verifier not in (liaison, "社区联络员") and "社区联络员" not in verifier:
        return None, f"只有样区所属社区的联络员（{liaison}）可以核验进场"

    actual_date = (actual_date or str(application.get("勘察日期"))).strip()
    if actual_date != application.get("勘察日期"):
        return None, (
            f"回执 {application.get('回执编号')} 只许可 "
            f"{application.get('勘察日期')} {application.get('勘察时段')} 进场，"
            f"不能改为 {actual_date}"
        )

    application["status"] = "已核验"
    application["pending"] = False
    application["核验人"] = verifier
    application["核验时间"] = _now()
    application["实际进场日期"] = actual_date
    if result:
        application["勘察结果"] = result
    return application, (
        f"已凭回执 {application.get('回执编号')} 核验「{application.get('项目名称')}」"
        f"于 {actual_date} {application.get('勘察时段')} 进场"
    )


def record_survey_result(
    application_id: int,
    findings: str,
    actor: str | None = None,
) -> tuple[dict[str, Any] | None, str]:
    application = store.find("_site_survey", application_id)
    if application is None:
        return None, f"场地勘察回执 {application_id} 不存在"
    if application.get("status") == "已完成":
        return None, f"回执 {application.get('回执编号')} 的勘察结果已经登记"
    if application.get("status") != "已核验":
        return None, "进场尚未核验，暂不能登记勘察结果"
    actor = (actor or application.get("项目负责人") or "").strip()
    if actor and actor not in (
        str(application.get("项目负责人") or ""),
        str(application.get("社区联系人") or ""),
    ):
        return None, "只有项目负责人或社区联络员可以登记勘察结果"
    findings = (findings or "").strip()
    if not findings:
        return None, "请填写现场勘察结果"
    application["勘察结果"] = findings
    application["status"] = "已完成"
    application["pending"] = False
    return application, f"已登记回执 {application.get('回执编号')} 的现场勘察结果"


# ---------------------------------------------------------------------------
# 6. 科研合作据回执调整野外安排
# ---------------------------------------------------------------------------
def adjust_research_plan(
    application_id: int,
    actor: str,
    project_id: int,
    adjustment: str,
    survey_date: str | None = None,
) -> tuple[dict[str, Any] | None, str]:
    application = store.find("_site_survey", application_id)
    if application is None:
        return None, f"场地勘察回执 {application_id} 不存在"
    if application.get("status") not in ("已核验", "已完成"):
        return None, (
            f"回执 {application.get('回执编号') or application.get('申请编号')} "
            "尚未核验进场，不能作为调整项目计划的依据"
        )
    if int(application.get("项目ID", 0)) != project_id:
        return None, (
            f"回执 {application.get('回执编号')} 只对「{application.get('项目名称')}」生效，"
            "不能用于调整其他项目计划"
        )
    project = store.find("research", project_id)
    if project is None:
        return None, f"科研项目 {project_id} 不存在"
    owner = str(project.get("项目负责人") or "").strip()
    if not owner or actor.strip() != owner:
        return None, f"只有项目负责人（{owner or '未登记'}）可以依据本回执调整项目计划"
    if survey_date and survey_date != application.get("勘察日期"):
        return None, (
            f"回执 {application.get('回执编号')} 仅确认 "
            f"{application.get('勘察日期')} 的样区许可，不能用于其他日期"
        )
    adjustment = (adjustment or "").strip()
    if not adjustment:
        return None, "请填写野外安排调整内容"

    row = {
        "id": _next_id(_adjustments()),
        "回执ID": application["id"],
        "回执编号": application.get("回执编号"),
        "项目ID": project_id,
        "项目名称": project.get("项目名称"),
        "样区名称": application.get("样区名称"),
        "勘察日期": application.get("勘察日期"),
        "勘察时段": application.get("勘察时段"),
        "勘察结果": application.get("勘察结果"),
        "调整内容": adjustment,
        "调整人": actor.strip(),
        "调整时间": _now(),
    }
    _adjustments().append(row)

    note = (
        f"{application.get('勘察日期')} 场地勘察（回执 {application.get('回执编号')}）："
        f"{application.get('勘察结果') or '按计划完成'}；野外安排调整为：{adjustment}"
    )
    existing = str(project.get("阶段成果") or "").strip()
    project["阶段成果"] = f"{existing}；{note}" if existing else note
    project["项目状态"] = "野外安排已按勘察回执调整"
    if application.get("status") == "已完成":
        application["计划调整"] = adjustment
    else:
        application["计划调整"] = adjustment

    return row, f"已依据回执 {application.get('回执编号')} 调整项目「{project.get('项目名称')}」的野外安排"


# ---------------------------------------------------------------------------
# 回执回看
# ---------------------------------------------------------------------------
def application_detail(application_id: int) -> tuple[dict[str, Any] | None, str]:
    application = store.find("_site_survey", application_id)
    if application is None:
        return None, f"场地勘察回执 {application_id} 不存在"
    project = store.find("research", int(application.get("项目ID", 0)))
    plot = _find_plot(int(application.get("样区ID", 0)))
    adjustments = [
        row for row in _adjustments() if int(row.get("回执ID", 0)) == application_id
    ]
    return {
        "回执": _application_snapshot(application),
        "记录": application,
        "项目": project,
        "样区": plot,
        "搜索条件": application.get("搜索条件快照") or {},
        "社区联系": application.get("社区联系快照") or {},
        "计划调整": adjustments,
    }, f"回执 {application.get('回执编号') or application.get('申请编号')} 已加载"


def find_receipt(receipt_no: str) -> tuple[dict[str, Any] | None, str]:
    receipt_no = (receipt_no or "").strip()
    application = next(
        (row for row in _applications() if str(row.get("回执编号")) == receipt_no),
        None,
    )
    if application is None:
        return None, f"回执编号 {receipt_no} 不存在"
    return application_detail(int(application["id"]))
