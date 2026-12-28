"""Confidence-calibration audit for the KG-search module (standard library only).

Two calibration problems are analysed on data that already exist in
``docs/experiments-search``:

1. Semantic scores returned by the live LLM node evaluator.  The model is asked
   for ``legal`` and ``score`` for a search prefix, but its notion of "legal"
   is wider than the query-level prefix constraints used by the search
   (relation plan, category plan, reviewed-source flag, cycles).  Raw scores
   are therefore over-confident w.r.t. the event "this prefix can still be
   completed into a valid proof".  Two fixes are compared offline:
   Platt scaling (label-free w.r.t. the search, fitted on the 72 audit nodes
   with leave-one-out) and a symbolic gate that zeroes the score of any
   prefix rejected by the verifier.
2. Probabilities produced by the small-sample path-value classifier.  The
   classifier is trained with class-balanced weights, so its probabilities are
   biased upward; Platt scaling fitted on a few dozen validation samples is
   evaluated on the held-out test split.

Nothing here changes search behaviour; it only measures calibration and is
reproducible offline without any API call.
"""
from __future__ import annotations

import json
import math
import random
import statistics
from pathlib import Path

DEFAULT_OUTPUT = Path(__file__).resolve().parents[2] / 'docs' / 'experiments-search'


# --------------------------------------------------------------------------- #
# metrics
# --------------------------------------------------------------------------- #
def expected_calibration_error(probabilities, labels, bins=5):
    """Equal-width ECE; ``labels`` are 0/1."""
    if len(probabilities) != len(labels) or not probabilities:
        raise ValueError('probabilities and labels must be non-empty and aligned')
    total = 0.0
    for index in range(bins):
        low, high = index / bins, (index + 1) / bins
        chosen = [i for i, p in enumerate(probabilities)
                  if low <= p < high or (index == bins - 1 and p == 1.0)]
        if chosen:
            confidence = sum(probabilities[i] for i in chosen) / len(chosen)
            accuracy = sum(labels[i] for i in chosen) / len(chosen)
            total += len(chosen) / len(probabilities) * abs(confidence - accuracy)
    return total


def brier_score(probabilities, labels):
    if len(probabilities) != len(labels) or not probabilities:
        raise ValueError('probabilities and labels must be non-empty and aligned')
    return statistics.mean((p - y) ** 2 for p, y in zip(probabilities, labels))


def roc_auc(probabilities, labels):
    positives = [p for p, y in zip(probabilities, labels) if y]
    negatives = [p for p, y in zip(probabilities, labels) if not y]
    if not positives or not negatives:
        raise ValueError('ROC-AUC requires both positive and negative labels')
    wins = sum(1.0 if a > b else 0.5 if a == b else 0.0 for a in positives for b in negatives)
    return wins / (len(positives) * len(negatives))


def _sigmoid(value):
    return 1 / (1 + math.exp(-max(-35.0, min(35.0, value))))


def _logit(probability):
    probability = min(max(probability, 1e-4), 1 - 1e-4)
    return math.log(probability / (1 - probability))


def fit_platt(probabilities, labels, iterations=300):
    """Two-parameter Platt scaling on logits by Newton's method."""
    if len(probabilities) != len(labels) or not probabilities:
        raise ValueError('probabilities and labels must be non-empty and aligned')
    if len(set(labels)) < 2:
        raise ValueError('Platt scaling needs both classes')
    a, b = 1.0, 0.0
    for _ in range(iterations):
        ga = gb = haa = hbb = hab = 0.0
        for p, y in zip(probabilities, labels):
            g = _logit(p)
            q = _sigmoid(a * g + b)
            delta = q - y
            w = q * (1 - q)
            ga += delta * g
            gb += delta
            haa += w * g * g
            hbb += w
            hab += w * g
        determinant = haa * hbb - hab * hab
        if abs(determinant) < 1e-12:
            break
        a -= (hbb * ga - hab * gb) / determinant
        b -= (-hab * ga + haa * gb) / determinant
    return {'a': a, 'b': b}


def apply_platt(probabilities, parameters):
    return [_sigmoid(parameters['a'] * _logit(p) + parameters['b']) for p in probabilities]


def leave_one_out_platt(probabilities, labels):
    calibrated = []
    for index in range(len(probabilities)):
        kept_p = [p for i, p in enumerate(probabilities) if i != index]
        kept_y = [y for i, y in enumerate(labels) if i != index]
        parameters = fit_platt(kept_p, kept_y)
        calibrated.append(apply_platt([probabilities[index]], parameters)[0])
    return calibrated


# --------------------------------------------------------------------------- #
# symbolic prefix verification (same rule as experiments.audit_live_constraints)
# --------------------------------------------------------------------------- #
def prefix_reasons(graph, question, path):
    """Return the list of query-level constraint violations for a prefix path."""
    reasons, visited = set(), {question.start}
    for index, edge_id in enumerate(path):
        edge = graph.edges[edge_id]
        if index >= question.hops or edge.relation != question.relations[index]:
            reasons.add('relation_plan')
        category = question.category_plan[index] if question.category_plan and index < question.hops else question.category
        if edge.category != category:
            reasons.add('category_plan')
        if question.reviewed_only and not edge.reviewed:
            reasons.add('unreviewed_source')
        if edge.tail in visited:
            reasons.add('cycle')
        visited.add(edge.tail)
    return sorted(reasons)


def llm_audit_calibration(graph, questions, audit):
    """Calibration of live LLM node scores against query-compatible prefixes."""
    rows = []
    for record in audit:
        if not (record.get('live') and record.get('status') == 'accepted'):
            continue
        question = questions[record['question_id']]
        reasons = prefix_reasons(graph, question, record['path'])
        rows.append({'question_id': record['question_id'], 'path': record['path'],
                     'compatible': not reasons, 'reasons': reasons,
                     'model_legal': bool(record['evaluation']['legal']),
                     'model_score': float(record['evaluation']['score']),
                     'elapsed_ms': record.get('elapsed_ms')})
    if not rows:
        raise ValueError('No accepted live model evaluations in audit')
    scores = [row['model_score'] for row in rows]
    labels = [int(row['compatible']) for row in rows]
    gated = [score if row['compatible'] else 0.0 for row, score in zip(rows, scores)]
    platt_params = fit_platt(scores, labels) if 0 < sum(labels) < len(labels) else None
    platt_loo = leave_one_out_platt(scores, labels) if 0 < sum(labels) < len(labels) else []
    compatible = [row for row in rows if row['compatible']]
    incompatible = [row for row in rows if not row['compatible']]
    summary = {
        'evaluated_nodes': len(rows),
        'compatible_nodes': len(compatible),
        'incompatible_nodes': len(incompatible),
        'legal_true_on_incompatible': sum(row['model_legal'] for row in incompatible),
        'legal_false_on_compatible': sum(not row['model_legal'] for row in compatible),
        'mean_score_compatible': statistics.mean(row['model_score'] for row in compatible) if compatible else None,
        'mean_score_incompatible': statistics.mean(row['model_score'] for row in incompatible) if incompatible else None,
        'incompatible_score_at_least_0_5': sum(row['model_score'] >= 0.5 for row in incompatible),
        'raw': {'ece5': expected_calibration_error(scores, labels, 5), 'brier': brier_score(scores, labels),
                'auc': roc_auc(scores, labels) if 0 < sum(labels) < len(labels) else None},
        'platt_loo': {'ece5': expected_calibration_error(platt_loo, labels, 5),
                      'brier': brier_score(platt_loo, labels),
                      'parameters_full_fit': platt_params} if platt_loo else None,
        'symbolic_gate': {'ece5': expected_calibration_error(gated, labels, 5),
                          'brier': brier_score(gated, labels)},
        'latency_ms': {'mean': statistics.mean(row['elapsed_ms'] for row in rows if row['elapsed_ms'] is not None),
                       'median': statistics.median(row['elapsed_ms'] for row in rows if row['elapsed_ms'] is not None)},
        'notice': 'The event being calibrated is query-compatible prefix, not natural-language truth; '
                  'symbolic gating uses only graph constraints and never asks the model.',
    }
    return summary, rows


# --------------------------------------------------------------------------- #
# path-value classifier calibration
# --------------------------------------------------------------------------- #
def stratified_subset(labels, size, seed):
    positives = [i for i, y in enumerate(labels) if y]
    negatives = [i for i, y in enumerate(labels) if not y]
    rng = random.Random(seed)
    rng.shuffle(positives)
    rng.shuffle(negatives)
    take_pos = max(1, min(len(positives), round(size * len(positives) / len(labels))))
    take_neg = max(1, min(len(negatives), size - take_pos))
    chosen = positives[:take_pos] + negatives[:take_neg]
    return sorted(chosen)


def value_model_calibration(graph, cases, model, calibration_sizes=(20, 40, 80), seed=42):
    """ECE/Brier of the path-value classifier before and after Platt scaling."""
    from .learning import path_samples

    samples = {split: path_samples(graph, cases, split=split, seed=seed)
               for split in ('train', 'validation', 'test')}
    report = {}
    for split, rows in samples.items():
        probabilities = [model.probability(row['features']) for row in rows]
        labels = [int(row['label']) for row in rows]
        report[split] = {'samples': len(rows), 'positives': sum(labels),
                         'mean_probability': statistics.mean(probabilities),
                         'positive_rate': statistics.mean(labels),
                         'ece10': expected_calibration_error(probabilities, labels, 10),
                         'ece5': expected_calibration_error(probabilities, labels, 5),
                         'brier': brier_score(probabilities, labels),
                         'auc': roc_auc(probabilities, labels)}
    positive_test = [model.probability(row['features']) for row in samples['test'] if row['label']]
    negative_test = [model.probability(row['features']) for row in samples['test'] if not row['label']]
    report['separation'] = {'positive_min': min(positive_test), 'positive_mean': statistics.mean(positive_test),
                            'negative_max': max(negative_test), 'negative_mean': statistics.mean(negative_test),
                            'overlap': sum(p >= min(positive_test) for p in negative_test)}
    validation = samples['validation']
    validation_probabilities = [model.probability(row['features']) for row in validation]
    validation_labels = [int(row['label']) for row in validation]
    test = samples['test']
    test_probabilities = [model.probability(row['features']) for row in test]
    test_labels = [int(row['label']) for row in test]
    scaling = []
    for size in calibration_sizes:
        chosen = stratified_subset(validation_labels, size, seed)
        parameters = fit_platt([validation_probabilities[i] for i in chosen],
                               [validation_labels[i] for i in chosen])
        calibrated = apply_platt(test_probabilities, parameters)
        scaling.append({'calibration_samples': len(chosen),
                        'positives_in_calibration': sum(validation_labels[i] for i in chosen),
                        'parameters': parameters,
                        'test_ece10': expected_calibration_error(calibrated, test_labels, 10),
                        'test_ece5': expected_calibration_error(calibrated, test_labels, 5),
                        'test_brier': brier_score(calibrated, test_labels),
                        'test_mean_probability': statistics.mean(calibrated)})
    report['platt_on_validation'] = scaling
    def reliability_curve(probabilities, labels, bins=10):
        curve = []
        for index in range(bins):
            low, high = index / bins, (index + 1) / bins
            chosen = [i for i, p in enumerate(probabilities)
                      if low <= p < high or (index == bins - 1 and p == 1.0)]
            if chosen:
                curve.append({'confidence': sum(probabilities[i] for i in chosen) / len(chosen),
                              'accuracy': sum(labels[i] for i in chosen) / len(chosen),
                              'count': len(chosen)})
        return curve

    report['reliability_bins'] = reliability_curve(test_probabilities, test_labels)
    if scaling:
        best = scaling[0]
        report['platt_reliability_bins'] = reliability_curve(
            apply_platt(test_probabilities, best['parameters']), test_labels)
    histogram = []
    for index in range(20):
        low, high = index / 20, (index + 1) / 20
        chosen = [i for i, p in enumerate(test_probabilities)
                  if low <= p < high or (index == 19 and p == 1.0)]
        histogram.append({'center': (index + 0.5) / 20,
                          'negative': sum(1 for i in chosen if not test_labels[i]),
                          'positive': sum(1 for i in chosen if test_labels[i])})
    report['test_histogram'] = histogram
    report['notice'] = ('Path features are nearly linearly separable on this template benchmark '
                        '(recall 1.0, no test overlap between classes), so Platt scaling saturates; '
                        'the raw probability bias comes from class-balanced training weights.')
    return report


def evaluate(output=DEFAULT_OUTPUT, seed=42):
    """Run both calibration audits against frozen experiment artifacts."""
    from .dataset import build_dataset, build_graph
    from .experiments import load_models
    from .model import Question

    output = Path(output)
    graph = build_graph()
    cases = build_dataset(graph, seed)
    questions = {c['question']['id']: Question.from_dict(c['question']) for c in cases}
    audit = json.loads((output / 'llm_live_audit.json').read_text(encoding='utf-8'))
    model, _ga = load_models(output)
    llm_summary, rows = llm_audit_calibration(graph, questions, audit)
    report = {'llm_node_scores': llm_summary,
              'path_value_classifier': value_model_calibration(graph, cases, model, seed=seed),
              'llm_nodes': rows}
    (output / 'calibration.json').write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding='utf-8')
    return report


if __name__ == '__main__':
    result = evaluate()
    llm = result['llm_node_scores']
    print('LLM node scores (n=%d): raw ECE5=%.3f Brier=%.3f AUC=%.3f | Platt-LOO ECE5=%.3f | gated ECE5=%.3f Brier=%.3f'
          % (llm['evaluated_nodes'], llm['raw']['ece5'], llm['raw']['brier'], llm['raw']['auc'],
             llm['platt_loo']['ece5'], llm['symbolic_gate']['ece5'], llm['symbolic_gate']['brier']))
    print('legal=true on incompatible: %d/%d' % (llm['legal_true_on_incompatible'], llm['incompatible_nodes']))
    classifier = result['path_value_classifier']
    for split in ('train', 'validation', 'test'):
        row = classifier[split]
        print('%-10s n=%d ECE10=%.4f Brier=%.4f pos_rate=%.3f mean_prob=%.3f'
              % (split, row['samples'], row['ece10'], row['brier'], row['positive_rate'], row['mean_probability']))
    for row in classifier['platt_on_validation']:
        print('Platt(%d samples): test ECE10=%.4f Brier=%.4f'
              % (row['calibration_samples'], row['test_ece10'], row['test_brier']))
