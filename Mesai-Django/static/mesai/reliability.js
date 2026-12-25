 'use strict';
function decorateReliabilityUI(){}

function showDebtHistory(id){
 const people=state.users.filter(u=>Object.hasOwn(state.debtHistory||{},u.id));
 id=people.some(u=>u.id===id)?id:people[0]?.id;
 const rows=state.debtHistory?.[id]||[], selected=people.find(u=>u.id===id);
 const amount=kind=>Math.max(0,rows.filter(r=>r.kind===kind).reduce((n,r)=>n+r.minutes,0));
 modal(`<h2>Ceza ve telafi geçmişi</h2>${manager()?`<label>Çalışan<select id="debt-person">${people.map(u=>`<option value="${esc(u.id)}" ${u.id===id?'selected':''}>${esc(u.name)}</option>`).join('')}</select></label>`:`<p>${esc(selected?.name||'')}</p>`}<div class="debt-summary"><span>Kalan ceza: <strong>${penaltyDuration(amount('penalty'))}</strong></span><span>Kalan telafi: <strong>${penaltyDuration(amount('makeup'))}</strong></span></div><p class="hint">Borç, çalışma tamamlanıp yönetici onayladığında azalır. Programa eklemek borcu silmez.</p><div class="debt-history">${rows.length?rows.map(r=>`<article><div><strong>${r.kind==='makeup'?'Telafi':'Ceza'} · ${r.minutes>0?'+':''}${penaltyDuration(Math.abs(r.minutes))} ${r.minutes<=0?'düşüldü':'eklendi'}</strong><small>${r.at?stamp(r.at):'Eski kayıt · tarih belirtilmemiş'}</small></div><p>${esc(r.detail)}</p><small>Onaylayan: ${esc(r.approvedBy)}</small></article>`).join(''):'<p>Henüz ceza veya telafi hareketi yok.</p>'}</div>`);
}
document.addEventListener('click',e=>{if(e.target.closest('[data-debt-history]'))showDebtHistory(state.me.id)});
document.addEventListener('change',e=>{if(e.target.id==='debt-person')showDebtHistory(e.target.value)});
