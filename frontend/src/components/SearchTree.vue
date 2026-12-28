<script setup>
import { computed, ref } from 'vue'

const props = defineProps({ run: { type: Object, required: true } })
const viewport = ref(null), zoom = ref(1)
const nodes = computed(() => {
  const trace = props.run.result.trace, first = trace.slice(0, 160)
  return first.concat(trace.filter(n => n.selected_path && !first.some(x => x.id === n.id)))
})
const layout = computed(() => {
  const counts = {}, positions = new Map()
  for (const n of nodes.value) {
    const row = counts[n.depth] || 0
    counts[n.depth] = row + 1
    positions.set(n.id, { x: 24 + n.depth * 224, y: 52 + row * 80 })
  }
  return { positions, height: Math.max(228, Math.max(0, ...Object.values(counts)) * 80 + 72),
    width: (props.run.question.relations.length + 1) * 224 + 8 }
})
const lines = computed(() => nodes.value.filter(n => layout.value.positions.has(n.parent)))
const label = n => props.run.entities[n.entity]?.label || n.entity
const link = n => {
  const a = layout.value.positions.get(n.parent), b = layout.value.positions.get(n.id)
  return `M${a.x + 176},${a.y + 25} C${a.x + 200},${a.y + 25} ${b.x - 24},${b.y + 25} ${b.x},${b.y + 25}`
}
function resize(delta) { zoom.value = Math.max(.35, Math.min(1.5, Number((zoom.value + delta).toFixed(2)))) }
function fit() { zoom.value = Math.max(.25, Math.min(1, (viewport.value.clientWidth - 8) / layout.value.width)) }
</script>

<template>
  <div class="search-tree">
    <div class="tree-toolbar">
      <div class="tree-legend"><span><i /> 已生成</span><span><i class="expanded" /> 已扩展</span><span><i class="chosen" /> 返回路径</span></div>
      <div class="tree-zoom"><button type="button" aria-label="缩小搜索树" :disabled="zoom <= .35" @click="resize(-.1)">−</button><output aria-live="polite">{{ Math.round(zoom * 100) }}%</output><button type="button" aria-label="放大搜索树" :disabled="zoom >= 1.5" @click="resize(.1)">+</button><button type="button" class="tree-fit" @click="fit">适应宽度</button></div>
    </div>
    <div ref="viewport" class="tree-scroll" tabindex="0" aria-label="可滚动搜索树">
      <svg :width="layout.width * zoom" :height="layout.height * zoom" :viewBox="`0 0 ${layout.width} ${layout.height}`" role="img" :aria-label="`${run.variant} 搜索状态树`">
        <g v-for="depth in run.question.relations.length + 1" :key="`depth-${depth}`" class="tree-depth">
          <text :x="24 + (depth - 1) * 224" y="27">{{ depth === 1 ? '起点 / START' : `第 ${depth - 1} 跳 / HOP 0${depth - 1}` }}</text>
          <line :x1="24 + (depth - 1) * 224" y1="38" :x2="200 + (depth - 1) * 224" y2="38" />
        </g>
        <path v-for="n in lines" :key="`line-${n.id}`" :d="link(n)" :class="['tree-link', { chosen: n.selected_path }]" />
        <g v-for="n in nodes" :key="n.id" :class="['tree-node', { chosen: n.selected_path, expanded: n.expanded }]" :transform="`translate(${layout.positions.get(n.id).x}, ${layout.positions.get(n.id).y})`">
          <title>{{ `状态 ${n.id} · ${n.entity} · ${label(n)} · ${n.edge || '起点'} · 评分 ${n.score}` }}</title>
          <rect width="176" height="50" rx="7" />
          <circle cx="14" cy="17" r="3" />
          <text class="tree-node-label" x="25" y="21">{{ label(n).slice(0, 12) }}{{ label(n).length > 12 ? '…' : '' }}</text>
          <text class="tree-node-id" x="25" y="38">{{ n.entity }} <tspan dx="5">{{ n.selected_path ? '返回路径' : n.expanded ? '已扩展' : '待扩展' }}</tspan></text>
        </g>
      </svg>
    </div>
    <p class="tree-note">滚动查看完整分支，悬停节点查看详情。展示前 160 个状态，并补充记录中的返回路径节点。</p>
    <p v-if="run.trace_truncated" class="tree-note">响应已截取前 800 个状态，指标仍按整次搜索计算。</p>
  </div>
</template>

<style scoped>
.search-tree { min-width: 0; margin-bottom: 12px; }
.tree-toolbar { display: flex; justify-content: space-between; align-items: center; gap: 12px; flex-wrap: wrap; margin-bottom: 12px; }
.tree-legend { display: flex; flex-wrap: wrap; gap: 14px; font-size: 10px; color: var(--text-2); }
.tree-legend span { display: flex; align-items: center; gap: 5px; }
.tree-legend i { width: 6px; height: 6px; border: 1px solid var(--text-2); border-radius: 2px; }
.tree-legend .expanded { border-color: var(--primary); background: var(--primary); }
.tree-legend .chosen { border-color: var(--success); background: var(--success); }
.tree-zoom { display: flex; align-items: center; gap: 4px; }
.tree-zoom button { width: 26px; height: 26px; font-size: 14px; background: none; border-radius: 4px; }
.tree-zoom output { font: 9px var(--font-mono); min-width: 36px; text-align: center; color: var(--text-2); }
.tree-zoom button.tree-fit { width: auto; font-size: 10px; padding: 0 8px; margin-left: 4px; }
.tree-scroll { overflow: auto; max-height: 400px; border: 1px solid var(--border); border-radius: 8px; background: radial-gradient(var(--border-strong) .6px, transparent .6px) 0 0 / 16px 16px, var(--lab-canvas); }
.tree-scroll svg { display: block; }
.tree-link { fill: none; stroke: var(--border-strong); stroke-width: 1.5; }
.tree-link.chosen { stroke: var(--success); stroke-width: 2; }
.tree-node rect { fill: var(--surface-solid); stroke: var(--border-strong); stroke-dasharray: 3 2; }
.tree-node.expanded rect { stroke: var(--primary); stroke-dasharray: none; }
.tree-node.chosen rect { stroke: var(--success); stroke-dasharray: none; }
.tree-node circle { fill: var(--text-3); }
.tree-node.expanded circle { fill: var(--primary); }
.tree-node.chosen circle { fill: var(--success); }
.tree-node:hover rect { stroke: var(--accent); }
.tree-node-label { fill: var(--text); font: 11px var(--font-sans); }
.tree-node-id { fill: var(--text-2); font: 9px var(--font-mono); }
.tree-node-id tspan { font-size: 8px; }
.tree-depth text { font: 9px var(--font-mono); fill: var(--text-2); letter-spacing: .6px; }
.tree-depth line { stroke: var(--border); }
.tree-note { font-size: 9px; line-height: 1.8; color: var(--text-2); margin-top: 10px !important; }
@media (max-width: 600px) { .tree-toolbar { gap: 10px; } .tree-legend { gap: 10px; } .tree-scroll { max-height: 320px; } }
</style>
