from django.contrib.auth import logout as auth_logout
from django.contrib.auth.decorators import login_required, user_passes_test
from django.views.decorators.http import require_POST
from django.http import JsonResponse
from django.core.mail import send_mail
from django.core.validators import validate_email
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from datetime import datetime, timedelta, time
from .models import *
from django.utils.dateparse import parse_date, parse_time
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.models import User
from django.db.models import Q
from django.contrib import messages
from django.utils import timezone
from django.urls import reverse, reverse_lazy
from django.utils.html import strip_tags
from django.conf import settings
import random
from django.template.loader import render_to_string
import string
import re
from django.contrib.auth import authenticate, login as auth_login,get_user_model
import logging
from django.http import JsonResponse, HttpResponseForbidden, HttpResponseBadRequest
from django.views.decorators.http import require_POST, require_http_methods
from django.views.decorators.csrf import ensure_csrf_cookie
from django.contrib.auth.hashers import check_password
logger = logging.getLogger(__name__)


def index(request):
    return render(request, 'index.html')


@login_required(login_url='login')
def dashboard(request):
    """
    User dashboard - for patients only.
    Redirects practitioners and admins to their respective dashboards.
    """
    user = request.user
    
    # Prevent practitioners and super admins from loading the patient dashboard
    if is_super_admin(user):
        return redirect('admin_dashboard')
    if is_health_practitioner(user):
        return redirect('practitioner_dashboard')
    
    # Get or create UserInfo
    user_info, created = UserInfo.objects.get_or_create(
        user=user,
        defaults={
            'username': user.username,
            'email': user.email,
            'first_name': user.first_name,
            'last_name': user.last_name,
            'role': 'patient'
        }
    )

    # Safety check: if existing user has wrong role
    if user_info.role and user_info.role not in ['patient', '']:
        if is_super_admin(user):
            return redirect('admin_dashboard')
        if is_health_practitioner(user):
            return redirect('practitioner_dashboard')
    
    if request.method == "POST":
        if request.POST.get('delete_profile_pic'):
            if user_info.profile_pic:
                user_info.profile_pic.delete(save=True)
            messages.success(request, 'Profile picture removed.')
        else:
            firstname = request.POST.get('firstname')
            lastname = request.POST.get('lastname')
            phone = request.POST.get('phone')
            dob = request.POST.get('dob')
            gender = request.POST.get('gender')
            weight_str = request.POST.get('weight')
            height_str = request.POST.get('height')
            address = request.POST.get('address')
            
            # Update User fields
            if firstname: user.first_name = firstname
            if lastname: user.last_name = lastname
            user.save()
            
            # Update UserInfo fields
            user_info.phone = phone
            user_info.dob = dob if dob else None
            user_info.gender = gender
            user_info.address = address
            
            # Safe float conversion
            try:
                user_info.weight = float(weight_str) if weight_str else None
            except ValueError:
                user_info.weight = None
                
            try:
                user_info.height = float(height_str) if height_str else None
            except ValueError:
                user_info.height = None

            # Handle profile_pic if present
            if 'profile_pic' in request.FILES:
                user_info.profile_pic = request.FILES['profile_pic']
            
            user_info.save()
            messages.success(request, 'Profile updated successfully.')
        
        # Reload to ensure we display latest data
        user_info.refresh_from_db()
    
    # Fetch patient appointments (where user is the patient)
    patient_appointments = Appointment.objects.filter(patient=user).order_by('-created_at')

    # Fetch notifications
    super_admin_users = User.objects.filter(userinfo__role='super_admin')
    practitioner_users = User.objects.filter(userinfo__role='health_practitioner')
    
    notifications = Notification.objects.filter(
        recipient=user
    ).filter(
        Q(sender__in=super_admin_users) | Q(sender__in=practitioner_users)
    ).filter(
        Q(appointment__isnull=True) | Q(appointment__admin_approved=True)
    ).order_by('-created_at')
    
    unread_notifications = notifications.filter(is_read=False).count()

    context = {
        'user_info': user_info,
        'appointments': patient_appointments,
        'notifications': notifications,
        'unread_notifications': unread_notifications,
    }
    return render(request, 'dashboard.html', context)



def service1(request):
    return render(request, 'service1.html')


def service2(request):
    return render(request, 'service2.html')

def bmi(request):
    return render(request, 'bmi.html')

def about(request):
    return render(request, 'about.html')


def contact(request):
    if request.method == 'POST':
        name = request.POST.get('name')
        email = request.POST.get('email')
        phone = request.POST.get('phone')
        subject = request.POST.get('subject')
        message = request.POST.get('message')

        if request.user.is_authenticated:
            ContactMessage.objects.create(
                name=name,
                email=email,
                phone=phone,
                subject=subject,
                message=message
            )
            messages.success(request, 'Your message has been sent successfully!')
            return redirect('contact')
        else:
            # Store pending message in session
            request.session['pending_contact_message'] = {
                'name': name,
                'email': email,
                'phone': phone,
                'subject': subject,
                'message': message
            }
            messages.info(request, 'Please sign up or log in to send your message.')
            return redirect('sign_up_page')

    return render(request, 'contact.html')


User = get_user_model()
def login(request):
   
    # If user is already authenticated, redirect based on role
    if request.user.is_authenticated:
       
        # Patient - redirect to dashboard or index
        return redirect('index')
    
    if request.method == 'POST':
        email = request.POST.get('get_email')
        password = request.POST.get('password')

        # Get the user by email
        try:
            user_obj = User.objects.get(email=email)
            username = user_obj.username
        except User.DoesNotExist:
            messages.error(request, "No account found with this email.")
            return render(request, 'login.html')

        # Check if user is a practitioner or admin - redirect them to admin_login
        try:
            user_info = UserInfo.objects.get(user=user_obj)
            if user_info.role in ['health_practitioner', 'super_admin']:
                messages.info(request, "Please use the admin login page to access your account.")
                return redirect('admin_login')
        except UserInfo.DoesNotExist:
            pass  # No UserInfo, treat as patient

        # Authenticate with username and password
        user = authenticate(request, username=username, password=password)

        if user is not None:
            if user.is_active:
                auth_login(request, user)
                # Double-check role after login
                try:
                    user_info = UserInfo.objects.get(user=user)
                    if user_info.role in ['health_practitioner', 'super_admin']:
                        auth_logout(request)  # Log them out
                        messages.info(request, "Please use the admin login page to access your account.")
                        return redirect('admin_login')
                except UserInfo.DoesNotExist:
                    pass  # No UserInfo, treat as patient
                return redirect('index')
            else:
                messages.error(request, "Your account is not active. Please verify your email.")
        else:
            messages.error(request, "Invalid password. Please try again.")

    return render(request, 'login.html')


# User logout view
@login_required
def logout(request):
    """
    Logout endpoint.
    - Redirects users to the 'login' page after logout.
    - Only handles POST requests from logout forms.
    """
    if request.method == "POST":
        # Log out the user
        auth_logout(request)
        return redirect(reverse('login'))

    # If someone tries GET directly, redirect them safely
    return redirect(reverse('login'))
def sign_up_page(request):
    if request.method == 'POST':
        firstname = request.POST.get('firstname')
        lastname = request.POST.get('lastname')
        dob = request.POST.get('dob')
        gender = request.POST.get('gender')
        get_email = request.POST.get('get_email')
        phone = request.POST.get('phone')
        weight = request.POST.get('weight')
        height = request.POST.get('height')
        username = request.POST.get('username')
        password = request.POST.get('password')
        confirm_password = request.POST.get('confirm_password')
        address = request.POST.get('address')

        errors = []

        # --- Required field validation ---
        if not all([firstname, lastname, get_email, password, confirm_password]):
            errors.append("Please fill in all required fields.")

        if password != confirm_password:
            errors.append("Passwords do not match.")

        # --- Email validation ---
        try:
            validate_email(get_email)
        except ValidationError:
            errors.append("Enter a valid email address.")

        # --- Check if email already exists in auth_user ---
        if User.objects.filter(email=get_email).exists():
            errors.append("Email is already registered.")

        if errors:
            for error in errors:
                messages.error(request, error)
            return render(request, 'sign_up_page.html', request.POST)

        try:
            # Generate a 6-digit verification code
            verification_code = str(random.randint(100000, 999999))

            # --- Create the user but keep it inactive ---
            user = User.objects.create_user(
                username=username,
                email=get_email,
                password=password,
                first_name=firstname,
                last_name=lastname,
                is_active=False
            )

            # --- Create UserInfo and store the verification code ---
            UserInfo.objects.create(
                user=user,
                email=get_email,
                first_name=firstname,
                last_name=lastname,
                username=username,
                phone=phone,
                gender=gender,
                dob=dob or None,
                height=height or None,
                weight=weight or None,
                address=address,
                verification_code=verification_code,
                is_verified=False
            )

            # --- Store email in session for verification ---
            request.session['pending_email'] = get_email

            # --- Send verification email ---
            html_message = render_to_string('verify_email.html', {
                'firstname': firstname,
                'lastname': lastname,
                'verification_code': verification_code,
            })
            plain_message = strip_tags(html_message)

            send_mail(
                'Verify Your Email Address',
                plain_message,
                settings.DEFAULT_FROM_EMAIL,
                [get_email],
                html_message=html_message
            )

            messages.info(request, 'A verification code has been sent to your email. Please check your inbox.')
            return redirect('verify_code_page')

        except Exception as e:
            messages.error(request, f"Error: {e}")
            return render(request, 'sign_up_page.html', request.POST)

    return render(request, 'sign_up_page.html')




def verify_code_page(request):
    if request.method == 'POST':
        code_entered = request.POST.get('code')
        email = request.session.get('pending_email')

        if not email:
            messages.error(request, "Session expired. Please sign up again.")
            return redirect('sign_up_page')

        try:
            # ✅ Since UserInfo now has an 'email' field
            user_info = UserInfo.objects.get(email=email)
        except UserInfo.DoesNotExist:
            messages.error(request, "User not found.")
            return redirect('sign_up_page')

        print("EMAIL FROM SESSION:", email)
        print("CODE ENTERED:", code_entered)
        print("CODE IN DB:", user_info.verification_code)

        # ✅ Compare as strings to avoid type mismatch
        if str(user_info.verification_code) == str(code_entered):
            # Activate user account if connected to User model
            if user_info.user:
                user_info.user.is_active = True
                user_info.user.save()

            # Mark verified
            user_info.is_verified = True
            user_info.verification_code = None
            user_info.save()

            # Clear session
            del request.session['pending_email']

            # Check for pending contact message (from deferred contact form submission)
            if 'pending_contact_message' in request.session:
                msg_data = request.session['pending_contact_message']
                ContactMessage.objects.create(
                    name=msg_data.get('name'),
                    email=msg_data.get('email'),
                    phone=msg_data.get('phone'),
                    subject=msg_data.get('subject'),
                    message=msg_data.get('message')
                )
                messages.success(request, "Your message has been sent successfully!")
                del request.session['pending_contact_message']

            messages.success(request, "Your email has been verified. You can now log in.")
            return redirect('login')
        else:
            messages.error(request, "Invalid verification code. Please try again.")

    return render(request, 'verify_code.html')




def admin_signup(request):
    """
    Create super admin immediately active, or create a health practitioner
    that requires email verification + super admin approval.
    """
    if request.method == 'POST':
        username = request.POST.get('username').strip()
        email = request.POST.get('email').strip().lower()
        password = request.POST.get('password')
        role = request.POST.get('role')  # 'super_admin' or 'health_practitioner'
        specialty = request.POST.get('specialty')  # may be blank or None
        first_name = request.POST.get('first_name', '').strip()
        last_name = request.POST.get('last_name', '').strip()

        # Basic validations
        if User.objects.filter(username=username).exists():
            return render(request, 'admin_signup.html', {'error': 'Username already exists'})
        if User.objects.filter(email=email).exists():
            return render(request, 'admin_signup.html', {'error': 'Email already registered'})

        if role == 'super_admin':
            # Super admin: active immediately, superuser/staff
            user = User.objects.create_user(
                username=username,
                email=email,
                password=password,
                first_name=first_name,
                last_name=last_name,
                is_superuser=True,
                is_staff=True,
                is_active=True
            )
            user.save()

            userinfo = UserInfo.objects.create(
                user=user,
                username=username,
                email=email,
                first_name=first_name,
                last_name=last_name,
                role='super_admin',
                is_verified=True,   # already trusted
                is_approved=True    # already approved
            )
            userinfo.save()

            messages.success(request, "Super Admin account created. Please login.")
            return redirect('admin_login')

        elif role == 'health_practitioner':
            # Practitioner: create inactive user (not active until approved),
            # but we will send verification code for email verification first
            user = User.objects.create_user(
                username=username,
                email=email,
                password=password,
                first_name=first_name,
                last_name=last_name,
                is_superuser=False,
                is_staff=True,    # practitioners are staff (able to access staff pages)
                is_active=False   # keep inactive until super admin approves
            )
            user.save()

            # Generate 6-digit verification code
            verification_code = str(random.randint(100000, 999999))

            userinfo = UserInfo.objects.create(
                user=user,
                username=username,
                email=email,
                first_name=first_name,
                last_name=last_name,
                role='health_practitioner',
                specialty=specialty or None,
                verification_code=verification_code,
                is_verified=False,
                is_approved=False
            )
            userinfo.save()

            # Keep email in session so we can verify easily
            request.session['pending_practitioner_email'] = email

            # Send email with code (MailPit will catch it locally)
            # Send email with code
            subject = 'Your Verification Code - Health Practitioner'
            html_message = render_to_string('practitioner_verify_email.html', {
                'name': first_name or username,
                'verification_code': verification_code
            })
            plain_message = strip_tags(html_message)
            send_mail(
                subject,
                plain_message,
                settings.DEFAULT_FROM_EMAIL,
                [email],
                html_message=html_message,
                fail_silently=False,
            )

            messages.info(request, "A 6-digit verification code has been sent to the practitioner's email. Please verify the email to continue.")
            return redirect('practitioner_verify_code')  # create this URL/view
        else:
            return render(request, 'admin_signup.html', {'error': 'Invalid role selected'})

    return render(request, 'admin_signup.html')


@login_required
@require_POST
def admin_update_profile(request):
    """Handle Super Admin profile updates from modal form (POST only)."""
    # Ensure caller is a super admin
    if not is_super_admin(request.user):
        return HttpResponseForbidden("You don't have permission to perform this action.")
    user = request.user
    # Ensure UserInfo exists (create if missing)
    try:
        userinfo = user.userinfo
    except Exception:
        userinfo = UserInfo.objects.create(user=user, username=user.username, email=user.email)

    # Read form fields
    first_name = request.POST.get('first_name', '').strip()
    last_name = request.POST.get('last_name', '').strip()
    phone = request.POST.get('phone', '').strip()
    address = request.POST.get('address', '').strip()

    # Update User model
    if first_name:
        user.first_name = first_name
    if last_name:
        user.last_name = last_name
    user.save()

    # Update UserInfo
    if first_name:
        userinfo.first_name = first_name
    if last_name:
        userinfo.last_name = last_name
    if phone:
        userinfo.phone = phone
    if address:
        userinfo.address = address

    # Handle profile picture upload
    if 'profile_pic' in request.FILES:
        try:
            userinfo.profile_pic = request.FILES['profile_pic']
        except Exception:
            pass

    userinfo.save()
    messages.success(request, 'Profile updated successfully.')
    return redirect('admin_dashboard')


@login_required
@require_POST
def practitioner_update_profile(request):
    """Handle Health Practitioner profile updates from modal form (POST only)."""
    # Ensure caller is a health practitioner
    if not is_health_practitioner(request.user):
        return HttpResponseForbidden("You don't have permission to perform this action.")
    
    user = request.user
    # Ensure UserInfo exists (create if missing)
    try:
        userinfo = user.userinfo
    except Exception:
        userinfo = UserInfo.objects.create(user=user, username=user.username, email=user.email)

    # Read form fields
    first_name = request.POST.get('first_name', '').strip()
    last_name = request.POST.get('last_name', '').strip()
    phone = request.POST.get('phone', '').strip()
    address = request.POST.get('address', '').strip()

    # Update User model
    if first_name:
        user.first_name = first_name
    if last_name:
        user.last_name = last_name
    user.save()

    # Update UserInfo
    if first_name:
        userinfo.first_name = first_name
    if last_name:
        userinfo.last_name = last_name
    if phone:
        userinfo.phone = phone
    if address:
        userinfo.address = address

    # Handle profile picture upload
    if 'profile_pic' in request.FILES:
        try:
            userinfo.profile_pic = request.FILES['profile_pic']
        except Exception:
            pass

    userinfo.save()
    messages.success(request, 'Profile updated successfully.')
    return redirect('practitioner_dashboard')


@login_required
@require_POST
def practitioner_update_settings(request):
    """Handle Health Practitioner settings updates from modal form (POST only)."""
    user = request.user
    
    # Ensure caller is authenticated
    if not user.is_authenticated:
        return HttpResponseForbidden("You must be logged in to access this page.")
    
    # Ensure caller is a health practitioner
    if not is_health_practitioner(user):
        return HttpResponseForbidden("You don't have permission to perform this action.")
    
    # Ensure UserInfo exists (create if missing)
    try:
        userinfo = user.userinfo
    except Exception:
        userinfo = UserInfo.objects.create(user=user, username=user.username, email=user.email)

    # Handle password change if provided
    current_password = request.POST.get('current_password', '').strip()
    new_password = request.POST.get('new_password', '').strip()
    confirm_password = request.POST.get('confirm_password', '').strip()

    if new_password:
        # Validate current password
        if not current_password:
            messages.error(request, 'Please enter your current password to change your password.')
            return redirect('practitioner_dashboard')
        
        if not user.check_password(current_password):
            messages.error(request, 'Current password is incorrect.')
            return redirect('practitioner_dashboard')
        
        # Validate new password
        if new_password != confirm_password:
            messages.error(request, 'New passwords do not match.')
            return redirect('practitioner_dashboard')
        
        if len(new_password) < 8:
            messages.error(request, 'Password must be at least 8 characters long.')
            return redirect('practitioner_dashboard')
        
        # Set the new password
        user.set_password(new_password)
        user.save()
        messages.success(request, 'Password changed successfully.')

    # Handle notification preferences (store as flags or in settings)
    # For now, we'll just acknowledge the settings were received
    email_notifications = request.POST.get('email_notifications') == 'on'
    sms_notifications = request.POST.get('sms_notifications') == 'on'
    appointment_reminders = request.POST.get('appointment_reminders') == 'on'
    
    # Handle appointment settings
    appointment_duration = request.POST.get('appointment_duration', '45')
    working_hours_from = request.POST.get('working_hours_from', '09:00')
    working_hours_to = request.POST.get('working_hours_to', '17:00')
    
    # Handle privacy settings
    profile_visibility = request.POST.get('profile_visibility') == 'on'
    show_ratings = request.POST.get('show_ratings') == 'on'

    # You can store these in a settings model or JSONField in UserInfo
    # For now, we'll just acknowledge them
    if not new_password:
        messages.success(request, 'Settings updated successfully.')
    
    return redirect('practitioner_dashboard')


def practitioner_verify_code(request):
    """
    Show the code-entry page (GET) and validate the 6-digit code (POST).
    Expects the signup flow to have set request.session['pending_practitioner_email'].
    On success: set userinfo.is_verified = True and clear verification_code.
    Do NOT activate user here; super admin approval will set user.is_active=True later.
    """
    email = request.session.get('pending_practitioner_email')
    
    if request.method == 'POST':
        code_entered = request.POST.get('verification_code', '').strip()
        
        if not email:
            messages.error(request, "Session expired. Please sign up again.")
            return redirect('admin_signup')

        try:
            userinfo = UserInfo.objects.get(email=email, role='health_practitioner')
        except UserInfo.DoesNotExist:
            messages.error(request, "Practitioner account not found.")
            return redirect('admin_signup')

        # Robust code comparison
        stored_code = str(userinfo.verification_code).strip() if userinfo.verification_code else None
        entered_code = str(code_entered).strip()
        
        if stored_code and stored_code == entered_code:
            userinfo.is_verified = True
            userinfo.verification_code = None
            userinfo.save()

            # Clear session
            try:
                del request.session['pending_practitioner_email']
            except KeyError:
                pass

            messages.success(request, "Email verified. You can now login. Your account will be activated after Super Admin approval.")
            return redirect('admin_login')
        else:
            messages.error(request, "Invalid verification code. Please try again.")

    # GET or invalid POST -> render the template
    return render(request, 'practitioner_verify_code.html', {'email': email})

def resend_verification_code(request):
    email = request.session.get('pending_practitioner_email')
    if not email:
        return JsonResponse({'success': False, 'error': 'Session expired'})
    
    try:
        userinfo = UserInfo.objects.get(email=email, role='health_practitioner')
        # Generate new code
        new_code = str(random.randint(100000, 999999))
        userinfo.verification_code = new_code
        userinfo.save()
        
        # Send email (update with your email sending logic)
        send_mail(
            'Your Verification Code',
            f'Your new verification code is: {new_code}',
            'noreply@yourapp.com',
            [email],
            fail_silently=False,
        )
        
        return JsonResponse({'success': True})
    except UserInfo.DoesNotExist:
        return JsonResponse({'success': False, 'error': 'User not found'})

def admin_login(request):
    """
    Login view that supports:
      - Super Admin: login with username (or first name fallback) + password
      - Health Practitioner: login with email + password

    The HTML form should send:
      - role: 'super_admin' or 'health_practitioner'
      - username (for super_admin) OR email (for health_practitioner)
      - password
    """
    if request.method == 'POST':
        role = request.POST.get('role')  # 'super_admin' or 'health_practitioner'
        password = request.POST.get('password', '').strip()

        # Basic validation
        if not role:
            return render(request, 'admin_login.html', {'error': 'Please select a role.'})

        # -----------------------
        # Super Admin login flow
        # -----------------------
        if role == 'super_admin':
            identifier = request.POST.get('username', '').strip()  # accepts username or name fallback
            if not identifier or not password:
                return render(request, 'admin_login.html', {'error': 'Please enter username and password.'})

            # Try username first, then first_name fallback (first matching user)
            user_obj = None
            try:
                user_obj = User.objects.get(username=identifier)
            except User.DoesNotExist:
                # fallback: try by first_name (not unique — we'll pick first match)
                q = User.objects.filter(first_name__iexact=identifier)
                user_obj = q.first() if q.exists() else None

            if not user_obj:
                return render(request, 'admin_login.html', {'error': 'Invalid credentials.'})

            # Authenticate normally (requires user.is_active True)
            user = authenticate(request, username=user_obj.username, password=password)

            if user is None:
                # Authentication failed (wrong password or inactive)
                # If user exists but inactive, show a helpful message
                if not user_obj.is_active:
                    return render(request, 'admin_login.html', {'error': 'Account is inactive. Contact Super Admin.'})
                return render(request, 'admin_login.html', {'error': 'Invalid credentials.'})

            # Check super admin privileges
            # You may use either user.is_superuser or user.userinfo.role == 'super_admin'
            # We'll check both for safety.
            is_super = user.is_superuser or (hasattr(user, 'userinfo') and user.userinfo.role == 'super_admin')
            if not is_super:
                return render(request, 'admin_login.html', {'error': 'You do not have super admin privileges.'})

            # Successful super-admin login
            auth_login(request, user)
            return redirect('admin_dashboard')

        # -----------------------------------
        # Health Practitioner login flow
        # -----------------------------------
        elif role == 'health_practitioner':
            email = request.POST.get('email', '').strip().lower()
            if not email or not password:
                return render(request, 'admin_login.html', {'error': 'Please enter email and password.'})

            # Resolve user by email
            try:
                user_obj = User.objects.get(email=email)
            except User.DoesNotExist:
                return render(request, 'admin_login.html', {'error': 'Invalid credentials.'})

            # Try normal authenticate (works if user.is_active True)
            user = authenticate(request, username=user_obj.username, password=password)

            if user is not None:
                # If authenticated, ensure role matches practitioner
                try:
                    ui = user.userinfo
                except UserInfo.DoesNotExist:
                    return render(request, 'admin_login.html', {'error': 'User info not found.'})

                if ui.role != 'health_practitioner':
                    return render(request, 'admin_login.html', {'error': 'Account is not a Health Practitioner.'})

                # If account is approved, allow full access; if not approved, allow limited login
                auth_login(request, user)
                if ui.is_approved:
                    return redirect('practitioner_dashboard')  # fully-approved dashboard
                else:
                    messages.info(request, "Your email is verified (or your account is created). Your account is pending Super Admin approval.")
                    return redirect('practitioner_dashboard')  # landing page can show pending status

            # If authenticate returned None, maybe user.is_active is False but user was verified (email verified)
            # Check fallback: allow verified practitioners to login even if user.is_active False (limited access)
            try:
                ui = user_obj.userinfo
            except UserInfo.DoesNotExist:
                ui = None

            if ui and ui.role == 'health_practitioner' and ui.is_verified:
                # Verify password manually against stored hash
                if check_password(password, user_obj.password):
                    # Manually attach backend and login (allow limited access)
                    user_obj.backend = 'django.contrib.auth.backends.ModelBackend'
                    auth_login(request, user_obj)
                    messages.info(request, "Logged in. Your account is pending Super Admin approval.")
                    return redirect('practitioner_dashboard')
                else:
                    return render(request, 'admin_login.html', {'error': 'Invalid credentials.'})

            # Default reject
            return render(request, 'admin_login.html', {'error': 'Invalid credentials or account not verified.'})

        else:
            return render(request, 'admin_login.html', {'error': 'Invalid role selected.'})

    # GET
    return render(request, 'admin_login.html')


def is_super_admin(user):
    """Return True if user is authenticated and is a super admin by role, Django superuser, or staff."""
    if not user or not user.is_authenticated:
        return False
    
    # Check standard permissions
    if user.is_superuser or user.is_staff:
        return True
    
    # Check custom role safely
    try:
        return user.userinfo.role == 'super_admin'
    except Exception:
        return False



@ensure_csrf_cookie
@user_passes_test(is_super_admin, login_url=reverse_lazy('admin_login'))
def admin_dashboard(request):
    """Render admin dashboard (no transactions needed)."""
    total_users = User.objects.count()
    total_practitioners = UserInfo.objects.filter(role='health_practitioner').count()
    active_practitioners = UserInfo.objects.filter(role='health_practitioner', is_approved=True).count()

    pending_practitioners = UserInfo.objects.filter(
        role='health_practitioner', is_verified=True, is_approved=False
    ).select_related('user')

    approved_practitioners = UserInfo.objects.filter(
        role='health_practitioner', is_approved=True
    ).select_related('user')

    # Safely attempt to load pending appointment requests awaiting admin approval.
    # If the database schema isn't migrated yet (missing `admin_approved` column),
    # catch the error and fall back to empty lists so the dashboard still renders.
    try:
        pending_appointments_admin_qs = Appointment.objects.filter(
            status=Appointment.STATUS_PENDING,
            admin_approved=False
        ).select_related('patient', 'practitioner')[:50]
        pending_appointments_admin_count = pending_appointments_admin_qs.count()
    except Exception as exc:
        logger.exception("Failed to load pending appointments for admin dashboard: %s", exc)
        pending_appointments_admin_qs = []
        pending_appointments_admin_count = 0

    # Additional stats for reports
    total_appointments = Appointment.objects.count()
    pending_appointments = Appointment.objects.filter(status=Appointment.STATUS_PENDING).count()
    completed_appointments = Appointment.objects.filter(status=Appointment.STATUS_COMPLETED).count()
    thirty_days_ago = timezone.now() - timedelta(days=30)
    recent_appointments = Appointment.objects.filter(created_at__gte=thirty_days_ago).count()

    # Get users data for the dashboard
    users = UserInfo.objects.filter(role='patient').select_related('user').order_by('-user__date_joined')[:10]  # Show latest 10 users

    # Fetch all appointments for the modal
    all_appointments = Appointment.objects.all().select_related('patient', 'practitioner').order_by('-created_at')

    # Fetch contact messages
    contact_messages = ContactMessage.objects.all().order_by('-created_at')
    unread_messages_count = contact_messages.filter(is_read=False).count()

    context = {
        'total_users': total_users,
        'unread_messages_count': unread_messages_count,
        'total_practitioners': total_practitioners,
        'active_practitioners': active_practitioners,
        'pending_practitioners': pending_practitioners,
        'approved_practitioners': approved_practitioners,
        'users': users,
        'contact_messages': contact_messages,
        # show appointment requests awaiting super-admin approval (may be empty if migrations pending)
        'pending_appointments_admin': pending_appointments_admin_qs,
        'pending_appointments_admin_count': pending_appointments_admin_count,
        # Additional stats for reports
        'total_appointments': total_appointments,
        'pending_appointments': pending_appointments,
        'completed_appointments': completed_appointments,
        'recent_appointments': recent_appointments,
        'all_appointments': all_appointments,
    }

    return render(request, 'admin_dashboard.html', context)

@login_required(login_url=reverse_lazy('admin_login'))
@user_passes_test(is_super_admin, login_url=reverse_lazy('admin_login'))
@require_POST
def approve_practitioner(request, userinfo_id):
    """
    Approve practitioner WITHOUT using transaction.atomic.
    Steps:
      1. verify record exists and is_verified
      2. set userinfo.is_approved = True and save
      3. try to activate linked auth user (if exists)
         - if activation fails, attempt to revert userinfo.is_approved to previous value
      4. optionally send email (fail_silently=True)
    """
    try:
        userinfo = get_object_or_404(UserInfo, id=userinfo_id, role='health_practitioner')
    except Exception:
        return JsonResponse({'success': False, 'error': 'Practitioner not found'}, status=404)

    if not userinfo.is_verified:
        return JsonResponse({'success': False, 'error': 'Health practitioner has not verified email.'}, status=400)

    # remember old state in case we need to revert
    prev_approved = userinfo.is_approved

    # 1) mark approved on UserInfo
    try:
        userinfo.is_approved = True
        userinfo.save(update_fields=['is_approved'])
    except Exception as e:
        logger.exception("Failed to set is_approved for UserInfo %s", userinfo_id)
        return JsonResponse({'success': False, 'error': 'Could not update practitioner record.'}, status=500)

    # 2) activate auth user if present
    if getattr(userinfo, 'user', None):
        try:
            auth_user = userinfo.user
            if not auth_user.is_active:
                auth_user.is_active = True
                auth_user.save(update_fields=['is_active'])
        except Exception as e:
            # attempt manual rollback of userinfo
            logger.exception("Failed to activate auth user for UserInfo %s; attempting rollback.", userinfo_id)
            try:
                userinfo.is_approved = prev_approved
                userinfo.save(update_fields=['is_approved'])
                logger.info("Rolled back is_approved for UserInfo %s", userinfo_id)
            except Exception:
                logger.exception("Rollback failed for UserInfo %s", userinfo_id)
            return JsonResponse({'success': False, 'error': 'Could not activate linked auth user; changes reverted.'}, status=500)

    # 3) optional: notify practitioner by email (do not fail the request if sending fails)
    recipient = userinfo.email or (userinfo.user.email if getattr(userinfo, 'user', None) else None)
    if recipient:
        try:
            subject = "Your Practitioner Account Has Been Approved"
            name = userinfo.first_name or userinfo.username or (userinfo.user.username if getattr(userinfo,'user',None) else 'Practitioner')
            html_message = render_to_string('practitioner_approved_email.html', {
                'name': name,
                'login_url': request.build_absolute_uri(reverse('admin_login'))
            })
            plain_message = strip_tags(html_message)
            
            send_mail(
                subject,
                plain_message,
                settings.DEFAULT_FROM_EMAIL,
                [recipient],
                html_message=html_message,
                fail_silently=True
            )
        except Exception:
            logger.exception("Email send failed for approved practitioner %s", userinfo_id)

    # 4) create in-app notification for the practitioner to update their dashboard
    try:
        Notification.objects.create(
            recipient=userinfo.user,
            sender=request.user,
            subject="Your Practitioner Account Has Been Approved",
            message=f"Hello {userinfo.first_name or userinfo.username},\n\nYour practitioner account has been approved by the admin and is now active. You can now log in and start accepting appointments."
        )
    except Exception:
        logger.exception("Failed to create notification for approved practitioner %s", userinfo_id)

    return JsonResponse({
        'success': True,
        'id': userinfo.id,
        'username': userinfo.username or (userinfo.user.username if getattr(userinfo, 'user', None) else None),
        'email': recipient,
    })

@login_required(login_url=reverse_lazy('admin_login'))
@user_passes_test(is_super_admin, login_url=reverse_lazy('admin_login'))
@require_POST
def reject_practitioner(request, userinfo_id):
    """
    Reject practitioner WITHOUT transaction.atomic:
      - set is_approved False (defensive)
      - try to deactivate auth user if present (if that fails, we try to revert is_approved)
    """
    try:
        userinfo = get_object_or_404(UserInfo, id=userinfo_id, role='health_practitioner')
    except Exception:
        return JsonResponse({'success': False, 'error': 'Practitioner not found'}, status=404)

    prev_approved = userinfo.is_approved

    try:
        userinfo.is_approved = False
        userinfo.save(update_fields=['is_approved'])
    except Exception:
        logger.exception("Failed to set is_approved=False for UserInfo %s", userinfo_id)
        return JsonResponse({'success': False, 'error': 'Could not update practitioner record.'}, status=500)

    # attempt to deactivate linked user
    if getattr(userinfo, 'user', None):
        try:
            auth_user = userinfo.user
            if auth_user.is_active:
                auth_user.is_active = False
                auth_user.save(update_fields=['is_active'])
        except Exception:
            logger.exception("Failed to deactivate auth user for UserInfo %s; attempting rollback.", userinfo_id)
            # try to revert is_approved to previous state
            try:
                userinfo.is_approved = prev_approved
                userinfo.save(update_fields=['is_approved'])
            except Exception:
                logger.exception("Rollback failed for UserInfo %s", userinfo_id)
            return JsonResponse({'success': False, 'error': 'Could not deactivate linked auth user; changes reverted.'}, status=500)

    # optional email to notify rejection (fail_silently True)
    recipient = userinfo.email or (userinfo.user.email if getattr(userinfo, 'user', None) else None)
    if recipient:
        try:
            subject = "Your Practitioner Application Has Been Rejected"
            name = userinfo.first_name or userinfo.username
            html_message = render_to_string('practitioner_rejected_email.html', {'name': name})
            plain_message = strip_tags(html_message)
            
            send_mail(
                subject,
                plain_message,
                settings.DEFAULT_FROM_EMAIL,
                [recipient],
                html_message=html_message,
                fail_silently=True
            )
        except Exception:
            logger.exception("Email send failed for rejected practitioner %s", userinfo_id)

    return JsonResponse({'success': True, 'id': userinfo.id, 'username': userinfo.username or (userinfo.user.username if getattr(userinfo, 'user', None) else None)})


@login_required
@user_passes_test(is_super_admin, login_url=reverse_lazy('admin_login'))
@require_POST
def delete_practitioner(request, userinfo_id):
    """
    Delete a practitioner WITHOUT transaction.atomic.
    Strategy:
      - Protect against deleting superusers or deleting yourself.
      - Prefer deleting the auth User first (so cascade removes UserInfo if configured).
      - If auth User doesn't exist, delete UserInfo.
      - If any step fails, return an error and do not attempt further destructive steps.
    """
    try:
        userinfo = get_object_or_404(UserInfo, id=userinfo_id, role='health_practitioner')
    except Exception:
        return JsonResponse({'success': False, 'error': 'Practitioner not found'}, status=404)

    # Protect: do not delete superuser accounts or allow self-delete
    if getattr(userinfo, 'user', None) and userinfo.user.is_superuser:
        return JsonResponse({'success': False, 'error': 'Cannot delete a superuser.'}, status=400)

    if getattr(userinfo, 'user', None) and (request.user.id == userinfo.user.id):
        return JsonResponse({'success': False, 'error': "You can't delete your own account from here."}, status=400)

    # If there is an associated auth user, delete it (this usually cascades to UserInfo)
    if getattr(userinfo, 'user', None):
        try:
            uid = userinfo.user.id
            username = userinfo.user.username
            userinfo.user.delete()  # if cascade is set, UserInfo will be removed automatically
            return JsonResponse({'success': True, 'username': username, 'id': userinfo_id})
        except Exception:
            logger.exception("Failed to delete auth User for UserInfo %s", userinfo_id)
            return JsonResponse({'success': False, 'error': 'Could not delete practitioner user.'}, status=500)

    # If there's no auth user, delete the UserInfo only
    try:
        userinfo.delete()
        return JsonResponse({'success': True, 'id': userinfo_id})
    except Exception:
        logger.exception("Failed to delete UserInfo %s", userinfo_id)
        return JsonResponse({'success': False, 'error': 'Could not delete practitioner record.'}, status=500)


@login_required(login_url=reverse_lazy('admin_login'))
@require_POST
def admin_approve_appointment(request, appt_id):
    """Super-admin approves a pending appointment request so practitioner can act on it."""
    # Verify user is a super admin
    if not is_super_admin(request.user):
        return JsonResponse({'success': False, 'error': 'Forbidden'}, status=403)
    
    try:
        appt = get_object_or_404(Appointment, id=appt_id, status=Appointment.STATUS_PENDING)
    except Exception:
        return JsonResponse({'success': False, 'error': 'Appointment not found'}, status=404)

    if appt.admin_approved:
        return JsonResponse({'success': False, 'error': 'Already approved'}, status=400)

    appt.admin_approved = True
    appt.updated_at = timezone.now()
    appt.save(update_fields=['admin_approved', 'updated_at'])

    # notify practitioner
    try:
        Notification.objects.create(
            recipient=appt.practitioner,
            sender=request.user,
            appointment=appt,
            subject=f"Appointment #{appt.pk} approved by admin",
            message=f"The appointment requested for {appt.requested_date} at {appt.requested_time} has been approved by admin. You may now schedule or respond."
        )
    except Exception:
        pass

    # notify patient that admin has approved the appointment
    try:
        Notification.objects.create(
            recipient=appt.patient,
            sender=request.user,
            appointment=appt,
            subject=f"Appointment #{appt.pk} approved by admin",
            message=f"Your appointment request for {appt.requested_date} at {appt.requested_time} has been approved by the admin. The practitioner will now schedule it."
        )
    except Exception:
        pass

    return JsonResponse({'success': True, 'appointment_id': appt.pk})


@login_required(login_url=reverse_lazy('admin_login'))
@require_POST
def admin_reject_appointment(request, appt_id):
    """Super-admin rejects (or cancels) an appointment request."""
    # Verify user is a super admin
    if not is_super_admin(request.user):
        return JsonResponse({'success': False, 'error': 'Forbidden'}, status=403)
    
    try:
        appt = get_object_or_404(Appointment, id=appt_id, status=Appointment.STATUS_PENDING)
    except Exception:
        return JsonResponse({'success': False, 'error': 'Appointment not found'}, status=404)

    appt.status = Appointment.STATUS_REJECTED
    appt.updated_at = timezone.now()
    appt.save(update_fields=['status', 'updated_at'])

    # notify patient and practitioner
    try:
        Notification.objects.create(
            recipient=appt.patient,
            sender=request.user,
            appointment=appt,
            subject=f"Appointment #{appt.pk} rejected by admin",
            message=f"Your appointment request for {appt.requested_date} at {appt.requested_time} has been rejected by the admin."
        )
        Notification.objects.create(
            recipient=appt.practitioner,
            sender=request.user,
            appointment=appt,
            subject=f"Appointment #{appt.pk} rejected by admin",
            message=f"Admin rejected the appointment request for {appt.requested_date} at {appt.requested_time}."
        )

        # Send email to patient
        if appt.patient.email:
            subject = "Appointment Request Rejected"
            html_message = render_to_string('appointment_rejected_email.html', {
                'name': appt.patient.get_full_name() or appt.patient.username,
                'requested_date': appt.requested_date,
                'requested_time': appt.requested_time,
            })
            plain_message = strip_tags(html_message)
            send_mail(subject, plain_message, settings.DEFAULT_FROM_EMAIL, [appt.patient.email], html_message=html_message, fail_silently=True)
    except Exception:
        pass

    return JsonResponse({'success': True, 'appointment_id': appt.pk})
    




def is_health_practitioner(user):
    if not getattr(user, 'is_authenticated', False):
        return False
    ui = getattr(user, 'userinfo', None)
    if ui is None:
        return False
    return ui.role == 'health_practitioner'


def is_patient(user):
    """Return True if user is authenticated and is a patient."""
    if not getattr(user, 'is_authenticated', False):
        return False
    ui = getattr(user, 'userinfo', None)
    if ui is None:
        # If no UserInfo exists, treat as patient (will be created in dashboard)
        return True
    return ui.role == 'patient' or ui.role is None or ui.role == ''
    

@login_required(login_url='admin_login')
def practitioner_dashboard(request):
    """
    Practitioner dashboard.
    Only health practitioners should access this.
    Redirects non-practitioners to 'admin_login'.
    """

    # Redirect any non-practitioner to admin login
    if not is_health_practitioner(request.user):
        return redirect('admin_login')

    # Query only appointments where THIS user is the practitioner
    qs = Appointment.objects.filter(practitioner=request.user).order_by('-created_at')

    today = timezone.localdate()
    today_appointments = qs.filter(scheduled_date=today)
    pending_appointments = qs.filter(status__in=[Appointment.STATUS_PENDING, 'pending'])
    upcoming_appointments = qs.filter(
        status__in=[Appointment.STATUS_SCHEDULED, 'scheduled'],
        scheduled_date__gte=today
    ).order_by('scheduled_date', 'scheduled_time')
    completed_appointments = qs.filter(status__in=[Appointment.STATUS_COMPLETED, 'completed'])

    # Notifications: only count appointment notifications once admin has approved
    notifications = Notification.objects.filter(
        recipient=request.user,
        is_read=False
    ).filter(
        Q(appointment__isnull=True) | Q(appointment__admin_approved=True)
    ).order_by('-created_at')[:20]

    unread_messages = Notification.objects.filter(
        recipient=request.user,
        is_read=False
    ).filter(
        Q(appointment__isnull=True) | Q(appointment__admin_approved=True)
    )

    appointment_notifications = Notification.objects.filter(
        recipient=request.user,
        appointment__isnull=False,
        is_read=False
    ).filter(
        Q(sender__userinfo__role='super_admin') | Q(sender__userinfo__role='patient')
    ).select_related('sender', 'appointment').order_by('-created_at')[:20]

    total_patients = Appointment.objects.filter(practitioner=request.user).values('patient').distinct().count()

    context = {
        'today_appointments': today_appointments,
        'pending_appointments': pending_appointments,
        'upcoming_appointments': upcoming_appointments,
        'completed_appointments': completed_appointments,
        'notifications': notifications,
        'unread_messages': unread_messages,
        'appointment_notifications': appointment_notifications,
        'total_patients': total_patients,
    }

    return render(request, 'practitioner_dashboard.html', context)
@login_required
@require_POST
def handle_appointment_action(request):
    """
    AJAX endpoint to approve/reject/complete/cancel an appointment.
    Expects: action (approve|reject|complete|cancel), appointment_id
    Returns JSON.
    """
    if not is_health_practitioner(request.user):
        return JsonResponse({'success': False, 'error': 'Forbidden'}, status=403)

    action = request.POST.get('action')
    appointment_id = request.POST.get('appointment_id')

    if not action or not appointment_id:
        return JsonResponse({'success': False, 'error': 'Missing parameters'}, status=400)

    try:
        appt = Appointment.objects.get(id=appointment_id, practitioner=request.user)
    except Appointment.DoesNotExist:
        return JsonResponse({'success': False, 'error': 'Appointment not found'}, status=404)

    now = timezone.now()

    if action == 'approve':
        # Practitioner can only approve after super-admin approval
        if not appt.admin_approved:
            return JsonResponse({'success': False, 'error': 'Awaiting admin approval'}, status=403)
        appt.status = Appointment.STATUS_APPROVED
        appt.approved_at = now
    elif action == 'reject':
        appt.status = Appointment.STATUS_REJECTED
    elif action == 'complete':
        # Practitioner can only complete after admin approval
        if not appt.admin_approved:
            return JsonResponse({'success': False, 'error': 'Awaiting admin approval'}, status=403)
        appt.status = Appointment.STATUS_COMPLETED
        appt.completed_at = now
    elif action == 'cancel':
        appt.status = Appointment.STATUS_CANCELLED
    else:
        return JsonResponse({'success': False, 'error': 'Unknown action'}, status=400)

    appt.updated_at = now
    appt.save()

    # If practitioner approved the appointment, notify the patient
    try:
        if action == 'approve' and appt.patient:
            # Create an in-app notification
            scheduled_info = ''
            if appt.scheduled_date and appt.scheduled_time:
                scheduled_info = f"Scheduled for {appt.scheduled_date} at {appt.scheduled_time}\n\n"
            
            notif_message = (
                f"Hello {appt.patient.get_full_name() or appt.patient.username},\n\n"
                f"Your appointment request for {appt.requested_date} at {appt.requested_time} has been approved by {request.user.get_full_name() or request.user.username}.\n"
                f"{scheduled_info}"
                "You will receive another notification when the appointment is scheduled."
            )
            
            Notification.objects.create(
                recipient=appt.patient,
                sender=request.user,
                appointment=appt,
                subject=f"Your appointment #{appt.pk} was approved by practitioner",
                message=notif_message
            )

        # Send email notification (non-fatal)
        try:
            if appt.patient.email:
                subject = f"Appointment #{appt.pk} Approved"
                scheduled_line = ''
                if appt.scheduled_date and appt.scheduled_time:
                    scheduled_line = f"Scheduled: {appt.scheduled_date} at {appt.scheduled_time}.\n"

                body = (
                    f"Hello {appt.patient.get_full_name() or appt.patient.username},\n\n"
                    f"Your appointment request with {request.user.get_full_name() or request.user.username} has been approved by the practitioner.\n"
                    f"Requested: {appt.requested_date} at {appt.requested_time}.\n"
                    f"{scheduled_line}\n"
                    "You will receive another email when the appointment is scheduled.\n\n-- Handzon"
                )

                # Send HTML email
                email_html = render_to_string("appointment_approved_email.html", {
                    "patient": appt.patient,
                    "practitioner": request.user,
                    "appointment": appt,
                    "notes": None  # No notes for approval
                })
                send_mail(subject, body, settings.DEFAULT_FROM_EMAIL, [appt.patient.email], fail_silently=True, html_message=email_html)
        except Exception:
            logger.exception("Failed to send approval email for appointment %s", appt.pk)
    except Exception:
        logger.exception("Failed to create/send approval notification for appointment %s", appt.pk)

    return JsonResponse({'success': True, 'appointment_id': appointment_id, 'action': action})



@login_required
@require_POST
def schedule_appointment(request):
    """
    Endpoint for scheduling an appointment (modal form).
    Expects: appointment_id, scheduled_date (YYYY-MM-DD), scheduled_time (HH:MM), notes (optional)
    Returns JSON.
    """
    if not is_health_practitioner(request.user):
        return JsonResponse({'success': False, 'error': 'Forbidden'}, status=403)

    appointment_id = request.POST.get('appointment_id')
    scheduled_date = request.POST.get('scheduled_date')
    scheduled_time = request.POST.get('scheduled_time')
    notes = request.POST.get('notes', '')

    if not appointment_id or not scheduled_date or not scheduled_time:
        return JsonResponse({'success': False, 'error': 'Missing parameters'}, status=400)

    try:
        appt = Appointment.objects.get(id=appointment_id, practitioner=request.user)
    except Appointment.DoesNotExist:
        return JsonResponse({'success': False, 'error': 'Appointment not found'}, status=404)

    # require admin approval before practitioner can schedule
    if not appt.admin_approved:
        return JsonResponse({'success': False, 'error': 'Awaiting admin approval'}, status=403)

    # parse scheduled date/time into proper types before saving
    try:
        parsed_date = parse_date(scheduled_date) if isinstance(scheduled_date, str) else scheduled_date
        parsed_time = parse_time(scheduled_time) if isinstance(scheduled_time, str) else scheduled_time
        if parsed_date is None or parsed_time is None:
            return JsonResponse({'success': False, 'error': 'Invalid date or time'}, status=400)
        appt.scheduled_date = parsed_date
        appt.scheduled_time = parsed_time
    except Exception:
        return JsonResponse({'success': False, 'error': 'Invalid date/time format'}, status=400)
    appt.notes = notes
    appt.status = Appointment.STATUS_SCHEDULED
    appt.updated_at = timezone.now()
    appt.save()

    # Create a notification to the patient and send email
    subject = "Appointment scheduled"
    msg = (
        f"Hello {appt.patient.get_full_name() or appt.patient.username},\n\n"
        f"Your appointment with Dr. {request.user.get_full_name() or request.user.username} "
        f"is scheduled for {scheduled_date} at {scheduled_time}.\n\n"
        f"{'Notes: ' + notes if notes else ''}"
    )

    try:
        Notification.objects.create(
            recipient=appt.patient,
            sender=request.user,
            appointment=appt,
            subject=subject,
            message=msg
        )
        # send email (MailPit will capture it in dev)
        if appt.patient.email:
            html_message = render_to_string('appointment_scheduled_email.html', {
                'patient_name': appt.patient.get_full_name() or appt.patient.username,
                'practitioner_name': request.user.get_full_name() or request.user.username,
                'scheduled_date': appt.scheduled_date,
                'scheduled_time': appt.scheduled_time,
                'notes': notes,
                'dashboard_url': request.build_absolute_uri(reverse('dashboard'))
            })
            plain_message = strip_tags(html_message)
            send_mail(subject, plain_message, settings.DEFAULT_FROM_EMAIL, [appt.patient.email], fail_silently=True, html_message=html_message)
    except Exception:
        # non-fatal; we still return success but you can log
        pass

    return JsonResponse({'success': True, 'appointment_id': appointment_id})


@login_required
@require_POST
def send_notification(request):
    """
    Practitioner sends notification to a patient (form or AJAX).
    Expects: recipient_id, subject, message, optional appointment_id
    Returns JSON for AJAX, or redirect for form submission.
    """
    if not is_health_practitioner(request.user):
        return JsonResponse({'success': False, 'error': 'Forbidden'}, status=403)

    recipient_id = request.POST.get('recipient_id')
    subject = request.POST.get('subject', '').strip()
    message = request.POST.get('message', '').strip()
    appointment_id = request.POST.get('appointment_id')
    # if sending notification tied to appointment, ensure admin approved
    if appointment_id:
        try:
            appt = Appointment.objects.get(id=appointment_id)
            if not appt.admin_approved and request.user == appt.practitioner:
                return JsonResponse({'success': False, 'error': 'Awaiting admin approval'}, status=403)
        except Appointment.DoesNotExist:
            pass

    if not recipient_id or not subject or not message:
        return JsonResponse({'success': False, 'error': 'Missing fields'}, status=400)

    try:
        recipient = User.objects.get(id=recipient_id)
    except User.DoesNotExist:
        return JsonResponse({'success': False, 'error': 'Recipient not found'}, status=404)

    appointment = None
    if appointment_id:
        try:
            appointment = Appointment.objects.get(id=appointment_id)
        except Appointment.DoesNotExist:
            appointment = None

    try:
        notif = Notification.objects.create(
            recipient=recipient,
            sender=request.user,
            appointment=appointment,
            subject=subject,
            message=message
        )
            # Send email (MailPit)
        if recipient.email:
                # Send HTML email for approval
                email_html = render_to_string("appointment_approved_email.html", {
                    "patient": recipient,
                    "practitioner": request.user,
                    "appointment": appt,
                    "notes": None  # No notes for approval
                })
                send_mail(subject, message, settings.DEFAULT_FROM_EMAIL, [recipient.email], fail_silently=True, html_message=email_html)
    except Exception as e:
        return JsonResponse({'success': False, 'error': 'Could not create notification'}, status=500)

    # If request is AJAX (fetch) return JSON, otherwise redirect back
    if request.is_ajax() or request.headers.get('x-requested-with') == 'XMLHttpRequest':
        return JsonResponse({'success': True, 'notification_id': notif.id})
    return redirect('practitioner_dashboard')


@login_required
@require_POST
def mark_notification_read(request, notif_id):
    """
    Marks a single notification as read and returns updated badge counts (JSON for AJAX).
    Accepts POST requests from fetch/AJAX.
    """

    notif = get_object_or_404(Notification, pk=notif_id)

    # security: only recipient can mark their notification
    if notif.recipient != request.user:
        return JsonResponse({'success': False, 'error': 'Not allowed'}, status=403)

    if not notif.is_read:
        notif.is_read = True
        notif.save(update_fields=['is_read'])

    # compute updated counts
    # total unread notifications (all types)
    unread_total = Notification.objects.filter(recipient=request.user, is_read=False).count()
    # unread appointment-related messages
    unread_appointment = Notification.objects.filter(recipient=request.user, appointment__isnull=False, is_read=False).count()
    # total notifications (if you want to update total count as well)
    total_notifications = Notification.objects.filter(recipient=request.user).count()

    # Always return JSON for POST requests
    return JsonResponse({
        'success': True,
        'notif_id': notif_id,
        'unread_total': unread_total,
        'unread_appointment': unread_appointment,
        'total_notifications': total_notifications,
    })


@login_required
def practitioner_approve(request, pk):

    appt = get_object_or_404(Appointment, pk=pk)

    if request.user != appt.practitioner:
        return HttpResponseForbidden("Not allowed")

    # Get data from POST
    notes = request.POST.get('notes', '')
    scheduled_date_str = request.POST.get('scheduled_date')
    scheduled_time_str = request.POST.get('scheduled_time')

    # Parse date and time
    try:
        scheduled_date = parse_date(scheduled_date_str) if scheduled_date_str else None
        scheduled_time = parse_time(scheduled_time_str) if scheduled_time_str else None
        if not scheduled_date or not scheduled_time:
            return JsonResponse({'success': False, 'error': 'Invalid date or time'}, status=400)
    except Exception:
        return JsonResponse({'success': False, 'error': 'Invalid date/time format'}, status=400)

    # Update appointment - mark as completed when practitioner approves
    appt.status = Appointment.STATUS_COMPLETED
    appt.practitioner_notes = notes
    appt.scheduled_date = scheduled_date
    appt.scheduled_time = scheduled_time
    appt.approved_at = appt.approved_at or timezone.now()
    appt.completed_at = timezone.now()
    appt.save(update_fields=['status', 'practitioner_notes', 'scheduled_date', 'scheduled_time', 'approved_at', 'completed_at'])

    # Mark ALL practitioner's notifications related to this appointment as read
    Notification.objects.filter(
        appointment=appt, recipient=appt.practitioner, is_read=False
    ).update(is_read=True)

    # Send notification to patient
    try:
        practitioner_name = request.user.get_full_name() or request.user.username
        scheduled_date_str = appt.scheduled_date.strftime("%B %d, %Y") if appt.scheduled_date else (appt.requested_date.strftime("%B %d, %Y") if appt.requested_date else "TBD")
        scheduled_time_str = appt.scheduled_time.strftime("%I:%M %p") if appt.scheduled_time else (appt.requested_time.strftime("%I:%M %p") if appt.requested_time else "TBD")
        
        notif_message = (
            f"Hello {appt.patient.get_full_name() or appt.patient.username},\n\n"
            f"Great news! Your appointment with Dr. {practitioner_name} has been approved and completed.\n\n"
            f"Appointment Details:\n"
            f"• Date: {scheduled_date_str}\n"
            f"• Time: {scheduled_time_str}\n"
            f"• Reason: {appt.reason or 'Not specified'}\n"
        )
        
        if notes:
            notif_message += f"\nPractitioner Notes:\n{notes}\n"
        
        notif_message += f"\nThank you for choosing Handzon Diet Therapy Consult!"

        Notification.objects.create(
            recipient=appt.patient,
            sender=request.user,
            appointment=appt,
            subject=f"Appointment #{appt.pk} Approved & Completed",
            message=notif_message,
            is_read=False
        )

        # Send email to patient
        if appt.patient.email:
            # Create email message
            email_subject = f"Appointment Approved & Completed — #{appt.pk}"
            email_body = (
                f"Hello {appt.patient.get_full_name() or appt.patient.username},\n\n"
                f"Your appointment with Dr. {practitioner_name} has been approved and completed.\n\n"
                f"Appointment Details:\n"
                f"Date: {scheduled_date_str}\n"
                f"Time: {scheduled_time_str}\n"
                f"Reason: {appt.reason or 'Not specified'}\n"
            )
            
            if notes:
                email_body += f"\nPractitioner Notes:\n{notes}\n"
            
            email_body += "\nThank you for choosing Handzon Diet Therapy Consult!\n\n"
            email_body += "You can view this appointment and all your notifications in your dashboard.\n\n"
            email_body += "-- Handzon Team"
            
            # Try to use HTML template if available
            try:
                email_html = render_to_string("appointment_approved_email.html", {
                    "patient": appt.patient,
                    "practitioner": request.user,
                    "appointment": appt,
                    "notes": notes,
                    "scheduled_date": scheduled_date_str,
                    "scheduled_time": scheduled_time_str
                })
            except Exception:
                # If template doesn't exist, use plain text
                email_html = None
            
            send_mail(
                subject=email_subject,
                message=email_body,
                from_email=settings.DEFAULT_FROM_EMAIL,
                recipient_list=[appt.patient.email],
                fail_silently=False,  # Changed to False to catch email errors
                html_message=email_html
            )
            logger.info(f"Email sent successfully to {appt.patient.email} for appointment #{appt.pk}")
    except Exception as e:
        # Log exception properly
        logger.exception("Failed to send notification/email to patient for appointment %s: %s", appt.pk, str(e))
        # Don't fail the request if notification/email fails, but log it

    # Recompute counts for practitioner's dashboard
    unread_total = Notification.objects.filter(recipient=request.user, is_read=False).count()
    unread_appointment = Notification.objects.filter(recipient=request.user, appointment__isnull=False, is_read=False).count()
    total_notifications = Notification.objects.filter(recipient=request.user).count()

    # Always return JSON for AJAX requests
    return JsonResponse({
        'success': True,
        'appointment_id': appt.pk,
        'unread_total': unread_total,
        'unread_appointment': unread_appointment,
        'total_notifications': total_notifications,
        'new_status': appt.status,
        'message': "Appointment approved and moved to completed. Patient notified."
    })


@login_required
@require_POST
def delete_appointment(request, appointment_id):
    """
    Delete a completed appointment.
    Only practitioners can delete their own appointments.
    """
    if not is_health_practitioner(request.user):
        return JsonResponse({'success': False, 'error': 'Forbidden'}, status=403)
    
    try:
        appt = get_object_or_404(Appointment, id=appointment_id, practitioner=request.user)
        
        # Only allow deletion of completed appointments
        if appt.status != Appointment.STATUS_COMPLETED:
            return JsonResponse({'success': False, 'error': 'Only completed appointments can be deleted'}, status=400)
        
        appointment_pk = appt.pk
        appt.delete()
        
        return JsonResponse({
            'success': True,
            'message': 'Appointment deleted successfully.',
            'appointment_id': appointment_pk
        })
    except Exception as e:
        logger.exception("Failed to delete appointment %s", appointment_id)
        return JsonResponse({'success': False, 'error': 'Could not delete appointment'}, status=500)


@login_required(login_url='login')
@require_http_methods(["GET", "POST"])
@ensure_csrf_cookie
def consultation(request):
    """
    GET: render consultation.html with practitioners from UserInfo (health_practitioner + super_admin)
    POST: handle booking form (expects professional_id, patient_name, patient_email, patient_phone, date, appointment_time, ...)
    """

    # ------------------ GET: render practitioners ------------------
    if request.method == "GET":
        # select user accounts for UserInfo entries with desired roles
        userinfos = UserInfo.objects.filter(role__in=['health_practitioner', 'super_admin']).select_related('user')
        # collect User objects (only those with a related user)
        practitioners = [ui.user for ui in userinfos if ui.user is not None]

        # Generate time slots from 9:00 AM to 10:00 PM every 30 minutes
        time_slots = []
        start = datetime.strptime("09:00", "%H:%M")
        end = datetime.strptime("22:00", "%H:%M")
        current = start
        while current <= end:
            display = current.strftime("%I:%M %p")  # e.g., 09:00 AM
            value = current.strftime("%H:%M")       # 24-hour format for form
            time_slots.append({'value': value, 'display': display})
            current += timedelta(minutes=30)

        return render(request, 'consultation.html', {
            'practitioners': practitioners,
            'time_slots': time_slots,
        })

    # ------------------ POST: process booking ------------------
    # collect POST fields
    professional_id = request.POST.get('professional_id')
    professional_name = request.POST.get('professional_name', '').strip()
    patient_name = request.POST.get('patient_name', '').strip()
    patient_email = request.POST.get('patient_email', '').strip()
    patient_phone = request.POST.get('patient_phone', '').strip()
    date_str = request.POST.get('date')
    time_str = request.POST.get('appointment_time')
    consultation_type = request.POST.get('consultation_type', '')
    appointment_reason = request.POST.get('appointment_reason', '')

    # minimal validation
    if not (professional_id and patient_name and patient_email and date_str and time_str):
        messages.error(request, "Please fill all required fields.")
        return redirect(reverse('consultation') + '?booked=0')

    # find practitioner user by id (preferred)
    try:
        practitioner_user = User.objects.get(pk=int(professional_id))
    except Exception:
        # fallback: try to find via UserInfo by matching professional_name
        practitioner_user = None
        if professional_name:
            ui = UserInfo.objects.filter(first_name__icontains=professional_name.split()[0]) \
                                 .select_related('user').first()
            if ui:
                practitioner_user = ui.user

    if practitioner_user is None:
        messages.error(request, "Selected practitioner not found. Please try again.")
        return redirect(reverse('consultation') + '?booked=0')

    # determine patient user: prefer authenticated user, otherwise find/create lightweight user by email
    if request.user.is_authenticated:
        patient_user = request.user
    else:
        patient_user = User.objects.filter(email__iexact=patient_email).first()
        if not patient_user:
            # create lightweight user with unusable password
            username_base = (patient_name.replace(" ", "_")[:150] or patient_email.split("@")[0])
            username = username_base
            i = 1
            while User.objects.filter(username=username).exists():
                username = f"{username_base}{i}"
                i += 1
            # create user with no usable password (so login not possible until set)
            patient_user = User.objects.create_user(username=username, email=patient_email, password=None)
            if " " in patient_name:
                first, last = patient_name.split(" ", 1)
                patient_user.first_name = first
                patient_user.last_name = last
            else:
                patient_user.first_name = patient_name
            patient_user.save()

    # parse date/time separately (Appointment expects DateField & TimeField)
    try:
        date_obj = parse_date(date_str)
        time_obj = parse_time(time_str)
        if date_obj is None or time_obj is None:
            raise ValueError("Invalid date/time")
    except Exception:
        messages.error(request, "Invalid date or time format.")
        return redirect(reverse('consultation') + '?booked=0')
    
    

    # create the appointment (status pending)
    appt = Appointment.objects.create(
        practitioner=practitioner_user,
        patient=patient_user,
        requested_date=date_obj,
        requested_time=time_obj,
        reason=appointment_reason or consultation_type,
        status=Appointment.STATUS_PENDING,
    )

    # create notification for practitioner (initial request) but mark read so it doesn't count until admin approves
    try:
        Notification.objects.create(
            recipient=practitioner_user,
            sender=patient_user if request.user.is_authenticated else None,
            appointment=appt,
            subject=f"New appointment request (#{appt.pk})",
            message=f"New appointment requested by {patient_name} for {date_obj} at {time_obj}. Reason: {appointment_reason}",
            is_read=True  # don't surface until admin approves
        )
    except Exception:
        # continue even if notification creation fails
        pass

    # notify all super admins (UserInfo.role == 'super_admin')
    super_admin_infos = UserInfo.objects.filter(role='super_admin').select_related('user')
    admin_emails = []
    for ui in super_admin_infos:
        if ui.user:
            try:
                Notification.objects.create(
                    recipient=ui.user,
                    sender=patient_user if request.user.is_authenticated else None,
                    appointment=appt,
                    subject=f"New appointment pending approval (#{appt.pk})",
                    message=f"Appointment requested for {practitioner_user.get_full_name() or practitioner_user.username} by {patient_name} ({patient_email})."
                )
                if ui.user.email:
                    admin_emails.append(ui.user.email)
            except Exception:
                pass

    # synchronous emails (Mailpit will receive them in dev)
    try:
        # to practitioner
        if practitioner_user.email:
            subject = f"New Appointment Request — #{appt.pk}"
            text_body = (
                f"Hello {practitioner_user.get_full_name() or practitioner_user.username},\n\n"
                f"You have a new appointment request.\n\n"
                f"Patient: {patient_name}\n"
                f"Email: {patient_email}\n"
                f"Phone: {patient_phone}\n"
                f"Requested: {date_obj} at {time_obj}\n"
                f"Reason: {appointment_reason}\n\n"
                "Please wait for admin approval. After admin approves, you will be able to respond on your dashboard.\n\n"
                "-- Handzon"
            )
            send_mail(subject, text_body, settings.DEFAULT_FROM_EMAIL, [practitioner_user.email], fail_silently=True)

        # to super admins (single email to all)
        if admin_emails:
            admin_subject = f"New Appointment Pending Approval — #{appt.pk}"
            admin_text = (
                f"Appointment requested for {practitioner_user.get_full_name() or practitioner_user.username} by {patient_name} ({patient_email}).\n"
                "Please review and approve in the admin dashboard."
            )
            send_mail(admin_subject, admin_text, settings.DEFAULT_FROM_EMAIL, admin_emails, fail_silently=True)
    except Exception:
        pass

    # finished — redirect with success query so your JS shows an alert
    return redirect(reverse('consultation') + '?booked=1')


@login_required(login_url=reverse_lazy('admin_login'))
@user_passes_test(is_super_admin, login_url=reverse_lazy('admin_login'))
def admin_users(request):
    """Admin view to manage all users."""
    users = UserInfo.objects.filter(role='patient').select_related('user').order_by('-user__date_joined')
    paginator = Paginator(users, 20)  # Show 20 users per page
    page_number = request.GET.get('page')
    page_obj = paginator.get_page(page_number)

    context = {
        'page_obj': page_obj,
        'total_users': users.count(),
    }
    return render(request, 'admin_users.html', context)


@login_required(login_url=reverse_lazy('admin_login'))
@user_passes_test(is_super_admin, login_url=reverse_lazy('admin_login'))
def admin_appointments(request):
    """Admin view to manage all appointments."""
    appointments = Appointment.objects.all().select_related('patient', 'practitioner').order_by('-created_at')
    paginator = Paginator(appointments, 20)  # Show 20 appointments per page
    page_number = request.GET.get('page')
    page_obj = paginator.get_page(page_number)

    context = {
        'page_obj': page_obj,
        'total_appointments': appointments.count(),
    }
    return render(request, 'admin_appointments.html', context)


@login_required(login_url=reverse_lazy('admin_login'))
@user_passes_test(is_super_admin, login_url=reverse_lazy('admin_login'))
def admin_reports(request):
    """Admin view for reports and analytics."""
    # Basic statistics
    total_users = User.objects.count()
    total_practitioners = UserInfo.objects.filter(role='health_practitioner').count()
    active_practitioners = UserInfo.objects.filter(role='health_practitioner', is_approved=True).count()
    total_appointments = Appointment.objects.count()
    pending_appointments = Appointment.objects.filter(status=Appointment.STATUS_PENDING).count()
    completed_appointments = Appointment.objects.filter(status=Appointment.STATUS_COMPLETED).count()

    # Recent appointments (last 30 days)
    thirty_days_ago = timezone.now() - timedelta(days=30)
    recent_appointments = Appointment.objects.filter(created_at__gte=thirty_days_ago).count()

    context = {
        'total_users': total_users,
        'total_practitioners': total_practitioners,
        'active_practitioners': active_practitioners,
        'total_appointments': total_appointments,
        'pending_appointments': pending_appointments,
        'completed_appointments': completed_appointments,
        'recent_appointments': recent_appointments,
    }
    return render(request, 'admin_reports.html', context)


@login_required(login_url=reverse_lazy('admin_login'))
@user_passes_test(is_super_admin, login_url=reverse_lazy('admin_login'))
@require_POST
def admin_settings(request):
    """Handle admin settings updates."""
    # Process the settings form
    site_name = request.POST.get('site_name', 'Handzon')
    timezone_setting = request.POST.get('timezone', 'UTC')
    contact_email = request.POST.get('contact_email', 'admin@handzon.com')
    email_notifications = request.POST.get('email_notifications') == 'on'
    sms_notifications = request.POST.get('sms_notifications') == 'on'
    appointment_reminders = request.POST.get('appointment_reminders') == 'on'
    appointment_duration = request.POST.get('appointment_duration', '45')
    working_hours_start = request.POST.get('working_hours_start', '09:00')
    working_hours_end = request.POST.get('working_hours_end', '17:00')
    session_timeout = request.POST.get('session_timeout', '60')
    two_factor_auth = request.POST.get('two_factor_auth') == 'on'
    password_complexity = request.POST.get('password_complexity') == 'on'

    # Here you would save these settings to a model or configuration
    # For now, we'll just acknowledge the settings were received
    messages.success(request, 'Settings updated successfully.')
    return redirect('admin_dashboard')


@login_required
@require_POST
def mark_message_read(request, message_id):
    try:
        msg = ContactMessage.objects.get(id=message_id)
        if not msg.is_read:
            msg.is_read = True
            msg.save()
        
        unread_count = ContactMessage.objects.filter(is_read=False).count()
        return JsonResponse({'success': True, 'unread_count': unread_count})
    except ContactMessage.DoesNotExist:
        return JsonResponse({'success': False, 'error': 'Message not found'}, status=404)
