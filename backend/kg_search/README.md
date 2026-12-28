# 知识图谱多跳搜索模块

这是第三次课堂任务的代码实现与原始实验数据入口。PPT 和实验报告暂不生成。

## 启动与复现

从项目根目录执行 `python run.py`，打开原网页后点击左侧“搜索”。直接地址是 `http://127.0.0.1:5180/#search`。

在 `backend/` 目录执行：

```powershell
python -m kg_search all
python -m unittest discover -s kg_search/tests -v
```

`all` 会依次生成图谱和问答集、训练分类器、运行 GA、执行离线比较、导出搜索树与失败案例。默认随机种子为 42，扩展预算为 80。独立命令包括 `prepare`、`train`、`benchmark`、`demo`。改变数据或划分种子后须重新训练；服务需重启以加载新问题集。旧模型与当前数据的指纹不匹配时拒绝评测。

新增核心代码使用 Python 标准库。网页接口复用项目已有的 FastAPI、Pydantic 和 Vue；接口测试还需要 `httpx`。

## 与任务要求的对应

| 要求 | 代码 |
| --- | --- |
| 实体、关系、三元组，2～4 跳问答 | `dataset.py`，数据导出为 `graph.json`、`triples.csv`、`questions.json` |
| 状态空间建模与三种搜索 | `model.py`、`search.py` |
| 手工 h 与 GA 优化 | `heuristic.py`、`learning.py:train_ga` |
| LLM 合法性、reward 和解释 | `llm.py:NodeGuide`；DeepSeek 仅返回节点评估对象 |
| 路径分类器、专家系统 | `learning.py:ValueModel`、`model.py:actions` |
| 对比实验、搜索树、失败分析 | `experiments.py`、`visualize.py`、`robustness.py` |
| 置信校准与约束审计 | `calibration.py`、`report_charts.py`、`tests/test_calibration.py` |
| 原网页集成 | `api.py`，前端 `SearchLab.vue`、`SearchTree.vue`、`SearchExperiments.vue` |

## 状态空间与规则语义

状态为 `(当前实体, 路径, 已知事实, 已访问实体序列)`。起始状态只接收明确的布尔观测。动作是当前实体的真实出边；边的合取前提全部成立才可执行。转移追加一条边，若是结论边则把新结论加入该路径的事实。各分支不共享可变事实。

正确终点必须同时满足：指定跳数、目标实体类型、完整关系序列、逐跳类别约束和主规则来源限制。完整答案集合仅在评测层使用，不放入 `Question`，也不传给搜索器、分类器预测函数或 LLM。

原规则被表示为独立规则实体。例如四跳逻辑链：

```text
E1 → supports_rule → R1 → concludes → F1
F1 → supports_rule → R11 → concludes → F11
```

进入 R1 和 R11 都必须满足各自的全部前提。不会把“多个条件同时成立才能推出结论”拆成若干独立的单现象因果边。另有“现象→规则→结论→复核步骤→来源”的四跳溯源题。跨类别的逻辑链用显式逐跳类别计划表达。

终止原因分为 `found`、`no_path`、`budget_exhausted`、`iteration_limit`。失败时答案为 `null`，不编造结果。

## 搜索算法与预算

- BFS 使用 FIFO 队列；A* 使用按 `f=g+h` 排序的优先队列。`A*_zero` 将全部权重设为 0，是同实现口径下的均匀代价对照。
- MCTS 实现 UCT 选择、扩展、随机 rollout 和回传，UCT 系数默认 1.4。rollout 的扩展也进入同一搜索树并扣除相同预算，不能隐藏额外搜索开销。
- 扩展数指“枚举某个非终止状态出边”的次数。另记生成状态数、队列弹出数 / UCT 迭代数和耗时。
- 不按实体全局去重：相同实体可能携带不同事实和路径约束，直接合并会丢失正确证明。

## 启发函数与 GA

`h = w0*剩余跳数 + w1*关系前缀错误数 + w2*类别前缀错误数 + w3*循环比例 + w4*非主规则来源比例`。

手工权重固定为 `[0.35, 0.8, 0.6, 0.3, 0.2]`。GA 使用 12 个体、8 代、精英保留、锦标赛选择、交叉和高斯变异。仅用固定抽样的验证集问题评价适应度：

```text
fitness = 4*命中率 - 0.3*平均扩展数/预算 - 0.05*惩罚后的归一化路径步数
```

失败题的路径步数按最大跳数惩罚。参数选择不读取测试题标签，测试前冻结模型并保存数据 / 模型 SHA-256 指纹。GA 优化后的 h 不保证可采纳或一致，所以保留 A* 排序公式，但不宣称最短路径最优性。

## 路径学习与专家约束

`path_samples_train.json` 保存训练题的成功 / 失败路径前缀、特征、标签和来源题号。正样本是能够延伸成有效证明的前缀，负样本来自受限盲目遍历且无法完成查询的分支。离线穷举器只负责标签和评测，不进入在线搜索。

分类器是从零实现的带类别平衡和 L2 正则的逻辑回归，特征只来自当前路径，不使用未来真实距离、答案 ID 或隐藏标签。标准化只在训练样本上拟合。验证 / 测试分类指标包括混淆矩阵、准确率、精确率、召回率、Brier 分数。

合取前提和矛盾事实检查是所有算法共有的合法性底线。可消融的专家模块提前剪去关系错误、类别错误、循环，以及查询明确要求主规则来源时的 overlay 分支。学习评估器只改变排序，不硬删除低分分支。

## DeepSeek V4.1 Flash

本机已配置 API Key，已完成 18 道留出题的真实配对实验，72 次模型评分均通过格式校验。原始审计与模拟故障注入分别保存。

```powershell
python -m kg_search.configure
python -m kg_search llm-check
python -m kg_search benchmark --live-llm --llm-cases 18 --llm-calls 4
```

配置程序通过隐藏输入保存密钥至项目根目录的 `.env.local`，该文件被 Git 忽略。也支持环境变量 `DEEPSEEK_API_KEY`、`DEEPSEEK_BASE_URL`、`DEEPSEEK_MODEL`。源码只提供空白 `.env.example`。不要把密钥填入前端变量。

2026-11-10 核对官方文档：V4.1 Flash 的公开 API 标识是 `deepseek-flash`，默认基址 `https://api.deepseek.com`。参考：

- https://api-docs.deepseek.com/quick_start/pricing
- https://api-docs.deepseek.com/guides/json_mode
- https://api-docs.deepseek.com/guides/thinking_mode

模型只评价已经由图谱产生的路径，输出严格 JSON：`legal`、`score`、`explanations`。禁止 `answer`、新边和额外字段；分数必须有限且在 [0,1]；解释只能引用本路径边 ID。程序最终从搜索终点读取答案，并按真实边生成可核验解释。模型文字仅为评分辅助，不能证明其自然语言内容没有幻觉。

LLM 的错误否决仅降低优先级，不能直接删除有效边。超时、HTTP 错误、空输出、非法 JSON、虚构边引用和调用配额耗尽均直接使用原启发函数，不再额外改变优先级。设置每次搜索调用上限并缓存重复节点；审计保存请求指纹、模型名、结构化评分、Token 用量和状态，不保存密钥或未经清理的异常文本。网页真实调用入口只允许本机访问。

## 数据、指标与结果边界

按知识类别分组划分 14 类训练 / 4 类验证 / 4 类测试，并保证两份留出集都包含真正的规则链问题。底层图谱共享，这是 transductive 评测。题目由课堂规则模板生成，既不是独立人工题库，也不代表实机诊断。

单答案准确率采用 Hit@1：返回实体是否属于离线穷举参考答案集合。多答案问题不宣称全量召回。成功路径步数只对命中题统计，须结合分跳数结果解释。冗余路径占比是关系 / 类别 / 来源前缀错误或循环的生成路径数除以总生成路径数。

比较项：BFS、A* 零启发、手工 A*、GA A*、MCTS、GA+规则、GA+ML、完整混合。MCTS 用 3 个随机种子，输出各种子的结果。额外模型收益可能与 GA 重叠；应报告实际消融结果，不能预设每个模块一定提高准确率。

真实 LLM 批量实验使用 `A*_manual` / `A*_manual_LLM` 同题配对，以单独衡量模型引导的效果。按 2/3/4 跳配额和类别轮转固定测试子集，优先包含规则链，不按答案或运行结果挑题。网页也提供 `Hybrid_LLM`，用于完整混合架构的模型评分与说明。本轮 18 题两组命中率均为 100%，平均扩展从 24.44 降到 22.89，平均耗时从 5.84 ms 增到 6045.01 ms。不能预设模型一定提高准确率。

原始数据在项目 `docs/experiments-search/`：

- `manifest.json`：规模、划分、来源和指纹。
- `runs.csv` / `runs.json` / `summary.json`：逐题运行与汇总指标，含分跳数和分种子结果。
- `ga.json`、`value_model.json`、`classifier_metrics.json`：参数、进化轨迹和分类器指标。
- `search_tree.html`：可直接打开的交互搜索树；`search_trees.json` 保存原轨迹。
- `failure_cases.json`：真实搜索失败题、状态和原因。
- `robustness.json`：预算不足、虚构答案字段、错误否决等受控注入。模拟 LLM 与真实模型记录严格区分。
- 显式运行真实 LLM 实验后生成 `llm_live_audit.json`，只有收到有效云端响应才标为已验证。
- `llm_live_summary.json` / `llm_live_runs.json`：真实模型配对汇总、题号、Token 用量和运行轨迹。
- `llm_failure_cases.json`：真实配对答案失败记录，本轮为空；不据此宣称节点评分完全正确。
- `llm_constraint_audit.json`：将模型 legal 与查询关系、类别、来源、循环前缀约束比较。本轮有 64 次对不相容前缀返回 legal=true；这不是自然语言幻觉率。

## 置信校准分析（calibration.py）

针对两类“分数不可信”问题做离线校准评估，不改变搜索行为、不调用任何 API，数据全部来自已冻结的实验产物：

- **大模型节点评分**：72 次真实评分中，模型对 64 个与查询前缀约束不相容的节点全部给出 `legal=true`；
  原始 score 的 ECE(5 桶)=0.401、Brier=0.241，但 AUC=0.844（有排序信号、缺可比置信度）。
  Platt 校准（留一法）=0.040 / 0.082；**符号约束门控**（不相容前缀直接置 0）=0.036 / 0.013。
- **路径价值分类器**：测试集 3 094 个前缀样本上正例率 0.229、平均预测概率 0.370，原始 ECE(10 桶)=0.193、Brier=0.080；
  用 20 条分层验证样本拟合 Platt 后 ECE≈0、Brier≈0（本模板数据上 5 维路径特征近似线性可分，正样本最小概率 0.880、负样本最大概率 0.719，无重叠）。

```powershell
cd backend
python -m kg_search.calibration        # 生成 docs/experiments-search/calibration.json
python -m kg_search.report_charts      # 生成 docs/charts/fig5~fig8
python -m unittest kg_search.tests.test_calibration -v
```
