"""Small logistic path-value classifier and validation-only genetic tuning."""
import math
import random
from collections import deque
from dataclasses import asdict, dataclass

from .dataset import fingerprint, oracle_paths
from .heuristic import FEATURE_NAMES, MANUAL_WEIGHTS, features
from .model import Question, actions, initial, transition
from .search import search


def path_samples(graph, cases, *, split='train', max_questions=120, seed=42):
    pool = [c for c in cases if c['split'] == split]
    random.Random(seed).shuffle(pool)
    samples = []
    for case in pool[:max_questions]:
        q = Question.from_dict(case['question'])
        proofs = oracle_paths(graph, q)
        prefixes = {path[:i] for answer, path in proofs for i in range(len(path) + 1)}
        states = {(): initial(q)}
        # Include the successful trajectories, even if the bounded blind trace misses them.
        for answer, path in proofs:
            state = initial(q)
            for edge_id in path:
                state = transition(state, graph.edges[edge_id])
                states[state.path] = state
        queue = deque([initial(q)])
        while queue and len(states) < 160:
            state = queue.popleft()
            for edge in actions(graph, q, state):
                child = transition(state, edge)
                states[child.path] = child
                if child.depth < q.hops:
                    queue.append(child)
        positives, negatives = [], []
        for path, state in states.items():
            sample = {'question_id': q.id, 'split': split, 'group': case['group'],
                      'path': list(path), 'features': features(graph, q, state),
                      'label': int(path in prefixes)}
            (positives if sample['label'] else negatives).append(sample)
        random.Random(seed + len(samples)).shuffle(negatives)
        samples.extend(positives + negatives[:max(16, len(positives) * 3)])
    return samples


@dataclass
class ValueModel:
    weights: list
    bias: float
    means: list
    scales: list
    metadata: dict

    @staticmethod
    def sigmoid(value):
        return 1 / (1 + math.exp(-max(-35, min(35, value))))

    def probability(self, row):
        return self.sigmoid(self.bias + sum(w * (x - m) / s
                            for w, x, m, s in zip(self.weights, row, self.means, self.scales)))

    def predict(self, graph, question, state):
        return self.probability(features(graph, question, state))

    def to_dict(self):
        return asdict(self)

    @classmethod
    def fit(cls, samples, epochs=180, learning_rate=0.08):
        if not samples or any(s['split'] != 'train' for s in samples):
            raise ValueError('Classifier fitting accepts training samples only')
        size, dim = len(samples), len(FEATURE_NAMES)
        means = [sum(s['features'][j] for s in samples) / size for j in range(dim)]
        scales = [max(1e-6, math.sqrt(sum((s['features'][j] - means[j]) ** 2 for s in samples) / size)) for j in range(dim)]
        positives = sum(s['label'] for s in samples)
        if positives in (0, size):
            raise ValueError('Both successful and failed path prefixes are required')
        model = cls([0.0] * dim, 0.0, means, scales,
                    {'train_samples': size, 'positive_samples': positives, 'epochs': epochs,
                     'feature_names': list(FEATURE_NAMES), 'train_ids': sorted({s['question_id'] for s in samples}),
                     'train_groups': sorted({s['group'] for s in samples}), 'samples_sha256': fingerprint(samples),
                     'method': 'class-balanced logistic regression, full-batch gradient descent, L2=0.01'})
        rows = [[(x - m) / scale for x, m, scale in zip(s['features'], means, scales)] for s in samples]
        for _ in range(epochs):
            gradient, gb = [0.0] * dim, 0.0
            for s, row in zip(samples, rows):
                probability = cls.sigmoid(model.bias + sum(w * x for w, x in zip(model.weights, row)))
                class_weight = size / (2 * (positives if s['label'] else size - positives))
                delta = (probability - s['label']) * class_weight
                gb += delta
                for j in range(dim):
                    gradient[j] += delta * row[j]
            model.bias -= learning_rate * gb / size
            model.weights = [w - learning_rate * (g / size + 0.01 * w) for w, g in zip(model.weights, gradient)]
        return model


def classifier_metrics(model, samples):
    tp = tn = fp = fn = 0
    loss = 0.0
    for s in samples:
        probability = model.probability(s['features'])
        prediction = probability >= 0.5
        label = bool(s['label'])
        tp += prediction and label
        tn += not prediction and not label
        fp += prediction and not label
        fn += not prediction and label
        loss += (probability - int(label)) ** 2
    return {'samples': len(samples), 'accuracy': (tp + tn) / max(1, len(samples)),
            'precision': tp / max(1, tp + fp), 'recall': tp / max(1, tp + fn),
            'brier_score': loss / max(1, len(samples)), 'tp': tp, 'tn': tn, 'fp': fp, 'fn': fn}


def train_ga(graph, validation_cases, *, generations=8, population=12, budget=80, seed=42, max_questions=36):
    if not validation_cases or any(c['split'] != 'validation' for c in validation_cases):
        raise ValueError('GA fitness accepts validation cases only; test data is forbidden')
    if generations < 1 or population < 4:
        raise ValueError('Expected at least 1 generation and 4 individuals')
    rng = random.Random(seed)
    pool = list(validation_cases)
    rng.shuffle(pool)
    cases = pool[:max_questions]
    cache = {}

    def fitness(weights):
        key = tuple(round(w, 5) for w in weights)
        if key not in cache:
            results = [(case, search(graph, Question.from_dict(case['question']), 'astar',
                                    weights=weights, budget=budget, trace_limit=0)) for case in cases]
            accuracy = sum(r.answer in c['answers'] for c, r in results) / len(cases)
            expansions = sum(r.expanded for c, r in results) / (len(cases) * budget)
            # Failure gets full step penalty; fewer hops cannot compensate for wrong answers.
            steps = sum((r.steps / 4 if r.answer in c['answers'] else 1.0) for c, r in results) / len(cases)
            cache[key] = {'fitness': 4 * accuracy - 0.3 * expansions - 0.05 * steps,
                          'accuracy': accuracy, 'normalized_expansions': expansions, 'normalized_steps': steps}
        return cache[key]

    individuals = [list(MANUAL_WEIGHTS)] + [[rng.uniform(0, 5) for _ in FEATURE_NAMES] for _ in range(population - 1)]
    history = []
    for generation in range(generations):
        ranked = sorted(individuals, key=lambda w: fitness(w)['fitness'], reverse=True)
        best = ranked[0]
        history.append({'generation': generation, 'weights': list(best), **fitness(best)})
        next_population = [list(w) for w in ranked[:2]]
        while len(next_population) < population:
            parents = [max(rng.sample(ranked, 3), key=lambda w: fitness(w)['fitness']) for _ in range(2)]
            child = []
            for a, b in zip(*parents):
                value = a if rng.random() < 0.5 else b
                if rng.random() < 0.3:
                    value += rng.gauss(0, 0.7)
                child.append(round(max(0, min(6, value)), 6))
            next_population.append(child)
        individuals = next_population
    return {'weights': history[-1]['weights'], 'history': history, 'seed': seed, 'budget': budget,
            'fitness_formula': '4*accuracy - 0.3*mean_expanded/budget - 0.05*penalized_steps/4',
            'validation_ids': [c['question']['id'] for c in cases], 'validation_sha256': fingerprint(cases),
            'features': list(FEATURE_NAMES), 'manual': fitness(MANUAL_WEIGHTS),
            'notice': 'This learned heuristic is not guaranteed admissible or consistent; A* shortest-path optimality is not claimed.'}
