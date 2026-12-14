import {icon as i} from './icons.js'

const $ = (q, ctx=document) => ctx.querySelector(q)
const root = $('#root'), sheet = $('#sheet')
const esc = value => String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]))
const showTime = (t, opts) => new Date(t).toLocaleString('en-IN', {timeZone:'Asia/Kolkata', ...opts})
const stamp = t => showTime(t,{day:'numeric',month:'short',hour:'numeric',minute:'2-digit'})
const startDate = d => showTime(d,{weekday:'long',day:'numeric',month:'long',year:'numeric'})
const button = (key,label,icon='',cls='') => `<button type="button" data-action="${key}" class="btn ${cls}">${icon?i(icon):''}${esc(label)}</button>`
const square = (key,icon,label) => `<button type="button" class="square" aria-label="${label}" title="${label}" data-action="${key}">${i(icon,19)}</button>`
const submit = label => `<button type="submit" class="btn primary">${label}</button>`
const exp = `<a class="btn" href="/api/export.xlsx" download>${i('download')}Export Excel</a>`
const brand = `<span class="brand"><img src="/icon-192.png" alt="" width="34" height="34"><strong>Hyper<span>Agent</span></strong></span>`
const pages = {overview:['Overview','home'],jobs:['Applications','bag'],review:['Review queue','queue'],drafts:['Drafts','doc'],runs:['Scan history','pulse'],rules:['Search settings','settings'],profile:['My profile','profile']}
let db, page='overview', filter='', mode='', keyword='', offset=0, profile, current, tab='details', scanning=false, timer, lastFocus, loadID=0
const waiting = j => ['Needs my action','Unconfirmed','New'].includes(j.status)
const reviewCount = () => db.jobs.filter(waiting).length
const colors = {'New':'#3274f5','Needs my action':'#eb9b26','Unconfirmed':'#df7250','Saved':'#169dba','Submitted':'#0baf86','Already applied':'#396be9','Interview':'#8a63e4','Offer':'#029b8f','Rejected':'#d85c66','Skipped':'#b8c4da'}
const badge = s => `<span class="badge" style="--dot:${colors[s]||'#7084a8'}">${esc(s)}</span>`
const initials = s => esc((s||'Private workspace').replace(/[^\p{L}\p{N} ]/gu,' ').trim().split(/\s+/).slice(0,2).map(w=>w[0]||"").join('').toUpperCase())
const mono = s => `<span aria-hidden="true" class="mono" style="--tone:${[221,157,257,17,190,335][(s.length+s.charCodeAt(0))%6]}">${initials(s)}</span>`
const option = (list,value) => list.map(x=>`<option${x===value?' selected':''} value="${esc(x)}">${esc(x)}</option>`).join('')
const input = (key,label,value='',extra='',wide='') => `<label class="${wide}">${label}<input name="${key}" value="${esc(value)}" ${extra}></label>`
const select = (key,label,opts,value) => `<label>${label}<select name="${key}">${option(opts,value)}</select></label>`
const area = (key,label,value,rows=4,extra='') => `<label class="wide">${label}<textarea rows="${rows}" name="${key}" ${extra}>${esc(value)}</textarea></label>`
const empty = (ico,title,copy,cta='') => `<div class="empty"><span class="tile">${i(ico,24)}</span><h3>${esc(title)}</h3><p>${esc(copy)}</p><div class="actions">${cta}</div></div>`
function toast(t){
  clearTimeout(timer)
  $('#toast').textContent=t
  $('#toast').classList.add('shown')
  timer=setTimeout(()=>$('#toast').classList.remove('shown'),4600)
}
function errorText(msg) {
  const out = sheet.open ? $('.error',sheet) : $('.error',root)
  if (out) {out.textContent=msg;out.scrollIntoView({block:'nearest'})}
  else toast(msg)
}
async function api(path,method='GET',data) {
  const file = data instanceof File
  let res
  try {
    res = await fetch('/api/'+path,{method,headers:{'X-Hyper-Agent':'1',...(!file && data ? {'Content-Type':'application/json'}:{})},body:file?data:data?JSON.stringify(data):undefined,cache:'no-store'})
  } catch {throw Error('The server is unreachable. Check your connection and try again.')}
  if(res.status===401 && path!=='login'){login();throw Error('Sign in to continue.')}
  const value=await res.json().catch(()=>({detail:'The server could not finish this action.'}))
  if(!res.ok) throw Error(value.detail||'Please try again.')
  return value
}
function login(message='') {
  loadID++;db=null;profile=null;current=null;page='overview';sheet.close()
  sheet.innerHTML='';$('#toast').classList.remove('shown')
  root.innerHTML=`<main class="center"><div class="login card"><div class="loginart"></div>
   <form id="login">${brand}<h1>Open your workspace</h1>
   <p>Use the password from your HyperAgent server.</p>
   ${input('password','Workspace password','','type="password" required autocomplete="current-password"')}
   <div class="error" role="alert">${esc(message)}</div>
   ${submit('Sign in')}<small>${i('lock',15)} Private workspace · Sign-in required</small></form></div></main>`
}
function popup(title,body,wide=false){
  if(!sheet.open) lastFocus=document.activeElement
  sheet.className=wide?'wide-sheet':''
  sheet.innerHTML=`<div class="sheet-header"><h2 id="dialog-title">${esc(title)}</h2>${square('close','close','Close')}</div><div class="inside">${body}<div class="error" role="alert"></div></div>`
  if(!sheet.open)sheet.showModal()
  sheet.scrollTop=0
}
sheet.addEventListener('close',()=>{sheet.innerHTML='';lastFocus?.focus?.({preventScroll:true})})
sheet.addEventListener('click',e=>{if(e.target===sheet && (e.clientX < sheet.getBoundingClientRect().left || e.clientX>sheet.getBoundingClientRect().right))sheet.close()})
function nav(key) {
  const [name,icon]=pages[key]
  return `<button data-action="go:${key}" class="nav-item ${page===key?'selected':''}" ${page===key?'aria-current="page"':''}>${i(icon,19)}${name}${key==='review' && reviewCount()?`<b>${reviewCount()}</b>`:''}</button>`
}
const scanButton = () => button('scan',scanning?'Scanning…':'Run scan',scanning?'refresh':'run','primary scan')
function frame(body) {
  const owner = db.owner||'My profile'
  root.innerHTML=`<div id="layout"><div class="shade" data-action="menu"></div><aside>
    ${brand}
    <nav><small>Workspace</small>${['overview','jobs','review','drafts'].map(nav).join('')}
    <small>Agent</small>${nav('runs')}${nav('rules')}</nav>
    <div class="side-foot">
      ${button('import','Import tracker','upload','text')}
      ${button('install','Get mobile app','phone','text')}
      <div class="account"><button data-action="go:profile" title="Edit profile"><span class="avatar">${initials(owner)}</span><span><strong>${esc(owner)}</strong><small>Private workspace</small></span></button>${square('logout','logout','Sign out')}</div>
    </div>
   </aside>
   <div class="space"><header>${square('menu','menu','Navigation')}<h2>${pages[page][0]}</h2><span class="spacer"></span>
   <button class="quick" data-action="search">${i('search')}<span>Search jobs</span><kbd>/</kbd></button>
   <button data-action="go:review" aria-label="Review pending roles" class="square notice">${i('bell',20)}${reviewCount()?'<em></em>':''}</button><span class="sep"></span>
   <button class="avatar" data-action="go:profile" aria-label="My profile">${initials(owner)}</button>
   </header><main class="content">${body}</main></div>
   <nav id="bottom">${['overview','jobs','review','drafts'].map(k=>`<button data-action="go:${k}" class="${page===k?'selected':''}">${i(pages[k][1],20)}${k==='review'?'Review':k==='jobs'?'Jobs':pages[k][0]}</button>`).join('')}<button data-action="menu">${i('menu',20)}More</button></nav></div>`
}
async function refresh() {
  const id=++loadID
  const next=await api('state')
  if(id!==loadID)return
  db=next
  if(page==='profile')profile=await api('profile')
  paint()
}
function go(key,status='',search='') {
  if(sheet.open)sheet.close()
  page=key;filter=status;mode='';offset=0;keyword=search
  window.scrollTo(0,0)
  if(page==='profile')return refresh()
  paint()
}
function paint(){
  if(!db)return
  frame(page==='overview'?overview() :page==='runs'?runs():page==='rules'?settings():page==='profile'?profileView():listView())
}
function overview() {
  const now=new Date(), hour=Number(showTime(now,{hour:'2-digit',hourCycle:'h23'}))
  const greet=hour<12?'Good morning':hour<17?'Good afternoon':'Good evening'
  const count=reviewCount(), jobs=db.jobs
  const message=jobs.length? count?`You have <b>${count} ${count===1?'role':'roles'}</b> waiting for review.`:'Your review queue is clear.':'Start with your tracker or scan employer job boards.'
  const hero=`<section class="hero"><small>${i('calendar',15)}${startDate(now)}</small>
    <h1>${db.owner?greet+', '+esc(db.owner.split(' ')[0]):'Your job search'}</h1>
    <p>${message}</p><div class="actions">${scanButton()}${button('add','Add job','plus')}</div></section>`
  const metrics = [
   ['Tracked roles','bag',jobs.length,'jobs','#3568ec'],
   ['Submitted','send',jobs.filter(j=>j.status==='Submitted').length,'jobs:Submitted','#059873'],
   ['Needs review','clock',count,'review','#dc881a'],
   ['Interviews','calendar',jobs.filter(j=>j.status==='Interview').length,'jobs:Interview','#8551dd']
  ].map(([name,icon,value,key,tone])=>`<button data-action="go:${key}" class="metric card" style="--tone:${tone}"><span class="tile">${i(icon,21)}</span><span><small>${name}</small><strong>${value.toLocaleString()}</strong></span>${i('right',15)}</button>`).join('')
  const recent=jobs.slice(0,6)
  const inbox=`<section class="card recent"><div class="title"><h2>Recent applications</h2>${button('go:jobs','View all','arrow','link reverse')}</div>
   ${recent.length?table(recent,true):empty('folder','Start your tracker','Import a CSV or Excel file, or add your first role.',button('import','Import tracker','upload','primary'))}</section>`
  return hero+`<div class="metrics">${metrics}</div><div class="overview-grid">${inbox}<div class="stack">${pipeline()}${scheduleCard()}</div></div>`
}
function pipeline() {
  const counts = db.statuses.map(s=>[s,db.jobs.filter(j=>j.status===s).length]).filter(a=>a[1]).sort((a,b)=>b[1]-a[1])
  let n=0
  const parts=counts.map(([s,num])=>{
    const from=n;n+=num/db.jobs.length*100
    return `${colors[s]} ${from}% ${Math.max(from,n-.45)}%,white ${Math.max(from,n-.45)}% ${n}%`
  })
  return `<section class="card pipeline"><div class="title"><h2>Application status</h2>${i('bars')}</div>
   ${parts.length?`<div class="donut" role="img" aria-label="Status breakdown of ${db.jobs.length} applications" style="background:conic-gradient(${parts.join(',')})"><div><strong>${db.jobs.length}</strong><small>Total roles</small></div></div>
   <div class="legend">${counts.map(([s,num])=>`<button data-action="go:jobs:${s}"><em style="background:${colors[s]}"></em>${esc(s)}<b>${num}</b></button>`).join('')}</div>`:
   empty('spark','Set up your profile','Save your experience to prepare role-specific drafts.',button('go:profile','Add résumé','plus'))}</section>`
}
function scheduleCard(){
  const p=db.prefs
  return `<section class="card pad"><div class="between"><h3>Scan schedule</h3>${button('go:rules','Edit','','link')}</div>
    <p>${p.scheduled?p.times.join(' · ')+' IST':'Manual scans only'} · ${p.boards.length} boards</p></section>`
}
function table(rows,mini=false){
 return `<div class="table ${mini?'mini':''}"><div class="row labels"><span>Role & company</span><span>Source</span>${mini?'':'<span>Work mode</span>'}<span>Status</span><span></span></div>
 ${rows.map(j=>`<button class="row" data-action="job:${j.id}">
  <span class="job-title">${mono(j.company)}<span><strong>${esc(j.title)}</strong><small>${esc(j.company)}</small></span></span>
  <span class="source">${esc(j.source?.startsWith('History (')?'History':j.source||'Manual')}</span>${mini?'':`<span class="mode">${esc(j.mode)}</span>`}<span>${badge(j.status)}</span>${i('right',16)}</button>`).join('')}</div>`
}
function listView(){
  const subtitle = {jobs:'Search every tracked role and record the next step.',review:'Review new jobs, missing details and unconfirmed submissions.',drafts:'Open a role to download or review its latest draft.'}
  return `<section class="heading"><p>${subtitle[page]}</p><div class="actions">${page==='jobs'?button('import','Import','upload')+exp+button('add','Add job','plus','primary'):page==='review'?scanButton():button('go:profile','Edit profile','profile')}</div></section>
    <section class="card"><div class="toolbar">
     <label class="query">${i('search')}<input id="query" type="search" placeholder="Search roles, companies, IDs…" aria-label="Filter jobs" value="${esc(keyword)}"></label>
     <select id="filter" aria-label="Status"><option value="">All statuses</option>${option(db.statuses.filter(s=>page!=='review'||waiting({status:s})),filter)}</select>
     <select id="mode" aria-label="Work mode"><option value="">All modes</option>${option(['Remote','Hybrid','On-site','Unknown'],mode)}</select>
    </div><div id="listing">${listing()}</div></section>`
}
function match(j,q){
  return [j.title,j.company,j.req,j.location,j.source,'#'+j.id].join(' ').toLowerCase().includes(q.trim().toLowerCase())
}
function listing(){
  const rows=db.jobs.filter(j=>(page!=='review'||waiting(j))&&(page!=='drafts'||j.method)&&(!filter||j.status===filter)&&(!mode||j.mode===mode)&&match(j,keyword))
  if(!rows.length) return (keyword||mode||filter)?empty('search','No matching roles','Try different filters.',button('go:'+page,'Reset filters')):
    page==='drafts'?empty('doc','No drafts yet','Open a job and choose Prepare draft.',button('go:jobs','Browse jobs','bag')):empty('check',page==='review'?'All caught up':'No jobs yet','Add a role or import your tracker.',button('add','Add job','plus'))
  if(offset>=rows.length) offset=0
  return table(rows.slice(offset,offset+15))+`<div class="pager"><span>${offset+1}–${Math.min(offset+15,rows.length)} of ${rows.length} roles</span>${offset?button('prev','Back','left'):''}${offset+15<rows.length?button('next','Next','right','reverse'):''}</div>`
}

function runs(){
  return `<section class="heading"><p>Search configured boards and save new matches. All times are IST.</p><div class="actions">${button('go:rules','Settings','settings')}${scanButton()}</div></section>
    <div class="stack">${scheduleCard()}${db.runs.length?db.runs.map(r=>`<details class="card pad" ${r===db.runs[0]?'open':''}><summary>${r.kind} · ${stamp(r.at)} · ${r.outcome?`${r.outcome.added} added${r.outcome.error||r.outcome.reports.some(x=>x.error)?' · Check sources':''}`:'Running'}</summary>
    ${r.outcome?report(r.outcome):button('reload','Refresh','refresh')}</details>`).join(''):`<section class="card">${empty('pulse','No scans yet','Run a search to see new roles, repeated listings and board errors here.',scanButton())}</section>`}</div>`
}
function report(result){
  const total = result.reports.reduce((n,r)=>n+r.fetched,0)
  return `<p>${total.toLocaleString()} listings checked · ${result.added} new · ${result.duplicates||0} duplicates</p>
  ${result.error?`<p class="warning">${esc(result.error)}</p>`:''}
  ${result.reports.map(r=>`<div class="report"><div><strong>${esc(r.company)}</strong><small>${esc(r.provider)}</small></div><span>${r.fetched} checked · ${r.matched} matched</span>${r.error?`<p class="warning">${esc(r.error)}</p>`:''}</div>`).join('')}
  <p class="hint">Up to 50 matches are retained per scan. Incomplete details go to your review queue. Scans never submit applications.</p>`
}
function boardRow(b={}) {
  return `<div class="board">${select('provider','Provider',['Greenhouse','Ashby','Lever'],b.provider)}
  ${input('company','Employer',b.company,'required maxlength="100" placeholder="Company"')}
  ${input('slug','Board slug',b.slug,'required maxlength="100" placeholder="company"')}
  ${square('remove','close','Remove board')}</div>`
}
function settings(){
  const p=db.prefs
  return `<form id="settings" class="stack form-page">
    <section class="card pad"><h2>Job preferences</h2><p>These filters apply to new scans. Roles with missing details go to review.</p>
      <div class="fields">
       ${input('cities','Cities, separated by commas',p.cities.join(', '),'required','wide')}
       <div class="checks wide">${['Hybrid','Remote','On-site'].map(v=>`<label><input type="checkbox" name="modes" value="${v}" ${p.modes.includes(v)?'checked':''}>${v}</label>`).join('')}</div>
       ${input('min_lpa','Minimum CTC (₹ lakh/year)',p.min_lpa,'type="number" step="0.1" min="0" max="5000" required')}
       ${input('hours','Posting age (hours)',p.hours,'type="number" min="1" max="720" required')}
       ${area('roles','Senior role keywords, separated by commas',p.roles.join(', '),3,'required')}
      </div>
    </section>
    <section class="card pad"><div class="between"><h2>Employer boards</h2>${button('board','Add board','plus')}</div>
     <p>Choose up to ten public job boards. Use the employer identifier from its careers page. For jobs.lever.co/apryse the slug is apryse.</p>
     <div id="boards">${p.boards.map(boardRow).join('')}</div></section>
    <section class="card pad"><h2>Scheduled scans</h2><p>The server must be running. This schedule is independent of your existing Claude task.</p>
     <div class="checks"><label><input type="checkbox" name="scheduled" ${p.scheduled?'checked':''}>Enable daily searches</label></div>
     ${input('times','Daily times in IST, separated by commas',p.times.join(', '),'placeholder="09:46, 13:46, 17:46, 21:46"')}
    </section><div class="error" role="alert"></div><div>${submit('Save search settings')}</div>
   </form>`
}
function profileView(){
  if(!profile)return ''
  return `<form class="stack form-page" id="profile"><section class="card pad"><h2>Résumé & contact details</h2>
   <p>Use your approved résumé. The app selects supporting lines for each role and keeps the original text intact.</p>
   <div class="actions" style="margin-bottom:18px">${button('loadresume','Import DOCX or TXT','upload')}${db.master?button('master','Load repository résumé','folder'):''}<input id="resumefile" hidden type="file" accept=".docx,.txt"></div>
   <div class="fields">${input('name','Full name',profile.name,'maxlength="120" required')}
    ${input('headline','Professional headline',profile.headline,'maxlength="200"')}
    ${input('contact','Contact line for documents',profile.contact,'maxlength="300"','wide')}
    ${area('resume','Résumé body',profile.resume,12,'required maxlength="40000" placeholder="Paste experience, achievements, skills and education. Use one fact per line."')}
   </div><p class="hint">Keep sensitive details out of the body. Saving changes clears earlier drafts so you can regenerate them from the latest facts.</p>
   <div class="error" role="alert"></div>${submit('Save profile')}</section>
   <section class="card pad"><h2>Drafting options</h2><p>Local matching runs on this server. ${db.ai?'AI review is available for individual roles when you choose it.':'For optional AI review, configure OPENAI_MODEL and OPENAI_API_KEY on your server and restart it.'}</p>
    <div class="actions">${button('install','Mobile setup','phone')}${button('logout','Sign out','logout')}</div>
   </section></form>`
}
function jobForm(j={}){
  popup(j.id?'Edit job':'Add job',`<form id="job"><div class="fields">
    ${input('company','Employer',j.company,'required maxlength="220"')}
    ${input('title','Job title',j.title,'required maxlength="300"')}
    ${input('url','Job link',j.url,'placeholder="https://…" maxlength="3000"','wide')}
    ${input('location','Location',j.location,'placeholder="Bengaluru, India"')}
    ${select('mode','Work mode',['Unknown','Hybrid','Remote','On-site'],j.mode)}
    ${input('source','Source',j.source||'Manual')}
    ${input('req','Requisition ID',j.req)}
    ${input('pay_min','Minimum CTC (₹ LPA)',j.pay_min,'type="number" min="0" step="any"')}
    ${input('pay_max','Maximum CTC (₹ LPA)',j.pay_max,'type="number" min="0" step="any"')}
    ${input('posted','Published at · include timezone if known',j.posted,'placeholder="2026-12-14T11:30:00+05:30"','wide')}
    ${area('description','Job description',j.description,5)}
   </div><p class="hint">Leave unknown details blank. ${j.id?'Editing clears the earlier draft and preserves the recorded status.':'Jobs outside your search rules are saved as Skipped.'}</p>
   <div class="actions">${submit(j.id?'Save changes':'Add job')}${button(j.id?'job:'+j.id:'close','Cancel')}</div></form>`,true)
  $('#job').dataset.id=j.id||''
}
async function openJob(id,next='details'){
  const r=await api('jobs/'+id)
  current=r;tab=next;showJob()
}
function showJob(){
 const {job:j,checks,events,pack}=current
 const field=(label,v)=>v?`<div><small>${label}</small><div class="pre">${esc(v)}</div></div>`:''
 const checksCopy=checks.reasons.length?checks.reasons.join(' · '):'Matches your current search rules.'
 const body=`<div class="job-head">${mono(j.company)}<div><h2>${esc(j.title)}</h2><p>${esc(j.company)} · ${esc(j.location||'Location unknown')}</p></div></div>
   <div class="actions row-actions">${badge(j.status)}${j.url?`<a class="btn link" href="${esc(j.url)}" target="_blank" rel="noopener noreferrer">${i('external',15)}${j.url.startsWith('mailto:')?'Open email':'View posting'}</a>`:''}${button('edit','Edit','edit','link')}</div>
   <div class="tabs">${[['details','Details'],['draft','Drafts'],['history','Timeline']].map(([key,label])=>button('tab:'+key,label,'',key===tab?'active':'')).join('')}</div>
   ${tab==='history'?events.map(e=>`<div class="event"><strong>${esc(e.kind)}</strong><small>${stamp(e.at)} IST</small><div class="pre">${esc(e.detail)}</div></div>`).join(''):
    tab==='draft'?draftView(pack):
   `<form id="transition" class="inset">
      <div class="fields">${select('status','Application status',db.statuses,j.status)}${input('note','Confirmation or note','','placeholder="Reference or next step" maxlength="4000"')}</div>
      <div class="actions">${submit('Save update')}${button('tab:draft',pack?'Open drafts':'Prepare draft','doc')}</div></form>
      <p class="hint">Updates record your actions. Opening a job never marks it submitted.</p>
      <div class="callout"><strong>Current screening · ${esc(checks.gate)}</strong><p>${esc(checksCopy)}</p></div>
      <div class="info">${field('Work mode',j.mode)}${field('Source',j.source)}${field('Requisition',j.req)}${field('Pay',j.pay||'Undisclosed')}${field('Published',j.posted)}${field('Tracker date',j.run_time)}${field('Role family',j.family)}${field('Résumé used',j.resume)}</div>
      <div class="info single">${field('Confirmation or blocker',j.evidence)}${field('Notes',j.notes)}${field('Match notes',j.reason)}${field('Description',j.description)}</div>`}`
 popup('Job #'+j.id,body,true)
}
function draftView(p){
  if(!db.profile_ready)return empty('doc','Tell the agent about your experience','Save a résumé before preparing a draft.',button('go:profile','Set up profile','profile','primary'))
  const id=current.job.id
  const list = (title,lines)=>lines?.length?`<h3>${title}</h3><ul>${lines.map(line=>`<li>${esc(line)}</li>`).join('')}</ul>`:''
  return `<p>Drafts require your review. Opening or downloading a draft never sends it to an employer.</p>
   <div class="actions">${button('local',p?'Rebuild locally':'Create local draft','doc','primary')}${db.ai?button('ai','AI review','spark'):''}</div>
   ${p?`<div class="callout"><h3>${esc(p.method)} ${p.score==null?'':'· '+p.score+'%'}</h3><p>${esc(p.summary)}</p></div>
   <div class="downloads">${['resume','letter'].map(kind=>`<div class="between"><strong>${kind==='resume'?'Résumé':'Cover letter'}</strong><div class="actions">${['docx','pdf'].map(ext=>`<a class="btn" download href="/api/jobs/${id}/${kind}.${ext}">${i('download',15)}${ext.toUpperCase()}</a>`).join('')}</div></div>`).join('')}</div>
    ${list('Check these requirements',p.gaps)}${list('Selected experience',p.highlights)}
    <details><summary>Cover letter</summary><p class="pre">${esc(p.letter)}</p></details>
    <details><summary>Recruiter message</summary><p class="pre">${esc(p.message)}</p></details>
    ${list('Screening notes',p.screening)}${list('Evidence',p.evidence)}`:
   '<p class="hint">Local drafting uses résumé lines and measures keyword coverage. Add a full job description for a better comparison.</p>'}`
}
function previewText(data){
  popup('Review extracted text',`<p>Check dates, contact details and line breaks. This replaces the résumé body on your form. Choose Save profile afterwards to keep it.</p>${area('preview','Extracted body',data.text,10,'maxlength="40000"')}<div class="actions">${button('acceptresume','Use this text','check','primary')}${button('close','Cancel')}</div>`)
}
function importing(){
  popup('Import tracker',`<p>Choose a CSV tracker, an Excel file with an Applications sheet or the JSON results from n8n discovery. Existing roles keep their current status and notes.</p>
  <form id="import"><label>Tracker file · up to 6 MB<input type="file" name="file" accept=".csv,.xlsx,.json" required></label>
   <div class="actions">${submit('Import file')}${exp}</div></form>
   ${db.seed?`<div class="callout"><h3>From this repository</h3><p>Load the original historical tracker into this private workspace. Your source file stays unchanged.</p>${button('seed','Import repository history','upload')}</div>`:''}
   <p class="hint">CSV needs Employer and Title. For the full layout, export Excel above. History stays in your workbook. For n8n, use real Greenhouse results from workflow 02, never a workflow definition or test file.</p>`)
}
function resultsFor(q){
  const jobs=db.jobs.filter(j=>match(j,q)).slice(0,10)
  return jobs.length?jobs.map(j=>`<button class="result" data-action="job:${j.id}">${mono(j.company)}<span><strong>${esc(j.title)}</strong><small>${esc(j.company)}</small></span>${i('right')}</button>`).join(''):'<p>No roles found.</p>'
}
function search(){
  popup('Find a role',`<label class="query">${i('search')}<input id="find" type="search" placeholder="Company, role or ID" aria-label="Find a role"></label><div id="results">${resultsFor('')}</div>`)
  $('#find').focus()
}
function install(){
  popup('Use HyperAgent on your phone',`<p>Open the same private HTTPS address on your phone and sign in. Your computer and phone share the same tracker.</p>
   <h3>iPhone or iPad</h3><p>In Safari, choose Share → Add to Home Screen, then Add.</p>
   <h3>Android</h3><p>In Chrome, open the menu and choose Install app or Add to Home screen.</p>
   <div class="callout">Your phone cannot reach your computer through localhost. Set up a private HTTPS host first. Native client projects are also included in the mobile folder.</div>`)
}

async function finishImport(result) {
  await refresh()
  go('jobs')
  toast(`${result.added} jobs added · ${result.duplicates} duplicates left unchanged`)
}
async function scan(){
  if(scanning)return
  scanning=true
  paint()
  try {
    const result=await api('scan','POST',{})
    scanning=false
    await refresh()
    if(!sheet.open)popup('Scan complete',report(result)+button('go:review','Review queue','queue','primary'))
    else toast('Scan complete. Check Scan history.')
  } finally {
    scanning=false
    document.querySelectorAll('.scan').forEach(el=>{el.innerHTML=i('run')+'Run scan'})
  }
}
async function changeAction(action,el){
 const [key,value,param]=action.split(':')
 switch(key){
 case 'menu': return $('#layout').classList.toggle('menu-open')
 case 'go': return go(value,param)
 case 'close': return sheet.close()
 case 'logout': await api('logout','POST',{});return login()
 case 'scan': return scan()
 case 'search':return search()
 case 'job': return openJob(value)
 case 'tab': tab=value; return showJob()
 case 'edit':return jobForm(current.job)
 case 'add':return jobForm()
 case 'prev':case 'next':offset+=key==='next'?15:-15;$('#listing').innerHTML=listing();window.scrollTo(0,0);break
 case 'board':
   if($('.board:last-child') && document.querySelectorAll('.board').length>=10)throw Error('Up to ten boards are supported.')
   return $('#boards').insertAdjacentHTML('beforeend',boardRow())
 case 'remove':
   if(document.querySelectorAll('.board').length===1)throw Error('Keep at least one board.')
   return el.closest('.board').remove()
 case 'acceptresume':$('#profile [name=resume]').value=$('dialog [name=preview]').value; sheet.close();break
 case 'loadresume':return $('#resumefile').click()
 case 'master':return previewText(await api('profile/master','POST',{}))
 case 'import': return importing()
 case 'install': return install()
 case 'seed':return finishImport(await api('seed','POST',{}))
 case 'reload':return refresh()
 case 'ai':
   return popup('Review with OpenAI?',`<p>This sends selected résumé lines and job details to the configured OpenAI API. Remove sensitive details first. API charges may apply. The new draft will replace the current one.</p><div class="actions">${button('runai','Send for review','spark','primary')}${button('tab:draft','Cancel')}</div>`)
 case 'runai':case 'local':{
   const id=current.job.id
   el.textContent='Preparing…'
   await api('jobs/'+id+'/draft','POST',{use_ai:key==='runai',version:current.job.version})
   await refresh()
   if(sheet.open && current?.job.id===id) await openJob(id,'draft')
   else toast('Draft saved.')
   break
 }
 }
}
async function submitted(form){
 const f=new FormData(form), values=Object.fromEntries(f.entries())
 switch(form.id){
 case 'login':
   await api('login','POST',values)
   return refresh()
 case 'profile':
   await api('profile','PUT',values);profile=values;await refresh();return toast('Profile saved.')
 case 'settings':{
   const split=k=>values[k].split(',').map(x=>x.trim()).filter(Boolean)
   const boards=f.getAll('provider').map((provider,idx)=>({provider,company:f.getAll('company')[idx],slug:f.getAll('slug')[idx]}))
   await api('prefs','PUT',{boards,modes:f.getAll('modes'),cities:split('cities'),roles:split('roles'),min_lpa:+values.min_lpa,hours:+values.hours,scheduled:f.has('scheduled'),times:split('times')})
   await refresh();return toast('Search settings saved.')
 }
 case 'import':
   if(values.file.size>6*1024*1024)throw Error('Choose a tracker file up to 6 MB.')
   return finishImport(await api('import?filename='+encodeURIComponent(values.file.name),'POST',values.file))
 case 'job':{
   const id=form.dataset.id
   for(const key of ['pay_min','pay_max'])values[key]=values[key]?+values[key]:null
   const result=await api('jobs'+(id?'/'+id:''),id?'PUT':'POST',{...values,version:id?current.job.version:0})
   await refresh();await openJob(result.id)
   return toast(id?'Job updated.':'Job added.')
 }
 case 'transition':{
   const j=current.job
   await api('jobs/'+j.id+'/status','POST',{...values,version:j.version})
   await refresh();await openJob(j.id,'history');return toast('Update recorded.')
 }
 }
}
async function run(el,fn){
  const text=el?.innerHTML
  if(el)el.disabled=true
  const out=sheet.open?$('.error',sheet):$('.error',root)
  if(out)out.textContent=''
  try{await fn()}catch(e){errorText(e.message)}
  finally{if(el?.isConnected){el.disabled=false;if(text && el.innerHTML!==text)el.innerHTML=text}}
}
document.addEventListener('click',e=>{
  const el=e.target.closest('[data-action]')
  if(!el)return
  e.preventDefault()
  if(el.closest('aside') && !el.dataset.action.startsWith('go:'))$('#layout').classList.remove('menu-open')
  run(el,()=>changeAction(el.dataset.action,el))
})
document.addEventListener('submit',e=>{
 e.preventDefault()
 run(e.submitter,()=>submitted(e.target))
})
document.addEventListener('change',e=>{
 if(e.target.id==='resumefile' && e.target.files[0]){
   const file=e.target.files[0]
   e.target.value=''
   run(null,async()=>{const data=await api('profile/extract?filename='+encodeURIComponent(file.name),'POST',file); if(page==='profile')previewText(data)})
 }
})
document.addEventListener('input',e=>{
 if(e.target.id==='find')$('#results').innerHTML=resultsFor(e.target.value)
 if(['filter','mode','query'].includes(e.target.id)){
   keyword=$('#query').value;filter=$('#filter').value;mode=$('#mode').value;offset=0
   $('#listing').innerHTML=listing()
 }
})
document.addEventListener('keydown',e=>{
 if(e.key==='Escape')$('#layout')?.classList.remove('menu-open')
 if(!db || sheet.open || e.target.matches('input,textarea,select'))return
 if(e.key==='/'||((e.ctrlKey||e.metaKey)&&e.key==='k')){e.preventDefault();search()}
})
window.addEventListener('online',()=>{if(!db)refresh().catch(()=>login())})
window.addEventListener('pageshow',e=>{if(e.persisted)location.reload()})
refresh().catch(e=>login(e.message.includes('Sign in')?'':e.message))
if('serviceWorker' in navigator)navigator.serviceWorker.register('/sw.js').catch(()=>{})

