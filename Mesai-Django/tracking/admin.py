import copy
import math
from django import forms
from django.contrib import admin, messages
from django.contrib.auth.admin import UserAdmin
from django.contrib.auth.forms import UserChangeForm, UserCreationForm
from django.core.exceptions import ValidationError
from django.db import IntegrityError
from django.shortcuts import redirect
from django.utils import timezone
from . import domain as d
from .repository import locked_state, read_state, save_state, account_data, to_ms
from .models import Account, Team, Shift, Attendance, WorkRequest, Penalty, Case, Photo, Holiday, Notification, AuditEvent, SiteState, Snapshot


def manager_permission(request):
    if not request.user.is_authenticated or not request.user.is_active or request.user.must_change_password:return False
    state=SiteState.objects.filter(pk=1).first()
    return request.user.role=='admin' or request.user.role=='employee' and state and state.representative_id==request.user.pk

admin.site.has_permission=manager_permission
admin.site.site_header='Mesai · Gelişmiş yönetim'
admin.site.site_title='Mesai yönetimi'
admin.site.index_title='Kayıtlar ve ayarlar'
admin.site.site_url='/'

class SafeEdit:
    def changeform_view(self,request,object_id=None,form_url='',extra_context=None):
        try:return super().changeform_view(request,object_id,form_url,extra_context)
        except (d.DomainError,IntegrityError) as exc:
            messages.error(request,str(exc) if isinstance(exc,d.DomainError) else 'Kayıt başka bir işlemle çakıştı. Yenileyip tekrar dene.')
            return redirect(request.path)
    def has_delete_permission(self,request,obj=None):return False

class ReadOnlyAdmin(admin.ModelAdmin):
    def has_add_permission(self,request):return False
    def has_change_permission(self,request,obj=None):return False
    def has_delete_permission(self,request,obj=None):return False
    list_per_page=30

class AccountForm(UserChangeForm):
    overrides=forms.JSONField(label='Kişisel kurallar',required=False,help_text='Örnek: {"weeklyMinutes":450,"changeLimit":2}. Boş nesne genel kuralları kullanır.')
    class Meta:
        model=Account
        fields=['username','password','display_name','role','employment_type','team','is_active','must_change_password','overrides']
    def __init__(self,*args,**kwargs):
        super().__init__(*args,**kwargs)
        if self.instance.pk:
            state=SiteState.objects.filter(pk=1).first()
            if state:self.fields['overrides'].initial=state.data.get('personRules',{}).get(str(self.instance.pk),{})
    def clean_username(self):return self.cleaned_data['username'].lower()
    def clean(self):
        data=super().clean()
        if self.instance.pk and (data.get('role')!='admin' or not data.get('is_active')) and Account.objects.filter(pk=self.instance.pk,role='admin',is_active=True).exists() and not Account.objects.filter(role='admin',is_active=True).exclude(pk=self.instance.pk).exists():raise ValidationError('Son aktif ana yönetici kapatılamaz veya çalışan yapılamaz.')
        overrides=data.get('overrides') or {}
        if not isinstance(overrides,dict):raise ValidationError('Kişisel kurallar nesne olmalı.')
        if self.instance.pk and Account.objects.filter(pk=self.instance.pk).exists():
            with read_state() as(_,s):
                person=d.user(s,str(self.instance.pk));person['kind']=data.get('employment_type',person['kind']);person['role']=data.get('role',person['role'])
                actor=next(u for u in s['users'] if d.is_manager(s,u))
                try:
                    if person['role']=='employee':d.save_person_rules(s,actor,dict(userId=person['id'],overrides=overrides))
                    elif overrides:d.fail('Kişisel çalışma kuralları yalnız çalışan içindir.')
                except d.DomainError as exc:raise ValidationError(str(exc))
        return data

class AccountCreate(UserCreationForm):
    class Meta:
        model=Account
        fields=['username','display_name','role','employment_type','team','is_active']

@admin.register(Account)
class AccountAdmin(SafeEdit,UserAdmin):
    form=AccountForm
    add_form=AccountCreate
    list_display=['username','display_name','role','employment_type','team','is_active']
    list_filter=['role','employment_type','is_active','team']
    search_fields=['username','display_name']
    ordering=['username']
    fieldsets=((None,{'fields':('username','password','display_name')}),('Hesap',{'fields':('role','employment_type','team','is_active','must_change_password')}),('Kişisel kurallar',{'fields':('overrides',)}))
    add_fieldsets=((None,{'fields':('username','display_name','password1','password2','role','employment_type','team','is_active')}),)
    def save_model(self,request,obj,form,change):
        with locked_state() as(site,s):
            actor=d.user(s,str(request.user.pk))
            if (obj.role!='admin' or not obj.is_active) and any(u['id']==str(obj.pk) and u['role']=='admin' and u['active'] for u in s['users']) and not any(u['id']!=str(obj.pk) and u['role']=='admin' and u['active'] for u in s['users']):d.fail('Son aktif ana yönetici değiştirilemez.')
            obj.save()
            # Refresh canonical account values; privilege flags are derived from roles, never editable.
            from .repository import load_state
            s=load_state(site)
            for team in s['teams']:
                if team.get('leadId')==str(obj.pk) and (not obj.is_active or obj.role!='employee' or str(obj.team_id)!=team['id']):team['leadId']=None
            if s['governance'].get('representativeId')==str(obj.pk) and (not obj.is_active or obj.role!='employee'):s['governance']['representativeId']=None
            if change and obj.role=='employee':
                s['personRules'][str(obj.pk)]={}
                d.save_person_rules(s,actor,dict(userId=str(obj.pk),overrides=form.cleaned_data.get('overrides') or {}))
            d.audit(s,actor,'admin.account',dict(id=str(obj.pk),created=not change,fields=[k for k in form.changed_data if 'password' not in k]))
            save_state(site,s)

    def user_change_password(self,request,id,form_url=''):
        response=super().user_change_password(request,id,form_url)
        if request.method=='POST' and response.status_code==302:
            with locked_state() as(site,s):
                d.audit(s,d.user(s,str(request.user.pk)),'admin.password',dict(id=str(id)))
                save_state(site,s)
        return response

class RecordAdmin(SafeEdit,admin.ModelAdmin):
    exclude=['data']
    list_per_page=30
    def canonical(self,obj,s,actor,form):raise NotImplementedError
    def save_model(self,request,obj,form,change):
        with locked_state() as(site,s):
            actor=d.user(s,str(request.user.pk));item=self.canonical(obj,s,actor,form)
            collection=self.collection
            old=next((x for x in s[collection] if x['id']==str(obj.pk)),None)
            if old:old.clear();old.update(item)
            else:s[collection].append(item)
            d.audit(s,actor,'admin.'+collection,dict(id=str(obj.pk),created=not change,fields=[k for k in form.changed_data if 'password' not in k]))
            if item.get('userId'):d.notice(s,item['userId'],'Yönetici kaydını düzenledi',self.model._meta.verbose_name+' · '+item.get('date',''))
            save_state(site,s)
    def existing(self,obj,s):return copy.deepcopy(next((x for x in s[self.collection] if x['id']==str(obj.pk)),{'id':str(obj.pk)}))

@admin.register(Team)
class TeamAdmin(RecordAdmin):
    collection='teams'
    list_display=['name','min_staff','max_staff','lead']
    def canonical(self,obj,s,actor,form):
        if not 0<=obj.min_staff<=obj.max_staff<=100: d.fail('Ekip kişi sınırları 0–100 arasında olmalı.')
        if obj.lead and (obj.lead.role!='employee' or not obj.lead.is_active or obj.lead.team_id!=obj.pk):d.fail('Ekip başı bu ekipteki aktif çalışan olmalı.')
        return self.existing(obj,s)|dict(name=obj.name,min=obj.min_staff,max=obj.max_staff,leadId=str(obj.lead_id) if obj.lead_id else None)

class ShiftForm(forms.ModelForm):
    kind=forms.ChoiceField(choices=[('normal','Normal mesai'),('penalty','Ceza'),('makeup','Telafi')],label='Çalışma türü')
    status=forms.ChoiceField(choices=[('approved','Onaylı'),('cancelled','İptal')],label='Durum')
    start_time=forms.TimeField(label='Başlangıç',widget=forms.TimeInput(attrs={'type':'time'},format='%H:%M'))
    end_time=forms.TimeField(label='Bitiş',widget=forms.TimeInput(attrs={'type':'time'},format='%H:%M'))
    class Meta:
        model=Shift
        fields=['user','team','work_date','kind','status','start_time','end_time']
    def __init__(self,*a,**kw):
        super().__init__(*a,**kw)
        if not self.instance._state.adding:
            self.fields['start_time'].initial=f'{self.instance.start_minute//60:02d}:{self.instance.start_minute%60:02d}'
            self.fields['end_time'].initial=f'{self.instance.end_minute//60:02d}:{self.instance.end_minute%60:02d}'
    def clean(self):
        data=super().clean()
        if data.get('start_time') and data.get('end_time'):
            self.instance.start_minute=data['start_time'].hour*60+data['start_time'].minute
            self.instance.end_minute=data['end_time'].hour*60+data['end_time'].minute
            if self.instance.end_minute<=self.instance.start_minute:raise ValidationError('Bitiş başlangıçtan sonra olmalı.')
        return data

@admin.register(Shift)
class ShiftAdmin(RecordAdmin):
    collection='shifts';form=ShiftForm
    list_display=['user','work_date','kind','start_minute','end_minute','status']
    list_filter=['work_date','kind','status','team'];search_fields=['user__display_name','user__username'];date_hierarchy='work_date'
    def canonical(self,obj,s,actor,form):
        item=self.existing(obj,s)|dict(userId=str(obj.user_id),teamId=str(obj.team_id),date=obj.work_date.isoformat(),start=obj.start_minute,end=obj.end_minute,kind=obj.kind,status=obj.status)
        if any(a['shiftId']==str(obj.pk) for a in s['attendance']):d.fail('Giriş kaydı olan mesaiyi buradan değiştirme; giriş/çıkış düzeltmesini kullan.')
        person=d.user(s,item['userId'])
        if person['teamId']!=item['teamId']:d.fail('Çalışanın ekibiyle mesai ekibi aynı olmalı.')
        if item['status']=='approved':
            d.validate_shift(s,person,item,exclude=str(obj.pk),now=d.day_start(item['date']),minute_precision=item['kind']=='makeup')
            if item['kind']=='makeup':
                free=d.makeup_planning({**s,'shifts':[x for x in s['shifts'] if x['id']!=str(obj.pk)]},person,d.now_ms())['unplanned']
                if item['end']-item['start']>free:d.fail('Telafi borcundan fazla saat yazılamaz.')
                item.setdefault('sourceWeek',d.monday(item['date']))
        return item

@admin.register(Attendance)
class AttendanceAdmin(RecordAdmin):
    collection='attendance'
    fields=['shift','enter_at','exit_at','approved']
    list_display=['user','work_date','enter_at','exit_at','approved'];list_filter=['work_date','approved'];search_fields=['user__display_name'];date_hierarchy='work_date'
    def canonical(self,obj,s,actor,form):
        shift=d.get_record(s,'shifts',str(obj.shift_id))
        if not shift or shift['status']!='approved':d.fail('Onaylı mesai seç.')
        enter=to_ms(obj.enter_at);exit=to_ms(obj.exit_at) if obj.exit_at else None
        if d.date_at(enter)!=shift['date'] or exit is not None and (exit<enter or d.date_at(exit)!=shift['date'] or exit>d.now_ms()) or enter>d.now_ms():d.fail('Giriş/çıkış mesai gününde ve geçmişte olmalı.')
        item=self.existing(obj,s)|dict(userId=shift['userId'],shiftId=shift['id'],date=shift['date'],kind=shift['kind'],enter=enter,exit=exit,approved=obj.approved,lateMinutes=max(0,math.ceil((enter-d.day_start(shift['date'])-shift['start']*60000)/60000)),manualReason='Gelişmiş yönetim paneli düzeltmesi')
        item['shortDelay']=0<item['lateMinutes']<=d.effective_rules(s,d.user(s,shift['userId']))['grace']
        if obj.approved:
            if exit is None:d.fail('Çıkışı olmayan çalışma onaylanamaz.')
            d.credit(item,shift,actor)
        else:item['creditedMinutes']=0
        return item

class PenaltyForm(forms.ModelForm):
    reason=forms.CharField(label='Gerekçe',max_length=2000,widget=forms.Textarea)
    class Meta:model=Penalty;fields=['user','minutes','reason']
    def __init__(self,*a,**kw):
        super().__init__(*a,**kw);self.fields['reason'].initial=self.instance.data.get('reason','')

@admin.register(Penalty)
class PenaltyAdmin(RecordAdmin):
    collection='penalties';form=PenaltyForm
    list_display=['user','minutes','request'];search_fields=['user__display_name'];list_filter=['user']
    def canonical(self,obj,s,actor,form):
        if not obj.minutes or abs(obj.minutes)>60000:d.fail('Ceza veya düzeltme süresi 1–60000 dakika olmalı.')
        item=self.existing(obj,s)
        if item.get('requestId') and d.get_record(s,'requests',item['requestId'])['userId']!=str(obj.user_id):d.fail('Talebe bağlı cezanın çalışanı değiştirilemez.')
        return item|dict(userId=str(obj.user_id),minutes=obj.minutes,reason=form.cleaned_data['reason'],at=item.get('at',d.now_ms()),approvedBy=actor['id'])

class HolidayForm(forms.ModelForm):
    start=forms.IntegerField(label='Başlangıç (dakika)',min_value=0,max_value=1439,initial=525)
    end=forms.IntegerField(label='Bitiş (dakika)',min_value=1,max_value=1440,initial=1035)
    label=forms.CharField(label='Açıklama',max_length=100)
    reduce=forms.BooleanField(label='Haftalık hedeften düş',required=False)
    class Meta:model=Holiday;fields=['work_date','start','end','label','reduce']
    def __init__(self,*a,**kw):
        super().__init__(*a,**kw)
        for key in ['start','end','label','reduce']:
            if key in self.instance.data:self.fields[key].initial=self.instance.data[key]
    def clean(self):
        data=super().clean()
        if data.get('end',0)<=data.get('start',0):raise ValidationError('Tatil bitişi başlangıçtan sonra olmalı.')
        return data

@admin.register(Holiday)
class HolidayAdmin(RecordAdmin):
    collection='holidays';form=HolidayForm;list_display=['work_date'];date_hierarchy='work_date'
    def canonical(self,obj,s,actor,form):return self.existing(obj,s)|dict(date=obj.work_date.isoformat())|{k:form.cleaned_data[k] for k in ['start','end','label','reduce']}

RULE_KEYS=['step','changeLimit','lateLimit','grace','penalty','partPenalty','iskurPenalty','deadlineDay','deadlineTime']
class RuleForm(forms.ModelForm):
    settings=forms.JSONField(label='Ortak çalışma kuralları',help_text='step: seçim adımı; changeLimit: değişiklik hakkı; lateLimit: gecikme hakkı; grace: gecikme sınırı; partPenalty/iskurPenalty: ceza dakikası; deadlineDay/Time: son seçim günü/saati.')
    class Meta:model=SiteState;fields=['settings']
    def __init__(self,*a,**kw):
        super().__init__(*a,**kw);self.fields['settings'].initial={k:self.instance.data.get('rules',{}).get(k) for k in RULE_KEYS}
    def clean_settings(self):
        value=self.cleaned_data['settings']
        if not isinstance(value,dict) or set(value)!=set(RULE_KEYS):raise ValidationError('Listedeki kural anahtarları korunmalı.')
        with read_state() as(_,s):
            actor=next(u for u in s['users'] if d.is_manager(s,u))
            try:d.mutate(s,actor,'rules',s['rules']|value)
            except d.DomainError as exc:raise ValidationError(str(exc))
        return value

@admin.register(SiteState)
class SettingsAdmin(SafeEdit,admin.ModelAdmin):
    form=RuleForm;fields=['revision','settings'];readonly_fields=['revision']
    def has_add_permission(self,request):return False
    def save_model(self,request,obj,form,change):
        with locked_state() as(site,s):
            d.mutate(s,d.user(s,str(request.user.pk)),'rules',s['rules']|form.cleaned_data['settings']);save_state(site,s)

@admin.register(WorkRequest)
class RequestAdmin(ReadOnlyAdmin):
    list_display=['user','kind','status','created_at'];list_filter=['kind','status'];search_fields=['user__display_name'];actions=['approve','reject']
    @admin.action(description='Seçili talepleri onayla',permissions=['view'])
    def approve(self,request,queryset):self.decide(request,queryset,True)
    @admin.action(description='Seçili talepleri reddet',permissions=['view'])
    def reject(self,request,queryset):self.decide(request,queryset,False)
    def decide(self,request,queryset,approve):
        for ident in queryset.values_list('pk',flat=True):
            try:
                with locked_state() as(site,s):d.mutate(s,d.user(s,str(request.user.pk)),'decision',dict(id=str(ident),approve=approve,reduceMinutes=0));save_state(site,s)
            except d.DomainError as exc:self.message_user(request,str(exc),messages.ERROR)

for model in [Case,Photo,Notification,AuditEvent,Snapshot]:admin.site.register(model,ReadOnlyAdmin)

# The advanced login shares the application's bounded login-attempt storage.
from django.contrib.admin.forms import AdminAuthenticationForm
from .models import LoginAttempt
from django.db import transaction
from datetime import timedelta
import hashlib
from django.conf import settings

class ThrottledAdminLogin(AdminAuthenticationForm):
    def clean(self):
        username=str(self.cleaned_data.get('username','')).lower()[:40]
        self.cleaned_data['username']=username
        ip=self.request.META.get('HTTP_X_FORWARDED_FOR','').split(',')[0].strip() if settings.PRODUCTION else self.request.META.get('REMOTE_ADDR','')
        keys=[hashlib.sha256((prefix+value).encode()).hexdigest() for prefix,value in [('user:',username),('ip:',ip)]]
        with transaction.atomic():
            now=timezone.now();LoginAttempt.objects.filter(window_at__lt=now-timedelta(minutes=15)).delete()
            attempts=[]
            for key in sorted(keys):
                LoginAttempt.objects.get_or_create(key=key,defaults={'window_at':now})
                attempts.append(LoginAttempt.objects.select_for_update().get(pk=key))
            if any(a.count>=(8 if a.key==keys[0] else 100) for a in attempts):raise ValidationError('Çok fazla giriş denemesi. 15 dakika sonra yeniden dene.')
            try:
                result=super().clean()
                if self.get_user().must_change_password:raise ValidationError('Önce ana panelden geçici şifreni değiştir.')
            except ValidationError as error:
                for attempt in attempts:attempt.count+=1;attempt.save(update_fields=['count'])
                failure=error
            else:
                LoginAttempt.objects.filter(pk__in=keys).delete();return result
        raise failure
admin.site.login_form=ThrottledAdminLogin

# Friendly names in the advanced index without changing the database schema.
original_app_list=admin.site.get_app_list
ADMIN_NAMES={'Account':'Kullanıcılar','Team':'Ekipler','Shift':'Mesailer','Attendance':'Giriş / çıkış kayıtları','WorkRequest':'Talepler','Penalty':'Ceza kayıtları','Case':'Raporlar ve konular','Photo':'Fotoğraflar','Holiday':'Tatiller','Notification':'Bildirimler','AuditEvent':'İşlem geçmişi','SiteState':'Ortak kurallar','Snapshot':'Kayıt sürümleri'}
def friendly_app_list(request,app_label=None):
    apps=original_app_list(request,app_label)
    for app in apps:
        if app['app_label']=='tracking':
            app['name']='Mesai yönetimi'
            for model in app['models']:model['name']=ADMIN_NAMES.get(model['object_name'],model['name'])
    return apps
admin.site.get_app_list=friendly_app_list
