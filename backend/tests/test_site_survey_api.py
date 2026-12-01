"""场地勘察 API 集成测试：覆盖检索 → 申请 → 签发 → 核验 → 计划调整全流程。"""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient


@pytest.fixture(autouse=True)
def fresh_store():
    from app.store import store

    store.reset()
    yield
    store.reset()


def sign(client: TestClient, application_id: int, signer: str = "社区联络员 罗晓梅"):
    return client.post(
        f"/api/site-survey/applications/{application_id}/sign", json={"signer": signer})


class TestSearchAPI:
    def test_search_returns_plots_and_criteria(self, client: TestClient):
        resp = client.get(
            "/api/site-survey/plots",
            params={"project_id": 1, "location": "云顶山北坡",
                    "date_from": "2026-12-01", "date_to": "2026-12-31"},
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body["ok"] is True
        assert body["result"]["检索条件"]["拟调查地点"] == "云顶山北坡"
        assert body["result"]["样区"][0]["社区名称"] == "云顶山麓光明村"

    def test_search_without_location_returns_not_ok(self, client: TestClient):
        resp = client.get("/api/site-survey/plots", params={"project_id": 1, "location": ""})
        assert resp.status_code == 200
        body = resp.json()
        assert body["ok"] is False
        assert body["result"] is None

    def test_search_history_and_candidates(self, client: TestClient):
        client.get(
            "/api/site-survey/plots",
            params={"project_id": 1, "location": "云顶山北坡"},
        )
        history = client.get("/api/site-survey/searches", params={"project_id": 1}).json()
        assert history["searches"]
        search_id = history["searches"][0]["搜索ID"]

        sign(client, 2)
        candidates = client.get(f"/api/site-survey/searches/{search_id}/candidates")
        assert candidates.status_code == 200
        body = candidates.json()
        assert body["result"]["检索条件"]["研究期"] == "2026.05—2028.05"
        slots = {(slot["日期"], slot["时段"]) for slot in body["result"]["候选时段"]}
        assert ("2026-12-08", "上午") not in slots

    def test_unknown_search_returns_404(self, client: TestClient):
        assert client.get("/api/site-survey/searches/999/candidates").status_code == 404


class TestApplicationAPI:
    def test_submit_contact_and_application(self, client: TestClient):
        contact = client.post("/api/site-survey/contacts", json={
            "project_id": 1, "plot_id": 1,
            "summary": "已与向导约好 12-15 上午带路", "guide_confirmed": True,
            "submitted_by": "张明",
        })
        assert contact.status_code == 200
        assert contact.json()["ok"] is True
        contact_id = contact.json()["entry"]["id"]

        resp = client.post("/api/site-survey/applications", json={
            "project_id": 1, "plot_id": 1, "survey_date": "2026-12-15", "period": "上午",
            "contact_id": contact_id, "applicant": "张明", "guide_confirmed": True,
        })
        assert resp.status_code == 200
        body = resp.json()
        assert body["ok"] is True
        assert body["entry"]["状态"] == "待签发"
        assert body["entry"]["社区联系"]["向导确认"] is True

    def test_two_projects_apply_for_same_slot(self, client: TestClient):
        first = client.post("/api/site-survey/applications", json={
            "project_id": 1, "plot_id": 1, "survey_date": "2026-12-15", "period": "上午",
            "contact_id": 1, "applicant": "张明", "guide_confirmed": True,
        }).json()
        second = client.post("/api/site-survey/applications", json={
            "project_id": 2, "plot_id": 1, "survey_date": "2026-12-15", "period": "上午",
            "applicant": "李明", "materials_complete": True,
        }).json()
        assert first["ok"] and second["ok"]
        assert first["entry"]["申请编号"] != second["entry"]["申请编号"]

    def test_application_for_occupied_slot_is_rejected(self, client: TestClient):
        sign(client, 2)
        resp = client.post("/api/site-survey/applications", json={
            "project_id": 1, "plot_id": 1, "survey_date": "2026-12-08", "period": "上午",
            "applicant": "张明",
        })
        body = resp.json()
        assert body["ok"] is False
        assert "续查候补" in body["message"]


class TestSignAndVerifyAPI:
    def test_signing_flow_issues_single_receipt(self, client: TestClient):
        first = sign(client, 1)
        assert first.json()["ok"] is True
        receipt_no = first.json()["entry"]["回执编号"]
        assert receipt_no.startswith("KC-2026-")

        second = sign(client, 2)
        assert second.json()["ok"] is False
        assert "只能签发一张" in second.json()["message"]

        listed = client.get("/api/site-survey/applications").json()
        statuses = {item["申请ID"]: item["状态"] for item in listed["items"]}
        assert statuses[1] == "已签发"
        assert statuses[2] == "时段冲突"

    def test_verify_requires_matching_date(self, client: TestClient):
        sign(client, 2)
        rejected = client.post("/api/site-survey/applications/2/verify", json={
            "verifier": "社区联络员 罗晓梅", "actual_date": "2026-12-15",
        })
        assert rejected.json()["ok"] is False

        accepted = client.post("/api/site-survey/applications/2/verify", json={
            "verifier": "社区联络员 罗晓梅", "actual_date": "2026-12-08",
        })
        assert accepted.json()["ok"] is True
        assert accepted.json()["entry"]["状态"] == "已核验"

    def test_verify_unissued_application_is_rejected(self, client: TestClient):
        resp = client.post("/api/site-survey/applications/1/verify", json={
            "verifier": "社区联络员 罗晓梅",
        })
        assert resp.json()["ok"] is False

    def test_full_flow_result_and_plan_adjustment(self, client: TestClient):
        sign(client, 2)
        client.post("/api/site-survey/applications/2/verify", json={
            "verifier": "社区联络员 罗晓梅", "actual_date": "2026-12-08",
        })
        result = client.post("/api/site-survey/applications/2/result", json={
            "findings": "样区北侧发现新鲜活动痕迹", "actor": "李明",
        })
        assert result.json()["ok"] is True

        adjustment = client.post("/api/site-survey/applications/2/adjust-plan", json={
            "actor": "李明", "project_id": 2, "adjustment": "下季度增设两个监测点",
        })
        assert adjustment.json()["ok"] is True

        detail = client.get("/api/site-survey/applications/2").json()
        assert detail["回执"]["状态"] == "已完成"
        assert detail["回执"]["勘察结果"] == "样区北侧发现新鲜活动痕迹"
        assert detail["计划调整"][0]["调整内容"] == "下季度增设两个监测点"
        assert detail["搜索条件"]["拟调查地点"] == "云顶山北坡"
        assert detail["社区联系"]["社区名称"] == "云顶山麓光明村"

    def test_other_project_owner_cannot_adjust_plan(self, client: TestClient):
        sign(client, 2)
        client.post("/api/site-survey/applications/2/verify", json={
            "verifier": "社区联络员 罗晓梅",
        })
        client.post("/api/site-survey/applications/2/result", json={
            "findings": "完成", "actor": "李明",
        })
        resp = client.post("/api/site-survey/applications/2/adjust-plan", json={
            "actor": "张明", "project_id": 1, "adjustment": "挪用许可",
        })
        assert resp.json()["ok"] is False
        assert "只对" in resp.json()["message"]

    def test_receipt_lookup_by_number(self, client: TestClient):
        receipt_no = sign(client, 2).json()["entry"]["回执编号"]
        resp = client.get(f"/api/site-survey/receipts/{receipt_no}")
        assert resp.status_code == 200
        body = resp.json()
        assert body["回执"]["项目名称"] == "高山湿地碳汇功能评估"
        assert body["搜索条件"]["项目日期止"] == "2026-12-31"

    def test_unknown_receipt_returns_404(self, client: TestClient):
        assert client.get("/api/site-survey/receipts/KC-2026-9999").status_code == 404


class TestCancelAPI:
    def test_cancelled_application_leaves_list(self, client: TestClient):
        resp = client.post("/api/site-survey/applications/1/cancel", json={
            "actor": "张明", "reason": "项目改期",
        })
        assert resp.json()["ok"] is True
        listed = client.get("/api/site-survey/applications").json()
        states = {item["申请ID"]: item["状态"] for item in listed["items"]}
        assert states[1] == "已作废"

    def test_issued_receipt_cannot_be_cancelled(self, client: TestClient):
        sign(client, 2)
        resp = client.post("/api/site-survey/applications/2/cancel", json={"actor": "李明"})
        assert resp.json()["ok"] is False
