"""BFS, best-first A* and UCT MCTS over identical guarded graph states.

Budget = number of nonterminal states whose outgoing edges are enumerated.
MCTS also reports UCT iterations as `work`; one iteration adds at most one state.
No rollout secretly traverses extra graph edges outside the expansion budget.
"""
import heapq
import math
import random
import time
from collections import Counter, deque
from dataclasses import dataclass, field

from .heuristic import MANUAL_WEIGHTS, heuristic, validate_weights
from .model import SearchResult, actions, category_at, initial, is_goal, transition


@dataclass
class TreeNode:
    state: object
    parent: int = -1
    children: list = field(default_factory=list)
    visits: int = 0
    value: float = 0.0
    opened: bool = False


def search(graph, question, algorithm='astar', *, budget=160, seed=42,
           weights=MANUAL_WEIGHTS, expert=False, evaluator=None, guide=None,
           trace_limit=1500, exploration=1.4):
    if algorithm not in ('bfs', 'astar', 'mcts'):
        raise ValueError('Unknown search algorithm')
    if not isinstance(budget, int) or isinstance(budget, bool) or budget < 1:
        raise ValueError('Expansion budget must be a positive integer')
    if not 2 <= question.hops <= 4 or question.start not in graph.entities:
        raise ValueError('Expected a known start and a 2-4-hop question')
    if question.category_plan and len(question.category_plan) != question.hops:
        raise ValueError('Category plan must match the relation plan length')
    if any(type(v) is not bool for v in question.observations.values()):
        raise ValueError('Observation values must be boolean')
    validate_weights(weights)
    started = time.perf_counter()
    rng, pruned = random.Random(seed), Counter()
    root = initial(question)
    nodes = [TreeNode(root)]
    trace = [{'id': 0, 'parent': None, 'entity': root.entity, 'depth': 0,
              'edge': None, 'expanded': False, 'goal': False, 'score': 0.0}]
    expanded = generated = redundant = work = 0
    found = None
    guide_before = dict(guide.stats) if guide else {}

    def priority(state):
        cost = state.depth + heuristic(graph, question, state, weights)
        if evaluator is not None:
            cost += 2.0 * (1 - evaluator.predict(graph, question, state))
        if guide is not None:
            evaluation = guide.evaluate(graph, question, state)
            # Model invalidity is advisory; a hallucinated veto cannot delete a real edge.
            if not evaluation.get('fallback', False):
                cost += 1.5 * (1 - evaluation['score']) + (0 if evaluation['legal'] else 0.5)
        return cost

    def add_child(parent_id, edge):
        nonlocal generated, redundant
        state = transition(nodes[parent_id].state, edge)
        index = len(nodes)
        nodes.append(TreeNode(state, parent_id))
        nodes[parent_id].children.append(index)
        generated += 1
        path = [graph.edges[i] for i in state.path]
        if (any(e.relation != question.relations[i] or e.category != category_at(question, i)
                or question.reviewed_only and not e.reviewed for i, e in enumerate(path))
                or len(set(state.visited)) < len(state.visited)):
            redundant += 1
        score = priority(state) if algorithm != 'bfs' else float(state.depth)
        if len(trace) < trace_limit:
            trace.append({'id': index, 'parent': parent_id, 'entity': state.entity,
                          'edge': edge.id, 'depth': state.depth, 'expanded': False,
                          'goal': is_goal(graph, question, state), 'score': round(score, 5)})
        return index, score

    def expand(index):
        nonlocal expanded
        nodes[index].opened = True
        expanded += 1
        if index < len(trace):
            trace[index]['expanded'] = True
            trace[index]['expansion_order'] = expanded
        return actions(graph, question, nodes[index].state, expert, pruned)

    if algorithm in ('bfs', 'astar'):
        frontier = deque([0]) if algorithm == 'bfs' else [(0.0, 0)]
        while frontier:
            work += 1
            index = frontier.popleft() if algorithm == 'bfs' else heapq.heappop(frontier)[1]
            state = nodes[index].state
            if is_goal(graph, question, state):
                found = state
                break
            if state.depth >= question.hops:
                continue
            if expanded >= budget:
                break
            for edge in expand(index):
                child, score = add_child(index, edge)
                if algorithm == 'bfs':
                    frontier.append(child)
                else:
                    heapq.heappush(frontier, (score, child))
    else:
        # UCT: selection, expansion, random rollout, backpropagation.
        # Rollout expansions enter the same tree and consume the SAME budget.
        max_iterations = max(100, budget * 12)
        while work < max_iterations:
            work += 1
            index, route = 0, [0]
            while nodes[index].opened and nodes[index].children:
                parent = nodes[index]
                unvisited = [i for i in parent.children if not nodes[i].visits]
                if unvisited:
                    index = rng.choice(unvisited)
                else:
                    def uct(i):
                        child = nodes[i]
                        return child.value / child.visits + exploration * math.sqrt(math.log(parent.visits + 1) / child.visits)
                    index = max(parent.children, key=uct)
                route.append(index)
            state = nodes[index].state
            if is_goal(graph, question, state):
                found = state
                reward = 1.0
            elif not nodes[index].opened and state.depth < question.hops:
                if expanded >= budget:
                    break
                for edge in expand(index):
                    add_child(index, edge)
                while nodes[index].children:
                    index = rng.choice(nodes[index].children)
                    route.append(index)
                    state = nodes[index].state
                    if is_goal(graph, question, state) or state.depth >= question.hops:
                        break
                    if not nodes[index].opened:
                        if expanded >= budget:
                            break
                        for edge in expand(index):
                            add_child(index, edge)
                if is_goal(graph, question, state):
                    found = state
                    reward = 1.0
                elif state.depth >= question.hops or not nodes[index].children and nodes[index].opened:
                    reward = 0.0
                else:
                    reward = 0.7 / (1 + max(0.0, priority(state) - state.depth))
            else:
                reward = 0.0
                nodes[index].opened = True
            for i in route:
                nodes[i].visits += 1
                nodes[i].value += reward
            if found is not None:
                break

    # An exhausted frontier is distinct from a computational cutoff.
    status = 'found' if found else ('budget_exhausted' if expanded >= budget else
                                    'iteration_limit' if algorithm == 'mcts' and work >= max_iterations else 'no_path')
    stats = {}
    if guide is not None:
        stats = {key: value - guide_before.get(key, 0) for key, value in guide.stats.items()}
        stats.update({'provider': guide.provider, 'model': guide.model, 'live': guide.live})
        stats['verified_live_responses'] = bool(guide.live and stats.get('successes', 0))
    if found is not None:
        winner = next(i for i, node in enumerate(nodes) if node.state.path == found.path)
        while winner >= 0:
            if winner < len(trace):
                trace[winner]['selected_path'] = True
            winner = nodes[winner].parent
    return SearchResult(algorithm, status, found.entity if found else None,
                        list(found.path) if found else [], expanded, generated,
                        found.depth if found else None, redundant, redundant / max(1, generated),
                        work, round((time.perf_counter() - started) * 1000, 4), dict(pruned), trace, stats)
