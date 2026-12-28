<script setup>
import { computed, onMounted, ref } from 'vue'
import { searchLabRequest } from '../api/searchLab'
import { searchVariants, variantLabel } from './searchPresentation'
import SearchExperiments from './SearchExperiments.vue'
import SearchRunResults from './SearchRunResults.vue'
import SearchQuery from './SearchQuery.vue'
import '../styles/search-lab.css'

const meta = ref(null), experiments = ref(null), questions = ref([]), selectedId = ref('')
const split = ref('test'), hops = ref('4'), variant = ref('Hybrid'), budget = ref(80), seed = ref(42)
const llmCalls = ref(4), busy = ref(false), error = ref(''), runs = ref([]), page = ref('workspace')
const current = computed(() => questions.value.find(q => q.id === selectedId.value))
const usesLLM = computed(() => variant.value.endsWith('_LLM'))
const stats = computed(() => [
  { value: meta.value?.entities, label: '图谱实体', unit: 'ENTITIES' },
  { value: meta.value?.triples, label: '关系三元组', unit: 'TRIPLES' },
  { value: meta.value?.questions, label: '多跳问题', unit: 'QUESTIONS' },
])
async function loadQuestions() {
  questions.value = await searchLabRequest(`/questions?split=${split.value}&hops=${hops.value}`)
  selectedId.value = questions.value[0]?.id || ''
  runs.value = []
}
async function refresh() {
  busy.value = true; error.value = ''
  try {
    const [m, e] = await Promise.all([searchLabRequest('/meta'), searchLabRequest('/experiments')])
    meta.value = m; experiments.value = e
    await loadQuestions()
  } catch (e) { error.value = e.message } finally { busy.value = false }
}
async function changeQuestions() {
  error.value = ''; busy.value = true
  try { await loadQuestions() } catch (e) { error.value = e.message } finally { busy.value = false }
}
async function run(compare = false) {
  busy.value = true; error.value = ''; runs.value = []
  try {
    const body = { question_id: selectedId.value, variant: variant.value, budget: Number(budget.value),
      seed: Number(seed.value), llm_max_calls: Number(llmCalls.value) }
    const response = await searchLabRequest(compare ? '/compare' : '/run', body)
    runs.value = compare ? response.runs : [response]
  } catch (e) { error.value = e.message } finally { busy.value = false }
}
onMounted(refresh)
</script>

<template>
  <div class="search-lab" :aria-busy="busy">
    <header class="lab-masthead">
      <div class="lab-intro">
        <p class="lab-eyebrow"><span class="lab-signal" /> KNOWLEDGE GRAPH / SEARCH LAB</p>
        <h2>多跳推理工作台<span class="lab-title-dot">.</span></h2>
        <p class="lab-subtitle">从问题出发，沿图谱探索。让每一步推理都有迹可循。</p>
      </div>
      <dl class="lab-stats">
        <div v-for="stat in stats" :key="stat.unit"><dt>{{ stat.label }}<small>{{ stat.unit }}</small></dt><dd>{{ stat.value?.toLocaleString() || '—' }}</dd></div>
      </dl>
    </header>
    <div class="lab-navigation">
      <nav class="lab-page-tabs" aria-label="搜索实验页面">
        <button type="button" :class="{ active: page === 'workspace' }" :aria-pressed="page === 'workspace'" @click="page = 'workspace'">搜索工作台 <span>01</span></button>
        <button type="button" :class="{ active: page === 'experiments' }" :aria-pressed="page === 'experiments'" @click="page = 'experiments'">对比实验 <span>02</span></button>
      </nav>
      <div class="lab-toolbar"><span class="lab-model-state" :class="{ ready: meta?.llm.configured }"><i /> DeepSeek {{ meta?.llm.configured ? '已配置' : '待配置' }}</span><button type="button" class="lab-icon-button" :disabled="busy" @click="refresh" aria-label="刷新实验状态" title="刷新实验状态">↻</button></div>
    </div>
    <p v-if="error" role="alert" class="lab-error"><b>本次操作未完成</b>{{ error }}</p>
    <div v-show="page === 'workspace'" class="lab-workspace">
      <aside class="lab-control-panel lab-panel">
        <div class="lab-panel-heading"><div><span class="lab-section-number">01 / CONFIGURE</span><h3>设置搜索实验</h3></div><span class="lab-mini-tag">2–4 HOPS</span></div>
        <form @submit.prevent="run(false)">
          <div class="lab-field-grid">
            <label>问题划分<select v-model="split" :disabled="busy" @change="changeQuestions"><option value="test">留出测试集</option><option value="validation">验证集</option><option value="train">训练集</option></select></label>
            <label>推理跳数<select v-model="hops" :disabled="busy" @change="changeQuestions"><option value="2">2 跳</option><option value="3">3 跳</option><option value="4">4 跳</option></select></label>
          </div>
          <label class="lab-question-select">选择问题 <span class="lab-field-meta">{{ questions.length }} 道可选</span><select v-model="selectedId" required :disabled="busy" @change="runs = []"><option v-for="q in questions" :key="q.id" :value="q.id">{{ q.id }} · {{ q.category_label }}{{ q.id.includes('chain') ? ' · 规则链' : '' }}</option></select></label>
          <div class="lab-field-divider" />
          <label>搜索配置<select v-model="variant" :disabled="busy"><option v-for="v in meta?.variants || []" :key="v" :value="v">{{ variantLabel(v) }}</option></select></label>
          <p class="lab-config-description">{{ searchVariants[variant]?.description }}</p>
          <div class="lab-field-grid">
            <label>扩展节点预算<input v-model.number="budget" type="number" min="1" max="500" required :disabled="busy" /><small>每次最多 500 个节点</small></label>
            <label>随机种子<input v-model.number="seed" type="number" min="0" max="2147483647" required :disabled="busy" /><small>固定种子，便于复现</small></label>
          </div>
          <div v-if="usesLLM" class="lab-llm-status">
            <label>模型调用上限<input v-model.number="llmCalls" type="number" min="1" max="8" required :disabled="busy" /></label>
            <p>{{ meta?.llm.model }} · {{ meta?.llm.configured ? '运行将调用真实模型' : '尚未配置密钥，真实调用待验证' }}。仅校验路径、给分并解释评分。</p>
            <p v-if="!meta?.llm.configured">在 backend 目录执行 <code>python -m kg_search.configure</code>，完成隐藏输入后刷新。</p>
          </div>
          <div class="lab-run-actions">
            <button class="lab-primary" type="submit" :disabled="busy || !selectedId"><span>{{ busy ? '正在搜索…' : '运行搜索' }}</span><span aria-hidden="true">↗</span></button>
            <button type="button" class="lab-compare-button" :disabled="busy || !selectedId" @click="run(true)"><span aria-hidden="true">⇄</span> 同题比较 8 种离线配置</button>
          </div>
          <p class="lab-control-footnote">BFS · A* · MCTS <span>同题 / 同预算</span></p>
        </form>
      </aside>
      <div class="lab-main-column">
        <SearchQuery v-if="current" :question="current" :relation-labels="meta?.relation_labels || {}" />
        <div v-if="busy" class="lab-loading lab-panel" role="status"><span class="lab-spinner" /><h3>正在展开搜索空间</h3><p>搜索轨迹将在运行结束后呈现。真实模型请求可能需要更长时间。</p></div>
        <SearchRunResults v-else-if="runs.length" :runs="runs" :relation-labels="meta?.relation_labels || {}" />
        <section v-else class="lab-empty lab-panel">
          <div class="lab-empty-heading"><span class="lab-section-number">02 / EXPLORE</span><span class="lab-mini-tag">等待运行</span></div>
          <svg class="lab-empty-graph" viewBox="0 0 520 160" aria-hidden="true"><path d="M60 80H150C180 80 180 36 210 36H290M150 80H290M150 80C180 80 180 124 210 124H290M290 36C330 36 330 80 370 80H455M290 124C330 124 330 80 370 80" /><path class="lab-graph-route" d="M60 80H290M290 80H455" /><circle cx="60" cy="80" r="9" /><circle cx="160" cy="80" r="7" /><circle cx="290" cy="36" r="6" /><circle cx="290" cy="80" r="9" /><circle cx="290" cy="124" r="6" /><circle cx="455" cy="80" r="9" /></svg>
          <h3>下一条证据链，等待探索</h3><p>运行搜索，查看算法如何选择分支、应用约束，<br class="lab-desktop-break" />最终沿图谱找到答案。</p>
          <div class="lab-empty-steps"><span><b>01</b> 选择问题</span><span><b>02</b> 执行搜索</span><span><b>03</b> 核验路径</span></div>
          <small>上方为结构示意，实际轨迹以运行结果为准</small>
        </section>
      </div>
    </div>
    <SearchExperiments v-if="experiments" v-show="page === 'experiments'" :data="experiments" />
    <footer class="lab-footnote"><span class="lab-mini-tag">教学数据</span><p>{{ meta?.dataset_notice || '正在读取实验数据…' }}</p><span class="lab-footnote-mark">TRACE EVERY STEP ↗</span></footer>
  </div>
</template>

