import json
from pathlib import Path

from .experiments import DEFAULT_OUTPUT, run_variant, write_json
from .llm import grounded_explanation
from .model import Question


HTML = r'''<!doctype html>
<html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>知识图谱多跳搜索树</title>
<style>
:root{color-scheme:dark;font-family:"Microsoft YaHei",sans-serif;background:#101923;color:#eef4fa}
body{margin:0;padding:32px;max-width:1500px;margin:auto}h1{font-size:28px;margin:0 0 16px}p{color:#bbcad9;line-height:1.7}
button,select{background:#203448;color:#eef4fa;border:1px solid #52728b;border-radius:5px;padding:9px 14px;font:inherit}
button{cursor:pointer}button[aria-pressed=true]{border-color:#5de1ba;color:#5de1ba}nav{display:flex;gap:10px;flex-wrap:wrap;margin:20px 0}
#metrics{font-size:18px;line-height:1.8;margin:16px 0}.tree{overflow:auto;max-height:600px;border:1px solid #3e556b;background:#152231}
svg text{font:12px "Microsoft YaHei",sans-serif;fill:#eef4fa;paint-order:stroke;stroke:#152231;stroke-width:3px}pre{white-space:pre-wrap;line-height:1.8;background:#152231;padding:20px}
.legend{font-size:14px;color:#bbcad9}label{display:block;margin-bottom:20px}select{max-width:100%}
</style>
<h1>知识图谱多跳搜索树</h1>
<p>由真实搜索轨迹生成。节点表示带路径的搜索状态；同一实体可能出现多次。绿色粗线标出返回路径。</p>
<label>问题样例 <select id="questions"></select></label><p id="question"></p><nav id="variants"></nav>
<div id="metrics"></div><p class="legend">○ 已生成　● 已扩展　◎ 返回路径；显示上限 240 个节点，完整轨迹在 search_trees.json。</p>
<div class="tree"><svg id="tree" role="img" aria-label="搜索状态树"></svg></div><pre id="proof"></pre>
<script id="data" type="application/json">__PAYLOAD__</script>
<script>
const data=JSON.parse(document.getElementById('data').textContent),ns='http://www.w3.org/2000/svg';let sample=0,variant=0;
const select=document.getElementById('questions');
data.forEach((d,i)=>{let o=document.createElement('option');o.value=i;o.textContent=d.question.id+' · '+d.question.text;select.append(o)});
select.addEventListener('change',()=>{sample=Number(select.value);variant=0;render()});
function el(tag,attrs,text){let node=document.createElementNS(ns,tag);for(const[k,v]of Object.entries(attrs))node.setAttribute(k,v);if(text!==undefined)node.textContent=text;return node}
function render(){let item=data[sample],run=item.runs[variant],r=run.result;
 document.getElementById('question').textContent=item.question.text;
 const nav=document.getElementById('variants');nav.replaceChildren();item.runs.forEach((x,i)=>{let b=document.createElement('button');b.textContent=x.variant;b.setAttribute('aria-pressed',i===variant);b.onclick=()=>{variant=i;render()};nav.append(b)});
 document.getElementById('metrics').textContent=(run.correct?'命中参考答案':'未命中')+'　扩展 '+r.expanded+'　生成 '+r.generated+'　路径 '+(r.steps??'—')+' 跳　冗余 '+(r.redundancy_ratio*100).toFixed(1)+'%　'+r.elapsed_ms.toFixed(2)+' ms';
 document.getElementById('proof').textContent=run.explanation;
 let nodes=r.trace.slice(0,240);const selected=r.trace.filter(n=>n.selected_path&&!nodes.some(x=>x.id===n.id));nodes=nodes.concat(selected);
 const counts={},positions=new Map();for(const n of nodes){let row=counts[n.depth]||0;counts[n.depth]=row+1;positions.set(n.id,{x:60+n.depth*270,y:32+row*60})}
 const svg=document.getElementById('tree');svg.replaceChildren();svg.setAttribute('width',Math.max(1000,(item.question.relations.length+1)*270));svg.setAttribute('height',Math.max(220,Math.max(...Object.values(counts))*60+60));
 for(const n of nodes){let p=positions.get(n.parent),c=positions.get(n.id);if(p)svg.append(el('line',{x1:p.x,y1:p.y,x2:c.x,y2:c.y,stroke:n.selected_path?'#5de1ba':'#456078','stroke-width':n.selected_path?3:1}));}
 for(const n of nodes){let p=positions.get(n.id),g=el('g',{}),title=el('title',{},n.id+' · '+item.entities[n.entity]+' · '+(n.edge||'root'));g.append(title);g.append(el('circle',{cx:p.x,cy:p.y,r:n.selected_path?8:5,fill:n.selected_path?'#5de1ba':n.expanded?'#70baff':'#152231',stroke:'#9bc0dd'}));let label=n.entity+' '+item.entities[n.entity];g.append(el('text',{x:p.x-3,y:p.y+23},label.length>19?label.slice(0,19)+'…':label));svg.append(g)}
}render();
</script></html>'''


def export_samples(graph, cases, model, ga, output=DEFAULT_OUTPUT):
    examples = []
    for hops in (2, 3, 4):
        case = next(c for c in cases if c['split'] == 'test' and len(c['question']['relations']) == hops)
        examples.append(case)
    chain = next((c for c in cases if c['origin'] == 'guarded_rule_chain'), None)
    if chain:
        examples.append(chain)
    samples = []
    for case in examples:
        q = Question.from_dict(case['question'])
        runs = []
        for variant in ('BFS', 'A*_manual', 'A*_GA', 'MCTS', 'Hybrid'):
            result = run_variant(graph, q, variant, model=model, ga=ga, budget=80)
            runs.append({'variant': variant, 'result': result.to_dict(), 'correct': result.answer in case['answers'],
                         'explanation': grounded_explanation(graph, result)})
        ids = {n['entity'] for run in runs for n in run['result']['trace']}
        samples.append({'question': case['question'], 'runs': runs,
                        'entities': {i: graph.entities[i].label for i in ids}})
    output = Path(output)
    write_json(output / 'search_trees.json', samples)
    # Avoid closing the script tag if the source labels ever contain HTML.
    payload = json.dumps(samples, ensure_ascii=False).replace('<', '\\u003c').replace('&', '\\u0026')
    (output / 'search_tree.html').write_text(HTML.replace('__PAYLOAD__', payload), encoding='utf-8')
    return samples
