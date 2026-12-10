
const $=s=>document.querySelector(s),nav=$('#nav');
const S=(a,b)=>a.split(',').map(x=>x.trim());
const M={
vendors:{t:'Vendors',f:[['name','Vendor name'],['company','Company'],['email','Email','email'],['whatsapp','WhatsApp'],['country','Country'],['website','Website'],['niche','Available niches'],['dr','DR','number'],['da','DA','number'],['traffic','Organic traffic','number'],['rds','Referring domains','number'],['price','Guest post price (USD)','number'],['niche_edit_price','Niche edit price (USD)','number'],['payment_details','Payment details','textarea'],['status','Account status'],['notes','Communication notes','textarea']],cols:['name','company','email','country','price','status']},
orders:{t:'Guest Post Orders',f:[['client','Client'],['client_id','Client record','select',[]],['vendor_id','Vendor','select',[]],['site','Target website'],['url','Website URL'],['niche','Niche'],['country','Country'],['dr','DR','number'],['da','DA','number'],['traffic','Organic traffic','number'],['target','Target URL'],['anchor','Anchor text'],['title','Article title'],['article_document','Article document URL'],['article_requirements','Article requirements','textarea'],['date','Order date','date'],['deadline','Submission deadline','date'],['submitted_date','Actual submission date','date'],['publication_date','Publication date','date'],['live','Live URL'],['delivered','Delivery date','date'],['price','Client price (USD)','number'],['cost','Vendor price (USD)','number'],['pay','Payment status','select',S('Unpaid,Partial,Partially Paid,Paid,Overdue,Refunded')],['status','Order status','select',S('Order Placed,Article Preparation,Article Ready,Article Submitted,Under Review,Revision Required,Approved,Published,Live Link Received,Indexing Pending,Indexed,Not Indexed,Rejected,Cancelled')],['notes','Notes','textarea']],cols:['client','vendor','site','deadline','price','pay','status'],flt:'status'},
backlinks:{t:'Backlink Tracker',f:[['url','Published URL'],['target','Target URL'],['anchor','Anchor text'],['vendor','Vendor'],['client','Client'],['site','Target website'],['pub','Publication date','date'],['status','Indexing status','select',S('Pending,Pending Publication,Live,Indexing Pending,Indexed,Not Indexed,Check Again,Needs Recheck,Lost Link,Broken Link')],['link_status','Link status','select',S('Pending,Pending Publication,Live,Indexing Pending,Indexed,Not Indexed,Check Again,Needs Recheck,Lost Link,Broken Link')],['checked','Last checked','date'],['notes','Notes','textarea']],flt:'status'},
clients:{t:'Clients / CRM',f:[['name','Client name'],['company','Company'],['email','Email','email'],['contact_person','Contact person'],['website','Website'],['country','Country'],['niche','Niche'],['member','Assigned member'],['source','Lead source'],['services','Services','textarea'],['budget','Budget','number'],['status','Status','select',S('New Prospect,Contacted,Email Sent,Follow-up Required,Replied,Interested,Negotiation,Proposal Sent,Converted,Not Interested,Lost')],['stage','Outreach stage','select',S('Initial Email,First Follow-up,Second Follow-up,Third Follow-up,Final Follow-up')],['last','Last contact','date'],['next','Next follow-up','date'],['notes','Notes','textarea']],cols:['name','company','email','member','status','stage','next'],flt:'status'},
outreach:{t:'Email Outreach',f:[['name','Template name'],['stage','Stage','select',S('Initial Email,First Follow-up,Second Follow-up,Third Follow-up,Final Follow-up')],['subject','Subject'],['body','Body (use {{name}}, {{website}})','textarea']],cols:['name','stage','subject']},
team:{t:'Team Members',f:[['name','Name'],['email','Email','email'],['niches','Niches'],['countries','Countries'],['target','Daily outreach target','number'],['sent','Emails sent today','number'],['fups','Follow-ups today','number'],['sites','Websites researched today','number']]},
tasks:{t:'Tasks',f:[['title','Title'],['desc','Description','textarea'],['member','Assigned member'],['member_id','Team member record','select',[]],['priority','Priority','select',S('Low,Medium,High')],['deadline','Deadline','date'],['status','Status','select',S('To Do,In Progress,Completed')]],cols:['title','member','priority','deadline','status'],flt:'status'},
websites:{t:'Website Database',f:[['domain','Domain'],['url','Website URL'],['niche','Niche'],['country','Country'],['language','Language'],['dr','DR','number'],['da','DA','number'],['traffic','Organic traffic','number'],['rds','Referring domains','number'],['spam','Spam score','number'],['traffic_country','Traffic country'],['contact_person','Contact person'],['email','Contact email','email'],['whatsapp','WhatsApp'],['price','Price (USD)','number'],['gp','Guest post','select',S('Yes,No')],['ne','Niche edit','select',S('Yes,No')],['sponsored','Sponsored post','select',S('Yes,No')],['news','News website','select',S('No,Yes')],['source','Vendor / source'],['researcher','Researcher'],['outreach','Outreach status','select',S('Not Contacted,Contacted,Replied,Interested,Not Interested')],['date_added','Date added','date'],['notes','Notes','textarea']],cols:['domain','niche','country','dr','da','traffic','price','outreach'],flt:'outreach'},
comms:{t:'Communications',f:[['party','Vendor or client name'],['type','Type','select',S('Client,Vendor')],['channel','Channel','select',S('Note,Email,WhatsApp,Call,Complaint,Payment discussion')],['date','Date','date'],['note','Details','textarea']],cols:['party','type','channel','date','note'],flt:'channel'},
finance:{t:'Finance',f:[['kind','Kind','select',S('Client payment,Vendor payment')],['party','Client or vendor'],['order','Order ID'],['invoice','Invoice number'],['amount','Amount','number'],['currency','Currency','select',S('USD,PKR,SAR,AED')],['date','Date','date'],['method','Payment method'],['status','Status','select',S('Unpaid,Partially Paid,Paid,Overdue,Refunded')]],cols:['kind','party','invoice','amount','currency','date','status'],flt:'status'}
};
let NAV=[['dashboard','Dashboard'],'vendors','orders','backlinks','websites','clients','outreach',['inbox','Gmail Inbox'],['sheets','Google Sheets'],'team','tasks','comms','finance',['reports','Reports'],['notifications','Notifications'],['settings','Settings']];
let account={role:'admin',permissions:[]};
let db=JSON.parse(localStorage.getItem('gbob')||'{}');Object.keys(M).forEach(k=>db[k]=db[k]||[]);
function getStoredToken(){const token=localStorage.getItem('tok');if(token)return token;const previousToken=sessionStorage.getItem('tok');if(previousToken){localStorage.setItem('tok',previousToken);sessionStorage.removeItem('tok')}return previousToken}
function clearStoredToken(){localStorage.removeItem('tok');sessionStorage.removeItem('tok')}
let tok=getStoredToken(),api=false,pt;
const save=()=>{try{localStorage.setItem('gbob',JSON.stringify(db))}catch(e){}
 if(api){clearTimeout(pt);pt=setTimeout(()=>fetch('/api/state',{method:'PUT',headers:{'Content-Type':'application/json',Authorization:'Bearer '+tok},body:JSON.stringify(db)}).then(async r=>{if(r.status===401){clearStoredToken();location.reload()}else if(!r.ok){const e=await r.json();toast(typeof e.detail==='string'?e.detail:'Could not save to the server')}}).catch(()=>toast('Could not save to the server')),400)}};
const newId=()=>window.crypto&&crypto.randomUUID?crypto.randomUUID():'xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx'.replace(/[xy]/g,c=>{const r=Math.random()*16|0;return(c==='x'?r:(r&3|8)).toString(16)});
const toast=(m,duration=2200)=>{const t=$('#toast');t.textContent=m;t.style.display='block';setTimeout(()=>t.style.display='none',duration)};
const esc=s=>String(s??'').replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const today=()=>new Date().toISOString().slice(0,10);
const num=x=>+x||0,sum=(a,k)=>a.reduce((n,r)=>n+num(r[k]),0);
const requestedView=new URLSearchParams(location.search).get('view');
const navViews=NAV.map(x=>Array.isArray(x)?x[0]:x);
let cur=navViews.includes(requestedView)||requestedView==='notifications'?requestedView:'dashboard',q='',fl='',range='all',customStart='',customEnd='',sortK='',tablePage=1,serverUnread=0,notificationEventsReady=false,inboxAccountId='',refreshInboxThreads=null,inboxThreadCount=0;
function alerts(){const n=[],t=today();
db.orders.forEach(o=>{if(o.deadline&&o.deadline<t&&!['Live Link Received','Published','Indexed','Indexing Pending','Not Indexed','Cancelled','Rejected'].includes(o.status))n.push(['Order overdue: '+o.site+' ('+o.vendor+')','orders']);
 if(['Live Link Received','Published'].includes(o.status))n.push(['Live link delivered: '+(o.live||o.site),'orders']);
 if(o.pay!=='Paid'&&o.status!=='Cancelled')n.push(['Payment pending: '+o.client+' – $'+num(o.price),'orders'])});
db.clients.forEach(c=>{if(c.next&&c.next<=t&&!['Converted','Lost','Not Interested'].includes(c.status))n.push(['Follow-up due: '+c.name,'clients']);if(c.status==='Interested')n.push(['Interested client: '+c.name,'clients'])});
db.tasks.forEach(k=>{if(k.deadline&&k.deadline<t&&k.status!=='Completed')n.push(['Task overdue: '+k.title,'tasks'])});return n}
function drawNav(){const a=api?serverUnread:alerts().length;nav.innerHTML='<h1><i></i>GBOB Master</h1>'+NAV.map(x=>{const id=Array.isArray(x)?x[0]:x,l=Array.isArray(x)?x[1]:(M[x]&&M[x].t)||x;return`<a class="${id===cur?'on':''}" tabindex=0 onclick="go('${id}')">${l}${id==='notifications'&&a?'<b>'+Math.min(a,99)+(a>99?'+':'')+'</b>':''}</a>`}).join('')+((api||tok)?'<button id="logoutButton" class="nav-logout" type="button" onclick="logout()">Log out</button>':'');const badge=$('#notificationBadge');badge.textContent=a>99?'99+':String(a);badge.hidden=!a}
async function logout(){
 const button=$('#logoutButton');
 if(button){button.disabled=true;button.textContent='Signing out…'}
 let warning='';
 if(api&&tok){
  try{
   const response=await fetch('/api/logout',{method:'POST',headers:{Authorization:'Bearer '+tok}});
   if(!response.ok)warning='Signed out on this device, but the server could not record the sign-out.';
  }catch(error){warning='Signed out on this device, but the server could not record the sign-out.'}
 }
 clearStoredToken();
 tok=null;
 toast(warning||'You have been signed out.');
 setTimeout(()=>location.reload(),1100);
}
function go(id){cur=id;q=fl='';sortK='';if(id!=='dashboard'){$('#gs').value='';lastS=''}nav.classList.remove('open');render()}
function inRange(d){if(range==='all'||!d)return true;const t=new Date(today()),x=new Date(d),df=(t-x)/864e5;const now=today();if(range==='custom')return d>=customStart&&d<=customEnd;return range==='today'?df===0:range==='yest'?df===1:range==='7'?df<=7&&df>=0:range==='30'?df<=30&&df>=0:range==='month'?d.slice(0,7)===now.slice(0,7):range==='lastmonth'?d.slice(0,7)===(new Date(t.getFullYear(),t.getMonth()-1,1).toISOString().slice(0,7)):true}
function render(){drawNav();const dashboardTools=cur==='dashboard';$('#gs').hidden=!dashboardTools;$('#notificationButton').hidden=!dashboardTools;$('#themeButton').hidden=!dashboardTools;const v=$('#view'),tl=$('#tools');tl.innerHTML='';
 const item=NAV.find(x=>(Array.isArray(x)?x[0]:x)===cur),name=Array.isArray(item)?item[1]:(M[cur]&&M[cur].t)||cur;$('#title').textContent=name;
 ({dashboard:dash,inbox:inbox,outreach:campaigns,sheets:sheets,notifications:notif,reports:reports,settings:settings,finance:financePage,vendor:vendorPortal}[cur]||table)(v,tl)}
function stat(l,v){return`<div class="card stat"><small>${l}</small><div>${v}</div></div>`}
function dash(v,tl){tl.innerHTML=`<select onchange="range=this.value;render()">${[['all','All time'],['today','Today'],['yest','Yesterday'],['7','Last 7 days'],['30','Last 30 days'],['month','This month'],['lastmonth','Last month'],['custom','Custom range']].map(r=>`<option value="${r[0]}" ${range===r[0]?'selected':''}>${r[1]}</option>`).join('')}</select>${range==='custom'?`<input type="date" value="${esc(customStart)}" onchange="customStart=this.value;render()"> <input type="date" value="${esc(customEnd)}" onchange="customEnd=this.value;render()">`:''}`;
 const o=db.orders.filter(x=>inRange(x.date)),b=db.backlinks,c=db.clients,rev=sum(o,'price'),exp=sum(o,'cost'),pend=sum(o.filter(x=>x.pay!=='Paid'),'price'),t=today();
 const cnt=(a,k,val)=>a.filter(x=>x[k]===val).length;
 const submitted=cnt(o,'status','Article Submitted'),review=cnt(o,'status','Under Review'),published=o.filter(x=>['Published','Live Link Received','Indexed','Indexing Pending','Not Indexed'].includes(x.status)).length;
 const live=o.filter(x=>x.live&&['Live Link Received','Published','Indexed','Indexing Pending','Not Indexed'].includes(x.status)).length;
 const od=o.filter(x=>x.deadline&&x.deadline<t&&!['Live Link Received','Published','Indexed','Cancelled','Rejected'].includes(x.status)).length;
 const mo={};o.forEach(x=>{const m=(x.date||'').slice(0,7)||'n/a';mo[m]=(mo[m]||0)+num(x.price)});const mx=Math.max(1,...Object.values(mo));
 v.innerHTML=`<h3 style="margin-top:0">Guest posting</h3><div class="grid">${stat('Vendors',db.vendors.length)+stat('Orders',o.length)+stat('Articles submitted',submitted)+stat('Under review',review)+stat('Published articles',published)+stat('Live backlinks',live)+stat('Pending backlinks',cnt(b,'status','Pending'))+stat('Indexed',cnt(b,'status','Indexed'))+stat('Not indexed',cnt(b,'status','Not Indexed'))+stat('Overdue orders',od)+stat('Cancelled orders',cnt(o,'status','Cancelled'))}</div>
 <h3>Client outreach</h3><div class="grid">${stat('Prospects',c.length)+stat('Contacted',c.filter(x=>x.status!=='New Prospect').length)+stat('Replied',cnt(c,'status','Replied'))+stat('Interested',cnt(c,'status','Interested'))+stat('Follow-ups due',c.filter(x=>x.next&&x.next<=t&&!['Converted','Lost','Not Interested'].includes(x.status)).length)+stat('Converted',cnt(c,'status','Converted'))}</div>
 <h3>Team</h3><div class="grid">${stat('Members',db.team.length)+stat('Emails sent today',sum(db.team,'sent'))+stat('Follow-ups today',sum(db.team,'fups'))+stat('Websites researched',sum(db.team,'sites'))}</div>
 <h3>Finance</h3><div class="grid">${stat('Revenue','$'+rev)+stat('Vendor expenses','$'+exp)+stat('Pending payments','$'+pend)+stat('Profit','$'+(rev-exp))+stat('Client payments received (USD)','$'+sum(db.finance.filter(x=>x.kind==='Client payment'&&x.status==='Paid'&&x.currency==='USD'),'amount'))+stat('Vendor payments pending (USD)','$'+sum(db.finance.filter(x=>x.kind==='Vendor payment'&&x.status!=='Paid'&&x.currency==='USD'),'amount'))}</div>
 <h3>Monthly revenue</h3><div class="card">${Object.keys(mo).length?'<div class="bars">'+Object.entries(mo).sort().map(([m,x])=>`<div><i style="height:${x/mx*100}px"></i>${m}<br>$${x}</div>`).join('')+'</div>':'<div class="empty">Add orders with prices to see revenue by month.</div>'}</div>`}
function table(v,tl){tablePage=1;const m=M[cur],cols=m.cols||m.f.slice(0,6).map(f=>f[0]),fo=m.flt&&m.f.find(f=>f[0]===m.flt);
 tl.innerHTML=`<input placeholder="Search…" value="${esc(q)}" oninput="q=this.value;rows()">${fo?`<select onchange="fl=this.value;rows()"><option value="">All ${m.flt}</option>${fo[3].map(o=>`<option ${fl===o?'selected':''}>${o}</option>`).join('')}</select>`:''}<button onclick="csv()">Export CSV</button><label style="display:inline"><input type="file" accept=".csv" hidden onchange="imp(this)"><button type="button" onclick="this.previousElementSibling.click()">Import CSV</button></label><button class="p" onclick="edit()">Add</button>`;
 v.innerHTML='<div class="tw" id="tb"></div>';rows()}
function rows(){const m=M[cur],cols=m.cols||m.f.slice(0,6).map(f=>f[0]);let a=db[cur].map((r,i)=>({...r,_i:i}));
 if(q)a=a.filter(r=>JSON.stringify(r).toLowerCase().includes(q.toLowerCase()));if(fl)a=a.filter(r=>r[m.flt]===fl);
 if(sortK)a.sort((x,y)=>String(x[sortK]||'').localeCompare(String(y[sortK]||''),0,{numeric:true}));
 const lab=k=>k==='vendor'?'Vendor':(m.f.find(f=>f[0]===k)?.[1]||k),tg=(k,x)=>['status','pay','priority','stage'].includes(k)&&x?`<span class="tag ${/Reject|Cancel|Not |Lost|Unpaid|High|Overdue/.test(x)?'r':/Pending|Check|Partial|Medium|To Do/.test(x)?'y':''}">${esc(x)}</span>`:esc(x);
 const pageSize=25,totalPages=Math.max(1,Math.ceil(a.length/pageSize));tablePage=Math.min(tablePage,totalPages);const start=(tablePage-1)*pageSize;const page=a.slice(start,start+pageSize);
 $('#tb').innerHTML=a.length?`<table><tr>${cols.map(k=>`<th onclick="sortK='${k}';tablePage=1;rows()">${lab(k)}</th>`).join('')}<th></th></tr>${page.map(r=>`<tr>${cols.map(k=>`<td>${tg(k,r[k])}</td>`).join('')}<td>${cur==='vendors'||cur==='clients'?`<button onclick="prof(${r._i})">Profile</button> `:''}<button onclick="edit(${r._i})">Edit</button> <button class="d" onclick="del(${r._i})">Delete</button></td></tr>`).join('')}</table><div style="padding:10px;text-align:right">Page ${tablePage} of ${totalPages} <button onclick="tablePage=Math.max(1,tablePage-1);rows()" ${tablePage===1?'disabled':''}>Previous</button> <button onclick="tablePage=Math.min(${totalPages},tablePage+1);rows()" ${tablePage===totalPages?'disabled':''}>Next</button></div>`:`<div class="empty">No ${m.t.toLowerCase()} yet. Use Add to create the first one.</div>`}
function edit(i){const m=M[cur],r=i==null?{}:db[cur][i],d=$('#dlg');
 d.innerHTML=`<form method="dialog" id="fm"><h3 style="margin-top:0">${i==null?'Add':'Edit'} · ${m.t}</h3>${m.f.map(([k,l,t,o])=>`<label>${l}</label>`+(t==='select'?`<select name="${k}">${(k==='vendor_id'?[['','Unassigned'],...db.vendors.map(x=>[x.id,x.name])]:k==='client_id'?[['','Match by client name'],...db.clients.map(x=>[x.id,x.name])]:k==='member_id'?[['','Match by member name'],...db.team.map(x=>[x.id,x.name])]:o.map(x=>[x,x])).map(([value,label])=>`<option value="${esc(value)}" ${String(r[k]||'')===String(value)?'selected':''}>${esc(label)}</option>`).join('')}</select>`:t==='textarea'?`<textarea name="${k}" rows="3">${esc(r[k])}</textarea>`:`<input name="${k}" type="${t||'text'}" value="${esc(r[k])}">`)).join('')}<div style="margin-top:14px;display:flex;gap:8px;justify-content:flex-end"><button type="button" onclick="dlg.close()">Cancel</button><button class="p">Save</button></div></form>`;
 d.showModal();$('#fm').onsubmit=e=>{const o=Object.fromEntries(new FormData(e.target));
  if(cur==='orders'){const c=db.clients.find(x=>x.id===o.client_id);if(c)o.client=c.name}
  if(cur==='orders'){const v=db.vendors.find(x=>x.id===o.vendor_id);if(v)o.vendor=v.name}
  if(cur==='tasks'){const m=db.team.find(x=>x.id===o.member_id);if(m)o.member=m.name}
  if(i==null){if(cur==='websites'&&o.domain&&db.websites.some((w,j)=>j!==i&&(w.domain||'').replace(/^https?:\/\//i,'').replace(/^www\./i,'').replace(/\/$/,'').toLowerCase()===o.domain.replace(/^https?:\/\//i,'').replace(/^www\./i,'').replace(/\/$/,'').toLowerCase())){toast('That domain is already in the website database');return e.preventDefault()}if(cur==='backlinks'&&o.url&&db.backlinks.some(b=>b.url.toLowerCase()===o.url.toLowerCase())){toast('That published URL is already tracked');return e.preventDefault()}if(['vendors','orders','clients','websites','backlinks','comms','team','tasks'].includes(cur))o.id=newId();db[cur].push(o);toast('Saved')}else{db[cur][i]={...r,...o};toast('Updated')}
  if(cur==='orders'&&['Live Link Received','Published'].includes(o.status)&&!o.delivered)(i==null?db[cur][db[cur].length-1]:db[cur][i]).delivered=today();
  if(cur==='orders'){const x=i==null?db[cur][db[cur].length-1]:db[cur][i];if(i==null||r.status!==o.status)(x.hist=x.hist||[]).push(today()+' – '+o.status);if(['Live Link Received','Published'].includes(o.status)&&x.live&&!db.backlinks.some(b=>b.url===x.live)){db.backlinks.push({id:newId(),url:x.live,target:x.target,anchor:x.anchor,vendor:x.vendor,vendor_id:x.vendor_id,client:x.client,client_id:x.client_id,site:x.site,order_id:x.id,pub:today(),status:'Pending',link_status:'Live'});toast('Live link added to Backlink Tracker')}}
  save();render()}}
function del(i){if(confirm('Delete this record? This cannot be undone.')){db[cur].splice(i,1);save();render();toast('Deleted')}}
function csv(){const m=M[cur],h=m.f.map(f=>f[0]);dl(cur+'.csv',[h.join(',')].concat(db[cur].map(r=>h.map(k=>'"'+String(r[k]??'').replace(/"/g,'""')+'"').join(','))).join('\n'))}
function dl(n,t){const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([t]));a.download=n;a.click()}
function parse(t){const R=[];let r=[],c='',q=0;for(let i=0;i<t.length;i++){const ch=t[i];if(q){if(ch=='"'&&t[i+1]=='"'){c+='"';i++}else if(ch=='"')q=0;else c+=ch}else if(ch=='"')q=1;else if(ch==','){r.push(c);c=''}else if(ch=='\n'){r.push(c);R.push(r);r=[];c=''}else if(ch!='\r')c+=ch}if(c||r.length){r.push(c);R.push(r)}return R}
function imp(el){const f=el.files[0];if(!f)return;f.text().then(t=>{const R=parse(t),h=R.shift().map(x=>x.trim().toLowerCase()),m=M[cur];
 const map=h.map(x=>(m.f.find(f=>f[0]===x||f[1].toLowerCase()===x)||[])[0]);let n=0,sk=0;const key=m.f[0][0];
 R.forEach(r=>{const o={};map.forEach((k,j)=>{if(k)o[k]=r[j]});if(!o[key])return;if(db[cur].some(x=>String(x[key]).toLowerCase()===o[key].toLowerCase()))sk++;else{if(['vendors','orders','clients','websites','backlinks','comms','team','tasks'].includes(cur))o.id=newId();db[cur].push(o);n++}});
 save();render();toast(`Imported ${n}, skipped ${sk} duplicates`)})}
async function notif(v){
 const a=alerts();
 let persisted=[];
 if(api){try{const r=await fetch('/api/notifications',{headers:{Authorization:'Bearer '+tok}});if(r.ok)persisted=await r.json();else toast('Could not load notifications')}catch(e){toast('Could not load notifications')}}
 const items=persisted.map(x=>`<button type="button" class="card notification-card ${x.is_read?'':'unread'}" data-notification-id="${esc(x.id)}" data-notification-link="${esc(x.link||'')}"><b>${esc(x.title)}</b><br><small class="notification-message">${esc(x.message)}</small><br><small>${esc(x.created_at||'')}</small></button>`).join('');
 const local=a.map(x=>`<div style="padding:10px 0;border-bottom:1px solid var(--line);cursor:pointer" onclick="go('${x[1]}')">${esc(x[0])}</div>`).join('');
 const help='<section class="card" style="margin-bottom:12px"><b>Device notifications</b><p id="pushStatus" class="notification-help" role="status">Checking this browser…</p><p class="notification-help">System alerts require HTTPS (localhost is allowed for development). On iPhone or iPad, install this site as an app before enabling web push.</p><p id="pushActionStatus" class="notification-help" role="status"></p><button id="enablePushButton" class="p" onclick="enablePush()">Enable this device</button> <button onclick="testPush()">Send a test notification</button></section>';
 v.innerHTML=help+(items||'')+(local?'<div class="card">'+local+'</div>':'')+(items||local?'':'<div class="empty">Nothing needs attention right now.</div>');
 v.querySelectorAll('[data-notification-id]').forEach(item=>item.addEventListener('click',()=>notifRead(item.dataset.notificationId,item.dataset.notificationLink)));
 refreshPushStatus();
}
async function notifRead(id,link){if(api){const r=await fetch('/api/notifications/'+encodeURIComponent(id)+'/read',{method:'POST',headers:{Authorization:'Bearer '+tok}});if(!r.ok){toast('Could not mark notification as read');return}}if(link)openNotificationLink(link);else go('notifications')}
function openNotificationLink(link){const target=new URL(link,location.origin);if(target.origin!==location.origin)return;const route=target.pathname.replace(/^\/+|\/+$/g,'')||target.searchParams.get('view')||'dashboard';const view=route==='inbox'?'inbox':route;if(navViews.includes(view)||view==='notifications'){history.replaceState(null,'','/?view='+encodeURIComponent(view));go(view)}else location.assign(target.pathname+target.search+target.hash)}
async function financePage(v,tl){
 tl.innerHTML='<button class="p" onclick="paymentDialog()">Add payment</button>';
 let payments=[];
 if(api){try{const r=await fetch('/api/payments',{headers:{Authorization:'Bearer '+tok}});if(r.ok)payments=await r.json()}catch(e){}}
 if(!payments.length){payments=db.finance||[]}
 v.innerHTML=payments.length?`<div class="tw"><table><tr><th>Kind</th><th>Party</th><th>Amount</th><th>Currency</th><th>Date</th><th>Status</th><th></th></tr>${payments.map(p=>`<tr><td>${esc(p.kind)}</td><td>${esc(p.party)}</td><td>${esc(p.amount)}</td><td>${esc(p.currency)}</td><td>${esc(p.payment_date||p.date||'')}</td><td>${esc(p.status)}</td><td><button onclick="paymentEdit('${esc(p.id||'')}')">Edit</button></td></tr>`).join('')}</table></div>`:'<div class="empty">No payments recorded yet.</div>';
}
function paymentDialog(row){
 const d=$('#dlg');
 d.innerHTML=`<form id="paymentForm"><h3>${row?'Edit':'Add'} payment</h3><label>Kind</label><select name="kind"><option ${row?.kind==='Client payment'?'selected':''}>Client payment</option><option ${row?.kind==='Vendor payment'?'selected':''}>Vendor payment</option></select><label>Party</label><input name="party" required value="${esc(row?.party||'')}"><label>Amount</label><input name="amount" type="number" min="0" step="0.01" required value="${esc(row?.amount||'')}"><label>Currency</label><select name="currency">${['USD','PKR','SAR','AED'].map(x=>`<option ${row?.currency===x?'selected':''}>${x}</option>`).join('')}</select><label>Payment date</label><input name="payment_date" type="date" value="${esc(row?.payment_date||row?.date||'')}"><label>Status</label><select name="status">${['Unpaid','Partially Paid','Paid','Overdue','Refunded'].map(x=>`<option ${row?.status===x?'selected':''}>${x}</option>`).join('')}</select><label>Method</label><input name="method" value="${esc(row?.method||'')}"><label>Invoice number</label><input name="invoice_number" value="${esc(row?.invoice_number||row?.invoice||'')}"><label>Notes</label><textarea name="notes">${esc(row?.notes||'')}</textarea><div style="text-align:right"><button type="button" onclick="dlg.close()">Cancel</button> <button class="p">Save</button></div></form>`;
 d.showModal();
 $('#paymentForm').onsubmit=async e=>{
  e.preventDefault();
  const body=Object.fromEntries(new FormData(e.target));
  const method=row?'PUT':'POST';
  const url=row?'/api/payments/'+encodeURIComponent(row.id):'/api/payments';
  const r=await fetch(url,{method,headers:{'Content-Type':'application/json',Authorization:'Bearer '+tok},body:JSON.stringify(body)});
  if(r.ok){dlg.close();toast('Payment saved');render()}else{const x=await r.json();toast(typeof x.detail==='string'?x.detail:'Could not save payment')}
 };
}
async function paymentEdit(id){
 if(!id)return toast('This browser-only payment needs to be migrated to the server');
 const r=await fetch('/api/payments',{headers:{Authorization:'Bearer '+tok}});
 if(r.ok){const rows=await r.json();paymentDialog(rows.find(p=>p.id===id))}
}
async function downloadReport(format){
 const extension=format==='xlsx'?'xlsx':'csv';
 const r=await fetch('/api/reports/export.'+extension,{headers:{Authorization:'Bearer '+tok}});
 if(!r.ok){toast('Could not export report');return}
 const blob=await r.blob();
 const url=URL.createObjectURL(blob);
 const a=document.createElement('a');
 a.href=url;
 a.download='gbob-report.'+extension;
 document.body.appendChild(a);
 a.click();
 a.remove();
 URL.revokeObjectURL(url);
}
async function reports(v,tl){
 tl.innerHTML='<button onclick="downloadReport(\'csv\')">Export CSV</button><button onclick="downloadReport(\'xlsx\')">Export Excel</button>';
 let summary=null;
 if(api){try{const r=await fetch('/api/reports/summary',{headers:{Authorization:'Bearer '+tok}});if(r.ok)summary=await r.json()}catch(e){}}
 if(summary){
  v.innerHTML='<h3 style="margin-top:0">Business summary</h3><div class="grid">'+stat('Orders',summary.orders)+stat('Revenue','$'+summary.revenue)+stat('Pending payments','$'+summary.pending_payments)+stat('Vendor expenses','$'+summary.vendor_expenses)+stat('Profit','$'+summary.profit)+'</div>';
  return;
 }
 const vs=db.vendors.map(x=>{const o=db.orders.filter(y=>y.vendor===x.name);return[x.name,o.length,o.filter(y=>['Live Link Received','Published','Indexed'].includes(y.status)).length,sum(o,'cost')]});
 const ts=db.team.map(x=>[x.name,x.target||0,x.sent||0,x.fups||0]);
 const tb=(h,r)=>r.length?`<div class="tw"><table><tr>${h.map(x=>`<th>${x}</th>`).join('')}</tr>${r.map(a=>'<tr>'+a.map(c=>`<td>${esc(c)}</td>`).join('')+'</tr>').join('')}</table></div>`:'<div class="empty">No data yet.</div>';
 v.innerHTML='<h3 style="margin-top:0">Vendor performance</h3>'+tb(['Vendor','Orders','Delivered','Cost $'],vs)+'<h3>Team performance</h3>'+tb(['Member','Target','Sent','Follow-ups'],ts)}
function rep(){dl('report.csv','Vendor,Orders,Delivered,Cost\n'+db.vendors.map(x=>{const o=db.orders.filter(y=>y.vendor===x.name);return[x.name,o.length,o.filter(y=>['Live Link Received','Published','Indexed'].includes(y.status)).length,sum(o,'cost')].join(',')}).join('\n'))}
async function inbox(v){
 inboxThreadCount=0;
 if(!api){v.innerHTML='<div class="card">Gmail sync is available only when the FastAPI server is running.</div>';return}
 let status;
 try{const r=await fetch('/api/gmail/status',{headers:{Authorization:'Bearer '+tok}});if(r.status===401){clearStoredToken();tok=null;return askLogin().then(()=>render())}status=await r.json()}catch(e){v.innerHTML='<div class="card">Could not load Gmail status.</div>';return}
 if(!status.configured){v.innerHTML='<div class="card"><b>Google OAuth is not configured.</b><p>Add GOOGLE_OAUTH_CLIENT_ID and GOOGLE_OAUTH_CLIENT_SECRET to <code>.env</code>, restart the server, and add the callback URL in Google Cloud.</p></div>';return}
 const accounts=status.accounts;
 v.innerHTML=`<section class="card mail-toolbar"><div class="mail-toolbar-top"><div><div class="mail-account-email">${accounts.length?esc(accounts[0].email):'No Gmail account connected'}</div><div id="mailStatus" class="mail-account-status">${accounts.length?esc(accounts[0].status)+(accounts[0].last_synced_at?' · last synced '+new Date(accounts[0].last_synced_at).toLocaleString():''):'Connect an account to read your mail'}</div></div><button class="p" onclick="location.href='/api/gmail/oauth/start?token='+encodeURIComponent(tok)">${accounts.length?'Add account':'Connect Gmail'}</button></div>${accounts.length?'<div class="mail-searchline"><input id="mailSearch" type="search" placeholder="Search sender, subject, or message"><span id="mailCount" class="mail-account-status"></span></div><div class="mail-controls"><label for="mailCategory" style="margin:0">Sender</label><select id="mailCategory"><option value="all">All senders</option><option value="client">Clients</option><option value="vendor">Vendors</option><option value="other">Other senders</option></select><label for="mailDateRange" style="margin:0">Date</label><select id="mailDateRange"><option value="all">Any time</option><option value="today">Today</option><option value="yesterday">Yesterday</option><option value="7">Last 7 days</option><option value="30">Last 30 days</option><option value="month">This month</option><option value="lastmonth">Last month</option><option value="custom">Custom range</option></select><span id="mailCustomDates" class="mail-custom-dates" hidden><input id="mailDateFrom" type="date" aria-label="Start date"><input id="mailDateTo" type="date" aria-label="End date"></span><button id="syncMailButton" type="button" onclick="syncInboxNow()">Sync now</button></div>':''}</section><div id="gmailThreads">${accounts.length?'<div class="card">Loading saved messages…</div>':''}</div>`;
 if(!accounts.length)return;
 const active=accounts[0],box=$('#gmailThreads');
 let threads=[];
 try{
  const cached=await fetch('/api/gmail/threads',{headers:{Authorization:'Bearer '+tok}});
  if(!cached.ok)throw new Error('Could not load saved Gmail messages.');
  threads=await cached.json();
  inboxThreadCount=threads.length;
 }catch(error){box.innerHTML=`<div class="card">${esc(error.message||'Could not load saved Gmail messages.')}</div>`;return}
 let category='all',dateRange='all';
 const fmtDate=value=>{const date=new Date(value);return Number.isNaN(date.getTime())?'':date.toLocaleString([],{month:'short',day:'numeric',hour:'numeric',minute:'2-digit'})};
 const dateKey=value=>{const date=new Date(value);if(Number.isNaN(date.getTime()))return '';return `${date.getFullYear()}-${String(date.getMonth()+1).padStart(2,'0')}-${String(date.getDate()).padStart(2,'0')}`};
 const matchesDateRange=value=>{
  if(dateRange==='all')return true;
  const date=new Date(value),key=dateKey(value);
  if(!key)return false;
  const now=new Date(),todayKey=dateKey(now);
  if(dateRange==='today')return key===todayKey;
  if(dateRange==='yesterday'){now.setDate(now.getDate()-1);return key===dateKey(now)}
  if(dateRange==='7'||dateRange==='30'){
   const dayNumber=Date.UTC(date.getFullYear(),date.getMonth(),date.getDate());
   const todayNumber=Date.UTC(new Date().getFullYear(),new Date().getMonth(),new Date().getDate());
   const daysAgo=Math.round((todayNumber-dayNumber)/86400000);
   return daysAgo>=0&&daysAgo<(dateRange==='7'?7:30);
  }
  if(dateRange==='month')return key.slice(0,7)===todayKey.slice(0,7);
  if(dateRange==='lastmonth'){const lastMonth=new Date(now.getFullYear(),now.getMonth()-1,1);return date.getFullYear()===lastMonth.getFullYear()&&date.getMonth()===lastMonth.getMonth()}
  if(dateRange==='custom'){
   const from=$('#mailDateFrom').value,to=$('#mailDateTo').value;
   return (!from||key>=from)&&(!to||key<=to);
  }
  return true;
 };
 const dayLabel=value=>{
  const date=new Date(value);if(Number.isNaN(date.getTime()))return 'Date unknown';
  const dateKey=date.toLocaleDateString(),todayKey=new Date().toLocaleDateString();
  const yesterday=new Date();yesterday.setDate(yesterday.getDate()-1);
  return dateKey===todayKey?'Today':dateKey===yesterday.toLocaleDateString()?'Yesterday':date.toLocaleDateString([],{weekday:'long',month:'long',day:'numeric',year:date.getFullYear()===new Date().getFullYear()?undefined:'numeric'});
 };
 const renderThreadRow=t=>{
  const sender=t.sender||'Unknown sender',recipients=(t.recipients||[]).join(', ')||'—',accountEmail=t.account_email||active.email||'—',direction=t.direction||'Email';
  return `<button type="button" class="mail-row ${t.unread?'unread':''}" onclick="gmailThread('${esc(t.id)}','${esc(active.id)}')" aria-label="Open ${esc(direction.toLowerCase())} email from ${esc(sender)} to ${esc(recipients)}"><span class="mail-sender" title="From: ${esc(sender)}"><span class="mail-field-label">From:</span> ${esc(sender)}<span class="mail-party ${t.party_type==='vendor'?'vendor':''}">${t.party_type==='client'?'Client':t.party_type==='vendor'?'Vendor':'Other'}</span></span><span class="mail-main"><span class="mail-subject">${esc(t.subject||'(No subject)')}</span><span class="mail-routing"><span class="tag">${esc(direction)}</span><span><b>To:</b> ${esc(recipients)}</span><span><b>Account:</b> ${esc(accountEmail)}</span></span><span class="mail-preview">${esc(t.preview||'No message preview')}</span></span><span class="mail-meta">${esc(fmtDate(t.last_message_at))}<span class="mail-count">${esc(t.message_count)} ${t.message_count===1?'message':'messages'}</span></span></button>`
 };
 const renderThreads=()=>{
  const query=$('#mailSearch').value.trim().toLowerCase();
  const filtered=threads.filter(t=>(category==='all'||t.party_type===category)&&matchesDateRange(t.last_message_at)&&[t.sender,t.subject,t.preview,t.party_name].some(value=>(value||'').toLowerCase().includes(query)));
  $('#mailCount').textContent=`${filtered.length} of ${threads.length} conversations`;
  box.className='mail-list';
  if(!filtered.length){box.innerHTML=threads.length?'<div class="empty">No emails match these filters. Try another date range, sender category, or search.</div>':'<div class="empty">No saved emails yet. Syncing Gmail now…</div>';return}
  const groups=new Map();
  filtered.forEach(t=>{const key=dayLabel(t.last_message_at);if(!groups.has(key))groups.set(key,[]);groups.get(key).push(t)});
  box.innerHTML=Array.from(groups,([day,group])=>`<div class="mail-day-heading">${esc(day)}</div>${group.map(renderThreadRow).join('')}`).join('');
 };
 $('#mailSearch').addEventListener('input',renderThreads);
 $('#mailCategory').addEventListener('change',event=>{category=event.target.value;renderThreads()});
 $('#mailDateRange').addEventListener('change',event=>{dateRange=event.target.value;$('#mailCustomDates').hidden=dateRange!=='custom';renderThreads()});
 $('#mailDateFrom').addEventListener('input',renderThreads);
 $('#mailDateTo').addEventListener('input',renderThreads);
 const loadSyncedThreads=async()=>{
  const response=await fetch('/api/gmail/threads',{headers:{Authorization:'Bearer '+tok}});
  if(!response.ok)throw new Error('Could not refresh the Gmail conversation list.');
  threads=await response.json();inboxThreadCount=threads.length;renderThreads();
 };
 inboxAccountId=active.id;
 refreshInboxThreads=loadSyncedThreads;
 renderThreads();
 syncInboxNow();
}
async function syncInboxNow(accountId,afterSync){
 const activeId=accountId||inboxAccountId;
 if(!activeId){toast('No Gmail account selected');return}
 const button=$('#syncMailButton'),status=$('#mailStatus');
 if(button)button.disabled=true;
 if(status)status.textContent='Checking Gmail for new messages…';
 try{
  const response=await fetch('/api/gmail/accounts/'+encodeURIComponent(activeId)+'/sync',{method:'POST',headers:{Authorization:'Bearer '+tok}});
  if(!response.ok){
   let detail;
   try{detail=JSON.parse(await response.text())}
   catch(error){throw new Error(`Gmail sync failed (HTTP ${response.status}; server returned a non-JSON response).`)}
   throw new Error(typeof detail.detail==='string'?detail.detail:`Gmail sync failed (HTTP ${response.status}).`);
  }
  const refresh=afterSync||refreshInboxThreads;
  if(refresh)await refresh();
  if(status)status.textContent='Inbox synced just now';
 }catch(error){
  if(status)status.textContent='Could not sync Gmail: '+(error.message||'unknown error')+' Existing saved emails are still available.';
  const refresh=afterSync||refreshInboxThreads;
  if(refresh){try{await refresh()}catch(refreshError){if(status)status.textContent=refreshError.message||'Could not refresh saved emails.'}}
  if(!inboxThreadCount&&$('#gmailThreads'))$('#gmailThreads').innerHTML=`<div class="empty">No saved emails yet. ${esc(error.message||'Gmail sync failed.')} Use Sync now after fixing the connection.</div>`;
 }finally{if(button)button.disabled=false}
}
function mailBodyHtml(body){
 const rendered=[];
 const link=(url,label)=>{
  try{
   const parsed=new URL(url);
   if(parsed.protocol!=='http:'&&parsed.protocol!=='https:')return esc(url);
   return `<a href="${esc(parsed.href)}" target="_blank" rel="noopener noreferrer">${esc(label)}</a>`;
  }catch(error){return esc(url)}
 };
 for(const line of body.split(/\r?\n/)){
  const urlOnly=line.trim().match(/^<?(https?:\/\/[^<>\s]+)>?$/i);
  if(urlOnly){
   let previous=rendered.length-1;
   while(previous>=0&&!rendered[previous].text.trim())previous--;
   const label=previous>=0&&rendered[previous].plain&&rendered[previous].text.trim().length<=90?rendered[previous].text.trim():'Open link';
   if(label!=='Open link')rendered[previous].html=link(urlOnly[1],label);
   else rendered.push({text:'',html:link(urlOnly[1],label)});
   rendered.push({text:'',html:''});
   continue;
  }
  const urlPattern=/<((?:https?):\/\/[^<>\s]+)>|((?:https?):\/\/[^\s<>]+)/gi;
  let cursor=0,html='';
  line.replace(urlPattern,(match,bracketed,plain,offset)=>{
   html+=esc(line.slice(cursor,offset))+link(bracketed||plain,'Open link');
   cursor=offset+match.length;
   return match;
  });
  html+=esc(line.slice(cursor));
  rendered.push({text:line,html:html,plain:html===esc(line)});
 }
 return rendered.map(line=>line.html).join('\n').replace(/\n{3,}/g,'\n\n');
}
async function gmailThread(threadId,accountId){
 const r=await fetch('/api/gmail/threads/'+encodeURIComponent(threadId)+'/messages',{headers:{Authorization:'Bearer '+tok}});
 if(!r.ok){toast('Could not load thread');return}
 const messages=await r.json();
 const d=$('#dlg');d.className='mail-reader';d.style.width='min(920px,96vw)';
 const fmtDate=value=>{const date=new Date(value);return Number.isNaN(date.getTime())?esc(value||''):esc(date.toLocaleString())};
 const accountEmail=messages[0]?.account_email||'Connected Gmail account';
 const readerMessages=messages.map(m=>{
  const labels=m.labels||[],sent=labels.includes('Sent')||labels.includes('SENT'),received=labels.includes('Incoming')||labels.includes('INBOX');
  const mailbox=m.account_email||accountEmail,recipients=(m.recipients||[]).join(', ')||'—',cc=(m.cc_recipients||[]).join(', ')||'—';
  return `<article class="mail-message"><div class="mail-message-head"><div class="mail-message-sender"><span class="mail-field-label">From:</span> ${esc(m.sender||'Unknown sender')}</div><time class="mail-message-date">${fmtDate(m.sent_at)}</time></div><div class="mail-message-direction">${sent?'Sent from':received?'Received by':'Mailbox'} ${esc(mailbox)}</div><div class="mail-message-routing"><div><b>To:</b> ${esc(recipients)}</div><div><b>Cc:</b> ${esc(cc)}</div></div><div class="mail-body">${mailBodyHtml(m.body_text||'No plain-text body available.')}</div></article>`
 }).join('');
 d.innerHTML=`<button type="button" class="mail-reader-close" onclick="dlg.close()">Close</button><div class="mail-reader-head"><h2 class="mail-reader-title">${esc(messages[0]?.subject||'Gmail thread')}</h2><div class="mail-reader-subtitle">${messages.length} ${messages.length===1?'message':'messages'} in this conversation</div><div class="mail-reader-account">Connected Gmail account: ${esc(accountEmail)}</div></div>${readerMessages}<form id="replyForm" class="mail-reply"><label>Reply to ${esc(messages[messages.length-1]?.sender||'sender')}</label><textarea name="text" rows="5" required placeholder="Write your reply…"></textarea><div style="margin-top:10px;text-align:right"><button type="submit" class="p">Send reply</button></div></form>`;
 d.showModal();
 $('#replyForm').onsubmit=async e=>{e.preventDefault();const text=new FormData(e.target).get('text');const sr=await fetch('/api/gmail/accounts/'+encodeURIComponent(accountId)+'/send',{method:'POST',headers:{'Content-Type':'application/json',Authorization:'Bearer '+tok},body:JSON.stringify({to:messages[messages.length-1]?.sender||'',subject:'Re: '+(messages[0]?.subject||''),text,thread_id:threadId})});if(sr.ok){toast('Reply sent');dlg.close()}else toast('Could not send reply')};
}
async function campaigns(v,tl){
 tl.innerHTML='<button class="p" onclick="campaignDialog()">New campaign</button>';
 let campaigns=[];
 if(api){try{const r=await fetch('/api/campaigns',{headers:{Authorization:'Bearer '+tok}});if(r.ok)campaigns=await r.json()}catch(e){}}
 v.innerHTML=campaigns.length?'<div class="tw"><table><tr><th>Name</th><th>Status</th><th>Sending</th><th></th></tr>'+campaigns.map(c=>`<tr><td>${esc(c.name)}</td><td>${esc(c.status)}</td><td>${c.sending_enabled?'Enabled':'Approval required'}</td><td><button onclick="sendCampaign('${c.id}')">Approve & send</button></td></tr>`).join('')+'</table></div>':'<div class="empty">No campaigns yet. Create a campaign with selected clients and an approved sending rule.</div>';
}
function campaignDialog(){
 const d=$('#dlg');
 d.innerHTML='<form id="campaignForm"><h3>New outreach campaign</h3><label>Name</label><input name="name" required><label>Gmail account</label><select name="account" id="campaignAccount"><option value="">Loading accounts...</option></select><label>Subject template</label><input name="subject" value="Business inquiry for {{name}}"><label>Body template</label><textarea name="body" rows="6" required>Hello {{name}},</textarea><label><input type="checkbox" name="enabled"> Sending approved</label><div style="margin-top:12px;text-align:right"><button type="button" onclick="dlg.close()">Cancel</button> <button class="p">Create</button></div></form>';
 d.showModal();
 fetch('/api/gmail/status',{headers:{Authorization:'Bearer '+tok}}).then(async r=>{
  if(!r.ok)return;
  const status=await r.json();
  $('#campaignAccount').innerHTML=(status.accounts||[]).length?
   status.accounts.map(a=>`<option value="${esc(a.id)}">${esc(a.email)}</option>`).join(''):
   '<option value="">Connect a Gmail account first</option>';
 }).catch(()=>{$('#campaignAccount').innerHTML='<option value="">Could not load Gmail accounts</option>'});
 $('#campaignForm').onsubmit=async e=>{e.preventDefault();const f=new FormData(e.target);const selected=db.clients.filter(c=>c.email).map(c=>c.id).filter(Boolean);const r=await fetch('/api/campaigns',{method:'POST',headers:{'Content-Type':'application/json',Authorization:'Bearer '+tok},body:JSON.stringify({name:f.get('name'),account_id:f.get('account')||null,subject_template:f.get('subject'),body_template:f.get('body'),sending_enabled:f.get('enabled')==='on',status:f.get('enabled')==='on'?'Approved':'Draft',client_ids:selected})});if(r.ok){dlg.close();render();toast('Campaign created')}else{const err=await r.json();toast(typeof err.detail==='string'?err.detail:'Could not create campaign')}};
}
async function sendCampaign(id){const r=await fetch('/api/campaigns/'+encodeURIComponent(id)+'/send',{method:'POST',headers:{Authorization:'Bearer '+tok}});if(r.ok){const d=await r.json();toast('Sent '+d.sent+' emails');render()}else{const e=await r.json();toast(typeof e.detail==='string'?e.detail:'Could not send campaign')}}
async function sheets(v,tl){
 tl.innerHTML='';
 let status={configured:false,connected:false};
 if(api){try{const r=await fetch('/api/sheets/status',{headers:{Authorization:'Bearer '+tok}});if(r.ok)status=await r.json()}catch(e){}}
 if(!status.configured){v.innerHTML='<div class="card"><b>Google Sheets OAuth is not configured.</b><p>Add GOOGLE_OAUTH_CLIENT_ID and GOOGLE_OAUTH_CLIENT_SECRET to <code>.env</code>, then restart the server.</p></div>';return}
 v.innerHTML=`<div class="card"><b>Google Sheets</b><p>${status.connected?'Connected: '+esc(status.account_email)+(status.spreadsheet_id?' · spreadsheet selected':' · select a spreadsheet'): 'No Google account connected.'}</p>${status.connected?'':`<button class="p" onclick="location.href='/api/sheets/oauth/start?token='+encodeURIComponent(tok)">Connect Google account</button>`}<div id="sheetControls" style="margin-top:12px"></div></div>`;
 if(!status.connected)return;
 try{
  const r=await fetch('/api/sheets/spreadsheets',{headers:{Authorization:'Bearer '+tok}});
  if(!r.ok)return;
  const d=await r.json();
  $('#sheetControls').innerHTML=`<label>Spreadsheet</label><select id="sheetId">${d.spreadsheets.map(s=>`<option value="${esc(s.id)}" ${status.spreadsheet_id===s.id?'selected':''}>${esc(s.name)}</option>`).join('')}</select><label>Worksheet</label><input id="sheetName" value="${esc(status.worksheet_name||'Sheet1')}"><button onclick="selectSheet()">Select</button><br><br><label>Collection</label><select id="sheetCollection"><option>vendors</option><option>clients</option><option>websites</option></select> <button onclick="sheetImport()">Import</button> <button onclick="sheetExport()">Export</button>`;
 }catch(e){}
}
async function selectSheet(){const r=await fetch('/api/sheets/select',{method:'POST',headers:{'Content-Type':'application/json',Authorization:'Bearer '+tok},body:JSON.stringify({spreadsheet_id:$('#sheetId').value,worksheet_name:$('#sheetName').value})});if(r.ok){toast('Sheet selected');render()}else{const e=await r.json();toast(typeof e.detail==='string'?e.detail:'Could not select sheet')}}
async function sheetImport(){const r=await fetch('/api/sheets/import',{method:'POST',headers:{'Content-Type':'application/json',Authorization:'Bearer '+tok},body:JSON.stringify({collection:$('#sheetCollection').value})});if(r.ok){const d=await r.json();toast('Imported '+d.imported+' rows')}else{const e=await r.json();toast(typeof e.detail==='string'?e.detail:'Import failed')}}
async function sheetExport(){const r=await fetch('/api/sheets/export',{method:'POST',headers:{'Content-Type':'application/json',Authorization:'Bearer '+tok},body:JSON.stringify({collection:$('#sheetCollection').value})});if(r.ok){const d=await r.json();toast('Exported '+d.exported+' rows')}else{const e=await r.json();toast(typeof e.detail==='string'?e.detail:'Export failed')}}
async function settings(v){
 v.innerHTML='<div class="card"><p>Loading settings...</p></div>';
 let status=null,settingsData={};
 if(api){
  try{const r=await fetch('/api/integrations/status',{headers:{Authorization:'Bearer '+tok}});if(r.ok)status=await r.json()}catch(e){}
  try{const r=await fetch('/api/settings',{headers:{Authorization:'Bearer '+tok}});if(r.ok)settingsData=await r.json()}catch(e){}
 }
 const badge=ok=>`<span class="tag ${ok?'':'r'}">${ok?'Configured':'Needs setup'}</span>`;
 const sections=status?`
 <h3>External integrations</h3>
 <div class="card"><b>Google OAuth</b> ${badge(status.google.configured)}<p>Configure Gmail and Google Sheets credentials in <code>.env</code>. Add both callback URLs in Google Cloud.</p></div>
 <div class="card"><b>Gmail Pub/Sub</b> ${badge(status.gmail_pubsub.configured)}<p>Set the topic and push secret in <code>.env</code> after configuring the Pub/Sub topic.</p></div>
 <div class="card"><b>AI reply classification</b> ${badge(status.openai.configured)}<p>${esc(status.openai.provider||'ai')} · ${esc(status.openai.model)}</p></div>
 <div class="card"><b>Browser push</b> ${badge(status.browser_push.configured)}<p>VAPID public and private keys plus a contact email are required. Production delivery requires HTTPS; iPhone and iPad generally require the installed PWA.</p></div>
 <div class="card"><b>Production HTTPS</b> ${badge(status.production_https.configured)}<p>Domain: ${esc(status.production_https.domain)}</p></div>`:'';
 v.innerHTML=`<h3 style="margin-top:0">Business profile</h3><form id="settingsForm" class="card"><label>Business name</label><input name="business_name" value="${esc(settingsData.business_name||'')}"><label>Business email</label><input name="business_email" type="email" value="${esc(settingsData.business_email||'')}"><label>Business phone</label><input name="business_phone" value="${esc(settingsData.business_phone||'')}"><label>Business address</label><textarea name="business_address" rows="3">${esc(settingsData.business_address||'')}</textarea><label>Default currency</label><select name="default_currency">${['USD','PKR','SAR','AED'].map(x=>`<option ${settingsData.default_currency===x?'selected':''}>${x}</option>`).join('')}</select><label><input type="checkbox" name="in_app" ${settingsData.notification_preferences?.in_app?'checked':''}> In-app notifications</label><label><input type="checkbox" name="browser_push" ${settingsData.notification_preferences?.browser_push?'checked':''}> Browser push</label><p class="notification-help">Email notifications are not configured yet.</p><div style="margin-top:12px;text-align:right"><button class="p">Save settings</button></div></form>
 <div class="card"><p>Data is stored in the database and backed up separately from browser storage. Back it up regularly.</p><button onclick="dl('gbob-backup.json',JSON.stringify(db))">Download browser backup</button> <label style="display:inline"><input type="file" accept=".json" hidden onchange="rest(this)"><button type="button" onclick="this.previousElementSibling.click()">Restore browser backup</button></label> <button onclick="enablePush()">Enable browser push</button> ${account.role==='admin'?'<button onclick="teamAccountDialog()">Create team account</button> <button onclick="vendorAccountDialog()">Create vendor account</button>':''}<button onclick="loadActivity()">View audit log</button><button class="d" onclick="if(confirm('Delete ALL data?')){db={};Object.keys(M).forEach(k=>db[k]=[]);save();render()}">Erase all data</button></div>${sections}<div id="auditLog"></div>`;
 $('#settingsForm').onsubmit=async e=>{
  e.preventDefault();
  const f=new FormData(e.target);
  const body={business_name:f.get('business_name'),business_email:f.get('business_email'),business_phone:f.get('business_phone'),business_address:f.get('business_address'),default_currency:f.get('default_currency'),notification_preferences:{in_app:f.get('in_app')==='on',browser_push:f.get('browser_push')==='on'}};
  const r=await fetch('/api/settings',{method:'PUT',headers:{'Content-Type':'application/json',Authorization:'Bearer '+tok},body:JSON.stringify(body)});
  toast(r.ok?'Settings saved':'Could not save settings');
 };
}
async function loadActivity(){
 const r=await fetch('/api/activity',{headers:{Authorization:'Bearer '+tok}});
 if(!r.ok){toast('Could not load audit log');return}
 const rows=await r.json();
 $('#auditLog').innerHTML='<h3>Audit log</h3>'+ (rows.length?'<div class="tw"><table><tr><th>Time</th><th>Action</th><th>Entity</th></tr>'+rows.map(x=>`<tr><td>${esc(x.created_at)}</td><td>${esc(x.action)}</td><td>${esc(x.entity_type||'-')}${x.entity_id?' · '+esc(x.entity_id):''}</td></tr>`).join('')+'</table></div>':'<div class="empty">No audit records yet.</div>');
}
function teamAccountDialog(){
 const d=$('#dlg');
 d.innerHTML=`<form id="teamAccountForm"><h3>Create team account</h3><label>Team member</label><select name="team_member_id" required><option value="">Select team member</option>${db.team.map(m=>`<option value="${esc(m.id)}">${esc(m.name)}</option>`).join('')}</select><label>Username</label><input name="username" required><label>Password</label><input name="password" type="password" minlength="10" required><label>Permissions</label>${['dashboard','vendors','orders','backlinks','websites','clients','outreach','inbox','sheets','team','tasks','comms','finance','reports','notifications'].map(p=>`<label><input type="checkbox" name="permissions" value="${p}"> ${esc(p)}</label>`).join('')}<div style="text-align:right"><button type="button" onclick="dlg.close()">Cancel</button> <button class="p">Create account</button></div></form>`;
 d.showModal();
 $('#teamAccountForm').onsubmit=async e=>{
  e.preventDefault();
  const f=new FormData(e.target);
  const body={team_member_id:f.get('team_member_id'),username:f.get('username'),password:f.get('password'),permissions:f.getAll('permissions')};
  const r=await fetch('/api/admin/team-accounts',{method:'POST',headers:{'Content-Type':'application/json',Authorization:'Bearer '+tok},body:JSON.stringify(body)});
  if(r.ok){dlg.close();toast('Team account created')}else{const x=await r.json();toast(typeof x.detail==='string'?x.detail:'Could not create team account')}
 };
}
function vendorAccountDialog(){
 const d=$('#dlg');
 d.innerHTML=`<form id="vendorAccountForm"><h3>Create vendor account</h3><label>Vendor</label><select name="vendor_id" required><option value="">Select vendor</option>${db.vendors.map(v=>`<option value="${esc(v.id)}">${esc(v.name)}</option>`).join('')}</select><label>Username</label><input name="username" required><label>Password</label><input name="password" type="password" minlength="10" required><div style="text-align:right"><button type="button" onclick="dlg.close()">Cancel</button> <button class="p">Create account</button></div></form>`;
 d.showModal();
 $('#vendorAccountForm').onsubmit=async e=>{
  e.preventDefault();
  const body=Object.fromEntries(new FormData(e.target));
  const r=await fetch('/api/admin/vendor-accounts',{method:'POST',headers:{'Content-Type':'application/json',Authorization:'Bearer '+tok},body:JSON.stringify(body)});
  if(r.ok){dlg.close();toast('Vendor account created')}else{const x=await r.json();toast(typeof x.detail==='string'?x.detail:'Could not create vendor account')}
 };
}
async function enablePush(){
 if(!window.isSecureContext){toast('Browser notifications require HTTPS or localhost');return}
 if(!('serviceWorker' in navigator)||!('PushManager' in window)||!('Notification' in window)){toast('Browser push is not supported on this device');return}
 try{
  const keyResponse=await fetch('/api/push/vapid-public-key',{headers:{Authorization:'Bearer '+tok}});
  if(!keyResponse.ok){const e=await keyResponse.json();toast(typeof e.detail==='string'?e.detail:'Push is not configured');return}
  const {publicKey}=await keyResponse.json();
  const permission=Notification.permission==='granted'?'granted':await Notification.requestPermission();
  if(permission!=='granted'){toast('Notification permission was not granted');return}
  const registration=await navigator.serviceWorker.ready;
  let subscription=await registration.pushManager.getSubscription();
  if(!subscription)subscription=await registration.pushManager.subscribe({userVisibleOnly:true,applicationServerKey:urlBase64ToUint8Array(publicKey)});
  const r=await fetch('/api/push/subscriptions',{method:'POST',headers:{'Content-Type':'application/json',Authorization:'Bearer '+tok},body:JSON.stringify(subscription.toJSON())});
  if(r.ok){const status=$('#pushActionStatus');if(status)status.textContent='This browser is registered for push notifications.';await refreshPushStatus();toast('Browser push enabled on this device')}else{const e=await r.json();const message=typeof e.detail==='string'?e.detail:'Could not register browser push';const status=$('#pushActionStatus');if(status)status.textContent=message;toast(message)}
 }catch(error){const message=error.message||'Could not enable browser push';const status=$('#pushActionStatus');if(status)status.textContent=message;toast(message)}
}
async function refreshPushStatus(){
 const status=$('#pushStatus'),button=$('#enablePushButton');
 if(!status||!button)return;
 button.disabled=false;
 if(!('serviceWorker' in navigator)||!('PushManager' in window)||!('Notification' in window)){
  status.textContent='Browser push is not supported on this device.';
  button.disabled=true;
  return;
 }
 if(Notification.permission==='denied'){
  status.textContent='Notifications are blocked for this site in Chrome. Allow them in site settings, then reload this page.';
  button.textContent='Allow notifications in Chrome';
  button.disabled=true;
  return;
 }
 if(Notification.permission!=='granted'){
  status.textContent='Notifications are not enabled for this browser yet.';
  button.textContent='Enable this device';
  return;
 }
 try{
  const registration=await navigator.serviceWorker.getRegistration();
  const subscription=registration?await registration.pushManager.getSubscription():null;
  if(!subscription){
   status.textContent='Chrome allows notifications, but this browser is not subscribed yet.';
   button.textContent='Finish enabling this device';
   return;
  }
  const response=await fetch('/api/push/subscriptions/status',{method:'POST',headers:{'Content-Type':'application/json',Authorization:'Bearer '+tok},body:JSON.stringify({endpoint:subscription.endpoint})});
  const data=await response.json();
  if(!response.ok)throw new Error(typeof data.detail==='string'?data.detail:'Could not check push registration');
  if(data.subscribed){
   status.textContent='Push is enabled for this account on this browser.';
   button.textContent='Enabled on this device';
   button.disabled=true;
  }else{
   status.textContent='This browser has a push subscription, but it is not linked to this account yet.';
   button.textContent='Finish setup on this device';
  }
 }catch(error){
  status.textContent='Could not check push status: '+(error.message||'Unknown error');
 }
}
function urlBase64ToUint8Array(value){const padding='='.repeat((4-value.length%4)%4);const base64=(value+padding).replace(/-/g,'+').replace(/_/g,'/');return Uint8Array.from(atob(base64),character=>character.charCodeAt(0))}
async function testPush(){const status=$('#pushActionStatus');try{const r=await fetch('/api/push/test',{method:'POST',headers:{Authorization:'Bearer '+tok}});const data=await r.json();if(!r.ok){const message=typeof data.detail==='string'?data.detail:'Test notification failed';if(status)status.textContent=message;toast(message);return}const message=data.sent?`Test notification sent to ${data.sent} device(s)`:'No devices are registered yet. Enable this device first.';if(status)status.textContent=message;toast(message)}catch(error){const message=error.message||'Test notification failed';if(status)status.textContent=message;toast(message)}}
let lastS='';
async function vendorPortal(v,tl){
 tl.innerHTML='';
 const r=await fetch('/api/vendor/orders',{headers:{Authorization:'Bearer '+tok}});
 if(!r.ok){v.innerHTML='<div class="card">Could not load your assigned orders.</div>';return}
 const orders=await r.json();
 v.innerHTML=orders.length?'<div class="tw"><table><tr><th>Client</th><th>Website</th><th>Deadline</th><th>Status</th><th>Payment</th><th></th></tr>'+orders.map(o=>`<tr><td>${esc(o.client_name)}</td><td>${esc(o.site)}</td><td>${esc(o.deadline||'')}</td><td>${esc(o.status)}</td><td>${esc(o.payment_status)}</td><td><button onclick="vendorSubmit('${esc(o.id)}')">Submit delivery</button></td></tr>`).join('')+'</table></div>':'<div class="empty">No orders are assigned to you yet.</div>';
}
async function renderVendorPortal(){
 $('#title').textContent='Vendor portal';
 drawNav();
 $('#tools').innerHTML='';
 await vendorPortal($('#view'),$('#tools'));
}
function vendorSubmit(orderId){
 const d=$('#dlg');
 d.innerHTML='<form id="vendorSubmitForm"><h3>Submit order delivery</h3><label>Article document URL</label><input name="article_document" type="url"><label>Published live URL</label><input name="live_url" type="url"><p>Leave the live URL empty to submit an article for review.</p><div style="text-align:right"><button type="button" onclick="dlg.close()">Cancel</button> <button class="p">Submit</button></div></form>';
 d.showModal();
 $('#vendorSubmitForm').onsubmit=async e=>{
  e.preventDefault();
  const f=new FormData(e.target);
  const r=await fetch('/api/vendor/orders/'+encodeURIComponent(orderId)+'/submit',{method:'POST',headers:{'Content-Type':'application/json',Authorization:'Bearer '+tok},body:JSON.stringify({article_document:f.get('article_document'),live_url:f.get('live_url')})});
  if(r.ok){dlg.close();toast('Delivery submitted');await renderVendorPortal()}else{const x=await r.json();toast(typeof x.detail==='string'?x.detail:'Submission failed')}
 };
}
function theme(){const t=document.documentElement,d=t.dataset.theme==='dark'||(!t.dataset.theme&&matchMedia('(prefers-color-scheme:dark)').matches);t.dataset.theme=d?'light':'dark'}
function gsearch(s){lastS=s;if(!s.trim()){render();return}$('#title').textContent='Search results';$('#tools').innerHTML='';const lo=s.toLowerCase();
 const out=Object.keys(M).map(k=>{const a=db[k].filter(r=>JSON.stringify(r).toLowerCase().includes(lo));return a.length?`<h3>${M[k].t} (${a.length})</h3><div class="card">${a.slice(0,8).map(r=>`<div style="padding:6px 0;cursor:pointer" onclick="cur='${k}';q=lastS;$('#gs').value='';render()">${esc(r[M[k].f[0][0]]||r[M[k].f[1][0]])} <span style="color:var(--mut)">${esc(r[M[k].f[2][0]]||'')}</span></div>`).join('')}</div>`:''}).join('');
 $('#view').innerHTML=out||'<div class="empty">No records match. Try a name, domain or email.</div>'}
function prof(i){const r=db[cur][i],v=cur==='vendors',o=db.orders.filter(x=>x[v?'vendor':'client']===r.name),p=db.finance.filter(x=>x.party===r.name),c=db.comms.filter(x=>x.party===r.name),n=s=>o.filter(x=>s.includes(x.status)).length,dd=o.filter(x=>x.delivered&&x.date).map(x=>(new Date(x.delivered)-new Date(x.date))/864e5),tot=sum(o,v?'cost':'price'),paid=sum(p.filter(x=>x.status==='Paid'&&x.currency==='USD'),'amount'),d=$('#dlg');
 d.style.width='min(780px,96vw)';
 d.innerHTML=`<h3 style="margin-top:0">${esc(r.name)} <small style="color:var(--mut)">${esc(r.company||r.email||'')}</small></h3><div class="grid">${stat('Orders',o.length)+stat('Delivered',n(['Live Link Received','Published','Indexing Pending','Indexed','Not Indexed']))+stat('Pending',n(['Order Placed','Article Preparation','Article Submitted','Under Review']))+stat('Cancelled',n(['Cancelled','Rejected']))+stat('Indexed',n(['Indexed']))+stat('Not indexed',n(['Not Indexed']))+stat('Avg delivery (days)',dd.length?(dd.reduce((a,b)=>a+b,0)/dd.length).toFixed(1):'–')+stat(v?'Total cost':'Revenue','$'+tot)+stat('Paid (USD)','$'+paid)+stat('Outstanding','$'+Math.max(0,tot-paid))}</div><h3>Order history</h3>${o.length?'<div class="tw"><table><tr><th>Site</th><th>Status</th><th>Price</th><th>Status log</th></tr>'+o.map(x=>`<tr><td>${esc(x.site)}</td><td>${esc(x.status)}</td><td>$${num(x.price)}</td><td>${esc((x.hist||[]).join('; '))}</td></tr>`).join('')+'</table></div>':'<div class="empty">No orders for this name yet. Orders match on the exact name.</div>'}<h3>Communication timeline</h3>${c.length?c.sort((a,b)=>(b.date||'').localeCompare(a.date||'')).map(x=>`<div class="card" style="margin-bottom:6px"><b>${esc(x.channel)}</b> · ${esc(x.date)}<br>${esc(x.note)}</div>`).join(''):'<div class="empty">No notes yet. Add one in Communications.</div>'}<div style="text-align:right;margin-top:12px"><button onclick="dlg.close()">Close</button></div>`;d.showModal()}
function rest(el){el.files[0].text().then(t=>{if(confirm('Replace all current data with this backup?')){db=JSON.parse(t);save();render();toast('Restored')}})}
function showAuthForm(dialog,resolve,signup){
 dialog.innerHTML=signup?'<form id="authForm"><h3 style="margin-top:0">Create your private workspace</h3><p>Sign up to keep your business data and Google connections private to your account.</p><label>Username</label><input name="u" autocomplete="username" minlength="3" maxlength="80" pattern="[A-Za-z0-9_.\\-]+" required><label>Password (at least 10 characters)</label><input name="p" type="password" autocomplete="new-password" minlength="10" maxlength="72" required><label>Confirm password</label><input name="confirm" type="password" autocomplete="new-password" minlength="10" maxlength="72" required><p id="le" style="color:var(--bad)" role="alert"></p><button class="p">Create account</button><button type="button" id="authSwitch">Back to sign in</button></form>':'<form id="authForm"><h3 style="margin-top:0">Sign in</h3><label>Username</label><input name="u" autocomplete="username" required><label>Password</label><input name="p" type="password" autocomplete="current-password" required><p id="le" style="color:var(--bad)" role="alert"></p><button class="p">Sign in</button><button type="button" id="authSwitch">Create an account</button></form>';
 $('#authSwitch').onclick=()=>showAuthForm(dialog,resolve,!signup);
 $('#authForm').onsubmit=async event=>{
  event.preventDefault();
  const form=new FormData(event.target),password=form.get('p');
  if(signup&&password!==form.get('confirm')){$('#le').textContent='Passwords do not match.';return}
  try{
   const response=await fetch(signup?'/api/register':'/api/login',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({username:form.get('u'),password})});
   const result=await response.json();
   if(response.ok){tok=result.token;localStorage.setItem('tok',tok);sessionStorage.removeItem('tok');dialog.close();resolve()}
   else $('#le').textContent=typeof result.detail==='string'?result.detail:(response.status===429?'Too many attempts. Try again later.':'Could not create account or sign in.');
  }catch(error){$('#le').textContent=error.message||'Could not reach the server.'}
 };
}
function askLogin(){return new Promise(resolve=>{const dialog=$('#dlg');dialog.style.width='';showAuthForm(dialog,resolve,false);dialog.addEventListener('cancel',event=>event.preventDefault());dialog.showModal()})}
async function boot(){try{const h=await fetch('/api/health');if(!h.ok)throw 0;api=true}catch(e){render();return}
 if(!tok)await askLogin();
 if(api){try{const ar=await fetch('/api/account',{headers:{Authorization:'Bearer '+tok}});if(ar.ok){account=await ar.json();if(account.role==='vendor'){NAV=[['vendor','Vendor portal']];cur='vendor'}else if(account.role==='team'){NAV=NAV.filter(x=>{const id=Array.isArray(x)?x[0]:x;return account.permissions.includes(id)})}}}catch(e){}}
 if(account.role==='vendor'){startNotificationEvents();renderVendorPortal();return}
 const r=await fetch('/api/state',{headers:{Authorization:'Bearer '+tok}});if(r.status===401){clearStoredToken();tok=null;return boot()}
 const s=await r.json();if(s&&Object.keys(s).length){db=s;Object.keys(M).forEach(k=>db[k]=db[k]||[])}else save();render();startNotificationEvents();}
function startNotificationEvents(){
 if(!api||!tok)return;
 const events=new EventSource('/api/events?token='+encodeURIComponent(tok));
 events.addEventListener('notifications',event=>{
  let payload={};
  try{payload=JSON.parse(event.data)}catch(e){}
  const previousUnread=serverUnread;
  serverUnread=Number(payload.unread)||0;
  if(notificationEventsReady&&serverUnread>previousUnread&&payload.notification)toast(payload.notification.message?`${payload.notification.title||'New notification'}\n${payload.notification.message}`:payload.notification.title||'New notification',4500);
  notificationEventsReady=true;
  drawNav();
  if(cur==='notifications')notif($('#view'));
 });
}
if('serviceWorker' in navigator){navigator.serviceWorker.register('/sw.js').catch(()=>toast('Could not register service worker'))}
boot();
