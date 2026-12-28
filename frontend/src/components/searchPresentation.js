export const searchVariants = {
  BFS: { label: 'BFS · 广度优先', description: '按层展开搜索，作为盲目搜索基线。' },
  'A*_zero': { label: 'A* · 零启发', description: '启发值设为零，观察无启发信息的搜索成本。' },
  'A*_manual': { label: 'A* · 手工启发', description: '根据剩余跳数、关系与类别约束评估下一步。' },
  'A*_GA': { label: 'A* · GA 优化', description: '使用验证集自动优化的启发函数参数。' },
  MCTS: { label: 'MCTS · 蒙特卡洛', description: '通过选择、扩展、模拟与回传探索搜索树。' },
  'A*_GA_rules': { label: 'A* · GA + 专家规则', description: '用专家规则约束高风险分支，减少无效扩展。' },
  'A*_GA_ML': { label: 'A* · GA + 路径学习', description: '结合已训练的路径价值分类器评价搜索状态。' },
  Hybrid: { label: 'Hybrid · 混合搜索', description: '专家规则、学习评估器与 GA 启发搜索协同工作。' },
  'A*_manual_LLM': { label: 'A* · 手工启发 + LLM', description: 'DeepSeek 辅助校验路径、评价节点并解释评分。' },
  Hybrid_LLM: { label: 'Hybrid · 混合搜索 + LLM', description: '在混合搜索中加入 DeepSeek 节点评估。' },
}
export const variantLabel = value => searchVariants[value]?.label || value
export const percent = value => value == null ? '—' : `${(value * 100).toFixed(1)}%`
export const statusLabel = value => ({ found: '已找到图谱路径', budget_exhausted: '预算耗尽', iteration_limit: '迭代上限', no_path: '未找到合法路径' }[value] || value)
