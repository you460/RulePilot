import {parseAdvancedRules} from './ruleImport.js';

export const storageKey='rulepilot.active-advanced-rules.v1';

export function saveRules(storage,name,rules){
  const lines=rules.map(({line,id,version,title,text})=>[line,{rule_id:id,version,title,rule_text:text}]);
  storage.setItem(storageKey,JSON.stringify({name:name.split(/[\\/]/).pop(),lines}));
}

export function loadRules(storage){
  const raw=storage.getItem(storageKey);
  if(raw===null)return null;
  const {name,lines}=JSON.parse(raw);
  if(typeof name!=='string' || !name || /[\\/]/.test(name) || !Array.isArray(lines) || lines.length!==60)
    throw Error('已保存的规则集合格式无效');
  const numbers=lines.map(([line])=>line);
  if(numbers.some(n=>!Number.isSafeInteger(n)||n<1) || new Set(numbers).size!==lines.length)
    throw Error('已保存的来源行号无效');
  const rules=parseAdvancedRules(lines.map(([,record])=>JSON.stringify(record)).join('\n'));
  return {name,rules:rules.map(r=>({...r,line:numbers[r.line-1]}))};
}
