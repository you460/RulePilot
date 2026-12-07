import React, { useEffect, useState, useRef } from 'react';
import RuleTrace from './RuleTrace.jsx';
import { parseRows, locate } from '../evidence.js';

function useRows(file, kind) {
  const [read, setRead] = useState(null);
  useEffect(() => {
    let active = true;
    if (file) file.text().then(raw => parseRows(raw, kind)).then(rows => {
      if (active) setRead({ file, rows });
    }).catch(e => { if (active) setRead({ file, error:e.message }); });
    return () => { active = false; };
  }, [file, kind]);
  return file && read?.file === file ? read : {};
}

export function PageImage({ file, box, material }) {
  const [image,setImage] = useState(null);
  const src = image?.file === file ? image.url : '';
  const [size,setSize] = useState('');
  const [zoom,setZoom] = useState(100);
  const viewer=useRef(null), region=useRef(null);
  useEffect(()=>{
    if(!region.current||!viewer.current)return;
    const area=region.current.getBoundingClientRect(), frame=viewer.current.getBoundingClientRect();
    viewer.current.scrollBy({left:area.left+area.width/2-frame.left-frame.width/2,
      top:area.top+area.height/2-frame.top-frame.height/2});
  },[box,size,zoom]);
  useEffect(() => {
    const url=URL.createObjectURL(file); setSize(''); setImage({file,url});
    return () => URL.revokeObjectURL(url);
  }, [file]);
  return <><div className="image-controls"><span>{material.relative_path} · 第 {material.page_index} 页 · {size}</span><label>显示比例<select aria-label="显示比例" value={zoom} onChange={e=>setZoom(Number(e.target.value))}>{[50,100,150,200].map(z=><option key={z} value={z}>{z}%</option>)}</select></label></div>
    {!box && <p>这条证据仅引用源页，没有区域框。</p>}

    <div ref={viewer} className="evidence-view" style={{overflow:'auto'}}><div style={{position:'relative',width:zoom+'%'}}>
      {src && <img alt={'材料 '+material.material_id+' 原始页图'} key={src} src={src} style={{display:'block',width:'100%',height:'auto'}}
        onLoad={e=>setSize(e.target.naturalWidth+' × '+e.target.naturalHeight)} onError={()=>setSize('图像解码失败')}/>}
      {src && size && size !== '图像解码失败' && box && <div ref={region} aria-label="证据区域" style={{position:'absolute',left:100*box[0]+'%',top:100*box[1]+'%',width:100*(box[2]-box[0])+'%',height:100*(box[3]-box[1])+'%',outline:'2px solid #d91c45',pointerEvents:'none'}}/>}
    </div></div></>;
}

export default function EvidenceBrowser() {
  const [predFile,setPred] = useState(null), [taskFile,setTask] = useState(null);
  const [files,setFiles] = useState([]), [unit,setUnit] = useState(0), [index,setIndex] = useState(0);
  const preds=useRows(predFile,'predictions'), tasks=useRows(taskFile,'tasks');
  const p=preds.rows?.[unit], e=p?.evidence[index];
  let page, error;
  if (e && tasks.rows && files.length) {
    try { page=locate(p,tasks.rows,e,files); } catch (err) { error=err.message; }
  }
  return <section className="panel evidence-browser"><p>选择已保存的 infer 输出、对应任务及任务 JSONL 所在的材料根目录。文件仅在此浏览器中读取。</p>
    <label>预测 JSONL <input type="file" accept=".jsonl" onChange={ev=>{setPred(ev.target.files[0]);setUnit(0);setIndex(0);}}/></label>
    <label>任务 JSONL <input type="file" accept=".jsonl" onChange={ev=>setTask(ev.target.files[0])}/></label>
    <label>材料根目录 <input type="file" webkitdirectory="" onChange={ev=>setFiles(Array.from(ev.target.files))}/></label>
    {(preds.error || tasks.error) && <p role="alert">{[preds.error,tasks.error].filter(Boolean).join('；')}</p>}
    {p && <><p><label>审核单元 <select value={unit} onChange={ev=>{setUnit(Number(ev.target.value));setIndex(0);}}>{preds.rows.map((r,i)=><option value={i} key={r.audit_unit_id}>{r.audit_unit_id}</option>)}</select></label></p>
      <h2>{p.label ?? '无判定'} · {p.rule_id} {p.rule_version}</h2><p>{p.reason_code} · {p.reason}</p>
      <p>预测声明的产物版本 <code>{p.artifact_version}</code></p>
      {p.evidence.length ? <label>证据 <select value={index} onChange={ev=>setIndex(Number(ev.target.value))}>{p.evidence.map((r,i)=><option key={i} value={i}>{i+1} · {r.material_id} · 第 {r.page_index} 页{r.bbox?' · 区域':' · 整页引用'}</option>)}</select></label> : <p>该预测没有材料证据。</p>}
      {e && <p style={{overflowWrap:'anywhere'}}>{e.fact}</p>}
      {e && !files.length && <p>请选择含该任务材料的根目录。</p>}
      {error && <p role="alert">{error}</p>}
      {page && <PageImage key={[unit,index,predFile?.name,taskFile?.name,files.indexOf(page.file)].join(':')} {...page}/>}
      <RuleTrace prediction={p}/>
    </>}
  </section>;
}
