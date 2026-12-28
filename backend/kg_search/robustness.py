"""Explicitly synthetic fault injection, never mislabeled as DeepSeek behavior."""
import json

from .experiments import DEFAULT_OUTPUT, run_variant, write_json
from .llm import NodeGuide
from .model import Graph, Question


def run_robustness(graph, cases, model, ga, output=DEFAULT_OUTPUT):
    case = next(c for c in cases if c['split'] == 'test' and len(c['question']['relations']) == 4)
    q = Question.from_dict(case['question'])
    rows, audits = [], []

    def record(name, result, analysis, simulated=False):
        rows.append({'name': name, 'question_id': q.id, 'simulated_llm': simulated,
                     'correct': result.answer in case['answers'], 'result': result.to_dict(), 'analysis': analysis})

    result = run_variant(graph, q, 'Hybrid', model=model, ga=ga, budget=1)
    record('expansion_budget_1', result, '单个根节点扩展不足以完成四跳证明；程序明确返回预算耗尽，不能编造答案。')

    def invented_answer(payload):
        return {'content': json.dumps({'legal': True, 'score': 1.0, 'answer': 'invented-entity', 'explanations': []}),
                'model': 'injected-invalid-schema', 'usage': {}}
    guide = NodeGuide(transport=invented_answer, max_calls=4)
    result = run_variant(graph, q, 'Hybrid_LLM', model=model, ga=ga, guide=guide)
    record('fabricated_answer_rejected', result, '注入含 answer 字段的虚构输出；严格结构校验拒绝并退回确定性评分。图谱无新增边。', True)
    audits.extend(guide.audit)

    def false_veto(payload):
        return {'content': json.dumps({'legal': False, 'score': 0.0, 'explanations': []}),
                'model': 'injected-false-veto', 'usage': {}}
    guide = NodeGuide(transport=false_veto, max_calls=4)
    result = run_variant(graph, q, 'Hybrid_LLM', model=model, ga=ga, guide=guide)
    record('false_veto_as_advice', result, '注入错误的“不合法”意见。生产实现只降低优先级，不据此删除图谱分支。', True)
    audits.extend(guide.audit)
    # Deliberately unsafe ablation, not a configurable production mode.
    unsafe_graph = Graph(graph.entities.values(), [])
    unsafe = run_variant(unsafe_graph, q, 'Hybrid', model=model, ga=ga)
    record('unsafe_hard_veto_ablation', unsafe,
           '反例：若无条件接受上述全部否决并删除所有动作，存在正确答案的同一问题就会失败；仅为受控故障注入。', True)
    write_json(output / 'robustness.json', {'notice': 'Synthetic fault injection. No live DeepSeek behavior is claimed.',
                                          'cases': rows, 'audits': audits})
    return rows
