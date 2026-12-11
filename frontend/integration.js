/* Afghanistan Smart Jobs: shared API integration for search, text, voice and video chat. */
(() => {
  const $ = (id) => document.getElementById(id);
  const esc = (v) => String(v ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const storedBase = localStorage.getItem('afsj_api_base') || '';
  const apiBase = () => ( $('api-base')?.value || storedBase || (location.protocol.startsWith('http') ? location.origin : '')).replace(/\/$/, '');
  const token = () => $('api-admin-token')?.value || sessionStorage.getItem('afsj_admin_token') || '';
  const apiUrl = (path) => `${apiBase()}${path}`;
  let remoteReady = false;

  function status(message, good=false) {
    const el=$('api-status'); if(!el) return;
    el.textContent=message; el.style.color=good?'#047857':'#b45309';
  }
  async function request(path, options={}) {
    if(!apiBase()) throw new Error('آدرس بک‌اند تنظیم نشده است.');
    const headers={...(options.headers||{})};
    if(options.body) headers['Content-Type']='application/json';
    if(options.admin) headers.Authorization=`Bearer ${token()}`;
    const res=await fetch(apiUrl(path),{...options,headers});
    const data=await res.json().catch(()=>({detail:'پاسخ سرور قابل خواندن نیست.'}));
    if(!res.ok) throw new Error(data.detail || `HTTP ${res.status}`);
    return data;
  }
  function normalizeJob(j) {
    return {...j, id:j.id, title:j.title||'عنوان نامشخص', org:j.org||j.organization||'سازمان نامشخص',
      province:j.province||'مشخص نشده', category:j.category||'Other',
      req:j.req||[j.education,j.experience].filter(Boolean).join('؛ ')||'در منبع مشخص نشده',
      deadline:j.deadline||'', applyEmail:j.applyEmail||j.apply_email||'',
      applyUrl:j.apply_url||j.applyUrl||'', sourceUrl:j.sourceUrl||j.source_url||'',
      sourceName:j.source_name||j.sourceName||'منبع خارجی', desc:j.description||j.desc||'',
      isExternal:true,isOpen:j.isOpen!==false&&j.status!=='closed'};
  }

  window.renderJobs = function() {
    const list=$('jobs-list'); if(!list) return;
    const kw=($('search-kw')?.value||'').trim().toLowerCase();
    const prov=$('filter-prov')?.value||'', cat=$('filter-cat')?.value||'';
    const filtered=(window.jobs || jobs || []).filter(j=>{
      const text=[j.title,j.org,j.organization,j.province,j.category,j.req,j.education,j.experience,j.desc,j.description].join(' ').toLowerCase();
      return (!kw||text.includes(kw))&&(!prov||j.province===prov)&&(!cat||j.category===cat);
    }).sort((a,b)=>(a.deadline||'9999').localeCompare(b.deadline||'9999'));
    const open=filtered.filter(j=>j.isOpen!==false).length;
    if($('job-counter')) $('job-counter').textContent=`${open} بست باز در ${filtered.length} نتیجه`;
    if(!filtered.length){list.innerHTML='<div class="card" style="text-align:center;color:#64748b">بستی با این مشخصات در بانک اطلاعاتی فعلی پیدا نشد. اتصال منابع را بررسی یا همگام‌سازی کنید.</div>';return;}
    list.innerHTML=filtered.map(j=>{
      const deadline=j.deadline?esc(j.deadline):'در منبع مشخص نشده';
      const email=j.applyEmail?`<span>ایمیل درخواست: <strong dir="ltr">${esc(j.applyEmail)}</strong></span>`:'';
      const apply=j.isOpen===false?'':(j.applyEmail?`<a class="btn btn-primary btn-sm" href="mailto:${esc(j.applyEmail)}?subject=${encodeURIComponent('Application for '+j.title)}">آماده‌سازی ایمیل درخواست</a>`:j.applyUrl?`<a class="btn btn-primary btn-sm" href="${esc(j.applyUrl)}" target="_blank" rel="noopener">فرم رسمی درخواست</a>`:'<span class="badge badge-orange">روش درخواست در منبع مشخص نشده</span>');
      return `<article class="card job-card ${j.isOpen===false?'is-closed':'is-new'}">
        <div class="job-head"><div><div class="job-title">${esc(j.title)}</div><div style="font-size:.88rem;font-weight:650;color:#475569">${esc(j.org)}</div></div><span class="badge ${j.isOpen===false?'badge-red':'badge-green'}">${j.isOpen===false?'بسته / منقضی':'آگهی منبع خارجی'}</span></div>
        <div class="job-meta"><span>ولایت: <strong>${esc(j.province||'مشخص نشده')}</strong></span><span>بخش: <strong>${esc(j.category||'مشخص نشده')}</strong></span><span>تاریخ ختم: <strong>${deadline}</strong></span>${email}${j.salary?`<span>معاش: ${esc(j.salary)}</span>`:''}</div>
        <div style="background:#f8fafc;border-radius:10px;padding:10px;font-size:.84rem;line-height:1.8"><strong>تحصیلات:</strong> ${esc(j.education||'در منبع مشخص نشده')}<br><strong>تجربه:</strong> ${esc(j.experience||'در منبع مشخص نشده')}</div>
        ${j.desc?`<p style="font-size:.86rem;color:#334155;line-height:1.8">${esc(j.desc).slice(0,1100)}</p>`:''}
        <div class="job-actions">${apply}${j.sourceUrl?`<a href="${esc(j.sourceUrl)}" target="_blank" rel="noopener" class="btn btn-outline btn-sm">مشاهده آگهی اصلی (${esc(j.sourceName)})</a>`:''}</div>
      </article>`;
    }).join('');
  };

  window.saveApiSettings = function() {
    const base=($('api-base')?.value||'').trim().replace(/\/$/,'');
    const t=($('api-admin-token')?.value||'').trim();
    if(base) localStorage.setItem('afsj_api_base',base); else localStorage.removeItem('afsj_api_base');
    if(t) sessionStorage.setItem('afsj_admin_token',t);
    status('تنظیمات در همین مرورگر ذخیره شد. حالا اتصال را آزمایش کنید.');
  };

  window.testApiConnection = async function() {
    try { const h=await request('/api/health'); status(`اتصال برقرار است؛ ${h.jobs} بست در بانک اطلاعاتی؛ هوش مصنوعی: ${h.ai_configured?'فعال':'کلید API تنظیم نشده'}.`,true); }
    catch(e){status(`اتصال برقرار نشد: ${e.message}`);}
  };

  window.loadJobsFromAPI = async function(showStatus=false) {
    try {
      const data=await request('/api/jobs?limit=500');
      if(data.jobs?.length){
        jobs=data.jobs.map(normalizeJob);
        localStorage.setItem('af_smart_jobs_v2',JSON.stringify(jobs));
        remoteReady=true; window.renderJobs(); updateAdminStats?.();
        if(showStatus) status(`${data.count} بست از بانک اطلاعاتی مرکزی دریافت شد.`,true);
      } else if(showStatus) status('اتصال برقرار است، اما هنوز بست وارد بانک اطلاعاتی نشده است.');
      return data;
    } catch(e) { if(showStatus) status(`دریافت بست‌ها ناکام شد: ${e.message}`); return null; }
  };

  window.syncExternalJobs = async function() {
    if(!token()){status('برای همگام‌سازی، رمز مدیر را وارد کنید.');return;}
    status('در حال دریافت آگهی‌ها از ACBAR؛ لطفاً صفحه را نبندید…');
    try {
      const data=await request('/api/admin/sync/acbar?max_pages=3&max_details=60',{method:'POST',admin:true});
      await loadJobsFromAPI(false);
      status(`همگام‌سازی تمام شد: ${data.fetched} بررسی، ${data.inserted} جدید، ${data.updated} به‌روزرسانی.`,true);
    } catch(e){status(`همگام‌سازی ناموفق: ${e.message}`);}
  };

  function jobCards(items) {
    if(!items?.length) return '<p>در بانک اطلاعاتی بست منطبق پیدا نشد. می‌توانی عنوان وظیفه، رشته تحصیلی یا ولایت را دقیق‌تر بگویی.</p>';
    return items.map(j=>{
      const x=normalizeJob(j);
      return `<div style="background:#f8fafc;padding:11px;margin-top:9px;border-radius:10px;border-right:3px solid #0f766e">
        <strong>${esc(x.title)}</strong> — ${esc(x.org)}<br>
        <small>ولایت: ${esc(x.province)} | ختم: ${esc(x.deadline||'نامشخص')}</small><br>
        <small><b>تحصیلات:</b> ${esc(x.education||'در منبع مشخص نشده')}<br><b>تجربه:</b> ${esc(x.experience||'در منبع مشخص نشده')}</small><br>
        ${x.applyEmail?`<small>ایمیل: <b dir="ltr">${esc(x.applyEmail)}</b></small><br>`:''}
        ${x.applyUrl?`<a href="${esc(x.applyUrl)}" target="_blank" rel="noopener">فرم درخواست رسمی</a>`:''}
        ${x.sourceUrl?` <a href="${esc(x.sourceUrl)}" target="_blank" rel="noopener">منبع آگهی</a>`:''}
      </div>`;
    }).join('');
  }

  window.sendChat = async function() {
    const input=$('chat-input'); const message=input.value.trim(); if(!message)return;
    addChatMsg(esc(message),'user'); input.value='';
    const wait=document.createElement('div');wait.className='msg msg-ai';wait.textContent='در حال بررسی بست‌ها…';$('chat-box').appendChild(wait);$('chat-box').scrollTop=$('chat-box').scrollHeight;
    let reply='';
    try {
      const cv=typeof collectCVData==='function'?collectCVData():{};
      const profile={role:cv.role||'',province:cv.province||'',education:cv.education||'',languages:cv.languages||'',skills:cv.skills||'',summary:cv.summary||'',experiences:cv.experiences||[]};
      const data=await request('/api/chat',{method:'POST',body:JSON.stringify({message,profile})});
      reply=`${esc(data.reply||'پاسخی دریافت نشد.')} ${data.ai?'':'<br><small>جستجوی بانک اطلاعاتی؛ هوش مصنوعی مولد هنوز فعال نیست.</small>'}${jobCards(data.jobs||[])}`;
    } catch(e) {
      const words=message.toLowerCase().split(/\s+/).filter(x=>x.length>2);
      const local=(jobs||[]).filter(j=>[j.title,j.org,j.province,j.req,j.desc].join(' ').toLowerCase().split(/\s+/).some(w=>words.includes(w))&&j.isOpen!==false).slice(0,8);
      reply=`اتصال به سرور برقرار نشد (${esc(e.message)}). نتایج محلی زیر فقط از اطلاعات ذخیره‌شده در همین مرورگر است؛ این پاسخ هوش مصنوعی زنده نیست.${jobCards(local)}`;
    }
    wait.innerHTML=reply;$('chat-box').scrollTop=$('chat-box').scrollHeight;
    if(typeof speakCallReply==='function') speakCallReply(reply);
  };

  window.addExternalJob = async function() {
    const job={
      title:$('adm-title')?.value.trim(), organization:$('adm-org')?.value.trim(),
      province:$('adm-prov')?.value||'', category:$('adm-cat')?.value||'Other',
      education:$('adm-req')?.value.trim()||'', experience:'', deadline:$('adm-date')?.value||null,
      apply_email:$('adm-email')?.value.trim()||'', source_url:$('adm-url')?.value.trim()||'',
      description:$('adm-desc')?.value.trim()||''
    };
    if(!job.title||!job.organization){alert('عنوان بست و نام سازمان الزامی است.');return;}
    if(token()&&apiBase()){
      try {
        await request('/api/admin/jobs',{method:'POST',admin:true,body:JSON.stringify(job)});
        await loadJobsFromAPI(false); alert('بست در بانک اطلاعاتی مرکزی ثبت شد.');
      } catch(e){alert('ثبت در سرور ناکام شد: '+e.message);return;}
    } else {
      const localJob={id:Date.now(),createdAt:Date.now(),title:job.title,org:job.organization,province:job.province,category:job.category,req:job.education,deadline:job.deadline||'',isExternal:true,applyEmail:job.apply_email,sourceUrl:job.source_url,desc:job.description,isOpen:true};
      jobs.unshift(localJob);localStorage.setItem('af_smart_jobs_v2',JSON.stringify(jobs));window.renderJobs();
      alert('بست فقط در همین مرورگر ثبت شد؛ برای اشتراک میان همه کاربران، API و رمز مدیر را تنظیم کنید.');
    }
    ['adm-title','adm-org','adm-email','adm-url','adm-req','adm-desc'].forEach(id=>{if($(id))$(id).value='';});
  };

  document.addEventListener('DOMContentLoaded',()=>{
    const base=$('api-base'); if(base) base.value=storedBase;
    const tokenInput=$('api-admin-token'); if(tokenInput) tokenInput.value='';
    loadJobsFromAPI(false);
  });
})();
