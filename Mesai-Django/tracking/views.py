import base64
import binascii
import hashlib
import io
import json
import logging
import warnings
from datetime import timedelta
from PIL import Image, ImageOps, UnidentifiedImageError
from django.contrib.auth import authenticate, login, logout, HASH_SESSION_KEY
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.core.exceptions import RequestDataTooBig
from django.db import transaction, IntegrityError, DatabaseError
from django.http import JsonResponse, FileResponse, HttpResponse
from django.shortcuts import render, redirect
from django.utils import timezone
from django.utils.crypto import constant_time_compare
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_GET
from . import domain as d
from .models import Account, LoginAttempt, Snapshot, Photo, SiteState
from .repository import locked_state, read_state, save_state, to_ms

logger = logging.getLogger(__name__)

def response(data, status=200): return JsonResponse(data, status=status, safe=isinstance(data, dict), json_dumps_params={'ensure_ascii': False})
def csrf_failure(request, reason=''): return response({'error': 'Güvenlik anahtarı yenilenmeli. Sayfayı yenileyip tekrar dene.'}, 403)

@ensure_csrf_cookie
@require_GET
def index(request):
    if request.user.is_authenticated and request.user.role == 'kiosk': return redirect('/kiosk/')
    return render(request, 'index.html')

@ensure_csrf_cookie
@require_GET
def kiosk(request):
    if not request.user.is_authenticated:return redirect('/')
    account=authenticated_account(request)
    if account.role!='kiosk':return response({'error':'QR görüntüsü yalnız QR hesabında açılır.'},403)
    return render(request,'kiosk.html')

@require_GET
def health(request):
    from django.db import connection
    with connection.cursor() as cursor: cursor.execute('SELECT 1'); cursor.fetchone()
    return response({'status': 'ok'})

def authenticated_account(request):
    if not request.user.is_authenticated: d.fail('Giriş yapmalısın.', 401)
    fresh = Account.objects.filter(pk=request.user.pk, is_active=True).first()
    if not fresh or not constant_time_compare(request.session.get(HASH_SESSION_KEY, ''), fresh.get_session_auth_hash()):
        logout(request); d.fail('Oturum sona ermiş. Yeniden giriş yap.', 401)
    return fresh

def actor(request, state, allow_kiosk=False):
    fresh = authenticated_account(request)
    u = next((p for p in state['users'] if p['id'] == str(fresh.pk) and p['active']), None)
    if not u: logout(request); d.fail('Oturum sona ermiş. Yeniden giriş yap.', 401)
    if u['role'] == 'kiosk' and not allow_kiosk: d.fail('QR hesabı yalnızca iş yeri QR ekranını kullanabilir.',403)
    return u

def state_response(request):
    account = authenticated_account(request)
    week = request.GET.get('week') or d.monday(d.date_at())
    if not d.valid_date(week): d.fail('Hafta geçersiz.')
    week = d.monday(week)
    now = d.now_ms()
    mode='work' if request.GET.get('mode')=='work' else 'management'
    token = lambda revision: f'{account.pk}:{revision}:{week}:{mode}:{now // 60000}'
    # An unchanged poll never reads historical records or takes the global write lock.
    revision = SiteState.objects.filter(pk=1).values_list('revision', flat=True).first()
    if revision is not None and account.role != 'kiosk' and request.GET.get('since') == token(revision):
        return response({'unchanged': True, 'serverTime': now, 'syncToken': token(revision)})
    with read_state() as (_, state):
        u = actor(request, state, allow_kiosk=True)
        data = d.view(state,u,week,work_mode=mode=='work')
    if account.role=='employee' and data.get('debtPlanningAlerts') and state.get('debtReminderDays',{}).get(str(account.pk))!=d.date_at(now):
        with locked_state() as (site,current):
            current_user=actor(request,current)
            if d.daily_debt_reminder(current,current_user,now):
                save_state(site,current,snapshot=False)
                data=d.view(current,current_user,week,work_mode=mode=='work')
    if account.role != 'kiosk': data['syncToken'] = token(data['revision'])
    return response(data)

def signin(request, body):
    username = str(body.get('username', '')).lower()[:40]
    # Caddy forwards real client IP and overwrites X-Forwarded-For. Never trust it in development.
    from django.conf import settings
    ip = request.META.get('HTTP_X_FORWARDED_FOR', '').split(',')[0].strip() if settings.PRODUCTION else request.META.get('REMOTE_ADDR', '')
    keys = [hashlib.sha256((prefix+value).encode()).hexdigest() for prefix, value in [('user:', username), ('ip:', ip)]]
    with transaction.atomic():
        now = timezone.now()
        LoginAttempt.objects.filter(window_at__lt=now-timedelta(minutes=15)).delete()
        attempts = []
        for key in sorted(keys):
            LoginAttempt.objects.get_or_create(key=key, defaults={'window_at': now})
            attempts.append(LoginAttempt.objects.select_for_update().get(key=key))
        if any(x.count >= (8 if x.key == keys[0] else 100) for x in attempts): return response({'error': 'Çok fazla giriş denemesi. 15 dakika sonra yeniden dene.'}, 429)
        pw = body.get('password', '')
        person = authenticate(request, username=username, password=pw if isinstance(pw, str) and len(pw) <= 200 else '')
        if person is None:
            for x in attempts: x.count += 1; x.save(update_fields=['count'])
            return response({'error': 'Kullanıcı adı veya şifre yanlış.'}, 401)
        LoginAttempt.objects.filter(pk__in=keys).delete()
    login(request, person)
    with locked_state() as (site, state):
        u = d.user(state, str(person.pk)); d.audit(state, u, 'login', {}); save_state(site, state, snapshot=False)
    return response({'me': d.public_user(u, state), 'redirectTo': '/kiosk/' if u['role']=='kiosk' else None})

def signup(request,body):
    if request.user.is_authenticated: d.fail('Yeni kayıt için önce mevcut hesabından çıkış yap.')
    from django.conf import settings
    ip=request.META.get('HTTP_X_FORWARDED_FOR','').split(',')[0].strip() if settings.PRODUCTION else request.META.get('REMOTE_ADDR','')
    key=hashlib.sha256(('register:'+ip).encode()).hexdigest()
    with transaction.atomic():
        now=timezone.now()
        LoginAttempt.objects.filter(window_at__lt=now-timedelta(minutes=15)).delete()
        LoginAttempt.objects.get_or_create(key=key,defaults={'window_at':now})
        attempt=LoginAttempt.objects.select_for_update().get(pk=key)
        if attempt.count>=50:return response({'error':'Çok fazla kayıt denemesi. 15 dakika sonra yeniden dene.'},429)
        attempt.count+=1;attempt.save(update_fields=['count'])
    with locked_state() as(site,state):
        u=d.register_employee(state,body);save_state(site,state)
    person=Account.objects.get(pk=u['id'])
    login(request,person,backend='django.contrib.auth.backends.ModelBackend')
    return response({'me':d.public_user(u,state)},201)


def normalized_photo(body):
    if body.get('mime') not in ['image/jpeg', 'image/png', 'image/webp'] or not isinstance(body.get('data'), str) or len(body['data']) > 2100000: d.fail('JPEG, PNG veya WebP fotoğraf yükle (en fazla 1,5 MB).')
    try: raw = base64.b64decode(body['data'], validate=True)
    except (ValueError, binascii.Error): d.fail('Fotoğraf okunamadı.')
    if not 16 <= len(raw) <= 1500000: d.fail('Fotoğraf boyutu geçersiz.')
    try:
        with warnings.catch_warnings():
            warnings.simplefilter('error', Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(raw), formats=['JPEG','PNG','WEBP']) as check:
                expected = {'image/jpeg': 'JPEG', 'image/png': 'PNG', 'image/webp': 'WEBP'}[body['mime']]
                if check.format != expected or check.width * check.height > 20_000_000: d.fail('Fotoğraf biçimi veya çözünürlüğü uygun değil.')
                check.verify()
            with Image.open(io.BytesIO(raw), formats=['JPEG','PNG','WEBP']) as src:
                im = ImageOps.exif_transpose(src).convert('RGB'); im.thumbnail((1280, 1280))
                output = io.BytesIO(); im.save(output, format='JPEG', quality=80, optimize=True)
                return output.getvalue()
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError, Image.DecompressionBombWarning): d.fail('Dosya geçerli ve güvenli boyutta bir fotoğraf değil.')

def endpoint(request, endpoint):
    allowed = {'weekly-pdf':'GET','register':'POST', 'status': 'GET', 'state': 'GET', 'login': 'POST', 'logout': 'POST', 'action': 'POST', 'scan-qr': 'POST', 'qr': 'GET', 'kiosk': 'GET', 'backup': 'GET', 'backups': 'GET', 'photo': request.method if request.method in ['GET', 'POST'] else 'GET'}
    if endpoint not in allowed: return response({'error': 'İşlem bulunamadı.'}, 404)
    if request.method != allowed[endpoint]: return response({'error': 'İstek yöntemi desteklenmiyor.'}, 405)
    try:
        body = {}
        if request.method == 'POST':
            if request.headers.get('X-Mesai-Request') != '1': d.fail('İstek doğrulanamadı.', 403)
            if len(request.body) > 5_000_000: d.fail('İstek çok büyük.', 413)
            try: body = json.loads(request.body)
            except (ValueError, UnicodeDecodeError): d.fail('İstek okunamadı.')
            if not isinstance(body, dict): d.fail('İstek biçimi geçersiz.')
        if endpoint == 'status':
            ready=Account.objects.filter(role='admin',is_active=True).exists()
            from .models import Team
            return response({'setup':False,'needsAdmin':not ready,'registrationOpen':ready,'registrationTeams':list(Team.objects.values('id','name')) if ready else []})
        if endpoint == 'login': return signin(request, body)
        if endpoint == 'register': return signup(request,body)
        if endpoint == 'logout': logout(request); return response({'ok': True})
        if endpoint == 'state': return state_response(request)
        if endpoint == 'weekly-pdf':
            week=request.GET.get('week') or d.monday(d.date_at())
            if not d.valid_date(week):d.fail('Hafta geçersiz.')
            week=d.monday(week)
            with read_state() as(_,state):
                u=actor(request,state)
                if u.get('mustChange'):d.fail('Önce şifreni değiştir.',403)
                if not d.is_manager(state,u) and state['rules'].get('requireCompleteWeek') and not d.weekly_gate(state,u)['ready']:d.fail('Önce haftalık programını tamamla ve onaylat.',403)
            from .schedule_pdf import weekly_pdf
            result=HttpResponse(weekly_pdf(state,week),content_type='application/pdf')
            result['Content-Disposition']='attachment; filename="mesai-'+week+'.pdf"'
            return result
        if endpoint == 'kiosk':
            site = SiteState.objects.filter(pk=1).first()
            if site is None:
                from .repository import ensure_site
                site = ensure_site()
            state = site.data
            account=authenticated_account(request)
            if account.role!='kiosk':d.fail('QR görüntüsü yalnız QR hesabında açılır.',403)
            now=d.now_ms()
            return response(d.qr(state,now) | {'serverTime':now})
        if endpoint == 'scan-qr':
            with locked_state() as (_, state):
                u=actor(request,state)
                if u['role']!='employee' or u.get('mustChange'): d.fail('Çalışan hesabınla giriş yapmalısın.',403)
                result=d.scan_context(state,u,body.get('code'))
                token=d.uid()
                request.session['qrGrant']={'token':token,'userId':u['id'],'mode':result['mode'],'shiftIds':[x['id'] for x in result['shifts']],'code':str(body.get('code','')).strip().upper(),'expiresAt':result['expiresAt']}
                return response(result|{'scanToken':token})
        if endpoint == 'photo' and request.method == 'POST':
            # Decode only after authorization; recheck under the commit lock afterwards.
            with locked_state() as (_, state):
                u = actor(request, state)
                if u['mustChange']: d.fail('Önce geçici şifreni değiştir.', 403)
                if state['rules'].get('requireCompleteWeek') and u['role']=='employee' and not d.is_manager(state,u) and not d.weekly_gate(state,u)['ready']: d.fail('Önce bu haftanın normal programını tamamla ve yönetici onayını bekle.',403)
                d.photo_permission(state, u, d.get_record(state, 'cases', body.get('caseId')))
            raw = normalized_photo(body); name = default_storage.save('case-photos/'+d.uid()+'.jpg', ContentFile(raw))
            try:
                with locked_state() as (site, state):
                    u = actor(request, state)
                    if u['mustChange']: d.fail('Önce geçici şifreni değiştir.', 403)
                    now = d.now_ms(); p = {'id': d.uid(), 'key': name, 'file': name, 'userId': u['id'], 'mime': 'image/jpeg', 'size': len(raw), 'uploadedAt': now}
                    d.attach_photo(state, u, body.get('caseId'), p, now); save_state(site, state)
                return response({'ok': True, 'photoId': p['id']})
            except Exception:
                default_storage.delete(name); raise
        with locked_state() as (site, state):
            u = actor(request, state, allow_kiosk=endpoint=='state')
            if endpoint == 'state': return response(d.view(state, u, request.GET.get('week')))
            if endpoint == 'qr':d.fail('QR görüntüsü için QR hesabıyla giriş yap.',403)
            if endpoint == 'photo':
                ident = request.GET.get('id'); c = next((c for c in state['cases'] if any(p['id'] == ident for p in c['photos'])), None)
                if not c or not d.can_view_case(state, u, c): d.fail('Fotoğraf bulunamadı.', 404)
                photo = Photo.objects.filter(pk=ident).first()
                if not photo or not photo.image or not default_storage.exists(photo.image.name): d.fail('Fotoğraf dosyası bulunamadı. Eski sistemden dosya aktarımı gerekebilir.', 404)
                return FileResponse(default_storage.open(photo.image.name, 'rb'), content_type=photo.mime, filename='talep-fotograf.jpg')
            if endpoint == 'backups':
                d.admin(u, state); return response([{'id': x.pk, 'at': to_ms(x.at), 'day': timezone.localdate(x.at).isoformat()} for x in Snapshot.objects.order_by('-at')[:100]])
            if endpoint == 'backup':
                d.admin(u, state); data = state
                if request.GET.get('id'):
                    obj = Snapshot.objects.filter(pk=request.GET['id']).first()
                    if not obj: d.fail('Yedek bulunamadı.', 404)
                    data = obj.data
                result = response({**data, 'sessions': [], 'attempts': {}}); result['Content-Disposition'] = 'attachment; filename="mesai-yedek-'+d.date_at()+'.json"'; return result
            if endpoint == 'action':
                if not isinstance(body.get('data', {}), dict): d.fail('İşlem verisi geçersiz.')
                action=body.get('action');data=body.get('data',{});verified=False
                if action=='managerRecord' and request.headers.get('X-Mesai-Mode','management')!='management':d.fail('Bu işlem yönetici modunda yapılır.',403)
                personal_actions={'weeklyPlan','weeklyContinue','penaltyPlan','makeupPlan','absence','shift','change','special','leave','missingAttendance','correction','completion','appeal','externalDuty'}
                if action in personal_actions and d.is_manager(state,u) and (u['role']=='admin' or request.headers.get('X-Mesai-Mode','management')!='work'): d.fail('Yönetici modunda kişisel talep oluşturulamaz. Çalışma moduna geç.',403)
                if action in ['checkin','checkout'] and data.get('scanToken'):
                    grant=request.session.get('qrGrant',{})
                    verified=bool(grant and grant.get('userId')==u['id'] and grant.get('mode')==action and grant.get('expiresAt',0)>d.now_ms() and constant_time_compare(str(grant.get('token','')),str(data['scanToken'])) and grant.get('code')==str(data.get('code','')).strip().upper() and (action=='checkout' or data.get('shiftId') in grant.get('shiftIds',[])))
                    if not verified:d.fail('QR doğrulaması sona erdi. Güncel QR kodunu yeniden okut.',403)
                result = d.mutate(state,u,action,data,qr_verified=verified)
                save_state(site,state,snapshot=action!='readNotifications')
                if action in ['checkin','checkout']:request.session.pop('qrGrant',None)
                if result.get('relogin'): logout(request)
                return response(result)
        return response({'error': 'İşlem bulunamadı.'}, 404)
    except d.DomainError as exc: return response({'error': str(exc)}, exc.status)
    except RequestDataTooBig: return response({'error': 'İstek çok büyük.'}, 413)
    except IntegrityError:
        logger.warning('Record constraint conflict in %s', endpoint)
        return response({'error': 'Başka bir işlemle çakıştı. Sayfayı yenileyip tekrar dene.'}, 409)
    except DatabaseError:
        logger.exception('Database error in %s', endpoint)
        return response({'error': 'Veritabanına ulaşılamadı. Lütfen yeniden dene.'}, 503)
    except (TypeError, KeyError, ValueError, OverflowError):
        return response({'error': 'Alanları ve tarihleri kontrol et.'}, 400)
