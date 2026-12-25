'use strict';
function penaltyDuration(m){return m<60?m+' dk':Math.floor(m/60)+' sa.'+(m%60?' '+m%60+' dk':'')}
let notificationReadBusy=false,notificationAccount=null,knownNotificationIds=new Set();
function requiresPenaltyQr(){return !!(state?.penaltyPlanning?.requiresQrScan||state?.attendance?.some(a=>a.userId===state.me.id&&!a.exit&&a.requiresQrScan))}
function attendanceActions(){const open=state.attendance.find(a=>a.userId===state.me.id&&!a.exit);return `<p class="notice">${open?'Girişin kaydedildi: '+stamp(open.enter)+'. Çıkış':'İşe giriş'} için sağ üstteki <strong>QR okut</strong> düğmesini kullan.</p>`}
function checkoutForm(){return '<p class="notice">Çıkış için sağ üstteki QR okut düğmesini kullan.</p>'}




async function markVisibleNotificationsRead(){if(notificationReadBusy||!state)return;const ids=state.notifications.filter(n=>!n.read).map(n=>n.id);if(!ids.length)return;notificationReadBusy=true;try{await api('action',{action:'readNotifications',data:{ids}});if(state)await refresh(true)}catch(err){toast(err.message)}finally{notificationReadBusy=false}}

function decorateDebtDeadlines(){if(!state||manager()||state.me.role!=='employee'||!state.debtPlanningAlerts?.length)return;$('#content').insertAdjacentHTML('afterbegin',`<section class="debt-deadline"><strong>Ceza ve telafi saatlerini programa dağıtmayı unutma</strong>${state.debtPlanningAlerts.map(a=>`<p>${a.kind==='penalty'?'Ceza':'Telafi'}: <b>${penaltyDuration(a.minutes)}</b> henüz planlanmadı. ${a.overdue?'Planlama süren geçti.':'Son 7 gün: '+dayLabel(a.deadline)+' tarihine kadar planla.'}</p>`).join('')}<p class="hint">Normal mesaine ek olarak planlayabilirsin. Bu hatırlatma işlemlerini engellemez.</p><button data-debt-plan="normal">Telafiyi planla</button> <button class="ghost" data-debt-plan="penalty">Cezayı planla</button></section>`)}
document.addEventListener('click',e=>{const b=e.target.closest('[data-debt-plan]');if(!b)return;plannerKind=b.dataset.debtPlan;schoolWeek=monday(today());tab='plan';showShell()});
