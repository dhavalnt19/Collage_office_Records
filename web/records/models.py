from django.contrib.auth.models import User
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models as m
from django.utils.timezone import localdate


class Offering(m.Model):
    course = m.CharField(max_length=90)
    batch = m.CharField(max_length=45)
    start = m.DateField()
    end = m.DateField()
    fee = m.DecimalField(
        max_digits=10, decimal_places=2, validators=[MinValueValidator(0)]
    )
    pass_mark = m.PositiveIntegerField(default=40, validators=[MaxValueValidator(100)])
    faculty = m.ManyToManyField(User, blank=True)
    opens = m.DateField(null=True, blank=True)
    closes = m.DateField(null=True, blank=True)
    revision = m.PositiveIntegerField(default=0, editable=False)
    retired = m.BooleanField(default=False)

    class Meta:
        unique_together = ("course", "batch")

    def __str__(self):
        return f"{self.course} · {self.batch}"


class Student(m.Model):
    registration_ref = m.CharField(max_length=80, unique=True, null=True, blank=True)
    code = m.CharField(max_length=32, unique=True)
    name = m.CharField(max_length=100)
    extra = m.JSONField(default=dict, blank=True)
    revision = m.PositiveIntegerField(default=0)
    phone = m.CharField(max_length=20, blank=True)

    def cleanup_after_purge(self):
        # A reserved ID is still needed while any transferred registration survives.
        for link in self.aliases.select_for_update().select_related("source"):
            live = list(
                self.entry_set.filter(pk__in=link.moved).values_list("pk", flat=True)
            )
            if not live and not link.source.entry_set.exists():
                link.source.delete()
            elif len(live) != len(link.moved):
                link.moved = live
                link.save(update_fields=["moved"])
        if (
            not self.entry_set.exists()
            and not ProfileMerge.objects.filter(source=self).exclude(moved=[]).exists()
        ):
            self.delete()

    def __str__(self):
        return f"{self.code} · {self.name}"


class Entry(m.Model):
    needs_assignment = m.BooleanField(default=False)
    source_fields = m.JSONField(default=dict, blank=True)
    student = m.ForeignKey(Student, on_delete=m.PROTECT)
    offering = m.ForeignKey(Offering, on_delete=m.PROTECT)
    source = m.ForeignKey("ImportRun", null=True, on_delete=m.SET_NULL)
    assigned = m.ManyToManyField(User, blank=True)
    removed = m.DateField(null=True)
    years = m.PositiveIntegerField(default=3)
    certificate = m.PositiveIntegerField(default=1)
    receipt = m.PositiveIntegerField(default=1)
    applied = m.DateField(default=localdate)
    enrolled = m.DateField(null=True)
    status = m.CharField(max_length=15, default="Applied")
    fee = m.DecimalField(max_digits=10, decimal_places=2)
    threshold = m.IntegerField()
    method = m.CharField(max_length=20, blank=True)
    paid_on = m.DateField(null=True)
    exit_date = m.DateField(null=True)
    revision = m.IntegerField(default=0)

    @property
    def payment(self):
        return "Free" if not self.fee else "Paid" if self.method else "Unpaid"

    @property
    def expiry(self):
        d = self.exit_date
        if d:
            try:
                return d.replace(year=d.year + self.years)
            except ValueError:
                return d.replace(year=d.year + self.years, day=28)

    class Meta:
        unique_together = ("student", "offering")


class Attempt(m.Model):
    entry = m.ForeignKey(Entry, on_delete=m.PROTECT)
    marks = m.IntegerField()
    date = m.DateField(default=localdate)


class Event(m.Model):
    actor = m.ForeignKey(User, null=True, on_delete=m.PROTECT)
    at = m.DateTimeField(auto_now_add=True)
    action = m.CharField(max_length=120)
    entry = m.ForeignKey(Entry, null=True, on_delete=m.DO_NOTHING, db_constraint=False)
    detail = m.TextField(blank=True)


class Policy(m.Model):
    college = m.CharField(max_length=120, default="Collage Office Records")
    certificate_title = m.CharField(max_length=100, default="Certificate of completion")
    signer = m.CharField(max_length=80, default="Authorized signature")
    fields = m.CharField(
        max_length=400,
        blank=True,
        help_text="Additional student fields, separated by commas. Prefix a required field with *.",
    )
    years = m.PositiveIntegerField(
        default=3,
        validators=[MinValueValidator(3), MaxValueValidator(30)],
        help_text="Retention years for new applications, minimum three.",
    )
    recovery_months = m.PositiveIntegerField(
        default=24, validators=[MinValueValidator(1), MaxValueValidator(24)]
    )
    backup_months = m.PositiveIntegerField(
        default=3, validators=[MinValueValidator(1), MaxValueValidator(12)]
    )
    backup_hour = m.PositiveIntegerField(
        default=20, validators=[MaxValueValidator(23)], help_text="Hour in India, 0–23"
    )

    @property
    def labels(self):
        return [x.strip() for x in self.fields.split(",") if x.strip()]


class Version(m.Model):
    entry = m.ForeignKey(Entry, on_delete=m.CASCADE)
    at = m.DateTimeField(auto_now_add=True)
    actor = m.ForeignKey(User, on_delete=m.PROTECT)
    reason = m.CharField(max_length=200)
    snapshot = m.JSONField()


class Mapping(m.Model):
    name = m.CharField(max_length=60, unique=True)
    columns = m.JSONField()


class ImportRun(m.Model):
    token = m.CharField(max_length=40, unique=True)
    actor = m.ForeignKey(User, on_delete=m.PROTECT)
    at = m.DateTimeField(auto_now_add=True)
    offering = m.ForeignKey(Offering, on_delete=m.PROTECT)
    total = m.PositiveIntegerField()
    reverted = m.BooleanField(default=False)


class Maintenance(m.Model):
    last_backup = m.DateTimeField(null=True)
    last_error = m.DateTimeField(null=True)


class OfficeControl(m.Model):
    portal_name = m.CharField(max_length=120, blank=True, null=True)
    paused = m.BooleanField(default=False)
    logo = m.TextField(blank=True)


class StaffBrowser(m.Model):
    label = m.CharField(max_length=60)
    invitation = m.CharField(max_length=64, unique=True, null=True)
    expires = m.DateTimeField()
    approval = m.CharField(max_length=64, unique=True, null=True)
    activated = m.DateTimeField(null=True)
    revoked = m.BooleanField(default=False)


class IdentityDecision(m.Model):
    first = m.ForeignKey(Student, on_delete=m.CASCADE, related_name="+")
    second = m.ForeignKey(Student, on_delete=m.CASCADE, related_name="+")
    signature = m.CharField(max_length=64)

    class Meta:
        unique_together = ("first", "second")


class ProfileMerge(m.Model):
    source = m.OneToOneField(
        Student, on_delete=m.CASCADE, related_name="merged_identity"
    )
    primary = m.ForeignKey(Student, on_delete=m.CASCADE, related_name="aliases")
    moved = m.JSONField(default=list)
    at = m.DateTimeField(auto_now_add=True)


class DuplicateReview(m.Model):
    actor = m.ForeignKey(User, on_delete=m.CASCADE)
    at = m.DateTimeField(auto_now_add=True)
    operation = m.CharField(max_length=12)
    selection = m.JSONField()
    signature = m.CharField(max_length=64)
    state = m.CharField(max_length=12, default="pending")
    archive = m.CharField(max_length=120, blank=True)
