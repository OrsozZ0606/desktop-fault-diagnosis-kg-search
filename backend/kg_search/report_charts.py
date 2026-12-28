# -*- coding: utf-8 -*-
"""Paper-ready charts for the KG-search / fusion / calibration chapters.

Reads only frozen experiment artifacts under ``docs/`` and writes PNGs to
``docs/charts/``:
    fig5-search-variants.png, fig6-calibration.png, fig7-fusion.png, fig8-architecture.png
matplotlib is an offline plotting dependency; the backend itself stays stdlib.
"""
from __future__ import annotations

import json
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch

ROOT = Path(__file__).resolve().parents[2]
DOCS = ROOT / 'docs'
OUT = DOCS / 'charts'

plt.rcParams['font.sans-serif'] = ['Microsoft YaHei', 'SimHei', 'Noto Sans CJK SC', 'DejaVu Sans']
plt.rcParams['axes.unicode_minus'] = False

FG, SUB, GRID = '#1f2733', '#5b6675', '#e3e8ef'
GRAY, BLUE, SKY, VIOLET, RED, GREEN, AMBER = '#94a3b8', '#2563eb', '#0ea5e9', '#7c3aed', '#dc2626', '#059669', '#d97706'


def style(ax, title=None, xlabel=None, ylabel=None):
    ax.set_facecolor('white')
    ax.grid(axis='y', color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    for side in ('top', 'right'):
        ax.spines[side].set_visible(False)
    for side in ('left', 'bottom'):
        ax.spines[side].set_color('#cbd5e1')
    ax.tick_params(colors=SUB, labelsize=9)
    if title:
        ax.set_title(title, color=FG, fontsize=11, fontweight='bold', pad=8)
    if xlabel:
        ax.set_xlabel(xlabel, color=SUB, fontsize=9.5)
    if ylabel:
        ax.set_ylabel(ylabel, color=SUB, fontsize=9.5)


def search_variants():
    summary = json.loads((DOCS / 'experiments-search' / 'summary.json').read_text(encoding='utf-8'))
    rows = {r['variant']: r for r in summary['results'] if r['split'] == 'test' and r['hops'] == 'all'}
    order = ['BFS', 'A*_zero', 'MCTS', 'A*_manual', 'A*_GA', 'A*_GA_rules', 'A*_GA_ML', 'Hybrid']
    names = ['BFS', 'A*（零启发）', 'MCTS', 'A*（手工）', 'A*（GA）', 'A*（GA+规则）', 'A*（GA+ML）', '混合（全模块）']
    colors = [GRAY, GRAY, VIOLET, SKY, BLUE, BLUE, BLUE, GREEN]
    fig, axes = plt.subplots(1, 2, figsize=(12.4, 4.4), dpi=130)
    accuracy = [rows[v]['accuracy'] * 100 for v in order]
    expanded = [rows[v]['mean_expanded'] for v in order]
    y = list(range(len(order)))[::-1]
    axes[0].barh(y, accuracy, color=colors, height=0.62)
    for yi, value in zip(y, accuracy):
        axes[0].text(value + 1.5, yi, f'{value:.1f}%', va='center', fontsize=9, color=FG)
    axes[0].set_yticks(y, names)
    axes[0].set_xlim(0, 118)
    style(axes[0], '(a) 留出测试集命中率（136 题，预算 80）', 'Hit@1 / %')
    axes[1].barh(y, expanded, color=colors, height=0.62)
    for yi, value in zip(y, expanded):
        axes[1].text(value + 1.0, yi, f'{value:.2f}', va='center', fontsize=9, color=FG)
    axes[1].set_yticks(y, [''] * len(y))
    axes[1].set_xlim(0, 72)
    style(axes[1], '(b) 平均扩展节点数（越小越好）', '扩展数 / 个')
    fig.suptitle('图 5  同一测试集上 8 种搜索配置的命中率与搜索代价对比', color=FG, fontsize=12.5, fontweight='bold', y=1.01)
    fig.tight_layout()
    fig.savefig(OUT / 'fig5-search-variants.png', bbox_inches='tight', facecolor='white')
    plt.close(fig)


def calibration_figure():
    report = json.loads((DOCS / 'experiments-search' / 'calibration.json').read_text(encoding='utf-8'))
    llm = report['llm_node_scores']
    nodes = report['llm_nodes']
    classifier = report['path_value_classifier']
    fig, axes = plt.subplots(1, 3, figsize=(14.6, 4.3), dpi=130)

    ax = axes[0]
    for offset, flag, color, label in ((0.0, True, BLUE, '查询前缀相容（8 条）'), (1.0, False, RED, '不相容（64 条）')):
        xs, ys = [], []
        for index, row in enumerate([n for n in nodes if n['compatible'] == flag]):
            xs.append(offset + (index % 9 - 4) * 0.022)
            ys.append(row['model_score'])
        ax.scatter(xs, ys, s=34, color=color, alpha=0.8, label=label, zorder=3, edgecolors='white', linewidths=0.5)
        ax.scatter([offset], [sum(ys) / len(ys)], marker='_', s=420, color=FG, zorder=4, linewidths=1.6)
    ax.axhline(0.5, color=SUB, linestyle='--', linewidth=1)
    ax.text(-0.42, 0.505, 'score = 0.5', fontsize=8, color=SUB, va='bottom', ha='left')
    ax.set_xticks([0, 1], ['相容前缀\n均值 0.67', '不相容前缀\n均值 0.49'])
    ax.set_xlim(-0.45, 1.45)
    ax.set_ylim(0.25, 0.95)
    ax.legend(fontsize=8, frameon=False, loc='lower left')
    style(ax, '(a) 大模型节点评分分布', '查询前缀类别', '模型 score')

    ax = axes[1]
    labels = ['原始评分', 'Platt 校准\n(LOO)', '符号门控']
    ece = [llm['raw']['ece5'], llm['platt_loo']['ece5'], llm['symbolic_gate']['ece5']]
    brier = [llm['raw']['brier'], llm['platt_loo']['brier'], llm['symbolic_gate']['brier']]
    x = [0, 1, 2]
    width = 0.36
    bars1 = ax.bar([i - width / 2 for i in x], ece, width, color=[GRAY, SKY, BLUE], label='ECE（5 桶）')
    bars2 = ax.bar([i + width / 2 for i in x], brier, width, color=[GRAY, SKY, BLUE], alpha=0.5, hatch='//', label='Brier')
    for bars in (bars1, bars2):
        for bar in bars:
            ax.text(bar.get_x() + bar.get_width() / 2, bar.get_height() + 0.008, f'{bar.get_height():.3f}',
                    ha='center', fontsize=8.2, color=FG)
    ax.set_xticks(x, labels)
    ax.set_ylim(0, 0.47)
    ax.legend(fontsize=8, frameon=False, loc='upper right')
    style(ax, '(b) 72 次真实评分：校准前后误差', '', '误差')

    ax = axes[2]
    histogram = classifier.get('test_histogram') or []
    if histogram:
        width = 0.045
        ax.bar([b['center'] for b in histogram], [b['negative'] for b in histogram], width,
               color=GRAY, label='负样本（未能延伸为证明）')
        ax.bar([b['center'] for b in histogram], [b['positive'] for b in histogram], width,
               bottom=[b['negative'] for b in histogram], color=BLUE, label='正样本（可延伸为证明）')
        ax.axvline(classifier['separation']['positive_min'], color=RED, linestyle='--', linewidth=1)
        ax.text(classifier['separation']['positive_min'] - 0.02, 560, '正样本最小概率\n0.880', ha='right',
                fontsize=7.8, color=RED)
        ax.text(0.52, 560, '负样本最大概率 0.719', fontsize=7.8, color=SUB)
        ax.set_xlim(0, 1)
        ax.set_ylim(0, 960)
    ax.legend(fontsize=7.6, frameon=False, loc='upper left', bbox_to_anchor=(0.0, 0.99))
    style(ax, '(c) 路径价值分类器测试集概率分布', '预测为“有效路径前缀”的概率', '样本数')

    fig.suptitle('图 6  置信校准分析：大模型节点评分与路径价值概率', color=FG, fontsize=12.5, fontweight='bold', y=1.02)
    fig.tight_layout()
    fig.savefig(OUT / 'fig6-calibration.png', bbox_inches='tight', facecolor='white')
    plt.close(fig)


def fusion_figure():
    data = json.loads((DOCS / 'experiments-v3' / 'results.json').read_text(encoding='utf-8'))['metrics']
    methods = ['严格规则', 'Noisy-OR', '标准D-S', '仅折扣D-S', '折扣+Yager']
    colors = {'严格规则': GRAY, 'Noisy-OR': AMBER, '标准D-S': SKY, '仅折扣D-S': VIOLET, '折扣+Yager': BLUE}
    noises = sorted({m['noise'] for m in data})
    fig, axes = plt.subplots(1, 2, figsize=(12.4, 4.3), dpi=130)
    for method in methods:
        rows = sorted([m for m in data if m['method'] == method], key=lambda m: m['noise'])
        xs = [r['noise'] * 100 for r in rows]
        axes[0].plot(xs, [r['selective_accuracy'] * 100 for r in rows], marker='o', markersize=4.5,
                     color=colors[method], linewidth=1.9, label=method)
        axes[1].plot(xs, [r['coverage'] * 100 for r in rows], marker='o', markersize=4.5,
                     color=colors[method], linewidth=1.9, label=method)
    for ax in axes:
        ax.set_xticks([0, 10, 20, 30])
        ax.set_xlabel('观测翻转率 / %', color=SUB, fontsize=9.5)
        ax.legend(fontsize=8, frameon=False, loc='lower left')
    axes[0].set_ylim(55, 103)
    axes[1].set_ylim(20, 104)
    style(axes[0], '(a) 选择性准确率（仅统计已判定案例）', '观测翻转率 / %', '%')
    style(axes[1], '(b) 判定覆盖率（已判定案例占比）', '观测翻转率 / %', '%')
    fig.suptitle('图 7  2000 个仿真案例上的准确率—覆盖率权衡（每档 500 例）', color=FG, fontsize=12.5, fontweight='bold', y=1.02)
    fig.tight_layout()
    fig.savefig(OUT / 'fig7-fusion.png', bbox_inches='tight', facecolor='white')
    plt.close(fig)


def architecture():
    fig, ax = plt.subplots(figsize=(13.2, 8.8), dpi=130)
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 72)
    ax.axis('off')

    def box(x, y, w, h, title, body, face, edge, title_color=FG, body_dy=5.4):
        patch = FancyBboxPatch((x, y), w, h, boxstyle='round,pad=0.35,rounding_size=1.1',
                               linewidth=1.4, edgecolor=edge, facecolor=face)
        ax.add_patch(patch)
        ax.text(x + w / 2, y + h - 1.9, title, ha='center', va='top', fontsize=10.4, fontweight='bold', color=title_color)
        if body:
            ax.text(x + w / 2, y + h - body_dy, body, ha='center', va='top', fontsize=8.7, color=SUB, linespacing=1.7)

    def arrow(x1, y1, x2, y2, color=SUB, lw=1.5):
        ax.add_patch(FancyArrowPatch((x1, y1), (x2, y2), arrowstyle='-|>', mutation_scale=12, linewidth=lw, color=color))

    box(3, 58.0, 94, 11.0, '交互层  Vue 3 + Vite + Element Plus 单页应用（run.py 一键启动，前端 5180 / 后端 8000）',
        '诊断工作台 · 推理思考流 · 反向问询 · D-S 融合实验台 · 搜索工作台 · 同题对比实验\n交互搜索树 · 人工标注与推理历史 · 搜索过程与模型评分审计',
        '#eff6ff', '#93c5fd', '#1d4ed8', body_dy=5.6)

    box(3, 47.0, 94, 8.6, '接口层  FastAPI（10 条诊断路由 + 搜索实验路由；Pydantic 强校验；三值证据传输）',
        '/api/chat/rule · /api/chat/ask · /api/chat/ds · /api/search · /api/knowledge/* · /api/search-lab/{run,compare,experiments,artifacts}',
        '#f0fdf4', '#86efac', '#15803d', body_dy=5.4)

    eng = [
        (3.0, '规则推理引擎', '三值正向链式推理\n议程驱动五道剪枝\n部分命中 · 反向问询'),
        (25.4, '证据融合引擎', 'Noisy-OR 贝叶斯\nD-S 标准/折扣/Yager\nBel-Pl 区间与拒判'),
        (47.8, '多跳搜索层', 'BFS · A* · UCT-MCTS\nGA 进化启发权重\n路径价值分类器'),
        (70.2, '语义引导与校准', 'DeepSeek 节点评分\n符号约束门控\n失败回退 · 审计'),
    ]
    for x, title, body in eng:
        box(x, 29.0, 20.6, 13.4, title, body, 'white', '#60a5fa', '#1e40af', body_dy=5.4)

    box(3, 12.5, 44.5, 12.0, '知识层：规则库 v2.0', '283 条规则 · 630 个现象 · 266 个结论\n276 正/反向 CSV 规则 + 7 条 overlay 补充规则\n每条结论带 rule_id / 复核步骤 / 来源 URL',
        '#fff7ed', '#fdba74', '#c2410c', body_dy=5.2)
    box(52.5, 12.5, 44.5, 12.0, '知识层：规则知识图谱', '1 531 个实体 · 3 640 条三元组\n实体：现象 E / 规则 R / 结论 F / 复核 C / 来源 S\n关系：supports_rule · concludes · has_check · cites_source',
        '#fff7ed', '#fdba74', '#c2410c', body_dy=5.2)

    box(3, 1.0, 94, 7.0, '评测与证据层  docs/experiments-search · docs/experiments-v3 · docs/charts',
        '816 道 2–4 跳题（540/140/136 按类别留出） · 2 000 个 D-S 仿真案例 · 136 题×8 配置搜索对比\n18 题×72 次真实大模型评分 · 校准分析（ECE/Brier/Platt） · 约束审计 · 鲁棒性注入',
        '#f8fafc', '#cbd5e1', '#334155', body_dy=4.3)

    arrow(50, 58.0, 50, 55.9)
    for x in (13, 35.5, 58, 80.5):
        arrow(x, 46.8, x, 42.7)
    arrow(25, 28.8, 25, 24.9)
    arrow(58, 28.8, 58, 24.9)
    arrow(73, 28.8, 73, 24.9)
    arrow(25, 12.3, 25, 8.3)
    arrow(75, 12.3, 75, 8.3)
    fig.savefig(OUT / 'fig8-architecture.png', bbox_inches='tight', facecolor='white')
    plt.close(fig)


if __name__ == '__main__':
    search_variants()
    calibration_figure()
    fusion_figure()
    architecture()
    print('charts written to', OUT)
