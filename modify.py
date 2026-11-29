from pathlib import Path
p=Path('/mnt/data/myfi_edit/frontend/src/App.tsx')
s=p.read_text()
start=s.index('function CategoryPicker(')
end=s.index('\n\nfunction TransactionModal', start)
new='''function CategoryPicker({options,value,onChange,emptyLabel='Uncategorized',placeholder='Search categories…',strictSelection=false,onQueryValidityChange}:{options:Category[];value:string;onChange:(value:string)=>void;emptyLabel?:string;placeholder?:string;strictSelection?:boolean;onQueryValidityChange?:(invalid:boolean)=>void}){
 const [query,setQuery]=useState('');
 const [open,setOpen]=useState(false);
 const selected=options.find(c=>String(c.id)===value);
 function categoryLabel(category:Category){
  if(!category.parent_id)return category.name;
  const parent=options.find(c=>c.id===category.parent_id);
  return `${parent?.name||'Main category'} > ${category.name}`;
 }
 useEffect(()=>{
  if(selected){setQuery(categoryLabel(selected));setOpen(false);onQueryValidityChange?.(false)}
 },[selected?.id,options]);
 const matches=options.filter(c=>categoryLabel(c).toLocaleLowerCase().includes(query.toLocaleLowerCase())).slice(0,10);
 function choose(id:string,name:string){
  onChange(id);
  setQuery(name);
  setOpen(false);
  onQueryValidityChange?.(false);
 }
 function clear(){
  onChange('');
  setQuery('');
  setOpen(true);
  onQueryValidityChange?.(false);
 }
 return <div className={`category-picker${strictSelection?' strict-category-picker':''}`}>
  <input value={query} placeholder={placeholder} autoComplete="off" readOnly={strictSelection&&!!value}
   onFocus={()=>{if(!strictSelection||!value)setOpen(true)}}
   onBlur={()=>setOpen(false)}
   onChange={e=>{if(strictSelection&&value)return;const next=e.target.value;setQuery(next);setOpen(true);if(value)onChange('');onQueryValidityChange?.(!!next.trim())}}
   aria-label="Search and select one category" aria-autocomplete="list" aria-expanded={open}/>
  {strictSelection&&!!value&&<button type="button" className="category-clear" title="Clear selected category" aria-label="Clear selected category" onMouseDown={e=>e.preventDefault()} onClick={clear}><X size={14}/></button>}
  {open&&<div className="tag-suggestions category-suggestions" role="listbox">
   <button type="button" role="option" onMouseDown={e=>e.preventDefault()} onClick={()=>choose('','')}>{emptyLabel}</button>
   {matches.map(c=><button type="button" role="option" key={c.id} onMouseDown={e=>e.preventDefault()} onClick={()=>choose(String(c.id),categoryLabel(c))}>{categoryLabel(c)}</button>)}
   {matches.length===0&&<span className="category-no-results">No matching categories</span>}
  </div>}
 </div>
}'''
s=s[:start]+new+s[end:]
# transaction form state
s=s.replace("const [categoryId,setCategoryId]=useState(String(initial?.category_id||''));const [date,setDate]", "const [categoryId,setCategoryId]=useState(String(initial?.category_id||''));const [categoryQueryInvalid,setCategoryQueryInvalid]=useState(false);const [date=setDate]", 1)
# correct accidental replacement structure carefully
s=s.replace("const [date=setDate]", "const [date", 1)
# pending form state (second occurrence)
needle="const [categoryId,setCategoryId]=useState(initial?.category_id?String(initial.category_id):'');const [date,setDate]"
s=s.replace(needle, "const [categoryId,setCategoryId]=useState(initial?.category_id?String(initial.category_id):'');const [categoryQueryInvalid,setCategoryQueryInvalid]=useState(false);const [date,setDate", 1)
# add submit validation to transaction before onSave for non-transfer only
needle="if(!amount||Number(amount)<=0){setLocalError('Enter an amount greater than zero.');return;}onSave({kind,amount,currency:account.currency"
s=s.replace(needle, "if(!amount||Number(amount)<=0){setLocalError('Enter an amount greater than zero.');return;}if(categoryQueryInvalid){setLocalError('Select a category from the suggestions, or clear the search and choose Uncategorized.');return;}onSave({kind,amount,currency:account.currency", 1)
# pending validation
needle="if(!amount||Number(amount)<=0){setLocalError('Enter an amount greater than zero.');return;}onSave({kind,amount,currency:account.currency,account_id:account.id,due_on:date"
s=s.replace(needle, "if(!amount||Number(amount)<=0){setLocalError('Enter an amount greater than zero.');return;}if(categoryQueryInvalid){setLocalError('Select a category from the suggestions, or clear the search and choose Uncategorized.');return;}onSave({kind,amount,currency:account.currency,account_id:account.id,due_on:date", 1)
# Apply strict selection props in only two transaction forms
s=s.replace("<CategoryPicker key={`transaction-category-${kind}`} options={options} value={categoryId} onChange={setCategoryId} emptyLabel=\"Uncategorized\" placeholder=\"Search categories…\"/>", "<CategoryPicker key={`transaction-category-${kind}`} options={options} value={categoryId} onChange={setCategoryId} emptyLabel=\"Uncategorized\" placeholder=\"Search categories…\" strictSelection onQueryValidityChange={setCategoryQueryInvalid}/>")
s=s.replace("<CategoryPicker key={`pending-category-${kind}`} options={options} value={categoryId} onChange={setCategoryId} emptyLabel=\"Uncategorized\" placeholder=\"Search categories…\"/>", "<CategoryPicker key={`pending-category-${kind}`} options={options} value={categoryId} onChange={setCategoryId} emptyLabel=\"Uncategorized\" placeholder=\"Search categories…\" strictSelection onQueryValidityChange={setCategoryQueryInvalid}/>")
p.write_text(s)
