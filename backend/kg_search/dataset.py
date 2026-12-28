"""A provenance-preserving graph derived from the existing classroom rule CSV.

This is a template-generated, transductive teaching benchmark, not a real-device
accuracy benchmark. The graph is shared; question categories are held out.
Rules remain entities with conjunctive guards instead of becoming false single
symptom -> fault implications. Source URLs are metadata, never downloaded.
"""
import hashlib
import json
import random
from collections import defaultdict

from kb_v2.kb_importer import load

from .model import Edge, Entity, Graph, Question, category_at

RELATIONS = ('supports_rule', 'concludes', 'has_check', 'cites_source')
RELATION_LABELS = {'supports_rule': '满足前提并进入规则', 'concludes': '推出结论',
                   'has_check': '建议复核', 'cites_source': '依据来源',
                   'in_category': '所属类别', 'lists_rule': '包含规则', 'mentions': '提及前提'}


def fingerprint(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode('utf-8')).hexdigest()


def build_graph(kb=None):
    kb = kb or load()
    entities = {code: Entity(code, label, 'symptom' if code.startswith('E') else 'conclusion')
                for code, label in kb.symbols.items()}
    edges = []
    for rule in kb.rules:
        rid, cat = rule['id'], rule['category_code']
        rule_node, check_node, category_node = 'rule:' + rid, 'check:' + rid, 'category:' + cat
        reviewed = rule['source'] == 'csv'
        entities[rule_node] = Entity(rule_node, rid + ' ' + rule['title'], 'rule')
        entities[check_node] = Entity(check_node, rule['verification_steps'] or '补充观测后复核', 'check')
        entities[category_node] = Entity(category_node, rule['category'], 'category')
        guards = tuple(sorted(rule['cond'].items()))

        def add(suffix, head, relation, tail, requires=(), asserts=()):
            edges.append(Edge(rid + ':' + suffix, head, relation, tail, cat, requires, asserts,
                              reviewed, rule['source']))

        for symbol in rule['cond']:
            add('enter:' + symbol, symbol, 'supports_rule', rule_node, guards)
            # A reference edge is NOT a diagnosis implication; it creates realistic distractors.
            add('mention:' + symbol, rule_node, 'mentions', symbol)
        add('conclusion', rule_node, 'concludes', rule['conclude'], guards, (rule['conclude'], True))
        add('check', rule['conclude'], 'has_check', check_node)
        add('category', rule_node, 'in_category', category_node)
        add('listing', category_node, 'lists_rule', rule_node)
        for source in rule['source_ids'].split(';'):
            if not source:
                continue
            source_node = 'source:' + source
            entities[source_node] = Entity(source_node, '知识库引用 ' + source, 'source')
            add('source:' + source, check_node, 'cites_source', source_node)
    graph = Graph(entities.values(), edges)
    graph.category_labels = {r['category_code']: r['category'] for r in kb.rules}
    graph.provenance = {
        'description': '由既有台式机规则库派生；CSV 与 AI overlay 明确区分；非实机故障样本',
        'rules': len(kb.rules), 'source_files': ['kb_v2/kb_data/规则库-v2.0.csv', 'kb_v2/overlay_branches.json'],
        'validation': '沿用课堂规则，未做硬件实测；source 引用存在不代表已核验外部文献内容',
        'category_labels': graph.category_labels,
    }
    return graph


def oracle_paths(graph, question):
    """Independent schema-constrained exhaustive enumerator, never called by search.

    It directly checks raw triples and three-valued guards. It does not call the
    search transition/actions/goal helpers, and never supplies a heuristic value.
    """
    paths = []

    def visit(entity, depth, facts, path):
        if depth == question.hops:
            if graph.entities[entity].kind == question.target_type:
                paths.append((entity, tuple(path)))
            return
        for edge in graph.out[entity]:
            if edge.relation != question.relations[depth] or edge.category != category_at(question, depth):
                continue
            if question.reviewed_only and not edge.reviewed:
                continue
            if not all(code in facts and facts[code] is value for code, value in edge.requires):
                continue
            next_facts = dict(facts)
            if edge.asserts:
                code, value = edge.asserts
                if code in facts and facts[code] is not value:
                    continue
                next_facts[code] = value
            visit(edge.tail, depth + 1, next_facts, path + [edge.id])

    visit(question.start, 0, dict(question.observations), [])
    return paths


def oracle_answers(graph, question):
    return sorted({entity for entity, path in oracle_paths(graph, question)})


def build_dataset(graph, seed=42):
    kb, rng = load(), random.Random(seed)
    categories = sorted({r['category_code'] for r in kb.rules})
    rng.shuffle(categories)
    chain_categories = {r['category_code'] for r in kb.rules
                        if r['source'] == 'csv' and any(s.startswith('F') for s in r['cond'])}
    # Cover actual rule chaining in BOTH held-out splits, without sharing categories.
    # Stratification uses graph structure, never algorithm outcomes or answer scores.
    for start, stop in ((14, 18), (18, len(categories))):
        if not any(cat in chain_categories for cat in categories[start:stop]):
            donor = next(i for i, cat in enumerate(categories[:14]) if cat in chain_categories)
            categories[donor], categories[start] = categories[start], categories[donor]
    split_by_cat = {cat: 'train' if i < 14 else 'validation' if i < 18 else 'test'
                    for i, cat in enumerate(categories)}
    by_conclusion = defaultdict(list)
    for r in kb.rules:
        by_conclusion[r['conclude']].append(r)
    eligible = [r for r in kb.rules if r['source'] == 'csv']
    cases = []
    for rule in eligible:
        observations = {'E1': True}

        def collect(symbol, value, seen):
            if symbol.startswith('E'):
                if symbol in observations and observations[symbol] is not value:
                    return False
                observations[symbol] = value
                return True
            if not value or symbol in seen:
                return False
            for parent in by_conclusion[symbol]:
                before = dict(observations)
                if all(collect(s, v, seen | {symbol}) for s, v in parent['cond'].items()):
                    return True
                observations.clear()
                observations.update(before)
            return False

        if not all(collect(s, v, set()) for s, v in rule['cond'].items()):
            continue
        # More than one active branch, with shared context and conflicting evidence kept explicit.
        for noise in rng.sample(eligible, min(14, len(eligible))):
            if any(s.startswith('F') for s in noise['cond']):
                continue
            if any(s in observations and observations[s] is not v for s, v in noise['cond'].items()):
                continue
            observations.update(noise['cond'])
        cat = rule['category_code']
        cat_label = rule['category']
        f_premises = [symbol for symbol in rule['cond'] if symbol.startswith('F')]
        if len(f_premises) == 1:
            for parent in by_conclusion[f_premises[0]]:
                parent_cat = parent['category_code']
                q = Question(f'{rule["id"]}-chain-h4',
                             f'在所列观测下，先推导{parent["category"]}的中间结论，再在{cat_label}中可推出哪些后续结论？',
                             'E1', ('supports_rule', 'concludes', 'supports_rule', 'concludes'),
                             'conclusion', cat, dict(observations), True, (parent_cat, parent_cat, cat, cat))
                answers = oracle_answers(graph, q)
                if answers:
                    cases.append({'question': q.to_dict(), 'answers': answers,
                                  'split': split_by_cat[cat], 'group': cat,
                                  'generation_anchor': rule['base_id'], 'origin': 'guarded_rule_chain'})
                    break
        for hops, target, suffix in ((2, 'conclusion', '能推出哪些结论'),
                                      (3, 'check', '有效结论对应哪些复核步骤'),
                                      (4, 'source', '相关复核步骤引用了哪些知识来源')):
            q = Question(f'{rule["id"]}-h{hops}', f'在已列出的观测下，针对“{cat_label}”，{suffix}？',
                         'E1', RELATIONS[:hops], target, cat, dict(observations), True)
            answers = oracle_answers(graph, q)
            if answers:
                cases.append({'question': q.to_dict(), 'answers': answers,
                              'split': split_by_cat[cat], 'group': cat,
                              'generation_anchor': rule['base_id'], 'origin': 'rule_template'})
    return cases

