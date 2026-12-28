<script setup>
import { searchLabArtifactUrl } from '../api/searchLab'
import { percent, variantLabel } from './searchPresentation'
defineProps({ data: { type: Object, required: true }, constraints: { type: Object, default: null } })
const signed = (value, digits = 2) => (value > 0 ? '+' : '') + value.toFixed(digits)
</script>

<template>
  <section class="live-experiment lab-panel">
    <header><div><span class="lab-section-number">DEEPSEEK / REAL MODEL EVALUATION</span><h4>真实 LLM 同题对照</h4></div><span class="live-status" :class="{ verified: data.status === 'verified_live_responses' }">{{ data.status === 'verified_live_responses' ? '已收到真实模型评分' : '真实模型响应未验证' }}</span></header>
    <p class="live-protocol">{{ data.question_count }} 道留出测试题 · 2–4 跳分层抽样 · 节点预算 {{ data.budget }} · 种子 {{ data.seed }} · 每题最多 {{ data.max_calls_per_question }} 次模型调用</p>
    <div class="live-facts"><span><b>{{ data.accepted_calls }}</b> / {{ data.attempted_calls }} 次评分通过校验</span><span><b>{{ data.questions_with_live_response }}</b> 道题收到有效模型评分</span><span>{{ data.failed_calls }} 次请求失败或输出被拒绝</span></div>
    <div class="lab-table-scroll" tabindex="0" aria-label="真实 LLM 对照实验结果"><table><thead><tr><th>搜索配置</th><th>答案命中率</th><th>平均扩展</th><th>成功路径跳数</th><th>冗余路径占比</th><th>平均耗时</th></tr></thead><tbody><tr v-for="row in data.results" :key="row.variant"><td>{{ variantLabel(row.variant) }}</td><td class="lab-numeric">{{ percent(row.accuracy) }}</td><td class="lab-numeric">{{ row.mean_expanded.toFixed(2) }}</td><td class="lab-numeric">{{ row.mean_steps_success?.toFixed(2) || '—' }}</td><td class="lab-numeric">{{ percent(row.mean_redundancy_ratio) }}</td><td class="lab-numeric">{{ row.mean_elapsed_ms.toFixed(2) }} ms</td></tr></tbody></table></div>
    <p v-if="data.differences.accuracy != null" class="live-difference">加入 LLM 后：命中率变化 {{ signed(data.differences.accuracy * 100, 1) }} 个百分点，平均扩展变化 {{ signed(data.differences.expanded) }} 个节点。负的扩展变化表示更少的搜索。</p>
    <p class="live-boundary">这是小样本教学实验。调用次数用尽或响应无效时，直接使用原启发函数；不能据此认定 LLM 总能提高准确率或效率。</p>
    <details v-if="constraints"><summary>节点约束审计与偏差样例</summary><p>{{ constraints.evaluated_nodes }} 次有效评分中，{{ constraints.legal_true_on_incompatible_prefix }} 次对不符合查询前缀约束的路径返回 legal=true。{{ constraints.notice }}</p><article v-for="example in constraints.examples" :key="example.question_id"><h5>{{ example.question_id }} · {{ example.reasons.join('、') }}</h5><p>模型评分 {{ example.model_score }} · 路径 {{ example.path.join(' → ') }}</p><p v-for="item in example.explanations" :key="item.edge_id">{{ item.text }}</p></article></details>
    <details><summary>模型、Token 与抽样题号</summary><p>实际返回模型：{{ data.models.join('、') || '无有效响应' }}。输入 {{ data.usage.input_tokens.toLocaleString() }} Tokens，输出 {{ data.usage.output_tokens.toLocaleString() }} Tokens。生成时间：{{ data.generated_at_utc }}。</p><p class="live-question-list">{{ data.questions.map(q => q.id).join(' · ') }}</p><p>抽样在模型运行前按跳数和类别固定，包含规则链，不根据答案或结果挑题。Token 数不等于固定金额。</p></details>
    <div class="live-exports"><a :href="searchLabArtifactUrl('llm_live_summary.json')" download>实验汇总 ↓</a><a :href="searchLabArtifactUrl('llm_live_audit.json')" download>真实评分审计 ↓</a><a :href="searchLabArtifactUrl('llm_live_runs.json')" download>配对轨迹 ↓</a><a :href="searchLabArtifactUrl('llm_failure_cases.json')" download>失败题记录 ↓</a></div>
  </section>
</template>

<style scoped>
.live-experiment { overflow: hidden; margin-bottom: 24px; padding: 24px; border-top: 2px solid var(--accent); }
header { display: flex; justify-content: space-between; align-items: center; gap: 16px; flex-wrap: wrap; }
header h4 { font-size: 17px; margin-top: 6px; font-weight: 500; }
.live-status { color: var(--warning); background: var(--warning-soft); border-radius: 4px; padding: 5px 8px; font-size: 10px; }
.live-status.verified { color: var(--success); background: var(--success-soft); }
.live-protocol { font-size: 11px; color: var(--text-2); line-height: 1.9; margin: 16px 0 !important; }
.live-facts { display: flex; flex-wrap: wrap; gap: 12px 24px; font-size: 11px; color: var(--text-2); margin-bottom: 20px; }
.live-facts b { color: var(--accent); font-family: var(--font-mono); }
.lab-table-scroll { border: 1px solid var(--border); border-radius: 6px; }
table { min-width: 680px; }
.live-difference { font-size: 12px; color: var(--text); line-height: 1.9; margin-top: 16px !important; }
.live-boundary { font-size: 10px; color: var(--text-2); line-height: 1.9; margin-top: 8px !important; }
.live-experiment details { border-top: 1px solid var(--border); margin-top: 16px; }
summary { padding: 14px 0; font-size: 11px; color: var(--text-2); }
.live-experiment details p { color: var(--text-2); font-size: 11px; line-height: 1.9; margin-bottom: 12px; overflow-wrap: anywhere; }
.live-question-list { font-family: var(--font-mono); font-size: 10px !important; }
.live-experiment article { border-top: 1px solid var(--border); padding: 12px 0; }
.live-experiment h5 { font-size: 11px; font-weight: 500; color: var(--text); margin: 0 0 8px; }
.live-exports { display: flex; flex-wrap: wrap; gap: 12px 24px; }
.live-exports a { font-size: 10px; color: var(--accent); text-decoration: none; padding: 4px 0; }
.live-exports a:hover { text-decoration: underline; }
@media (max-width: 600px) { .live-experiment { padding: 20px 16px; } header h4 { font-size: 16px; } }
</style>
