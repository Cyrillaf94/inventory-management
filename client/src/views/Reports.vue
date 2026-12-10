<script setup>
import { ref, computed, watch, onMounted } from 'vue'
import { api } from '../api'
import { useFilters } from '../composables/useFilters'
import { useI18n } from '../composables/useI18n'
import { formatCurrency } from '../utils/currency'

const { t, currentLocale, currentCurrency } = useI18n()
const {
  selectedPeriod,
  selectedLocation,
  selectedCategory,
  selectedStatus,
  getCurrentFilters
} = useFilters()

const MAX_BAR_HEIGHT = 200

const loading = ref(true)
const error = ref(null)
const quarterlyData = ref([])
const monthlyData = ref([])

// Filter changes can overlap; only the latest response is applied.
let requestSeq = 0
const loadData = async () => {
  const seq = ++requestSeq
  try {
    loading.value = true
    error.value = null
    const filters = getCurrentFilters()
    const [quarterly, monthly] = await Promise.all([
      api.getQuarterlyReports(filters),
      api.getMonthlyTrends(filters)
    ])
    if (seq !== requestSeq) return
    quarterlyData.value = quarterly
    monthlyData.value = monthly
  } catch (err) {
    if (seq !== requestSeq) return
    console.error('Failed to load reports:', err)
    error.value = `${t('reports.loadFailed')}: ${err.message}`
  } finally {
    if (seq === requestSeq) loading.value = false
  }
}

watch([selectedPeriod, selectedLocation, selectedCategory, selectedStatus], loadData)
onMounted(loadData)

// Each month paired with the previous month's revenue for the comparison columns.
const monthRows = computed(() => monthlyData.value.map((month, i) => ({
  ...month,
  previousRevenue: i > 0 ? monthlyData.value[i - 1].revenue : null
})))

const totalRevenue = computed(() => monthlyData.value.reduce((sum, m) => sum + m.revenue, 0))
const totalOrders = computed(() => monthlyData.value.reduce((sum, m) => sum + m.order_count, 0))
const avgMonthlyRevenue = computed(() =>
  monthlyData.value.length ? totalRevenue.value / monthlyData.value.length : 0
)
const bestQuarter = computed(() => {
  const best = quarterlyData.value.reduce(
    (top, q) => (!top || q.total_revenue > top.total_revenue ? q : top),
    null
  )
  return best ? formatQuarter(best.quarter) : '-'
})
const maxMonthlyRevenue = computed(() => Math.max(0, ...monthlyData.value.map(m => m.revenue)))

const money = (amount) => formatCurrency(amount, currentCurrency.value)

const formatMonth = (monthStr) => {
  const [year, month] = monthStr.split('-').map(Number)
  const locale = currentLocale.value === 'ja' ? 'ja-JP' : 'en-US'
  return new Date(year, month - 1, 1).toLocaleDateString(locale, { year: 'numeric', month: 'short' })
}

// API quarters look like "Q1-2025".
const formatQuarter = (quarterStr) => {
  const [q, year] = quarterStr.split('-')
  return currentLocale.value === 'ja' ? `${year}年 第${q.slice(1)}四半期` : `${q} ${year}`
}

const getBarHeight = (revenue) =>
  maxMonthlyRevenue.value > 0 ? (revenue / maxMonthlyRevenue.value) * MAX_BAR_HEIGHT : 0

const getFulfillmentClass = (rate) => {
  if (rate >= 90) return 'success'
  if (rate >= 75) return 'warning'
  return 'danger'
}

const getChangeClass = (current, previous) => {
  if (current > previous) return 'positive-change'
  if (current < previous) return 'negative-change'
  return ''
}

const getChangeValue = (current, previous) => {
  const change = current - previous
  const sign = change > 0 ? '+' : change < 0 ? '-' : ''
  return sign + money(Math.abs(change))
}

const getGrowthRate = (current, previous) => {
  if (previous === 0) return t('reports.notAvailable')
  const rate = ((current - previous) / previous) * 100
  return (rate > 0 ? '+' : '') + rate.toFixed(1) + '%'
}
</script>

<template>
  <div class="reports">
    <div class="page-header">
      <h2>{{ t('reports.title') }}</h2>
      <p>{{ t('reports.description') }}</p>
    </div>

    <div v-if="loading && !monthlyData.length" class="loading">{{ t('common.loading') }}</div>
    <div v-else-if="error" class="error">{{ error }}</div>
    <div v-else-if="!monthlyData.length" class="card empty-state">{{ t('reports.noData') }}</div>
    <div v-else :class="{ refreshing: loading }">
      <div class="stats-grid">
        <div class="stat-card info">
          <div class="stat-label">{{ t('reports.summary.totalRevenue') }}</div>
          <div class="stat-value">{{ money(totalRevenue) }}</div>
        </div>
        <div class="stat-card info">
          <div class="stat-label">{{ t('reports.summary.avgMonthlyRevenue') }}</div>
          <div class="stat-value">{{ money(avgMonthlyRevenue) }}</div>
        </div>
        <div class="stat-card info">
          <div class="stat-label">{{ t('reports.summary.totalOrders') }}</div>
          <div class="stat-value">{{ totalOrders.toLocaleString() }}</div>
        </div>
        <div class="stat-card success">
          <div class="stat-label">{{ t('reports.summary.bestQuarter') }}</div>
          <div class="stat-value">{{ bestQuarter }}</div>
        </div>
      </div>

      <div class="card">
        <div class="card-header">
          <h3 class="card-title">{{ t('reports.quarterlyPerformance') }}</h3>
        </div>
        <div class="table-container">
          <table>
            <thead>
              <tr>
                <th>{{ t('reports.table.quarter') }}</th>
                <th>{{ t('reports.table.totalOrders') }}</th>
                <th>{{ t('reports.table.totalRevenue') }}</th>
                <th>{{ t('reports.table.avgOrderValue') }}</th>
                <th>{{ t('reports.table.fulfillmentRate') }}</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="q in quarterlyData" :key="q.quarter">
                <td><strong>{{ formatQuarter(q.quarter) }}</strong></td>
                <td>{{ q.total_orders }}</td>
                <td>{{ money(q.total_revenue) }}</td>
                <td>{{ money(q.avg_order_value) }}</td>
                <td>
                  <span :class="['badge', getFulfillmentClass(q.fulfillment_rate)]">
                    {{ q.fulfillment_rate }}%
                  </span>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>

      <div class="card">
        <div class="card-header">
          <h3 class="card-title">{{ t('reports.monthlyRevenueTrend') }}</h3>
        </div>
        <div class="chart-container">
          <div class="bar-chart">
            <div v-for="month in monthlyData" :key="month.month" class="bar-wrapper">
              <div class="bar-container">
                <div
                  class="bar"
                  :style="{ height: getBarHeight(month.revenue) + 'px' }"
                  :title="money(month.revenue)"
                ></div>
              </div>
              <div class="bar-label">{{ formatMonth(month.month) }}</div>
            </div>
          </div>
        </div>
      </div>

      <div class="card">
        <div class="card-header">
          <h3 class="card-title">{{ t('reports.monthOverMonth') }}</h3>
        </div>
        <div class="table-container">
          <table>
            <thead>
              <tr>
                <th>{{ t('reports.table.month') }}</th>
                <th>{{ t('reports.table.orders') }}</th>
                <th>{{ t('reports.table.revenue') }}</th>
                <th>{{ t('reports.table.change') }}</th>
                <th>{{ t('reports.table.growthRate') }}</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="row in monthRows" :key="row.month">
                <td><strong>{{ formatMonth(row.month) }}</strong></td>
                <td>{{ row.order_count }}</td>
                <td>{{ money(row.revenue) }}</td>
                <template v-if="row.previousRevenue !== null">
                  <td :class="getChangeClass(row.revenue, row.previousRevenue)">
                    {{ getChangeValue(row.revenue, row.previousRevenue) }}
                  </td>
                  <td :class="getChangeClass(row.revenue, row.previousRevenue)">
                    {{ getGrowthRate(row.revenue, row.previousRevenue) }}
                  </td>
                </template>
                <template v-else>
                  <td>-</td>
                  <td>-</td>
                </template>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
/* Cards, stat cards, tables, badges, loading and error states use the global styles in App.vue. */
.refreshing {
  opacity: 0.6;
  transition: opacity 0.15s;
}

.empty-state {
  padding: 2rem;
  text-align: center;
  color: #64748b;
}

.chart-container {
  padding: 1rem 1rem 2rem;
}

.bar-chart {
  display: flex;
  align-items: flex-end;
  justify-content: space-around;
  height: 250px;
  gap: 0.5rem;
}

.bar-wrapper {
  display: flex;
  flex-direction: column;
  align-items: center;
  flex: 1;
  max-width: 80px;
}

.bar-container {
  height: 200px;
  display: flex;
  align-items: flex-end;
  width: 100%;
}

.bar {
  width: 100%;
  background: linear-gradient(to top, #3b82f6, #60a5fa);
  border-radius: 4px 4px 0 0;
  transition: height 0.3s;
  cursor: pointer;
}

.bar:hover {
  background: linear-gradient(to top, #2563eb, #3b82f6);
}

.bar-label {
  margin-top: 1.5rem;
  font-size: 0.75rem;
  color: #64748b;
  text-align: center;
  transform: rotate(-45deg);
  white-space: nowrap;
}

.positive-change {
  color: #16a34a;
  font-weight: 600;
}

.negative-change {
  color: #dc2626;
  font-weight: 600;
}
</style>
