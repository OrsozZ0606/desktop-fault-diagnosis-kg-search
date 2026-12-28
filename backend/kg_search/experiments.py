"""Reproducible raw experimental evidence, without authoring a classroom report."""
import csv
import io
import json
import platform
import statistics
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

from .dataset import build_dataset, build_graph, fingerprint
from .heuristic import MANUAL_WEIGHTS
from .learning import ValueModel, classifier_metrics, path_samples, train_ga
from .llm import NodeGuide, configuration, grounded_explanation
from .model import Question
from .search import search

DEFAULT_OUTPUT = Path(__file__).resolve().parents[2] / 'docs' / 'experiments-search'
VARIANTS = {
    'BFS': {'algorithm': 'bfs'},
    'A*_zero': {'algorithm': 'astar', 'weights': [0] * 5},
    'A*_manual': {'algorithm': 'astar'},
    'A*_GA': {'algorithm': 'astar', 'ga': True},
    'MCTS': {'algorithm': 'mcts'},
    'A*_GA_rules': {'algorithm': 'astar', 'ga': True, 'expert': True},
    'A*_GA_ML': {'algorithm': 'astar', 'ga': True, 'ml': True},
    'Hybrid': {'algorithm': 'astar', 'ga': True, 'expert': True, 'ml': True},
}
LIVE_VARIANTS = {'A*_manual_LLM': 'A*_manual', 'Hybrid_LLM': 'Hybrid'}


def write_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False, allow_nan=False), encoding='utf-8')


def prepare(output=DEFAULT_OUTPUT, seed=42):
    graph = build_graph()
    cases = build_dataset(graph, seed)
    output = Path(output)
    graph_data = {**graph.to_dict(), 'provenance': graph.provenance}
    write_json(output / 'graph.json', graph_data)
    write_json(output / 'questions.json', cases)
    rows = io.StringIO(newline='')
    writer = csv.writer(rows)
    writer.writerow(['edge_id', 'head', 'relation', 'tail', 'category', 'requires', 'asserts', 'reviewed', 'source'])
    for e in graph.edges.values():
        writer.writerow([e.id, e.head, e.relation, e.tail, e.category,
                         json.dumps(e.requires), json.dumps(e.asserts), e.reviewed, e.source])
    (output / 'triples.csv').write_text(rows.getvalue(), encoding='utf-8-sig')
    manifest = {'seed': seed, 'entities': len(graph.entities), 'triples': len(graph.edges),
                'questions': len(cases), 'splits': dict(Counter(c['split'] for c in cases)),
                'hops': dict(Counter(len(c['question']['relations']) for c in cases)),
                'origins_by_split': {split: dict(Counter(c['origin'] for c in cases if c['split'] == split))
                                     for split in ('train', 'validation', 'test')},
                'graph_sha256': fingerprint(graph_data), 'questions_sha256': fingerprint(cases),
                'split_policy': 'Hold out entire category_code groups (14 train / 4 validation / 4 test), stratified to include guarded rule chains in both holdouts; graph is shared.',
                'limits': ['Questions are generated from classroom rules, not human-authored independent questions.',
                           'This is transductive evaluation, not unseen-graph generalization or real hardware diagnosis.',
                           'CSV provenance is distinguished from AI overlay; CSV review status does not mean hardware validation.']}
    write_json(output / 'manifest.json', manifest)
    return graph, cases, manifest


def train(graph, cases, output=DEFAULT_OUTPUT, seed=42):
    output = Path(output)
    samples = path_samples(graph, cases, seed=seed)
    model = ValueModel.fit(samples)
    model.metadata.update(graph_sha256=fingerprint(graph.to_dict()), dataset_sha256=fingerprint(cases), seed=seed)
    write_json(output / 'path_samples_train.json', samples)
    write_json(output / 'value_model.json', model.to_dict())
    metrics = {split: classifier_metrics(model, path_samples(graph, cases, split=split, seed=seed))
               for split in ('train', 'validation', 'test')}
    write_json(output / 'classifier_metrics.json', metrics)
    ga = train_ga(graph, [c for c in cases if c['split'] == 'validation'], seed=seed)
    ga.update(graph_sha256=fingerprint(graph.to_dict()), dataset_sha256=fingerprint(cases))
    write_json(output / 'ga.json', ga)
    return model, ga


def load_models(output=DEFAULT_OUTPUT):
    output = Path(output)
    try:
        return ValueModel(**json.loads((output / 'value_model.json').read_text(encoding='utf-8'))), json.loads((output / 'ga.json').read_text(encoding='utf-8'))
    except FileNotFoundError:
        raise ValueError('MODELS_NOT_TRAINED: run python -m kg_search all') from None


def validate_models(graph, cases, model, ga):
    graph_hash, dataset_hash = fingerprint(graph.to_dict()), fingerprint(cases)
    if any(item.get('graph_sha256') != graph_hash or item.get('dataset_sha256') != dataset_hash
           for item in (model.metadata, ga)):
        raise ValueError('STALE_MODELS: graph, questions, split seed or model changed; rerun python -m kg_search all')
    train_ids = {c['question']['id'] for c in cases if c['split'] == 'train'}
    val_ids = {c['question']['id'] for c in cases if c['split'] == 'validation'}
    if not set(model.metadata['train_ids']) <= train_ids or not set(ga['validation_ids']) <= val_ids:
        raise ValueError('SPLIT_LEAKAGE: model provenance does not match current dataset splits')


def run_variant(graph, question, variant, *, model=None, ga=None, budget=80, seed=42, guide=None, trace_limit=1500):
    if variant in LIVE_VARIANTS:
        if guide is None:
            raise ValueError('Live LLM guide is required')
        options = dict(VARIANTS[LIVE_VARIANTS[variant]])
    else:
        options = dict(VARIANTS[variant])
    if options.pop('ga', False):
        if ga is None:
            raise ValueError('GA model is required')
        options['weights'] = ga['weights']
    if options.pop('ml', False):
        if model is None:
            raise ValueError('Value model is required')
        options['evaluator'] = model
    return search(graph, question, budget=budget, seed=seed, guide=guide, trace_limit=trace_limit, **options)


def aggregate(records):
    grouped = defaultdict(list)
    for row in records:
        grouped[(row['split'], row['variant'], 'all')].append(row)
        grouped[(row['split'], row['variant'], str(row['hops']))].append(row)
    summary = []
    for (split, variant, hops), group in sorted(grouped.items()):
        successful = [r for r in group if r['correct']]
        summary.append({'split': split, 'variant': variant, 'hops': hops, 'runs': len(group),
                        'unique_questions': len({r['question_id'] for r in group}),
                        'accuracy': len(successful) / len(group),
                        'mean_expanded': statistics.mean(r['expanded'] for r in group),
                        'mean_steps_success': statistics.mean(r['steps'] for r in successful) if successful else None,
                        'mean_redundancy_ratio': statistics.mean(r['redundancy_ratio'] for r in group),
                        'mean_elapsed_ms': statistics.mean(r['elapsed_ms'] for r in group),
                        'mean_work': statistics.mean(r['work'] for r in group),
                        'accuracy_by_seed': {str(seed): statistics.mean(int(r['correct']) for r in group if r['seed'] == seed)
                                             for seed in sorted({r['seed'] for r in group})}})
    return summary


def select_live_cases(cases, count):
    """Freeze a test-only sample without consulting answers or run outcomes."""
    if not 1 <= count <= 30:
        raise ValueError('Live sample size must be between 1 and 30')
    available = sorted((c for c in cases if c['split'] == 'test'), key=lambda c: c['question']['id'])
    count = min(count, len(available))
    selected, ids = [], set()
    for index, hops in enumerate((2, 3, 4)):
        target = count // 3 + int(index < count % 3)
        pool = [c for c in available if len(c['question']['relations']) == hops]
        chosen = [c for c in pool if c['origin'] == 'guarded_rule_chain'][:target]
        chosen_ids = {c['question']['id'] for c in chosen}
        groups = defaultdict(list)
        for case in pool:
            if case['question']['id'] not in chosen_ids:
                groups[case['question']['category']].append(case)
        while len(chosen) < target and any(groups.values()):
            for category in sorted(groups):
                if groups[category] and len(chosen) < target:
                    chosen.append(groups[category].pop(0))
        selected.extend(chosen)
        ids.update(c['question']['id'] for c in chosen)
    for case in available:
        if len(selected) >= count:
            break
        if case['question']['id'] not in ids:
            selected.append(case)
            ids.add(case['question']['id'])
    return selected


def audit_live_constraints(graph, cases, audit):
    questions = {c['question']['id']: Question.from_dict(c['question']) for c in cases}
    counts = Counter(evaluated_nodes=0, query_compatible_nodes=0, query_incompatible_nodes=0,
                     legal_true_on_incompatible_prefix=0, legal_false_on_compatible_prefix=0)
    examples, shown = [], set()
    for record in audit:
        if not record.get('live') or record['status'] != 'accepted':
            continue
        q = questions[record['question_id']]
        edges = [graph.edges[e] for e in record['path']]
        reasons, visited = set(), {q.start}
        for index, edge in enumerate(edges):
            if index >= q.hops or edge.relation != q.relations[index]:
                reasons.add('关系序列不匹配')
            category = q.category_plan[index] if q.category_plan and index < q.hops else q.category
            if edge.category != category:
                reasons.add('类别不匹配')
            if q.reviewed_only and not edge.reviewed:
                reasons.add('来源未审核')
            if edge.tail in visited:
                reasons.add('循环分支')
            visited.add(edge.tail)
        compatible = not reasons
        counts['evaluated_nodes'] += 1
        counts['query_compatible_nodes' if compatible else 'query_incompatible_nodes'] += 1
        legal = record['evaluation']['legal']
        mismatch = compatible != legal
        if mismatch:
            counts['legal_false_on_compatible_prefix' if compatible else 'legal_true_on_incompatible_prefix'] += 1
            if q.id not in shown and len(examples) < 4:
                shown.add(q.id)
                examples.append({'question_id': q.id, 'path': record['path'], 'query_prefix_valid': compatible,
                                 'model_legal': legal, 'model_score': record['evaluation']['score'],
                                 'reasons': sorted(reasons), 'explanations': record['evaluation']['explanations']})
    return {**counts, 'examples': examples,
            'notice': '比较模型 legal 与程序的查询前缀约束。模型可能将 legal 理解为图边本身合法，'
                      '因此这些不一致不能直接当作自然语言幻觉率；最终答案仍由图谱约束核验。'}


def summarize_live_experiment(records, audit, chosen, *, budget, max_calls, seed):
    paired = [r for r in aggregate(records) if r['split'] == 'test_llm_paired' and r['hops'] == 'all']
    by_variant = {r['variant']: r for r in paired}
    baseline, guided = by_variant.get('A*_manual'), by_variant.get('A*_manual_LLM')
    accepted = [a for a in audit if a.get('live') and a['status'] == 'accepted']
    return {
        'status': 'verified_live_responses' if accepted else 'no_successful_live_response',
        'generated_at_utc': datetime.now(timezone.utc).isoformat(),
        'question_count': len(chosen), 'budget': budget, 'seed': seed, 'max_calls_per_question': max_calls,
        'sampling': 'Test only; balanced 2/3/4-hop quotas; category round robin; include guarded rule chains. No answer-dependent selection.',
        'questions': [{'id': c['question']['id'], 'hops': len(c['question']['relations']),
                       'category': c['question']['category'], 'origin': c['origin']} for c in chosen],
        'accepted_calls': len(accepted), 'attempted_calls': len(audit),
        'failed_calls': sum(a['status'] == 'fallback' for a in audit),
        'questions_with_live_response': len({a['question_id'] for a in accepted}),
        'models': sorted({a['returned_model'] for a in accepted if a.get('returned_model')}),
        'usage': {'input_tokens': sum(a.get('usage', {}).get('prompt_tokens', 0) for a in accepted),
                  'output_tokens': sum(a.get('usage', {}).get('completion_tokens', 0) for a in accepted)},
        'results': paired,
        'differences': {key: guided[field] - baseline[field] for key, field in
                        [('accuracy', 'accuracy'), ('expanded', 'mean_expanded'),
                         ('redundancy_ratio', 'mean_redundancy_ratio'), ('elapsed_ms', 'mean_elapsed_ms')]}
                       if baseline and guided else {},
        'limits': ['Small template-generated test sample; not real hardware accuracy or broad LLM quality.',
                   'LLM calls are capped. Only accepted model evaluations affect search; fallback preserves baseline priority.',
                   'Per-node latency and token usage are observed, not a fixed price quote.',
                   'Valid JSON and edge IDs do not guarantee truthful natural-language explanations.'],
    }


def benchmark(graph, cases, model, ga, output=DEFAULT_OUTPUT, *, budget=80, seeds=(42, 43, 44),
              live_llm=False, llm_cases=6, llm_calls=4):
    validate_models(graph, cases, model, ga)
    records, failures, live_audit, live_runs = [], [], [], []
    for case in cases:
        if case['split'] not in ('validation', 'test'):
            continue
        q = Question.from_dict(case['question'])
        for variant in VARIANTS:
            for seed in seeds if variant == 'MCTS' else seeds[:1]:
                result = run_variant(graph, q, variant, model=model, ga=ga, budget=budget, seed=seed, trace_limit=0)
                row = {**{k: v for k, v in result.to_dict().items() if k not in ('trace', 'llm', 'pruned')},
                       'question_id': q.id, 'split': case['split'], 'hops': q.hops,
                       'variant': variant, 'seed': seed, 'correct': result.answer in case['answers'],
                       'expected_answers': case['answers']}
                records.append(row)
                if not row['correct'] and len(failures) < 20:
                    failures.append({'question': q.to_dict(), 'expected_answers': case['answers'], 'run': row,
                                     'analysis': '预算不足或搜索方向失误；搜索未返回经图谱核验的路径。终止状态见 run.status。'})
    if live_llm:
        chosen = select_live_cases(cases, llm_cases)
        for index, case in enumerate(chosen, 1):
            q = Question.from_dict(case['question'])
            guide = NodeGuide(max_calls=llm_calls)
            # Isolate model guidance from rule and ML effects in the paired run.
            for variant, active_guide in (('A*_manual', None), ('A*_manual_LLM', guide)):
                result = run_variant(graph, q, variant, model=model, ga=ga, budget=budget,
                                     seed=seeds[0], guide=active_guide, trace_limit=160)
                records.append({**{k: v for k, v in result.to_dict().items() if k not in ('trace', 'pruned')},
                                'question_id': q.id, 'split': 'test_llm_paired', 'hops': q.hops,
                                'variant': variant, 'seed': seeds[0], 'correct': result.answer in case['answers'],
                                'expected_answers': case['answers']})
                live_runs.append({'question': q.to_dict(), 'variant': variant, 'result': result.to_dict(),
                                  'correct': result.answer in case['answers'], 'expected_answers': case['answers'],
                                  'explanation': grounded_explanation(graph, result)})
            live_audit.extend(guide.audit)
            print(f'LLM paired {index}/{len(chosen)}: {q.id} ({q.hops} hops) '
                  f'accepted={guide.stats["successes"]}/{guide.stats["calls"]}', flush=True)
    output = Path(output)
    write_json(output / 'runs.json', records)
    csv_rows = io.StringIO(newline='')
    fieldnames = ['question_id', 'split', 'variant', 'seed', 'hops', 'correct', 'answer', 'status',
                  'expanded', 'generated', 'steps', 'redundant', 'redundancy_ratio', 'work', 'elapsed_ms']
    writer = csv.DictWriter(csv_rows, fieldnames=fieldnames, extrasaction='ignore')
    writer.writeheader()
    writer.writerows(records)
    (output / 'runs.csv').write_text(csv_rows.getvalue(), encoding='utf-8-sig')
    summary = {'budget': budget, 'mcts_seeds': list(seeds), 'results': aggregate(records),
               'metrics': {'accuracy': 'Returned entity is in independently enumerated gold answer set. This is single-answer Hit@1, not full-set recall.',
                           'expanded': 'Nonterminal states whose outgoing edges are enumerated; includes MCTS rollout expansions.',
                           'steps': 'Edges in successful proof, reported only for correct answers; compare within each hop group.',
                           'redundancy_ratio': 'Generated paths with a wrong relation/category/review prefix or a cycle divided by all generated paths.',
                           'work': 'BFS/A*: frontier pops; MCTS: UCT iterations. These are different operations and are reported separately.'},
               'environment': {'python': platform.python_version(), 'platform': platform.platform()},
               'frozen_models': {'classifier_sha256': fingerprint(model.to_dict()), 'ga_sha256': fingerprint(ga)},
               'llm_status': 'verified_live_responses' if any(a['live'] and a['status'] == 'accepted' for a in live_audit)
                             else 'no_successful_live_response' if live_llm else
                             'not_run_missing_api_key' if not configuration()['api_key'] else 'not_requested',
               'limits': ['Template-generated questions and shared graph can overstate generalization.',
                          'GA tunes on a fixed validation subset; compare held-out test and validation results for overfitting.',
                          'Learned heuristic is not necessarily admissible; no shortest-path optimality guarantee.',
                          'All answer paths have fixed query hop counts; fewer expansions do not imply fewer proof steps.',
                          'LLM node scores can be wrong even when JSON and edge references are valid.']}
    write_json(output / 'summary.json', summary)
    write_json(output / 'failure_cases.json', failures)
    if live_llm:
        write_json(output / 'llm_live_audit.json', live_audit)
        write_json(output / 'llm_live_runs.json', live_runs)
        write_json(output / 'llm_failure_cases.json', [r for r in live_runs if not r['correct']])
        write_json(output / 'llm_live_summary.json', summarize_live_experiment(
            records, live_audit, chosen, budget=budget, max_calls=llm_calls, seed=seeds[0]))
        write_json(output / 'llm_constraint_audit.json', audit_live_constraints(graph, cases, live_audit))
    return summary
