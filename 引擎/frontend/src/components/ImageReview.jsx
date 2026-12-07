import React, { useEffect, useState } from 'react';
import { API_BASE_URL } from '../api.js';
import { PageImage } from './EvidenceBrowser.jsx';
import './imageReview.css';

const start = {version:'3.1', review_date:new Date().toLocaleDateString('sv-SE'), market:'', category:'', power_mode:'', declared_model:'', package_longest_edge_mm:''};
const fields = [['market','销售市场','例如 Q'],['category','商品类别','例如 桌面灯'],['power_mode','供电方式','例如 可充电'],['declared_model','申报型号','照申报信息填写']];
const roleNames = {package_photos:'包装材料', certificate_pages:'证明材料'};
const sourceNames = {photo:'实拍',design:'设计稿',render:'渲染图',unknown:'未知'};
const labels = {pass:'通过',reject:'拒绝',ambiguous:'待澄清'};
const pick = (items) => Object.entries(items).map(([v,n])=><option key={v} value={v}>{n}</option>);
function readImage(file) {
  return new Promise((resolve,reject)=>{
    const r = new FileReader();
    r.onload = () => resolve(r.result.split(',')[1]);
    r.onerror = () => reject(Error('图片读取失败，请重新选择。'));
    r.readAsDataURL(file);
  });
}
function exampleFile(p,i) {
  const bytes=Uint8Array.from(atob(p.image),c=>c.charCodeAt(0));
  const jpeg=bytes[0]===255;
  return new File([bytes], '样例材料-'+(i+1)+(jpeg?'.jpg':'.png'), {type:jpeg?'image/jpeg':'image/png'});
}
function DownloadReview({value, filename, children}) {
  const [url,setUrl] = useState('');
  useEffect(() => {
    const record = new Blob([JSON.stringify(value), '\n'], {type:'application/x-ndjson;charset=utf-8'});
    const href = URL.createObjectURL(record);
    setUrl(href);
    return () => URL.revokeObjectURL(href);
  }, [value]);
  return url && <a href={url} download={filename}>
    {children}
  </a>;
}

export default function ImageReview() {
  const [rule,setRule]=useState('B001');
  const [busy,setBusy]=useState('');
  return <><label>审核规则 <select id="ir-rule" disabled={!!busy} value={rule} onChange={e=>setRule(e.target.value)}>
    <option value="B001">B001 · 基础审核</option><option value="R024">R024 · 练习标志位置</option><option value="R027">R027 · 圆标与方标位置</option><option value="R039">R039 · 可调高度范围</option>
  </select></label><ReviewForm key={rule} rule={rule} busy={busy} setBusy={setBusy}/></>;
}
const modes={local:'纯本机',replay:'历史答卷回放',loopback:'本机模拟实时服务',live:'授权在线模型'};
const fallbacks = {
  vision_response_unavailable: '未找到这张图片的匹配答卷',
  vision_gateway_failed: '模型服务请求失败',
  vision_cache_mismatch: '答卷与当前图片或模型不匹配',
  vision_response_invalid: '模型答卷格式无效',
};
function ReviewForm({rule,busy,setBusy}) {
  const height=rule==='R039', basic=rule==='B001', position=rule==='R024' || rule==='R027';
  const [mode,setMode]=useState('local'),[cm,setCm]=useState(''),[available,setAvailable]=useState({});
  useEffect(()=>{if(height) fetch(API_BASE_URL+'/image-review/modes').then(r=>r.ok?r.json():{}).then(setAvailable).catch(()=>setAvailable({}));},[height]);
  const [field,setField]=useState(''),[targetPage,setTargetPage]=useState(0);
  const [meta,setMeta]=useState(start),[pages,setPages]=useState([]);
  const [error,setError]=useState(''),[result,setResult]=useState(null),[index,setIndex]=useState(0);
  function reset(){setResult(null);setError('');setIndex(0);}
  function change(key,value){reset();setMeta({...meta,[key]:value});}
  function updatePage(i,key,value){reset();setPages(pages.map((p,j)=>i===j?{...p,[key]:value}:p));}
  function add(files){
    reset();
    if (height && pages.length+files.length>1){setError("R039 每次审核一张包装图片，请先移除当前材料。");return;}
    if (pages.length+files.length>8 || [...pages.map(p=>p.file),...files].reduce((n,f)=>n+f.size,0)>11*1024*1024) {
      setError('最多 8 张图片，图片合计上限 11 MB。');return;
    }
    setPages([...pages,...files.map((file,i)=>({file,role:'package_photos',source:'unknown',page_index:pages.length+i+1}))]);
  }
  async function loadExample(){
    reset();setBusy('正在读取样例');
    try {
      const response=await fetch(API_BASE_URL+'/image-review/example');
      if (!response.ok) throw Error('读取样例失败，请检查本机服务。');
      const {pages:items,...data}=await response.json();
      setTargetPage(0);setField('');setPages(items.map((p,i)=>({role:p.role,source:p.source,page_index:p.page_index,file:exampleFile(p,i)})));
      setMeta(data);
    } catch(e){setError(e.message);} finally {setBusy('');}
  }
  async function submit(event){
    event.preventDefault();reset();setBusy('正在审核图片');
    try {
      const materials=await Promise.all(pages.map(async({file,...p})=>({...p,page_index:Number(p.page_index),...(position?{standard_front:p.standard_front===true}:{}),image:await readImage(file)})));
      const response=await fetch(API_BASE_URL+'/image-review',{method:'POST',headers:{'Content-Type':'application/json'},
        body:JSON.stringify(position ? {rule_id:rule,version:"3.0",review_date:meta.review_date,pages:materials} : height ? {rule_id:"R039",version:"3.0",review_date:meta.review_date,declared_height_cm:Number(cm),mode,pages:materials} : {...meta,...(field?{annotation:{field,page_number:targetPage+1}}:{}),package_longest_edge_mm:meta.package_longest_edge_mm===''?null:Number(meta.package_longest_edge_mm),pages:materials})});
      const data=await response.json();
      if (!response.ok) throw Error(data.detail || '审核失败');
      const relevant=data.prediction.evidence.findIndex(e=>e.bbox && e.fact.startsWith(data.prediction.reason_code+':'));
      setIndex(relevant<0 ? 0 : relevant);
      setResult(data);
    } catch(e){setError(e.message);} finally {setBusy('');}
  }
  const prediction=result?.prediction, reference=prediction?.evidence[index];
  const matched=result?.task.materials.findIndex(m=>m.material_id===reference?.material_id && m.page_index===reference?.page_index);
  const reviewed = result?.reviewed_pages || [];
  const source = reviewed.find(p=>p.material_id===reference?.material_id && p.page_index===reference?.page_index);
  return <div className="image-review"><form onSubmit={submit}><fieldset disabled={!!busy} className="panel">
    <div className="panel-heading"><h2>商品申报</h2>{basic && <button type="button" onClick={loadExample}>载入示例材料</button>}</div>
    {height ? <><p>提交一张包装图，核对申报高度是否在包装标注范围内。规则版本 3.0。默认纯本机；回放和本机模拟服务须由管理员配置。在线模型仅在服务端已有授权时可选，离线启动器会清除云端凭据。</p><label>审核路径 <select id="ir-mode" value={mode} onChange={e=>{reset();setMode(e.target.value);}}>{Object.entries(modes).map(([k,v])=><option value={k} key={k} disabled={k!=="local" && !available[k]}>{v}{k!=="local" && !available[k]?"（未配置）":""}</option>)}</select></label><p className="muted">{mode==="live"?"点击开始即授权将本图发送至百炼，可能按服务商用量计费。":mode==="replay"?"按图片和提示词匹配本机答卷，未命中时使用本机识别。":mode==="loopback"?"仅发送至本机测试服务，不产生云端调用。":"图片仅在本机处理。"}</p><label>申报高度（厘米）<input id="ir-cm" type="number" step="any" required value={cm} onChange={e=>{reset();setCm(e.target.value);}}/></label></> : position ? <p>{rule==="R024"?"核对练习标志中心是否位于展示面上半区。":"核对正视图中的圆标是否位于方标左侧。"} 规则版本 3.0，图片仅在本机处理。</p> : <p className="muted">B001 3.0 / 3.1：此页面用本机识别审核包装与证明材料。B001 的可信答卷回放使用正式 infer 命令；页面上的模型路径选择仅用于 R039。</p>}
    <div className="ir-fields">
    {basic && fields.map(([k,n,h])=><label key={k}>{n}<input value={meta[k]} maxLength={128} placeholder={h} onChange={e=>change(k,e.target.value)}/></label>)}
    {basic && <label>规则版本<select value={meta.version} onChange={e=>change('version',e.target.value)}><option>3.0</option><option>3.1</option></select></label>}
    <label>审核日期<input type="date" required value={meta.review_date} onChange={e=>change('review_date',e.target.value)}/></label>
    {basic && <label>包装最长边（毫米）<input type="number" min="0.001" step="any" max="100000" placeholder="未知可留空" value={meta.package_longest_edge_mm??''} onChange={e=>change('package_longest_edge_mm',e.target.value)}/></label>}</div>
    <h2>材料图片</h2><label>添加 PNG 或 JPEG <input type="file" multiple={!height} accept="image/png,image/jpeg" onChange={e=>{add(Array.from(e.target.files));e.target.value='';}}/></label>
    {pages.map((p,i)=><div className="ir-page" key={i}><strong>page-{i+1} · {p.file.name}</strong>
      <label>材料类型<select disabled={!basic} value={p.role} onChange={e=>updatePage(i,'role',e.target.value)}>{pick(roleNames)}</select></label>
      <label>来源<select value={p.source} onChange={e=>updatePage(i,'source',e.target.value)}>{pick(sourceNames)}</select></label>
      {position && <label><input type="checkbox" checked={p.standard_front===true} onChange={e=>updatePage(i,'standard_front',e.target.checked)}/>指定为标准正视图</label>}
      <label>页码<input type="number" required min="1" max="10000" value={p.page_index} onChange={e=>updatePage(i,'page_index',e.target.value)}/></label>
      <button type="button" onClick={()=>{reset();setField('');setTargetPage(0);setPages(pages.filter((_,j)=>i!==j));}}>移除</button></div>)}
    {basic && pages.length>0 && <div className="ir-fields">
      <label>附加字段标注<select id="ir-field" value={field} onChange={e=>{reset();setField(e.target.value);}}>
        <option value="">仅审核</option><option>型号</option><option>材料编号</option></select></label>
      {field && <label>标注材料<select value={targetPage} onChange={e=>{reset();setTargetPage(Number(e.target.value));}}>
        {pages.map((p,i)=><option key={i} value={i}>page-{i+1} · {p.file.name} · 第 {p.page_index} 页</option>)}</select></label>}</div>}
    <button type="submit" className="ir-submit" disabled={!pages.length}>开始图片审核</button>
    </fieldset></form>{busy && <p role="status">{busy}…</p>}{error && <p role="alert">{error}</p>}
    {prediction && <section className="panel"><h2>审核结果 · {prediction.applicability==='not_applicable'?'不适用':labels[prediction.label]||prediction.label}</h2>
    <p><DownloadReview value={prediction} filename={'prediction-'+prediction.audit_unit_id+'.jsonl'}>下载协议输出（JSONL 1.3.1）</DownloadReview>
      {' · '}<DownloadReview value={result} filename={'image-review-'+prediction.audit_unit_id+'.jsonl'}>下载完整审核记录</DownloadReview></p>
    {result.annotation && <section aria-label="字段标注"><h3>字段标注 · {result.annotation.target.target}</h3>
      {result.annotation.row ? <><p>{result.annotation.row.status==='unreadable'?'字段不可读':result.annotation.row.value}</p>
        <PageImage file={pages[targetPage].file} box={result.annotation.row.bbox} material={result.task.materials[targetPage]}/>
        <DownloadReview value={result.annotation.row} filename={'annotation-'+result.annotation.row.annotation_id+'.jsonl'}>下载字段标注（JSONL）</DownloadReview></> :
        <p role="alert">本页未生成标注，请核对所选材料及字段是否清晰完整。原因代码：{result.annotation.error}</p>}</section>}
    <p>{prediction.rule_id} · 版本 {prediction.rule_version} · {prediction.reason_code}</p><p>{prediction.reason}</p>
    <details><summary>规则原文与执行产物</summary>
      <p>执行产物版本 <code style={{overflowWrap:"anywhere"}}>{prediction.artifact_version}</code></p>
      <p>构建根 SHA-256 <code style={{overflowWrap:"anywhere"}}>{result.root_sha256}</code></p>
      <p className="review-rule-text" style={{whiteSpace:"pre-wrap"}}>{result.rule_text}</p>
    </details>
    {height ? <p id="ir-source">已选路径：{modes[result.route.requested]} · 判定来源：{modes[result.route.source]} · 本题模型请求 {result.route.calls} 次{result.route.fallback && ' · 已回退本机：'+(fallbacks[result.route.fallback] || '模型证据未通过核验')+'（'+result.route.fallback+'）'}</p> : <p className="muted">{reviewed.length ? '本机识别与缓存复核一致，已采纳 '+reviewed.length+' 页历史模型答卷。' : result.model_answers ? '本机识别，历史答卷回放 '+result.model_answers+' 次。' : '本次依据本机识别结果判定。'}{prediction.label==='ambiguous' && ' 待核验：现有证据不足以作出通过或拒绝判断。'}</p>}
    {reference ? <><label>引用证据<select value={index} onChange={e=>setIndex(Number(e.target.value))}>{prediction.evidence.map((r,i)=><option value={i} key={i}>{i+1} · {r.material_id} · 第 {r.page_index} 页 · {r.bbox?'区域':'整页'}</option>)}</select></label><details><summary>查看提取的原始事实</summary><p style={{overflowWrap:'anywhere'}}>{reference.fact}</p></details>
    {source && <p className="review-source">复核来源：{roleNames[result.task.materials[matched].role]} {source.material_id} · 第 {source.page_index} 页 · {source.model} 缓存答卷与本机 OCR 核对。{reference.bbox && '区域来自原图定位。'}</p>}
    {reference.rule_quote && <blockquote>{reference.rule_quote}</blockquote>}
    {matched>=0 && <PageImage key={matched} file={pages[matched].file} box={reference.bbox} material={{...result.task.materials[matched],relative_path:pages[matched].file.name}}/>}</> : <p>本次判定没有引用材料页。</p>}
    </section>}</div>;
}

