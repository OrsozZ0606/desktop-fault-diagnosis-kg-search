from __future__ import annotations

from collections import defaultdict
from dataclasses import asdict, dataclass, field
from typing import Optional


@dataclass(frozen=True)
class Entity:
    id: str
    label: str
    kind: str


@dataclass(frozen=True)
class Edge:
    id: str
    head: str
    relation: str
    tail: str
    category: str = ''
    requires: tuple = ()
    asserts: tuple = ()
    reviewed: bool = True
    source: str = 'classroom_kb'


class Graph:
    def __init__(self, entities, edges):
        entities, edges = list(entities), list(edges)
        self.entities = {n.id: n for n in entities}
        self.edges = {e.id: e for e in edges}
        if len(self.entities) != len(entities) or len(self.edges) != len(edges):
            raise ValueError('Duplicate entity or edge ID')
        self.out = defaultdict(list)
        for e in edges:
            if e.head not in self.entities or e.tail not in self.entities:
                raise ValueError('Edge endpoint is absent from graph')
            self.out[e.head].append(e)

    def to_dict(self):
        return {'entities': [asdict(e) for e in self.entities.values()],
                'triples': [asdict(e) for e in self.edges.values()]}


@dataclass(frozen=True)
class Question:
    id: str
    text: str
    start: str
    relations: tuple
    target_type: str
    category: str
    observations: dict
    reviewed_only: bool = False
    category_plan: tuple = ()

    @property
    def hops(self):
        return len(self.relations)

    def to_dict(self):
        return asdict(self)

    @classmethod
    def from_dict(cls, data):
        return cls(**{**data, 'relations': tuple(data['relations']), 'category_plan': tuple(data.get('category_plan', ()))})


@dataclass(frozen=True)
class State:
    entity: str
    path: tuple = ()
    facts: tuple = ()
    visited: tuple = ()

    @property
    def depth(self):
        return len(self.path)


def initial(question):
    return State(question.start, facts=tuple(sorted(question.observations.items())),
                 visited=(question.start,))


def transition(state, edge):
    facts = dict(state.facts)
    if edge.asserts:
        facts[edge.asserts[0]] = edge.asserts[1]
    return State(edge.tail, state.path + (edge.id,), tuple(sorted(facts.items())),
                 state.visited + (edge.tail,))


def category_at(question, depth):
    return question.category_plan[depth] if question.category_plan else question.category


def is_goal(graph, question, state):
    if state.depth != question.hops or graph.entities[state.entity].kind != question.target_type:
        return False
    path = [graph.edges[i] for i in state.path]
    return (tuple(e.relation for e in path) == question.relations
            and all(e.category == category_at(question, i) for i, e in enumerate(path))
            and (not question.reviewed_only or all(e.reviewed for e in path)))


def actions(graph, question, state, expert=False, rejected=None):
    """Conjunction guards are mandatory in EVERY baseline; experts only prune sooner."""
    if state.depth >= question.hops:
        return []
    facts, result = dict(state.facts), []
    for edge in graph.out[state.entity]:
        reason = None
        if any(code not in facts or facts[code] is not value for code, value in edge.requires):
            reason = 'unsatisfied_conditions'
        elif edge.asserts and edge.asserts[0] in facts and facts[edge.asserts[0]] is not edge.asserts[1]:
            reason = 'contradictory_fact'
        elif expert:
            if edge.relation != question.relations[state.depth]:
                reason = 'relation_mismatch'
            elif edge.category != category_at(question, state.depth):
                reason = 'category_mismatch'
            elif question.reviewed_only and not edge.reviewed:
                reason = 'unreviewed_branch'
            elif edge.tail in state.visited:
                reason = 'cycle'
        if reason:
            if rejected is not None:
                rejected[reason] += 1
        else:
            result.append(edge)
    return result


@dataclass
class SearchResult:
    algorithm: str
    status: str
    answer: Optional[str]
    path: list
    expanded: int
    generated: int
    steps: Optional[int]
    redundant: int
    redundancy_ratio: float
    work: int
    elapsed_ms: float
    pruned: dict = field(default_factory=dict)
    trace: list = field(default_factory=list)
    llm: dict = field(default_factory=dict)

    def to_dict(self):
        return asdict(self)

