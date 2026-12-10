<script setup>
import { ref, computed, watch, onMounted, onBeforeUnmount } from 'vue'
import { api } from '../api'
import { useI18n } from '../composables/useI18n'
import { formatCurrency, formatCurrencyWithDecimals } from '../utils/currency'

const { t, currentCurrency, translateProductName } = useI18n()

const BUDGET_STEP = 500

const loading = ref(true)
const error = ref(null)
const maxBudget = ref(0)
const budget = ref(0)
const recommendation = ref(null)
const submitting = ref(false)
const submitError = ref(null)
const placedOrder = ref(null)

// Slider max rounded up to a whole step so the full restock is always reachable.
const sliderMax = computed(() => Math.ceil(maxBudget.value / BUDGET_STEP) * BUDGET_STEP)

const items = computed(() => recommendation.value?.items ?? [])
const totalCandidates = ref(0)

const money = (amount) => formatCurrency(amount, currentCurrency.value)
const moneyExact = (amount) => formatCurrencyWithDecimals(amount, currentCurrency.value, 2)

// Responses can arrive out of order while the slider is dragged; only the latest one is applied.
let requestSeq = 0
const fetchRecommendation = async (value) => {
  const seq = ++requestSeq
  try {
    const data = await api.getRestockingRecommendations(value)
    if (seq === requestSeq) {
      recommendation.value = data
      error.value = null
    }
  } catch (err) {
    if (seq === requestSeq) error.value = 'Failed to load recommendations: ' + err.message
  }
}

let debounceTimer = null
watch(budget, (value) => {
  placedOrder.value = null
  submitError.value = null
  clearTimeout(debounceTimer)
  debounceTimer = setTimeout(() => fetchRecommendation(value), 250)
})
onBeforeUnmount(() => clearTimeout(debounceTimer))

const loadInitial = async () => {
  try {
    loading.value = true
    // Without a budget the API returns the full restock, which gives the slider range.
    const full = await api.getRestockingRecommendations()
    maxBudget.value = full.max_budget
    totalCandidates.value = full.items.length
    const initial = Math.round(sliderMax.value / 2 / BUDGET_STEP) * BUDGET_STEP
    await fetchRecommendation(initial)
    budget.value = initial
  } catch (err) {
    error.value = 'Failed to load recommendations: ' + err.message
  } finally {
    loading.value = false
  }
}

const placeOrder = async () => {
  if (!items.value.length || submitting.value) return
  submitting.value = true
  submitError.value = null
  try {
    clearTimeout(debounceTimer)
    placedOrder.value = await api.createRestockingOrder(budget.value)
  } catch (err) {
    submitError.value = t('restocking.orderFailed') + ': ' + (err.response?.data?.detail || err.message)
  } finally {
    submitting.value = false
  }
}

onMounted(loadInitial)
</script>

<template>
  <div class="restocking">
    <div class="page-header">
      <h2>{{ t('restocking.title') }}</h2>
      <p>{{ t('restocking.description') }}</p>
    </div>

    <div v-if="loading" class="loading">{{ t('common.loading') }}</div>
    <div v-else-if="error && !recommendation" class="error">{{ error }}</div>
    <div v-else>
      <div class="stats-grid">
        <div class="stat-card info">
          <div class="stat-label">{{ t('restocking.budget') }}</div>
          <div class="stat-value">{{ money(budget) }}</div>
        </div>
        <div class="stat-card success">
          <div class="stat-label">{{ t('restocking.allocated') }}</div>
          <div class="stat-value">{{ money(recommendation?.total_cost ?? 0) }}</div>
        </div>
        <div class="stat-card warning">
          <div class="stat-label">{{ t('restocking.remaining') }}</div>
          <div class="stat-value">{{ money(recommendation?.remaining_budget ?? 0) }}</div>
        </div>
        <div class="stat-card">
          <div class="stat-label">{{ t('restocking.itemsCovered') }}</div>
          <div class="stat-value">
            {{ t('restocking.itemsCoveredValue', { covered: items.length, total: totalCandidates }) }}
          </div>
        </div>
      </div>

      <div class="card">
        <label class="budget-control" for="budget-slider">
          <span class="budget-label">{{ t('restocking.budgetSlider') }}</span>
          <input
            id="budget-slider"
            v-model.number="budget"
            type="range"
            min="0"
            :max="sliderMax"
            :step="BUDGET_STEP"
            class="budget-slider"
          />
          <span class="budget-range">
            <span>{{ money(0) }}</span>
            <span>{{ money(sliderMax) }}</span>
          </span>
        </label>
      </div>

      <div class="card">
        <div class="card-header">
          <h3 class="card-title">{{ t('restocking.recommendation') }} ({{ items.length }})</h3>
          <button
            class="place-order-btn"
            :disabled="!items.length || submitting"
            @click="placeOrder"
          >
            {{ submitting ? t('restocking.placingOrder') : t('restocking.placeOrder') }}
          </button>
        </div>

        <div v-if="placedOrder" class="order-banner success-banner">
          {{ t('restocking.orderPlaced', {
            orderNumber: placedOrder.order_number,
            total: moneyExact(placedOrder.total_cost),
            days: placedOrder.lead_time_days
          }) }}
          <router-link to="/orders" class="banner-link">{{ t('restocking.viewOrders') }}</router-link>
        </div>
        <div v-if="submitError" class="order-banner error-banner">{{ submitError }}</div>
        <div v-if="error && recommendation" class="order-banner error-banner">{{ error }}</div>

        <div v-if="!items.length" class="empty-state">{{ t('restocking.noItemsFit') }}</div>
        <div v-else class="table-container">
          <table>
            <thead>
              <tr>
                <th>{{ t('restocking.table.sku') }}</th>
                <th>{{ t('restocking.table.item') }}</th>
                <th>{{ t('restocking.table.trend') }}</th>
                <th class="num">{{ t('restocking.table.needed') }}</th>
                <th class="num">{{ t('restocking.table.recommended') }}</th>
                <th class="num">{{ t('restocking.table.unitCost') }}</th>
                <th class="num">{{ t('restocking.table.lineTotal') }}</th>
                <th class="num">{{ t('restocking.table.leadTime') }}</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="item in items" :key="item.sku">
                <td><strong>{{ item.sku }}</strong></td>
                <td>{{ translateProductName(item.name) }}</td>
                <td><span :class="['badge', item.trend]">{{ t(`trends.${item.trend}`) }}</span></td>
                <td class="num">{{ item.quantity_needed.toLocaleString() }}</td>
                <td class="num">
                  <strong>{{ item.recommended_quantity.toLocaleString() }}</strong>
                  <span v-if="item.recommended_quantity < item.quantity_needed" class="partial">
                    ({{ Math.round(item.recommended_quantity / item.quantity_needed * 100) }}%)
                  </span>
                </td>
                <td class="num">{{ moneyExact(item.unit_cost) }}</td>
                <td class="num"><strong>{{ moneyExact(item.line_total) }}</strong></td>
                <td class="num">{{ t('restocking.days', { count: item.lead_time_days }) }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.budget-control {
  display: flex;
  flex-direction: column;
  gap: 0.75rem;
}

.budget-label {
  font-size: 0.875rem;
  font-weight: 600;
  color: #0f172a;
}

.budget-slider {
  width: 100%;
  accent-color: #0f172a;
  cursor: pointer;
}

.budget-range {
  display: flex;
  justify-content: space-between;
  font-size: 0.813rem;
  color: #64748b;
}

.card-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
}

.place-order-btn {
  background: #0f172a;
  color: white;
  border: none;
  border-radius: 6px;
  padding: 0.625rem 1.25rem;
  font-size: 0.875rem;
  font-weight: 600;
  cursor: pointer;
  transition: background 0.15s;
}

.place-order-btn:hover:not(:disabled) {
  background: #334155;
}

.place-order-btn:disabled {
  background: #cbd5e1;
  cursor: not-allowed;
}

.order-banner {
  margin-bottom: 1rem;
  padding: 0.75rem 1rem;
  border-radius: 6px;
  font-size: 0.875rem;
}

.success-banner {
  background: #ecfdf5;
  border: 1px solid #a7f3d0;
  color: #065f46;
}

.error-banner {
  background: #fef2f2;
  border: 1px solid #fecaca;
  color: #991b1b;
}

.banner-link {
  margin-left: 0.5rem;
  font-weight: 600;
  color: #065f46;
}

.empty-state {
  padding: 2rem;
  text-align: center;
  color: #64748b;
}

.num {
  text-align: right;
}

.partial {
  margin-left: 0.25rem;
  font-size: 0.75rem;
  color: #64748b;
}
</style>
