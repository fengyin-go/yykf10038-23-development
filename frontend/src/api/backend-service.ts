import { request } from './client'
import { moduleMeta } from '@/data/modules'
import type { ActionResult, EntryRow, OverviewResult, PageResult } from '@/data/types'

export { moduleMeta }

export async function listEntries(
  key: string,
  filters: Record<string, string> = {},
): Promise<PageResult> {
  const query = new URLSearchParams(filters).toString()
  const response = await request(`/api/${key}?${query}`)
  if (!response.ok) throw new Error('业务数据读取失败')
  return await response.json()
}

export async function createEntry(
  key: string,
  values: Record<string, string>,
): Promise<ActionResult> {
  const response = await request(`/api/${key}`, {
    method: 'POST',
    body: JSON.stringify({ values }),
  })
  return await response.json()
}

export async function runAction(
  key: string,
  id: number,
  action: string,
): Promise<ActionResult> {
  const response = await request(`/api/${key}/${id}/actions`, {
    method: 'POST',
    body: JSON.stringify({ action }),
  })
  return await response.json()
}

export async function downloadEntries(
  key: string,
  filters: Record<string, string> = {},
): Promise<void> {
  const query = new URLSearchParams(filters).toString()
  const response = await request(`/api/${key}/export?${query}`)
  if (!response.ok) throw new Error('业务数据导出失败')
  const url = URL.createObjectURL(await response.blob())
  const anchor = document.createElement('a')
  anchor.href = url
  anchor.download = `${key}.csv`
  document.body.appendChild(anchor)
  anchor.click()
  document.body.removeChild(anchor)
  URL.revokeObjectURL(url)
}

export async function loadOverview(): Promise<OverviewResult> {
  const response = await request('/api/overview')
  if (!response.ok) throw new Error('运营概览读取失败')
  return await response.json()
}

// --- 跨模块联动 API ---

export async function loadCrossDashboard(): Promise<any> {
  const response = await request('/api/cross/dashboard')
  if (!response.ok) throw new Error('跨模块看板读取失败')
  return await response.json()
}

export async function loadRouteObservations(routeId: number): Promise<any> {
  const response = await request(`/api/cross/route/${routeId}/observations`)
  if (!response.ok) throw new Error('路线关联观测加载失败')
  return await response.json()
}

export async function loadRouteIllegalClues(routeId: number): Promise<any> {
  const response = await request(`/api/cross/route/${routeId}/illegal-clues`)
  if (!response.ok) throw new Error('路线关联线索加载失败')
  return await response.json()
}

export async function loadReportSummary(reportId: number): Promise<any> {
  const response = await request(`/api/cross/report/${reportId}/summary`)
  if (!response.ok) throw new Error('报告汇总加载失败')
  return await response.json()
}

// --- 科研样区场地勘察 API ---

export type SurveySlot = {
  日期: string
  时段: string
  状态: string
  占用项目?: string
  回执编号?: string
}

export type SurveyPlot = {
  样区ID: number
  样区编号: string
  样区名称: string
  拟调查地点: string
  所属区域: string
  面积: string
  主要植被: string
  社区共管ID: number
  社区名称: string
  社区联系人: string
  联系方式: string
  向导: string
  备注: string
  可约时段: SurveySlot[]
  可预约数: number
  已占用数: number
}

export type SurveyCriteria = {
  搜索ID: number | null
  项目ID: number
  项目名称: string
  拟调查地点: string
  项目日期起: string
  项目日期止: string
  研究期: string
  检索时间: string
  检索人: string
}

export type SurveySearchResult = {
  搜索ID: number
  检索条件: SurveyCriteria
  样区: SurveyPlot[]
  候选时段数: number
}

export type SurveyCandidateResult = {
  搜索ID: number
  检索条件: SurveyCriteria
  候选时段: (SurveySlot & {
    样区ID: number
    样区编号: string
    样区名称: string
    社区名称: string
    社区联系人: string
  })[]
  样区: SurveyPlot[]
}

export type SurveyApplication = {
  申请ID: number
  申请编号: string
  回执编号: string
  状态: string
  项目ID: number
  项目名称: string
  项目负责人: string
  样区ID: number
  样区编号: string
  样区名称: string
  拟调查地点: string
  勘察日期: string
  勘察时段: string
  社区名称: string
  社区联系人: string
  材料状态: string
  向导状态: string
  签发人: string
  签发时间: string
  核验人: string
  核验时间: string
  勘察结果: string
  冲突说明?: string
  搜索条件: SurveyCriteria
  社区联系: Record<string, unknown>
}

export type SurveyDetail = {
  回执: SurveyApplication
  记录: Record<string, unknown>
  项目: Record<string, unknown> | null
  样区: SurveyPlot | null
  搜索条件: SurveyCriteria
  社区联系: Record<string, unknown>
  计划调整: Record<string, unknown>[]
}

async function readJson(response: Response, fallback: string): Promise<any> {
  if (!response.ok) {
    let detail = fallback
    try {
      const body = await response.json()
      if (body?.detail) detail = body.detail
    } catch {
      /* 保持兜底文案 */
    }
    throw new Error(detail)
  }
  return await response.json()
}

export async function searchSurveyPlots(params: {
  project_id: number | string
  location: string
  date_from?: string
  date_to?: string
  searcher?: string
}): Promise<{ ok: boolean; message: string; result: SurveySearchResult | null }> {
  const query = new URLSearchParams(
    Object.entries(params).filter(([, value]) => value !== '' && value !== undefined) as [string, string][],
  ).toString()
  const response = await request(`/api/site-survey/plots?${query}`)
  return await readJson(response, '可预约样区检索失败')
}

export async function loadSurveySearches(projectId?: number): Promise<{ searches: SurveyCriteria[] }> {
  const query = projectId ? `?project_id=${projectId}` : ''
  return await readJson(await request(`/api/site-survey/searches${query}`), '检索条件读取失败')
}

export async function loadSurveyCandidates(
  searchId: number,
): Promise<{ ok: boolean; message: string; result: SurveyCandidateResult }> {
  return await readJson(
    await request(`/api/site-survey/searches/${searchId}/candidates`),
    '候补时段检索失败',
  )
}

export async function submitSurveyContact(
  payload: Record<string, unknown>,
): Promise<ActionResult & { entry?: Record<string, unknown> }> {
  return await readJson(
    await request('/api/site-survey/contacts', { method: 'POST', body: JSON.stringify(payload) }),
    '社区联系提交失败',
  )
}

export async function loadSurveyApplications(params: {
  project_id?: number
  status?: string
} = {}): Promise<{ items: SurveyApplication[]; total: number }> {
  const query = new URLSearchParams(
    Object.entries(params).filter(([, value]) => value !== undefined && value !== '') as [string, string][],
  ).toString()
  return await readJson(
    await request(`/api/site-survey/applications${query ? `?${query}` : ''}`),
    '勘察事项读取失败',
  )
}

export async function submitSurveyApplication(
  payload: Record<string, unknown>,
): Promise<ActionResult & { entry?: SurveyApplication }> {
  return await readJson(
    await request('/api/site-survey/applications', { method: 'POST', body: JSON.stringify(payload) }),
    '勘察申请提交失败',
  )
}

export async function loadSurveyDetail(applicationId: number): Promise<{ ok: boolean; message: string } & SurveyDetail> {
  return await readJson(
    await request(`/api/site-survey/applications/${applicationId}`),
    '回执回看失败',
  )
}

export async function loadSurveyReceipt(receiptNo: string): Promise<{ ok: boolean; message: string } & SurveyDetail> {
  return await readJson(
    await request(`/api/site-survey/receipts/${encodeURIComponent(receiptNo)}`),
    '回执查询失败',
  )
}

export async function signSurveyApplication(
  applicationId: number,
  payload: { signer?: string; remark?: string },
): Promise<ActionResult> {
  return await readJson(
    await request(`/api/site-survey/applications/${applicationId}/sign`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
    '回执签发失败',
  )
}

export async function cancelSurveyApplication(
  applicationId: number,
  payload: { actor?: string; reason?: string },
): Promise<ActionResult> {
  return await readJson(
    await request(`/api/site-survey/applications/${applicationId}/cancel`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
    '申请撤回失败',
  )
}

export async function verifySurveyApplication(
  applicationId: number,
  payload: { verifier?: string; actual_date?: string; result?: string },
): Promise<ActionResult> {
  return await readJson(
    await request(`/api/site-survey/applications/${applicationId}/verify`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
    '回执核验失败',
  )
}

export async function recordSurveyResult(
  applicationId: number,
  payload: { findings: string; actor?: string },
): Promise<ActionResult> {
  return await readJson(
    await request(`/api/site-survey/applications/${applicationId}/result`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
    '勘察结果登记失败',
  )
}

export async function adjustSurveyPlan(
  applicationId: number,
  payload: {
    actor: string
    project_id: number
    adjustment: string
    survey_date?: string
  },
): Promise<ActionResult> {
  return await readJson(
    await request(`/api/site-survey/applications/${applicationId}/adjust-plan`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
    '项目计划调整失败',
  )
}
