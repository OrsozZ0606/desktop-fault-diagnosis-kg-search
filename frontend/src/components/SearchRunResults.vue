<script setup>
import { computed, ref, watch } from 'vue'
import SearchTree from './SearchTree.vue'
import { percent, statusLabel, variantLabel } from './searchPresentation'
const props = defineProps({ runs: { type: Array, required: true }, relationLabels: { type: Object, required: true } })
const active = ref(0)
watch(() => props.runs, () => { active.value = 0 })
const selected = computed(() => props.runs[active.value] || props.runs[0])
const pruneLabels = { cycle: '循环分支', relation_mismatch: '关系不匹配', category_mismatch: '类别不匹配', unreviewed_branch: '来源未审核', unsatisfied_conditions: '前提未满足', contradictory_fact: '事实矛盾' }
const pruned = computed(() => Object.entries(selected.value.result.pruned).map(([key, value]) => `${pruneLabels[key] || key} ${value}`).join(' · ') || '无')
</script>

<template>
  <section class="lab-results lab-panel">
    <header class="lab-result-heading"><div><span class="lab-section-number">02 / SEARCH RESULT</span><h3>{{ variantLabel(selected.variant) }}</h3></div><span class="lab-result-status" :class="{ success: selected.correct }">{{ selected.correct ? '✓ 参考答案命中' : statusLabel(selected.result.status) }}</span></header>
    <p v-if="selected.variant.endsWith('_LLM')" class="lab-live-run-status">真实模型评分：{{ selected.result.llm.successes || 0 }} / {{ selected.result.llm.calls || 0 }} 次通过校验 · {{ selected.result.llm.verified_live_responses ? '已验证真实响应' : '本次没有有效模型响应，使用确定性回退' }}</p>
    <div v-if="runs.length > 1" class="lab-table-scroll lab-run-table" tabindex="0" aria-label="同题搜索结果对比">
      <table><thead><tr><th>搜索配置</th><th>状态</th><th>扩展 / 生成</th><th>跳数</th><th>冗余占比</th><th>耗时</th><th>轨迹</th></tr></thead><tbody><tr v-for="(r, i) in runs" :key="r.variant" :class="{ 'lab-selected-row': i === active }"><td>{{ variantLabel(r.variant) }}</td><td><span class="lab-table-status" :class="{ success: r.correct }">{{ r.correct ? '命中' : statusLabel(r.result.status) }}</span></td><td class="lab-numeric">{{ r.result.expanded }} / {{ r.result.generated }}</td><td class="lab-numeric">{{ r.result.steps ?? '—' }}</td><td class="lab-numeric">{{ percent(r.result.redundancy_ratio) }}</td><td class="lab-numeric">{{ r.result.elapsed_ms.toFixed(2) }} ms</td><td><button type="button" class="lab-row-button" :aria-pressed="i === active" :aria-label="`查看 ${variantLabel(r.variant)} 搜索树`" @click="active = i">{{ i === active ? '查看中' : '查看树' }}</button></td></tr></tbody></table>
    </div>
    <dl class="lab-run-metrics"><div><dt>扩展节点</dt><dd>{{ selected.result.expanded }}<small>/ {{ selected.result.generated }} 生成</small></dd></div><div><dt>推理跳数</dt><dd>{{ selected.result.steps ?? '—' }}<small>HOPS</small></dd></div><div><dt>冗余路径</dt><dd>{{ percent(selected.result.redundancy_ratio) }}</dd></div><div><dt>搜索耗时</dt><dd>{{ selected.result.elapsed_ms.toFixed(2) }}<small>ms</small></dd></div></dl>
    <div class="lab-answer-block"><span class="lab-section-number">{{ selected.correct ? '图谱返回答案' : '搜索结果' }}</span><p>{{ selected.answer_label || '当前预算与约束下未找到答案' }}</p></div>
    <div class="lab-trace-heading"><h4>搜索状态树</h4><span>{{ selected.result.trace.length }} 个已记录状态</span></div>
    <SearchTree :key="`${selected.question_id}-${selected.variant}`" :run="selected" />
    <details class="lab-evidence-details"><summary>逐跳证明与专家规则剪枝</summary><ol v-if="selected.path_edges.length" class="lab-proof-path"><li v-for="(edge, i) in selected.path_edges" :key="`${edge.id}-${i}`"><b>{{ String(i + 1).padStart(2, '0') }}</b><div><span>{{ selected.entities[edge.head]?.label || edge.head }}</span><small>{{ relationLabels[edge.relation] || edge.relation }} →</small><span>{{ selected.entities[edge.tail]?.label || edge.tail }}</span></div></li></ol><pre>{{ selected.explanation }}</pre><p>专家规则剪枝：{{ pruned }}</p></details>
    <details v-if="selected.node_evaluations.length" class="lab-evidence-details"><summary>模型节点评分与审计记录 <span>{{ selected.node_evaluations.length }} 条</span></summary><p>文字为模型对节点评分的辅助说明；最终答案只取自经核验的图谱路径。</p><pre>{{ JSON.stringify(selected.node_evaluations, null, 2) }}</pre></details>
    <details class="lab-evidence-details"><summary>评测参考答案 <span>搜索结束后显示</span></summary><p>{{ selected.expected_answers.map(a => a.label).join('；') }}</p></details>
  </section>
</template>
