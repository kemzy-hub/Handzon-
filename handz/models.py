from django.db import models
from django.contrib.auth.models import User


class UserInfo(models.Model):

    ROLE_CHOICES = [
        ('patient', 'Patient'),
        ('super_admin', 'Super Admin'),
        ('health_practitioner', 'Health Practitioner'),
    ]

    SPECIALTY_CHOICES = [
        ('dietitian', 'Dietitian'),
        ('medical_doctor', 'Medical Doctor'),
        ('nurse', 'Nurse'),
        ('physiotherapist', 'Physiotherapist'),
        ('psychologist', 'Psychologist'),
        ('other', 'Other'),
    ]

    user = models.OneToOneField(User, on_delete=models.CASCADE)

    # Basic details
    first_name = models.CharField(max_length=150, blank=True, null=True)
    last_name = models.CharField(max_length=150, blank=True, null=True)
    username = models.CharField(max_length=150, blank=True, null=True)
    email = models.EmailField(max_length=254, blank=True, null=True, unique=True)

    # Verification
    verification_code = models.CharField(max_length=6, null=True, blank=True)
    is_verified = models.BooleanField(default=False)
    is_approved = models.BooleanField(default=False) 

    # Roles (only TWO admin levels)
    role = models.CharField(max_length=32, choices=ROLE_CHOICES, default='patient')

    # Only required when role = health_practitioner
    specialty = models.CharField(max_length=50, choices=SPECIALTY_CHOICES, null=True, blank=True)

    # Extra profile info
    phone = models.CharField(max_length=20, null=True, blank=True)
    gender = models.CharField(max_length=10, null=True, blank=True)
    dob = models.DateField(null=True, blank=True)
    height = models.FloatField(null=True, blank=True)
    weight = models.FloatField(null=True, blank=True)
    address = models.TextField(null=True, blank=True)
    profile_pic = models.ImageField(upload_to='profile_pics/', null=True, blank=True)

    def __str__(self):
        return self.username or self.user.username or str(self.user)
    
    class Meta:
        db_table = 'UserInfo'

# Appointment model
class Appointment(models.Model):

    STATUS_PENDING = 'pending'
    STATUS_SCHEDULED = 'scheduled'
    STATUS_APPROVED = 'approved'
    STATUS_REJECTED = 'rejected'
    STATUS_COMPLETED = 'completed'
    STATUS_CANCELLED = 'cancelled'

    STATUS_CHOICES = [
        (STATUS_PENDING, 'Pending'),
        (STATUS_SCHEDULED, 'Scheduled'),
        (STATUS_APPROVED, 'Approved'),
        (STATUS_REJECTED, 'Rejected'),
        (STATUS_COMPLETED, 'Completed'),
        (STATUS_CANCELLED, 'Cancelled'),
    ]

    practitioner = models.ForeignKey(User, on_delete=models.CASCADE, related_name='practitioner_appointments')
    patient = models.ForeignKey(User, on_delete=models.CASCADE, related_name='patient_appointments')

    # Requested by patient
    requested_date = models.DateField(null=True, blank=True)
    requested_time = models.TimeField(null=True, blank=True)

    # Scheduled by practitioner
    scheduled_date = models.DateField(null=True, blank=True)
    scheduled_time = models.TimeField(null=True, blank=True)

    reason = models.TextField( max_length=1000, null=True, blank=True)
    practitioner_notes = models.TextField(blank=True, null=True)
    status = models.CharField(max_length=32, choices=STATUS_CHOICES, default=STATUS_PENDING)
    created_at = models.DateTimeField(auto_now_add=True, null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True, null=True, blank=True)
    approved_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    # Flag set by super admin when they approve a requested appointment
    admin_approved = models.BooleanField(default=False)

    def __str__(self):
        return f"Appointment | {self.patient} with {self.practitioner} | {self.status}"

    class Meta:
        db_table = 'Appointment'
        ordering = ['-created_at']


# ---------------------------
# Notification model
# ---------------------------
class Notification(models.Model):

    recipient = models.ForeignKey(User, on_delete=models.CASCADE, related_name='notifications')
    sender = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name='sent_notifications')
    appointment = models.ForeignKey(Appointment, null=True, blank=True, on_delete=models.SET_NULL, related_name='notifications')

    subject = models.CharField(max_length=200, null=True, blank=True)
    message = models.TextField(max_length=1000, null=True, blank=True)

    is_read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Notification to {self.recipient}: {self.subject}"

    class Meta:
        db_table = 'Notification'
        ordering = ['-created_at']

# ---------------------------
# Contact Message model
# ---------------------------
class ContactMessage(models.Model):
    name = models.CharField(max_length=150)
    email = models.EmailField()
    phone = models.CharField(max_length=20, blank=True, null=True)
    subject = models.CharField(max_length=255)
    message = models.TextField()
    is_read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Message from {self.name}: {self.subject}"

    class Meta:
        db_table = 'ContactMessage'
        ordering = ['-created_at']