<script setup>
import { computed } from 'vue'
import { searchLabArtifactUrl } from '../api/searchLab'
import { percent, variantLabel, searchVariants } from './searchPresentation'
import SearchLiveExperiments from './SearchLiveExperiments.vue'
const props = defineProps({ data: { type: Object, required: true } })
const rows = computed(() => (props.data.summary?.results.filter(r => r.split === 'test' && r.hops === 'all') || [])
  .slice().sort((a, b) => Object.keys(searchVariants).indexOf(a.variant) - Object.keys(searchVariants).indexOf(b.variant)))
const hybrid = computed(() => rows.value.find(r => r.variant === 'Hybrid'))
const baseline = computed(() => rows.value.find(r => r.variant === 'BFS'))
const maxExpanded = computed(() => Math.max(1, ...rows.value.map(r => r.mean_expanded)))
const savedExpansions = computed(() => hybrid.value && baseline.value?.mean_expanded ? 1 - hybrid.value.mean_expanded / baseline.value.mean_expanded : null)
const names = ['剩余跳数', '关系前缀错误数', '类别前缀错误数', '循环比例', '非主规则来源比例']
const featureWeights = computed(() => (props.data.ga?.weights || []).map((weight, i) => ({ name: names[i], weight })))
</script>

<template>
  <section class="experiments">
    <header class="experiment-heading"><div><span class="lab-section-number">BENCHMARK / HELD-OUT TEST SET</span><h3>搜索算法对比<span>.</span></h3><p>相同的问题，相同的预算，观察不同搜索策略的表现。</p></div><span class="lab-mini-tag">节点预算 {{ data.summary?.budget || '—' }}</span></header>
    <dl v-if="hybrid && baseline" class="experiment-highlights"><div><dt>Hybrid 测试集命中率</dt><dd>{{ percent(hybrid.accuracy) }}<small>模板教学问答</small></dd></div><div><dt>Hybrid 较 BFS 平均扩展减少</dt><dd>{{ percent(savedExpansions) }}<small>同预算对比</small></dd></div><div><dt>留出测试问题</dt><dd>{{ hybrid.unique_questions }}<small>2–4 跳</small></dd></div></dl>
    <SearchLiveExperiments v-if="data.live_llm" :data="data.live_llm" :constraints="data.live_llm_constraints" />
    <div class="experiment-table-panel lab-panel"><div class="experiment-table-heading"><h4>八种配置 · 指标总览</h4><span>平均扩展越少，搜索成本越低</span></div>
    <div class="table-wrap" v-if="rows.length">
      <table><thead><tr><th>搜索配置</th><th>答案命中率</th><th>平均扩展节点数 ↓</th><th>成功路径跳数</th><th>冗余路径占比</th></tr></thead>
        <tbody><tr v-for="r in rows" :key="r.variant" :class="{ featured: r.variant === 'Hybrid' }"><td><span class="algorithm-name">{{ variantLabel(r.variant) }}</span><small v-if="r.variant === 'Hybrid'" class="hybrid-label">混合架构</small></td><td class="lab-numeric"><span class="accuracy-mark" :class="{ full: r.accuracy === 1 }">{{ percent(r.accuracy) }}</span></td>
          <td><div class="expansion-cell"><span class="expansion-bar"><i :style="{ width: (r.mean_expanded / maxExpanded * 100) + '%' }" /></span><b class="lab-numeric">{{ r.mean_expanded.toFixed(2) }}</b></div></td><td class="lab-numeric">{{ r.mean_steps_success?.toFixed(2) || '—' }}</td><td class="lab-numeric">{{ percent(r.mean_redundancy_ratio) }}</td></tr></tbody>
      </table>
    </div>
    <p v-else>尚无批量实验结果。在 backend 目录运行 python -m kg_search all 后刷新。</p>
    <p class="experiment-table-note">命中率按返回的单个实体是否属于参考答案集合计分，不代表完整答案召回率或实机诊断准确率。MCTS 汇总 {{ data.summary?.mcts_seeds?.length || 1 }} 个随机种子。</p></div>
    <details>
      <summary>GA 参数、训练指标与实验边界</summary>
      <h4>启发函数参数</h4>
      <p>f(n) = 已走跳数 + h(n)，h(n) 为下列特征的加权和。GA 与学习评分不保证启发函数可采纳，因此不宣称最短路径最优性。</p>
      <div class="table-wrap"><table><thead><tr><th>特征</th><th>手工参数</th><th>GA 参数</th></tr></thead>
        <tbody><tr v-for="(r, i) in featureWeights" :key="r.name"><td>{{ r.name }}</td><td>{{ [0.35, 0.8, 0.6, 0.3, 0.2][i] }}</td><td>{{ r.weight.toFixed(4) }}</td></tr></tbody>
      </table></div>
      <h4>遗传算法进化记录</h4>
      <div class="table-wrap"><table><thead><tr><th>代数</th><th>验证子集命中率</th><th>归一化扩展数</th><th>适应度</th></tr></thead>
        <tbody><tr v-for="r in data.ga?.history || []" :key="r.generation"><td>{{ r.generation + 1 }}</td><td>{{ percent(r.accuracy) }}</td><td>{{ r.normalized_expansions.toFixed(4) }}</td><td>{{ r.fitness.toFixed(4) }}</td></tr></tbody>
      </table></div>
      <h4>逻辑回归路径价值分类器</h4>
      <div class="table-wrap"><table><thead><tr><th>划分</th><th>样本数</th><th>准确率</th><th>精确率</th><th>召回率</th><th>Brier 分数</th></tr></thead>
        <tbody><tr v-for="(r, split) in data.classifier || {}" :key="split"><td>{{ split }}</td><td>{{ r.samples }}</td><td>{{ percent(r.accuracy) }}</td><td>{{ percent(r.precision) }}</td><td>{{ percent(r.recall) }}</td><td>{{ r.brier_score.toFixed(4) }}</td></tr></tbody>
      </table></div>
      <p>GA 只在验证子集上优化；分类器只用训练集路径前缀拟合。按类别划分问题，底层图谱共享。模板问题可能高估泛化，仍需人工题和外部图谱验证。</p>
      <p>相同问题的证明跳数固定，效率收益主要体现在扩展节点数。混合模块可能与 GA 收益重叠，应结合消融结果判断。</p>
      <p>DeepSeek 实验状态：{{ data.summary?.llm_status || '尚未运行' }}。模拟故障注入不代表真实模型表现。</p>
    </details>
    <details v-if="data.robustness"><summary>失败与幻觉故障注入</summary>
      <article v-for="c in data.robustness.cases" :key="c.name"><h4>{{ c.name }} · {{ c.result.status }}</h4><p>{{ c.analysis }}</p></article>
      <p>以上 LLM 场景均为明确标记的合成注入，用于验证约束和回退。</p>
    </details>
    <section class="downloads-panel"><div><span class="lab-section-number">EXPORT / REPRODUCE</span><h4>实验数据与样例</h4></div><div class="downloads">
      <a :href="searchLabArtifactUrl('runs.csv')" download><span>CSV</span>逐题实验数据 <b>↓</b></a>
      <a :href="searchLabArtifactUrl('graph.json')" download><span>JSON</span>实体与三元组 <b>↓</b></a>
      <a :href="searchLabArtifactUrl('questions.json')" download><span>JSON</span>问题集与划分 <b>↓</b></a>
      <a :href="searchLabArtifactUrl('search_tree.html')" target="_blank" rel="noopener"><span>HTML</span>独立搜索树样例 <b>↗</b></a>
    </div></section>
  </section>
</template>

<style scoped>
.experiments { min-width: 0; }
.experiment-heading { display: flex; align-items: center; justify-content: space-between; gap: 20px; margin: 8px 0 28px; }
.experiment-heading h3 { font: 500 28px var(--lab-display); margin: 8px 0; }
.experiment-heading h3 > span { color: var(--accent); }
.experiment-heading p { font-size: 12px; }
.experiments p { color: var(--text-2); line-height: 1.9; }
.experiment-highlights { display: grid; grid-template-columns: 1fr 1.2fr .8fr; border-block: 1px solid var(--border); margin-bottom: 28px; padding: 24px 0; }
.experiment-highlights > div { padding: 0 28px; border-left: 1px solid var(--border); }
.experiment-highlights > div:first-child { padding-left: 0; border: 0; }
.experiment-highlights dt { font-size: 11px; color: var(--text-2); }
.experiment-highlights dd { font: 500 34px/1.6 var(--lab-display); margin: 4px 0 0; }
.experiment-highlights small { font: 10px var(--font-sans); color: var(--text-2); margin-left: 12px; white-space: nowrap; }
.experiment-table-panel { overflow: hidden; }
.experiment-table-heading { display: flex; justify-content: space-between; align-items: center; gap: 12px; padding: 20px 24px; }
.experiments h4 { font-size: 13px; font-weight: 600; }
.experiment-table-heading > span { font-size: 10px; color: var(--text-2); }
.table-wrap { overflow: auto; }
.experiments table { min-width: 700px; }
.experiments :is(th, td) { padding: 16px 24px; }
.experiments tr.featured { background: var(--accent-soft); }
.algorithm-name { font-size: 12px; }
.hybrid-label { color: var(--accent); font-size: 9px; margin-left: 10px; }
.accuracy-mark { color: var(--text); }
.accuracy-mark.full { color: var(--success); }
.expansion-cell { display: flex; gap: 12px; align-items: center; }
.expansion-bar { width: 96px; height: 4px; background: var(--border); border-radius: 2px; overflow: hidden; }
.expansion-bar i { display: block; height: 100%; min-width: 2px; background: var(--primary); }
.featured .expansion-bar i { background: var(--accent); }
.expansion-cell b { font-weight: 400; min-width: 40px; }
.experiment-table-note { padding: 16px 24px; border-top: 1px solid var(--border); font-size: 10px; }
.experiments details { border: 1px solid var(--border); border-radius: 10px; background: var(--lab-panel); margin-top: 16px; padding: 0 24px; }
.experiments summary { cursor: pointer; padding: 20px 0; font-size: 12px; color: var(--text-2); }
.experiments details h4 { margin: 20px 0 12px; }
.experiments details p { font-size: 11px; margin: 12px 0 20px; }
.experiments details .table-wrap { border: 1px solid var(--border); border-radius: 6px; }
.experiments details :is(th, td) { padding: 12px 16px; }
.downloads-panel { display: grid; grid-template-columns: 180px minmax(0, 1fr); gap: 24px; margin-top: 28px; padding: 24px 0; border-top: 1px solid var(--border); }
.downloads-panel h4 { margin-top: 6px; }
.downloads { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 12px; }
.downloads a { color: var(--text-2); display: flex; align-items: center; gap: 10px; border: 1px solid var(--border); border-radius: 6px; padding: 12px 16px; font-size: 11px; background: var(--lab-panel); text-decoration: none; }
.downloads a:hover { border-color: var(--accent); color: var(--text); }
.downloads a > span { font: 9px var(--font-mono); color: var(--accent); }
.downloads a > b { font-size: 14px; font-weight: 400; margin-left: auto; }
@media (max-width: 940px) { .experiment-highlights small { display: block; margin: 0; } .downloads-panel { grid-template-columns: 1fr; gap: 16px; } }
@media (max-width: 600px) {
  .experiment-heading { gap: 12px; align-items: flex-start; flex-direction: column; }
  .experiment-heading h3 { font-size: 24px; }
  .experiment-highlights { grid-template-columns: 1fr; gap: 16px; padding: 20px 0; }
  .experiment-highlights > div { padding: 0; border: 0; display: flex; justify-content: space-between; gap: 16px; align-items: center; }
  .experiment-highlights dt { font-size: 10px; }
  .experiment-highlights dd { font-size: 27px; margin: 0; text-align: right; }
  .experiment-highlights small { font-size: 9px; }
  .experiment-table-heading { padding: 16px; flex-wrap: wrap; }
  .experiment-table-note { padding: 16px; }
  .experiments details { padding: 0 16px; }
  .experiments summary { font-size: 11px; line-height: 1.8; }
  .downloads { grid-template-columns: 1fr; }
}
</style>
