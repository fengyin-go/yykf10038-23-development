import { createRouter, createWebHistory } from 'vue-router'

import CrossDashboard from '@/views/CrossDashboard.vue'
import Overview from '@/views/Overview.vue'
import SiteSurveyView from '@/views/SiteSurveyView.vue'
import WorkbenchView from '@/views/WorkbenchView.vue'

const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/', name: 'overview', component: Overview },
    { path: '/cross', name: 'cross-dashboard', component: CrossDashboard },
    // 固定路径必须排在 /:moduleKey 之前
    { path: '/site-survey', name: 'site-survey', component: SiteSurveyView },
    { path: '/:moduleKey', name: 'module', component: WorkbenchView, props: true },
  ],
})

export default router