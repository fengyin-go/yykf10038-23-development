"""场地勘察领域服务脚本级测试：检索、候补、签发、核验与计划调整。"""
from __future__ import annotations

import pytest

from app.services import site_survey as survey
from app.store import store


@pytest.fixture(autouse=True)
def fresh_store():
    store.reset()
    yield
    store.reset()


SEARCH_ARGS = {"location": "云顶山北坡", "date_from": "2026-12-01", "date_to": "2026-12-31"}


def search(project_id: int = 1, **overrides):
    args = {**SEARCH_ARGS, **overrides}
    return survey.search_plots(project_id, **args)


# ---------------------------------------------------------------------------
# 检索
# ---------------------------------------------------------------------------
class TestSearchPlots:
    def test_search_returns_matching_plot_and_free_slots(self):
        result, message = search()
        assert result is not None
        assert "1 块样区" in message
        plot = result["样区"][0]
        assert plot["样区名称"] == "云顶山北坡样区"
        assert plot["社区名称"] == "云顶山麓光明村"
        # 12-08 上午已被种子申请占用（待签发不算签发），其他时段可约
        assert plot["可预约数"] == 6
        assert plot["已占用数"] == 0
        own = [slot for slot in plot["可约时段"] if slot["状态"] == "本项目已申请"]
        assert own and own[0]["日期"] == "2026-12-08"

    def test_search_persists_criteria(self):
        result, _ = search()
        searches = survey.list_searches(project_id=1)
        assert searches[0]["搜索ID"] == result["搜索ID"]
        assert searches[0]["拟调查地点"] == "云顶山北坡"
        assert searches[0]["研究期"] == "2026.05—2028.05"

    def test_dates_clamped_to_project_period(self):
        result, _ = search(date_from="2020-01-01", date_to="2030-12-31")
        criteria = result["检索条件"]
        assert criteria["项目日期起"] == "2026-05-01"
        assert criteria["项目日期止"] == "2028-05-31"

    def test_outside_project_period_has_no_overlap(self):
        result, message = search(date_from="2030-01-01", date_to="2030-12-31")
        assert result is None
        assert "没有交集" in message

    def test_unknown_location_returns_empty_plots(self):
        result, _ = search(location="不存在的地点")
        assert result == {"搜索ID": result["搜索ID"], "检索条件": result["检索条件"], "样区": [], "候选时段数": 0}

    def test_missing_location_is_rejected(self):
        result, message = search(location="  ")
        assert result is None
        assert "拟调查地点" in message

    def test_unknown_project_is_rejected(self):
        result, message = search(project_id=999)
        assert result is None
        assert "不存在" in message

    def test_invalid_date_is_rejected(self):
        result, message = search(date_from="2026-13-40")
        assert result is None
        assert "不是有效日期" in message


# ---------------------------------------------------------------------------
# 申请与独占
# ---------------------------------------------------------------------------
class TestApplications:
    def test_application_records_search_and_contact_snapshots(self):
        result, _ = search(1)
        application, message = survey.submit_application(
            1, 1, "2026-12-15", "上午",
            search_id=result["搜索ID"], contact_id=1, applicant="张明", guide_confirmed=True,
        )
        assert application is not None, message
        assert application["status"] == "待签发"
        assert application["搜索条件快照"]["研究期"] == "2026.05—2028.05"
        assert application["社区联系快照"]["向导确认"] is True
        assert application["材料状态"] == "待补齐"
        assert application["向导状态"] == "已约定"

    def test_slot_outside_open_slots_is_rejected(self):
        application, message = survey.submit_application(1, 1, "2026-12-09", "上午", contact_id=1)
        assert application is None
        assert "没有开放可预约时段" in message

    def test_slot_outside_project_period_is_rejected(self):
        application, message = survey.submit_application(1, 1, "2028-06-01", "上午", contact_id=1)
        assert application is None
        assert "超出项目研究期" in message

    def test_finished_project_cannot_apply(self):
        application, message = survey.submit_application(3, 1, "2026-12-15", "上午")
        assert application is None
        assert "已结题" in message

    def test_duplicate_application_by_same_project_is_rejected(self):
        application, message = survey.submit_application(1, 1, "2026-12-08", "上午", contact_id=1)
        assert application is None
        assert "提交过" in message

    def test_two_projects_may_apply_for_same_slot(self):
        first, _ = survey.submit_application(1, 1, "2026-12-15", "上午", contact_id=1)
        second, message = survey.submit_application(2, 1, "2026-12-15", "上午", applicant="李明")
        assert first is not None
        assert second is not None, message
        assert first["申请编号"] != second["申请编号"]

    def test_search_belonging_to_other_project_is_rejected(self):
        application, message = survey.submit_application(
            2, 1, "2026-12-15", "上午", search_id=1)
        assert application is None
        assert "不属于当前项目" in message

    def test_contact_from_other_community_is_rejected(self):
        contact, _ = survey.submit_contact(1, 3, "联系湿地社区", guide_confirmed=True)
        application, message = survey.submit_application(
            1, 1, "2026-12-15", "上午", contact_id=int(contact["id"]))
        assert application is None
        assert "社区不一致" in message

    def test_contact_summary_creates_contact_record(self):
        before = len(store.rows("_survey_contacts"))
        application, message = survey.submit_application(
            2, 1, "2026-12-15", "上午",
            guide_confirmed=True, contact_summary="已与向导约好带路", applicant="李明")
        assert application is not None, message
        assert len(store.rows("_survey_contacts")) == before + 1
        assert application["社区联系快照"]["向导确认"] is True


# ---------------------------------------------------------------------------
# 签发：同一时段只能一张回执
# ---------------------------------------------------------------------------
class TestSigning:
    def _two_applications(self):
        first, _ = survey.submit_application(
            1, 1, "2026-12-15", "上午", contact_id=1, guide_confirmed=True)
        second, _ = survey.submit_application(
            2, 1, "2026-12-15", "上午", applicant="李明", materials_complete=True)
        return first, second

    def test_signing_issues_receipt_for_first_applicant(self):
        first, _ = self._two_applications()
        signed, message = survey.sign_application(int(first["id"]), signer="社区联络员 罗晓梅")
        assert signed is not None, message
        assert signed["status"] == "已签发"
        assert signed["回执编号"].startswith("KC-2026-")

    def test_second_application_becomes_slot_conflict(self):
        first, second = self._two_applications()
        survey.sign_application(int(first["id"]), signer="社区联络员 罗晓梅")
        blocked, message = survey.sign_application(int(second["id"]), signer="社区联络员 罗晓梅")
        assert blocked is None
        stored = store.find("_site_survey", int(second["id"]))
        assert stored["status"] == "时段冲突"
        assert stored["abnormal"] is True
        assert "KC-2026-" in stored["冲突说明"]

    def test_only_one_receipt_exists_for_slot(self):
        first, second = self._two_applications()
        survey.sign_application(int(first["id"]), signer="社区联络员 罗晓梅")
        survey.sign_application(int(second["id"]), signer="社区联络员 罗晓梅")
        receipts = [
            row for row in store.rows("_site_survey")
            if row.get("勘察日期") == "2026-12-15" and row.get("回执编号")
        ]
        assert len(receipts) == 1

    def test_application_without_materials_or_guide_cannot_be_signed(self):
        application, _ = survey.submit_application(2, 1, "2026-12-15", "上午", applicant="李明")
        signed, message = survey.sign_application(int(application["id"]))
        assert signed is None
        assert "不符合签发条件" in message

    def test_signing_requires_community_liaison(self):
        first, _ = self._two_applications()
        signed, message = survey.sign_application(int(first["id"]), signer="科研项目负责人")
        assert signed is None
        assert "社区联络员" in message

    def test_slot_with_existing_receipt_cannot_be_signed_again(self):
        # 种子数据中 12-08 上午有甲、乙两份申请；先签乙，再签甲应被拒
        signed, _ = survey.sign_application(2, signer="社区联络员 罗晓梅")
        assert signed is not None
        blocked, message = survey.sign_application(1, signer="社区联络员 罗晓梅")
        assert blocked is None
        assert "只能签发一张" in message

    def test_cancelled_application_frees_slot(self):
        first, _ = self._two_applications()
        survey.cancel_application(int(first["id"]), reason="项目改期")
        signed, message = survey.sign_application(int(_id_of_pending(2, "2026-12-15")), signer="社区联络员 罗晓梅")
        assert signed is not None, message


def _id_of_pending(project_id: int, survey_date: str) -> int:
    for row in store.rows("_site_survey"):
        if (row.get("项目ID") == project_id and row.get("勘察日期") == survey_date
                and row.get("status") == "待签发"):
            return int(row["id"])
    raise AssertionError("未找到待签发申请")


# ---------------------------------------------------------------------------
# 候补续查
# ---------------------------------------------------------------------------
class TestCandidates:
    def test_candidates_keep_original_criteria(self):
        result, _ = search(2)
        first, _ = survey.submit_application(
            1, 1, "2026-12-15", "上午", contact_id=1, guide_confirmed=True)
        survey.sign_application(int(first["id"]), signer="社区联络员 罗晓梅")

        candidates, message = survey.search_candidates(result["搜索ID"])
        assert candidates is not None, message
        assert candidates["检索条件"]["拟调查地点"] == "云顶山北坡"
        assert candidates["检索条件"]["项目日期起"] == "2026-12-01"
        assert candidates["检索条件"]["项目日期止"] == "2026-12-31"
        assert candidates["检索条件"]["研究期"] == "2026.09—2028.09"
        dates = {(slot["日期"], slot["时段"]) for slot in candidates["候选时段"]}
        assert ("2026-12-15", "上午") not in dates
        assert ("2026-12-15", "下午") in dates
        assert all(slot["状态"] == "可预约" for slot in candidates["候选时段"])

    def test_unknown_search_is_rejected(self):
        candidates, message = survey.search_candidates(999)
        assert candidates is None
        assert "不存在" in message


# ---------------------------------------------------------------------------
# 核验、结果与计划调整
# ---------------------------------------------------------------------------
class TestVerificationAndPlan:
    def _signed(self):
        signed, _ = survey.sign_application(2, signer="社区联络员 罗晓梅")
        return signed

    def test_verify_requires_matching_date(self):
        signed = self._signed()
        blocked, message = survey.verify_application(
            int(signed["id"]), verifier="社区联络员 罗晓梅", actual_date="2026-12-15")
        assert blocked is None
        assert "不能改为" in message

    def test_verify_requires_receipt(self):
        blocked, message = survey.verify_application(1, verifier="社区联络员 罗晓梅")
        assert blocked is None
        assert "只有已签发" in message

    def test_verify_then_record_result_then_adjust_plan(self):
        signed = self._signed()
        verified, message = survey.verify_application(
            int(signed["id"]), verifier="社区联络员 罗晓梅", actual_date="2026-12-08")
        assert verified is not None, message
        assert verified["status"] == "已核验"

        done, message = survey.record_survey_result(
            int(signed["id"]), "样区北侧发现新鲜活动痕迹", actor="李明")
        assert done is not None, message
        assert done["status"] == "已完成"

        adjustment, message = survey.adjust_research_plan(
            int(signed["id"]), actor="李明", project_id=2,
            adjustment="下季度在北坡东侧增设两个监测点")
        assert adjustment is not None, message
        project = store.find("research", 2)
        assert "增设两个监测点" in project["阶段成果"]
        assert project["项目状态"] == "野外安排已按勘察回执调整"

    def test_other_project_cannot_reuse_receipt(self):
        signed = self._signed()
        survey.verify_application(int(signed["id"]), verifier="社区联络员 罗晓梅")
        survey.record_survey_result(int(signed["id"]), "完成", actor="李明")
        adjustment, message = survey.adjust_research_plan(
            int(signed["id"]), actor="张明", project_id=1, adjustment="挪用别人的许可")
        assert adjustment is None
        assert "只对" in message

    def test_non_owner_cannot_adjust_project(self):
        signed = self._signed()
        survey.verify_application(int(signed["id"]), verifier="社区联络员 罗晓梅")
        survey.record_survey_result(int(signed["id"]), "完成", actor="李明")
        adjustment, message = survey.adjust_research_plan(
            int(signed["id"]), actor="王五", project_id=2, adjustment="别人代改")
        assert adjustment is None
        assert "只有项目负责人" in message

    def test_old_receipt_cannot_be_used_for_other_date(self):
        signed = self._signed()
        survey.verify_application(int(signed["id"]), verifier="社区联络员 罗晓梅")
        survey.record_survey_result(int(signed["id"]), "完成", actor="李明")
        adjustment, message = survey.adjust_research_plan(
            int(signed["id"]), actor="李明", project_id=2,
            adjustment="挪到别的日子", survey_date="2026-12-15")
        assert adjustment is None
        assert "仅确认" in message

    def test_adjustment_requires_verified_receipt(self):
        signed = self._signed()
        adjustment, message = survey.adjust_research_plan(
            int(signed["id"]), actor="李明", project_id=2, adjustment="提前调整")
        assert adjustment is None
        assert "尚未核验" in message


# ---------------------------------------------------------------------------
# 回执回看
# ---------------------------------------------------------------------------
class TestReceiptLookup:
    def test_detail_contains_criteria_and_contact(self):
        signed, _ = survey.sign_application(2, signer="社区联络员 罗晓梅")
        detail, message = survey.application_detail(int(signed["id"]))
        assert detail is not None, message
        assert detail["搜索条件"]["拟调查地点"] == "云顶山北坡"
        assert detail["社区联系"]["社区名称"] == "云顶山麓光明村"
        assert detail["回执"]["回执编号"] == signed["回执编号"]

    def test_receipt_lookup_by_number(self):
        signed, _ = survey.sign_application(2, signer="社区联络员 罗晓梅")
        detail, message = survey.find_receipt(signed["回执编号"])
        assert detail is not None, message
        assert detail["回执"]["项目名称"] == "高山湿地碳汇功能评估"

    def test_unknown_receipt_returns_none(self):
        detail, message = survey.find_receipt("KC-2026-9999")
        assert detail is None
        assert "不存在" in message
