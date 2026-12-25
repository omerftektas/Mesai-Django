import uuid
from django.db import models
from django.contrib.auth.models import AbstractUser
from django.core.validators import RegexValidator

def new_id():
    return str(uuid.uuid4())

class Account(AbstractUser):
    id = models.CharField(primary_key=True, max_length=128, default=new_id, editable=False)
    username = models.CharField(max_length=40, unique=True, validators=[RegexValidator(r'^[a-zA-Z0-9_.-]{2,40}$')])
    display_name = models.CharField(max_length=80)
    role = models.CharField(max_length=16, choices=[('admin', 'Ana yönetici'), ('employee', 'Çalışan'), ('kiosk', 'QR ekranı')], default='employee')
    employment_type = models.CharField(max_length=16, choices=[('part', 'Kısmi zamanlı'), ('iskur', 'İŞKUR')], default='part')
    team = models.ForeignKey('Team', null=True, blank=True, on_delete=models.SET_NULL, related_name='members')
    must_change_password = models.BooleanField(default=True)

    def save(self, *args, **kwargs):
        self.username = self.username.lower()
        super().save(*args, **kwargs)

class Record(models.Model):
    id = models.CharField(primary_key=True, max_length=128, default=new_id, editable=False)
    data = models.JSONField(default=dict)
    class Meta:
        abstract = True

class Team(Record):
    name = models.CharField(max_length=80)
    min_staff = models.PositiveSmallIntegerField(default=0)
    max_staff = models.PositiveSmallIntegerField(default=3)
    lead = models.ForeignKey(Account, null=True, blank=True, on_delete=models.SET_NULL, related_name='led_teams')
    class Meta:
        constraints = [models.CheckConstraint(condition=models.Q(max_staff__gte=models.F('min_staff')), name='team_capacity_valid')]

class SiteState(models.Model):
    id = models.PositiveSmallIntegerField(primary_key=True, default=1)
    revision = models.PositiveBigIntegerField(default=0)
    data = models.JSONField(default=dict)
    representative = models.ForeignKey(Account, null=True, blank=True, on_delete=models.SET_NULL, related_name='+')

class Shift(Record):
    user = models.ForeignKey(Account, on_delete=models.PROTECT)
    team = models.ForeignKey(Team, on_delete=models.PROTECT)
    work_date = models.DateField(db_index=True)
    start_minute = models.PositiveSmallIntegerField()
    end_minute = models.PositiveSmallIntegerField()
    kind = models.CharField(max_length=12)
    status = models.CharField(max_length=16, db_index=True)
    class Meta:
        constraints = [models.CheckConstraint(condition=models.Q(end_minute__gt=models.F('start_minute')), name='shift_positive_duration')]
        indexes = [models.Index(fields=['team', 'work_date', 'status'])]

class Attendance(Record):
    user = models.ForeignKey(Account, on_delete=models.PROTECT)
    shift = models.OneToOneField(Shift, on_delete=models.PROTECT)
    work_date = models.DateField(db_index=True)
    enter_at = models.DateTimeField()
    exit_at = models.DateTimeField(null=True, blank=True)
    approved = models.BooleanField(default=False)

class WorkRequest(Record):
    user = models.ForeignKey(Account, on_delete=models.PROTECT)
    kind = models.CharField(max_length=24, db_index=True)
    status = models.CharField(max_length=24, db_index=True)
    created_at = models.DateTimeField()

class Penalty(Record):
    user = models.ForeignKey(Account, on_delete=models.PROTECT)
    minutes = models.IntegerField()
    request = models.ForeignKey(WorkRequest, null=True, blank=True, on_delete=models.PROTECT)

class Case(Record):
    author = models.ForeignKey(Account, on_delete=models.PROTECT)
    team = models.ForeignKey(Team, null=True, blank=True, on_delete=models.PROTECT)
    kind = models.CharField(max_length=16)
    stage = models.CharField(max_length=20, db_index=True)
    status = models.CharField(max_length=24, db_index=True)
    work_date = models.DateField(db_index=True)
    class Meta:
        constraints = [models.UniqueConstraint(fields=['team', 'work_date'], condition=models.Q(kind='daily'), name='one_daily_report_per_team')]

class Photo(models.Model):
    id = models.CharField(primary_key=True, max_length=128, default=new_id, editable=False)
    case = models.ForeignKey(Case, on_delete=models.PROTECT, related_name='private_photos')
    uploaded_by = models.ForeignKey(Account, on_delete=models.PROTECT)
    image = models.FileField(upload_to='case-photos/%Y/%m/', blank=True)
    uploaded_at = models.DateTimeField()
    mime = models.CharField(max_length=32, default='image/jpeg')
    size = models.PositiveIntegerField(default=0)
    legacy_key = models.CharField(max_length=256, blank=True)

class Holiday(Record):
    work_date = models.DateField(db_index=True)

class Notification(Record):
    recipient = models.CharField(max_length=128, db_index=True)
    at = models.DateTimeField(db_index=True)

class AuditEvent(Record):
    actor = models.ForeignKey(Account, null=True, blank=True, on_delete=models.PROTECT)
    at = models.DateTimeField(db_index=True)
    action = models.CharField(max_length=48)

class Snapshot(models.Model):
    id = models.CharField(primary_key=True, max_length=128, default=new_id, editable=False)
    at = models.DateTimeField(auto_now_add=True, db_index=True)
    revision = models.PositiveBigIntegerField()
    data = models.JSONField()

class LoginAttempt(models.Model):
    key = models.CharField(primary_key=True, max_length=64)
    count = models.PositiveIntegerField(default=0)
    window_at = models.DateTimeField()
