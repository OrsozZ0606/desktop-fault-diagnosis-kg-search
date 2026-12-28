import math
from .model import category_at

FEATURE_NAMES = ('remaining_hops', 'relation_errors', 'category_errors', 'cycle_ratio', 'unreviewed_ratio')
MANUAL_WEIGHTS = (0.35, 0.8, 0.6, 0.3, 0.2)


def features(graph, question, state):
    path = [graph.edges[i] for i in state.path]
    return [float(question.hops - state.depth),
            float(sum(e.relation != question.relations[i] for i, e in enumerate(path))),
            float(sum(e.category != category_at(question, i) for i, e in enumerate(path))),
            (len(state.visited) - len(set(state.visited))) / max(1, len(state.visited)),
            sum(not e.reviewed for e in path) / max(1, len(path))]


def validate_weights(weights):
    if len(weights) != len(FEATURE_NAMES) or any(isinstance(w, bool) or not math.isfinite(w) or w < 0 for w in weights):
        raise ValueError('Expected five finite, nonnegative heuristic weights')


def heuristic(graph, question, state, weights=MANUAL_WEIGHTS):
    return sum(x * w for x, w in zip(features(graph, question, state), weights))

