"""__NAME__领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class ResearchService(BaseModuleService):
    MODULE = "research"
    ENTITY = "合作项目"
    OPERATION_TERM = "跟踪进度"
    LIST_FIELDS = ["项目名称", "合作单位", "研究方向", "起止时间", "阶段成果", "研究人员", "项目负责人", "项目状态", "备注说明"]
    REQUIRED_FIELDS = ["项目名称", "合作单位", "研究方向"]
    STATUS_ORDER = ["草稿", "待跟踪", "进行中", "已结题"]
    ACTION_RULES = {"跟踪进度": "进行中", "调整计划": "待跟踪", "结题归档": "已结题"}
    NEGATIVE_ACTIONS = []
