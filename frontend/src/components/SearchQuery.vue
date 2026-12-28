<script setup>
defineProps({ question: { type: Object, required: true }, relationLabels: { type: Object, required: true } })
</script>

<template>
  <section class="lab-query lab-panel">
    <div class="lab-query-meta"><span class="lab-section-number">CURRENT QUESTION</span><span class="lab-query-category">{{ question.category_label }}</span><span class="lab-mini-tag">{{ question.id }}</span></div>
    <h3>{{ question.text }}</h3>
    <div class="lab-relation-flow" aria-label="查询关系序列"><span class="lab-flow-start">{{ question.start }}</span><template v-for="(relation, i) in question.relations" :key="`${relation}-${i}`"><span class="lab-flow-arrow" aria-hidden="true">→</span><span>{{ relationLabels[relation] || relation }}</span></template><b>{{ question.hops }} 跳</b></div>
    <details class="lab-query-details"><summary>观测与查询约束 <span>{{ Object.keys(question.observations).length }} 项观测</span></summary><p>起点：{{ question.start }} · 目标类型：{{ question.target_type }} · 关系序列：{{ question.relations.join(' → ') }}</p><div class="lab-observations"><span v-for="(value, code) in question.observations" :key="code" :class="{ negative: !value }">{{ code }} <b>{{ value ? '成立' : '不成立' }}</b></span></div></details>
  </section>
</template>
