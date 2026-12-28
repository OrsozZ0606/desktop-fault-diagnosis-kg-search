import argparse
import json

from .dataset import build_dataset, build_graph
from .experiments import DEFAULT_OUTPUT, benchmark, load_models, prepare, train, validate_models
from .llm import configuration
from .robustness import run_robustness
from .visualize import export_samples


def main():
    parser = argparse.ArgumentParser(description='台式机知识图谱多跳搜索：数据、训练、实验、搜索树')
    parser.add_argument('command', choices=['prepare', 'train', 'benchmark', 'demo', 'all', 'llm-check'])
    parser.add_argument('--output', type=type(DEFAULT_OUTPUT), default=DEFAULT_OUTPUT)
    parser.add_argument('--seed', type=int, default=42)
    parser.add_argument('--budget', type=int, default=80)
    parser.add_argument('--live-llm', action='store_true', help='显式启用 DeepSeek 付费调用；默认不调用云模型')
    parser.add_argument('--llm-cases', type=int, default=6)
    parser.add_argument('--llm-calls', type=int, default=4)
    args = parser.parse_args()
    if args.budget < 1 or not 1 <= args.llm_cases <= 30 or not 1 <= args.llm_calls <= 8:
        parser.error('budget >= 1, llm-cases 1..30, llm-calls 1..8')
    if args.command == 'llm-check':
        config = configuration()
        print(json.dumps({'configured': bool(config['api_key']), 'model': config['model'],
                          'base_url': config['base_url'], 'live_call_made': False}, ensure_ascii=False))
        return
    if args.live_llm and not configuration()['api_key']:
        parser.error('尚未配置密钥；先运行 python -m kg_search.configure。未调用模型，也不生成伪造结果。')
    if args.command in ('prepare', 'all'):
        graph, cases, manifest = prepare(args.output, args.seed)
        print(f'数据准备完成：{manifest["entities"]} 实体 / {manifest["triples"]} 三元组 / {len(cases)} 问题', flush=True)
        if args.command == 'prepare':
            return
    else:
        graph = build_graph()
        cases = build_dataset(graph, args.seed)
    if args.command in ('train', 'all'):
        model, ga = train(graph, cases, args.output, args.seed)
        print(f'训练完成：{model.metadata["train_samples"]} 路径样本，GA {len(ga["history"])} 代', flush=True)
        if args.command == 'train':
            return
    else:
        model, ga = load_models(args.output)
    validate_models(graph, cases, model, ga)
    if args.command in ('benchmark', 'all'):
        summary = benchmark(graph, cases, model, ga, args.output, budget=args.budget,
                            seeds=(args.seed, args.seed + 1, args.seed + 2), live_llm=args.live_llm,
                            llm_cases=args.llm_cases, llm_calls=args.llm_calls)
        for row in summary['results']:
            if row['split'] == 'test' and row['hops'] == 'all':
                print(f'{row["variant"]:16} accuracy={row["accuracy"]:.3f} expanded={row["mean_expanded"]:.2f}')
        print('LLM 状态：' + summary['llm_status'], flush=True)
    if args.command in ('demo', 'all'):
        export_samples(graph, cases, model, ga, args.output)
        run_robustness(graph, cases, model, ga, args.output)
        print('搜索树与失败注入样例已导出：' + str(args.output), flush=True)


if __name__ == '__main__':
    main()
