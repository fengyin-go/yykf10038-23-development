<template>
  <section class="page survey-page">
    <header class="page-head">
      <div>
        <h2>科研样区场地勘察</h2>
        <p class="page-desc">
          按拟调查地点和项目日期检索可预约样区，向社区共管申请独占勘察时段；
          社区联络员在事项列表签发场地勘察回执，凭回执核验进场。
        </p>
      </div>
      <div class="page-actions">
        <button class="btn" data-testid="refresh" type="button" @click="refreshAll">刷新事项</button>
      </div>
    </header>

    <p v-if="errorMessage" class="error-text" data-testid="error">{{ errorMessage }}</p>
    <p v-if="noticeMessage" class="notice-text" data-testid="notice">{{ noticeMessage }}</p>

    <section class="survey-block">
      <h3>1. 检索可预约样区</h3>
      <form class="analysis-form" data-testid="search-form" @submit.prevent="doSearch">
        <label>
          <span>科研项目</span>
          <select v-model="searchForm.projectId" data-testid="search-project" @change="syncProjectPeriod">
            <option v-for="project in projects" :key="project.id" :value="String(project.id)">
              {{ project.项目名称 }}（{{ project.项目负责人 || '未登记负责人' }}）
            </option>
          </select>
        </label>
        <label>
          <span>拟调查地点</span>
          <input v-model="searchForm.location" data-testid="search-location" placeholder="如：云顶山北坡" />
        </label>
        <label>
          <span>项目日期起</span>
          <input v-model="searchForm.dateFrom" type="date" data-testid="search-date-from" />
        </label>
        <label>
          <span>项目日期止</span>
          <input v-model="searchForm.dateTo" type="date" data-testid="search-date-to" />
        </label>
        <button class="btn primary" data-testid="search-submit" type="submit" :disabled="searching">
          {{ searching ? '检索中…' : '检索可预约样区' }}
        </button>
      </form>
      <p class="muted-line">
        研究期：{{ currentProject?.起止时间 || '—' }}
        （检索日期会与项目研究期取交集，项目日期之外不返回结果）
      </p>

      <div v-if="searchResult" data-testid="search-result">
        <p class="muted-line">
          检索条件 #{{ searchResult.搜索ID }}：{{ searchResult.检索条件.拟调查地点 }} ·
          {{ searchResult.检索条件.项目日期起 }} 至 {{ searchResult.检索条件.项目日期止 }} ·
          共 {{ searchResult.候选时段数 }} 个可预约时段
        </p>
        <table class="data-table">
          <thead>
            <tr>
              <th>样区</th><th>拟调查地点</th><th>所属社区</th><th>向导</th><th>可约时段</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="plot in searchResult.样区" :key="plot.样区ID" :data-testid="`plot-${plot.样区ID}`">
              <td>{{ plot.样区编号 }} {{ plot.样区名称 }}</td>
              <td>{{ plot.拟调查地点 }}</td>
              <td>{{ plot.社区名称 }} / {{ plot.社区联系人 }}</td>
              <td>{{ plot.向导 }}</td>
              <td class="slot-cell">
                <button
                  v-for="slot in plot.可约时段"
                  :key="`${slot.日期}-${slot.时段}`"
                  class="slot-chip"
                  :class="slotClass(slot)"
                  type="button"
                  :disabled="slot.状态 !== '可预约'"
                  :data-testid="`slot-${plot.样区ID}-${slot.日期}-${slot.时段}`"
                  @click="openBooking(plot, slot)"
                >
                  {{ slot.日期 }} {{ slot.时段 }} · {{ slot.状态 }}
                </button>
              </td>
            </tr>
            <tr v-if="!searchResult.样区.length">
              <td colspan="5" class="empty-state">该地点和日期区间内没有可预约样区</td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>

    <section class="survey-block">
      <h3>2. 保留的检索条件（时段被占后按原条件续查候补）</h3>
      <table class="data-table" data-testid="search-history">
        <thead>
          <tr><th>检索ID</th><th>项目</th><th>拟调查地点</th><th>日期区间</th><th>研究期</th><th>检索时间</th><th>操作</th></tr>
        </thead>
        <tbody>
          <tr v-for="item in searches" :key="`${item.搜索ID}-${item.检索时间}`">
            <td>{{ item.搜索ID }}</td>
            <td>{{ item.项目名称 }}</td>
            <td>{{ item.拟调查地点 }}</td>
            <td>{{ item.项目日期起 }} 至 {{ item.项目日期止 }}</td>
            <td>{{ item.研究期 }}</td>
            <td>{{ item.检索时间 }}</td>
            <td>
              <button class="link" type="button" data-testid="continue-search" @click="continueSearch(item)">
                续查候补
              </button>
            </td>
          </tr>
          <tr v-if="!searches.length">
            <td colspan="7" class="empty-state">还没有留存检索条件</td>
          </tr>
        </tbody>
      </table>

      <div v-if="candidateResult" class="candidate-panel" data-testid="candidate-panel">
        <p>
          按原条件「{{ candidateResult.检索条件.拟调查地点 }} ·
          {{ candidateResult.检索条件.项目日期起 }} 至 {{ candidateResult.检索条件.项目日期止 }}」
          续查到 {{ candidateResult.候选时段.length }} 个候补时段。
        </p>
        <table class="data-table">
          <thead><tr><th>日期</th><th>时段</th><th>样区</th><th>社区</th><th>操作</th></tr></thead>
          <tbody>
            <tr v-for="slot in candidateResult.候选时段" :key="`${slot.样区ID}-${slot.日期}-${slot.时段}`">
              <td>{{ slot.日期 }}</td>
              <td>{{ slot.时段 }}</td>
              <td>{{ slot.样区编号 }} {{ slot.样区名称 }}</td>
              <td>{{ slot.社区名称 }}</td>
              <td>
                <button
                  class="link"
                  type="button"
                  @click="openBooking(candidateResult.样区.find((p) => p.样区ID === slot.样区ID)!, slot, candidateResult.搜索ID)"
                >
                  申请该时段
                </button>
              </td>
            </tr>
            <tr v-if="!candidateResult.候选时段.length">
              <td colspan="5" class="empty-state">原条件下暂无候补时段，可调整日期后重新检索</td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>

    <section class="survey-block">
      <h3>3. 社区联络员事项列表（签发场地勘察回执 / 凭回执核验）</h3>
      <div class="filter-bar">
        <label class="filter-item">
          <span>按状态筛选</span>
          <select v-model="statusFilter" data-testid="status-filter">
            <option value="">全部</option>
            <option v-for="status in applicationStatuses" :key="status" :value="status">{{ status }}</option>
          </select>
        </label>
      </div>
      <table class="data-table" data-testid="application-list">
        <thead>
          <tr>
            <th>申请编号</th><th>项目</th><th>样区</th><th>勘察时段</th><th>社区</th>
            <th>材料</th><th>向导</th><th>状态</th><th>回执</th><th>操作</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="item in filteredApplications" :key="item.申请ID" :data-testid="`application-${item.申请ID}`">
            <td>{{ item.申请编号 }}</td>
            <td>{{ item.项目名称 }}</td>
            <td>{{ item.样区编号 }} {{ item.样区名称 }}</td>
            <td>{{ item.勘察日期 }} {{ item.勘察时段 }}</td>
            <td>{{ item.社区名称 }}</td>
            <td>{{ item.材料状态 }}</td>
            <td>{{ item.向导状态 }}</td>
            <td>
              <span class="status-pill" :class="`status-${item.状态}`">{{ item.状态 }}</span>
              <small v-if="item.冲突说明" class="conflict-note">{{ item.冲突说明 }}</small>
            </td>
            <td>{{ item.回执编号 || '—' }}</td>
            <td class="row-actions">
              <button
                v-if="item.状态 === '待签发'"
                class="link"
                type="button"
                :data-testid="`sign-${item.申请ID}`"
                @click="signApplication(item)"
              >
                签发回执
              </button>
              <button
                v-if="item.状态 === '已签发'"
                class="link"
                type="button"
                :data-testid="`verify-${item.申请ID}`"
                @click="verifyApplication(item)"
              >
                核验进场
              </button>
              <button
                v-if="item.状态 === '已核验' || item.状态 === '已完成'"
                class="link"
                type="button"
                :data-testid="`result-${item.申请ID}`"
                @click="openResult(item)"
              >
                勘察结果
              </button>
              <button class="link" type="button" :data-testid="`detail-${item.申请ID}`" @click="openDetail(item.申请ID)">
                回执回看
              </button>
            </td>
          </tr>
          <tr v-if="!filteredApplications.length">
            <td colspan="10" class="empty-state">没有符合条件的勘察事项</td>
          </tr>
        </tbody>
      </table>
    </section>

    <!-- 预约申请 -->
    <div v-if="booking" class="modal-backdrop" data-testid="booking-modal">
      <form class="modal" @submit.prevent="submitBooking">
        <h3>申请独占勘察时段</h3>
        <p class="muted-line">
          {{ booking.plot.样区编号 }} {{ booking.plot.样区名称 }} ·
          {{ booking.slot.日期 }} {{ booking.slot.时段 }} · 社区：{{ booking.plot.社区名称 }}
        </p>
        <label class="create-field">
          <span>申请人</span>
          <input v-model="bookingForm.applicant" data-testid="booking-applicant" required />
        </label>
        <label class="create-field">
          <span>社区沟通内容（原社区联系，将随申请留痕并在回执上回看）</span>
          <textarea v-model="bookingForm.contactSummary" data-testid="booking-contact" rows="3" />
        </label>
        <label class="check-field">
          <input v-model="bookingForm.guideConfirmed" type="checkbox" data-testid="booking-guide" />
          <span>已与社区向导约好当日带路</span>
        </label>
        <label class="check-field">
          <input v-model="bookingForm.materialsComplete" type="checkbox" data-testid="booking-materials" />
          <span>预约材料已交齐</span>
        </label>
        <label class="create-field">
          <span>申请说明</span>
          <input v-model="bookingForm.summary" data-testid="booking-summary" placeholder="如：例行样区勘察" />
        </label>
        <p v-if="bookingError" class="error-text">{{ bookingError }}</p>
        <div class="page-actions">
          <button class="btn" type="button" @click="booking = null">取消</button>
          <button class="btn primary" data-testid="booking-submit" type="submit" :disabled="bookingSubmitting">
            {{ bookingSubmitting ? '提交中…' : '提交勘察申请' }}
          </button>
        </div>
      </form>
    </div>

    <!-- 回执回看 -->
    <div v-if="detail" class="modal-backdrop" data-testid="detail-modal">
      <div class="modal wide">
        <h3>场地勘察回执 {{ detail.回执.回执编号 || detail.回执.申请编号 }}</h3>
        <p class="muted-line">
          状态：{{ detail.回执.状态 }} · 项目：{{ detail.回执.项目名称 }}（{{ detail.回执.项目负责人 }}）
          · 样区：{{ detail.回执.样区名称 }} · 许可时段：{{ detail.回执.勘察日期 }} {{ detail.回执.勘察时段 }}
        </p>
        <div class="detail-grid">
          <section>
            <h4>搜索条件（检索时留存）</h4>
            <dl class="detail-list" data-testid="detail-criteria">
              <dt>检索ID</dt><dd>{{ detail.搜索条件.搜索ID ?? '—' }}</dd>
              <dt>拟调查地点</dt><dd>{{ detail.搜索条件.拟调查地点 }}</dd>
              <dt>项目日期</dt><dd>{{ detail.搜索条件.项目日期起 }} 至 {{ detail.搜索条件.项目日期止 }}</dd>
              <dt>研究期</dt><dd>{{ detail.搜索条件.研究期 }}</dd>
              <dt>检索时间</dt><dd>{{ detail.搜索条件.检索时间 }}</dd>
            </dl>
          </section>
          <section>
            <h4>原社区联系</h4>
            <dl class="detail-list" data-testid="detail-contact">
              <dt>社区</dt><dd>{{ detail.社区联系.社区名称 }}</dd>
              <dt>联络员</dt><dd>{{ detail.社区联系.社区联络员 }}</dd>
              <dt>向导</dt><dd>{{ detail.社区联系.向导 }}（{{ detail.社区联系.向导确认 ? '已确认' : '未确认' }}）</dd>
              <dt>联系内容</dt><dd>{{ detail.社区联系.联系内容 }}</dd>
              <dt>联系时间</dt><dd>{{ detail.社区联系.联系时间 || '—' }}</dd>
            </dl>
          </section>
          <section>
            <h4>签发与进场</h4>
            <dl class="detail-list">
              <dt>材料/向导</dt><dd>{{ detail.回执.材料状态 }} / {{ detail.回执.向导状态 }}</dd>
              <dt>签发</dt><dd>{{ detail.回执.签发人 || '—' }} {{ detail.回执.签发时间 }}</dd>
              <dt>核验</dt><dd>{{ detail.回执.核验人 || '—' }} {{ detail.回执.核验时间 }}</dd>
              <dt>勘察结果</dt><dd>{{ detail.回执.勘察结果 || '—' }}</dd>
            </dl>
          </section>
          <section>
            <h4>本项目野外安排调整</h4>
            <ul class="adjust-list">
              <li v-for="row in detail.计划调整" :key="String(row.id)">
                {{ row.调整时间 }}：{{ row.调整内容 }}（{{ row.调整人 }}）
              </li>
              <li v-if="!detail.计划调整.length" class="muted-line">尚未登记调整</li>
            </ul>
          </section>
        </div>
        <div class="page-actions">
          <button class="btn" data-testid="detail-close" type="button" @click="detail = null">关闭</button>
        </div>
      </div>
    </div>

    <!-- 勘察结果 / 项目计划调整 -->
    <div v-if="resultTarget" class="modal-backdrop" data-testid="result-modal">
      <form class="modal" @submit.prevent="submitResult">
        <h3>勘察结果：{{ resultTarget.回执编号 || resultTarget.申请编号 }}</h3>
        <p class="muted-line">{{ resultTarget.项目名称 }} · {{ resultTarget.样区名称 }} · {{ resultTarget.勘察日期 }} {{ resultTarget.勘察时段 }}</p>
        <label v-if="resultTarget.状态 === '已核验'" class="create-field">
          <span>现场勘察结果</span>
          <textarea v-model="resultForm.findings" data-testid="result-findings" rows="3" required />
        </label>
        <label class="create-field">
          <span>依据勘察结果调整本项目野外安排</span>
          <textarea v-model="resultForm.adjustment" data-testid="result-adjustment" rows="3" placeholder="如：下季度在样区东侧增设两个监测点" />
        </label>
        <label class="create-field">
          <span>操作人（须为项目负责人）</span>
          <input v-model="resultForm.actor" data-testid="result-actor" required />
        </label>
        <p v-if="resultTarget.状态 === '已核验'" class="muted-line">
          登记结果后，可再提交野外安排调整；调整只对本项目生效。
        </p>
        <p v-if="resultError" class="error-text">{{ resultError }}</p>
        <div class="page-actions">
          <button class="btn" type="button" @click="resultTarget = null">取消</button>
          <button class="btn primary" data-testid="result-submit" type="submit" :disabled="resultSubmitting">
            {{ resultSubmitting ? '提交中…' : '提交' }}
          </button>
        </div>
      </form>
    </div>
  </section>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'

import {
  adjustSurveyPlan,
  loadSurveyApplications,
  loadSurveyCandidates,
  loadSurveyDetail,
  loadSurveySearches,
  listEntries,
  recordSurveyResult,
  searchSurveyPlots,
  signSurveyApplication,
  submitSurveyApplication,
  submitSurveyContact,
  verifySurveyApplication,
} from '@/api/backend-service'
import type {
  SurveyApplication,
  SurveyCandidateResult,
  SurveyCriteria,
  SurveyPlot,
  SurveySearchResult,
  SurveySlot,
} from '@/api/backend-service'
import type { EntryRow } from '@/data/types'

const projects = ref<EntryRow[]>([])
const searches = ref<SurveyCriteria[]>([])
const applications = ref<SurveyApplication[]>([])
const searchResult = ref<SurveySearchResult | null>(null)
const candidateResult = ref<SurveyCandidateResult | null>(null)
const errorMessage = ref('')
const noticeMessage = ref('')
const searching = ref(false)
const statusFilter = ref('')
const applicationStatuses = ['待签发', '已签发', '已核验', '已完成', '时段冲突', '已作废']

const searchForm = ref({
  projectId: '1',
  location: '云顶山北坡',
  dateFrom: '2026-12-01',
  dateTo: '2026-12-31',
})

const currentProject = computed(() => projects.value.find((p) => String(p.id) === searchForm.value.projectId))

const filteredApplications = computed(() =>
  applications.value.filter((item) => !statusFilter.value || item.状态 === statusFilter.value),
)

const booking = ref<{ plot: SurveyPlot; slot: SurveySlot; searchId?: number } | null>(null)
const bookingForm = ref({ applicant: '', contactSummary: '', guideConfirmed: false, materialsComplete: false, summary: '' })
const bookingError = ref('')
const bookingSubmitting = ref(false)

const detail = ref<Awaited<ReturnType<typeof loadSurveyDetail>> | null>(null)

const resultTarget = ref<SurveyApplication | null>(null)
const resultForm = ref({ findings: '', adjustment: '', actor: '' })
const resultError = ref('')
const resultSubmitting = ref(false)

function setNotice(message: string) {
  noticeMessage.value = message
  errorMessage.value = ''
}

function setError(error: unknown, fallback: string) {
  errorMessage.value = error instanceof Error ? error.message : fallback
  noticeMessage.value = ''
}

function syncProjectPeriod() {
  const project = currentProject.value
  if (!project) return
  const match = String(project.起止时间 || '').match(/^(\d{4})\.(\d{1,2}).*?(\d{4})\.(\d{1,2})/)
  if (!match) return
  const [, y1, m1, y2, m2] = match
  searchForm.value.dateFrom = `${y1}-${String(m1).padStart(2, '0')}-01`
  const lastDay = new Date(Number(y2), Number(m2), 0).getDate()
  searchForm.value.dateTo = `${y2}-${String(m2).padStart(2, '0')}-${lastDay}`
}

async function doSearch() {
  searching.value = true
  errorMessage.value = ''
  noticeMessage.value = ''
  try {
    const payload = await searchSurveyPlots({
      project_id: searchForm.value.projectId,
      location: searchForm.value.location,
      date_from: searchForm.value.dateFrom,
      date_to: searchForm.value.dateTo,
      searcher: String(currentProject.value?.项目负责人 || ''),
    })
    if (!payload.ok) throw new Error(payload.message)
    searchResult.value = payload.result
    candidateResult.value = null
    setNotice(payload.message)
    await loadSearches()
  } catch (error) {
    setError(error, '可预约样区检索失败')
  } finally {
    searching.value = false
  }
}

async function loadSearches() {
  const payload = await loadSurveySearches()
  searches.value = payload.searches
}

async function continueSearch(item: SurveyCriteria) {
  errorMessage.value = ''
  try {
    const payload = await loadSurveyCandidates(Number(item.搜索ID))
    candidateResult.value = payload.result
    setNotice(payload.message)
  } catch (error) {
    setError(error, '候补时段检索失败')
  }
}

function slotClass(slot: SurveySlot) {
  return {
    'slot-free': slot.状态 === '可预约',
    'slot-taken': slot.状态 === '已占用',
    'slot-own': slot.状态 === '本项目已申请',
  }
}

function openBooking(plot: SurveyPlot, slot: SurveySlot, searchId?: number) {
  booking.value = { plot, slot, searchId }
  bookingError.value = ''
  bookingForm.value = {
    applicant: String(currentProject.value?.项目负责人 || ''),
    contactSummary: '',
    guideConfirmed: false,
    materialsComplete: false,
    summary: '',
  }
}

async function submitBooking() {
  if (!booking.value) return
  bookingSubmitting.value = true
  bookingError.value = ''
  try {
    const projectId = Number(searchForm.value.projectId)
    let contactId: number | undefined
    if (bookingForm.value.contactSummary.trim()) {
      const contact = await submitSurveyContact({
        project_id: projectId,
        plot_id: booking.value.plot.样区ID,
        summary: bookingForm.value.contactSummary,
        guide_confirmed: bookingForm.value.guideConfirmed,
        submitted_by: bookingForm.value.applicant,
      })
      if (!contact.ok) throw new Error(contact.message)
      contactId = Number(contact.entry?.id)
    }
    const payload = await submitSurveyApplication({
      project_id: projectId,
      plot_id: booking.value.plot.样区ID,
      survey_date: booking.value.slot.日期,
      period: booking.value.slot.时段,
      search_id: booking.value.searchId ?? searchResult.value?.搜索ID,
      contact_id: contactId,
      applicant: bookingForm.value.applicant,
      guide_confirmed: bookingForm.value.guideConfirmed,
      materials_complete: bookingForm.value.materialsComplete,
      summary: bookingForm.value.summary,
    })
    if (!payload.ok) throw new Error(payload.message)
    booking.value = null
    setNotice(payload.message)
    await searchAgainSilently()
    await refreshApplications()
    await loadSearches()
  } catch (error) {
    bookingError.value = error instanceof Error ? error.message : '勘察申请提交失败'
  } finally {
    bookingSubmitting.value = false
  }
}

async function searchAgainSilently() {
  try {
    const payload = await searchSurveyPlots({
      project_id: searchForm.value.projectId,
      location: searchForm.value.location,
      date_from: searchForm.value.dateFrom,
      date_to: searchForm.value.dateTo,
    })
    if (payload.ok) searchResult.value = payload.result
  } catch {
    /* 结果刷新失败不覆盖主提示 */
  }
}

async function refreshApplications() {
  const payload = await loadSurveyApplications()
  applications.value = payload.items
}

async function refreshAll() {
  errorMessage.value = ''
  try {
    await Promise.all([loadProjects(), loadSearches(), refreshApplications()])
  } catch (error) {
    setError(error, '事项刷新失败')
  }
}

async function loadProjects() {
  const payload = await listEntries('research', {})
  projects.value = payload.items.filter((item) => item.status !== '已结题')
  if (!projects.value.some((item) => String(item.id) === searchForm.value.projectId)) {
    searchForm.value.projectId = String(projects.value[0]?.id ?? '')
  }
  syncProjectPeriod()
}

async function signApplication(item: SurveyApplication) {
  errorMessage.value = ''
  try {
    const payload = await signSurveyApplication(item.申请ID, { signer: item.社区联系人 })
    if (!payload.ok) throw new Error(payload.message)
    setNotice(payload.message)
    await Promise.all([refreshApplications(), searchAgainSilently()])
  } catch (error) {
    setError(error, '回执签发失败')
  }
}

async function verifyApplication(item: SurveyApplication) {
  const actualDate = window.prompt('核验进场的实际日期（须与回执一致）', item.勘察日期) ?? ''
  if (!actualDate) return
  errorMessage.value = ''
  try {
    const payload = await verifySurveyApplication(item.申请ID, {
      verifier: item.社区联系人,
      actual_date: actualDate,
    })
    if (!payload.ok) throw new Error(payload.message)
    setNotice(payload.message)
    await refreshApplications()
  } catch (error) {
    setError(error, '回执核验失败')
  }
}

function openResult(item: SurveyApplication) {
  resultTarget.value = item
  resultForm.value = { findings: item.勘察结果 || '', adjustment: '', actor: item.项目负责人 || '' }
  resultError.value = ''
}

async function submitResult() {
  if (!resultTarget.value) return
  resultSubmitting.value = true
  resultError.value = ''
  try {
    const target = resultTarget.value
    if (target.状态 === '已核验') {
      const result = await recordSurveyResult(target.申请ID, {
        findings: resultForm.value.findings,
        actor: resultForm.value.actor,
      })
      if (!result.ok) throw new Error(result.message)
    }
    if (resultForm.value.adjustment.trim()) {
      const adjusted = await adjustSurveyPlan(target.申请ID, {
        actor: resultForm.value.actor,
        project_id: target.项目ID,
        adjustment: resultForm.value.adjustment,
      })
      if (!adjusted.ok) throw new Error(adjusted.message)
      setNotice(adjusted.message)
    } else {
      setNotice('勘察结果已登记')
    }
    resultTarget.value = null
    await Promise.all([refreshApplications(), loadProjects(), loadSearches()])
  } catch (error) {
    resultError.value = error instanceof Error ? error.message : '勘察结果提交失败'
  } finally {
    resultSubmitting.value = false
  }
}

async function openDetail(applicationId: number) {
  errorMessage.value = ''
  try {
    detail.value = await loadSurveyDetail(applicationId)
  } catch (error) {
    setError(error, '回执回看失败')
  }
}

onMounted(async () => {
  try {
    await Promise.all([loadProjects(), loadSearches(), refreshApplications()])
  } catch (error) {
    setError(error, '场地勘察数据加载失败')
  }
})
</script>
