"""
URL configuration for handzon project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/5.1/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""
from django.contrib import admin
from django.urls import path, include
from handz import views
from django.conf import settings
from django.conf.urls.static import static

urlpatterns = [
   
    path('', views.index, name='index'), 
    path('index/', views.index, name='index'),
    path('consultation/', views.consultation, name='consultation'),
    path('dashboard/', views.dashboard, name='dashboard'),
    path('service1/', views.service1, name='service1'),
    path('service2/', views.service2, name='service2'),
    path('bmi/', views.bmi, name='bmi'),
    path('about/', views.about, name='about'),
    path('contact/', views.contact, name='contact'),
    path('login/', views.login, name='login'),
    path('logout/', views.logout, name='logout'),
    path('sign_up_page/', views.sign_up_page, name='sign_up_page'),
    path('verify_code/', views.verify_code_page, name='verify_code_page'),
    # path('forgot_password/', views.forgot_password, name='forgot_password'),
    # path('reset_password/', views.reset_password, name='reset_password'),
    path('admin_signup/', views.admin_signup, name='admin_signup'),
    path('admin_login/', views.admin_login, name='admin_login'),
    path('admin_dashboard/', views.admin_dashboard, name='admin_dashboard'),
    path('mark-message-read/<int:message_id>/', views.mark_message_read, name='mark_message_read'),
    path('admin/update-profile/', views.admin_update_profile, name='admin_update_profile'),
    path('practitioner/update-profile/', views.practitioner_update_profile, name='practitioner_update_profile'),
    path('practitioner/update-settings/', views.practitioner_update_settings, name='practitioner_update_settings'),
    path('admin/approve-practitioner/<int:userinfo_id>/', views.approve_practitioner, name='approve_practitioner'),
    path('admin/reject-practitioner/<int:userinfo_id>/', views.reject_practitioner, name='reject_practitioner'),
    path('admin/delete-practitioner/<int:userinfo_id>/', views.delete_practitioner, name='delete_practitioner'),    
    path('admin/signup/practitioner/verify/', views.practitioner_verify_code, name='practitioner_verify_code'),
    path('admin/signup/practitioner/resend-code/', views.resend_verification_code, name='resend_verification_code'),
    path('admin/approve-appointment/<int:appt_id>/', views.admin_approve_appointment, name='admin_approve_appointment'),
    path('admin/reject-appointment/<int:appt_id>/', views.admin_reject_appointment, name='admin_reject_appointment'),
    path('admin/users/', views.admin_users, name='admin_users'),
    path('admin/appointments/', views.admin_appointments, name='admin_appointments'),
    path('admin/reports/', views.admin_reports, name='admin_reports'),
    path('admin/settings/', views.admin_settings, name='admin_settings'),
    path('practitioner/dashboard/', views.practitioner_dashboard, name='practitioner_dashboard'),
    path('practitioner/appointment/action/', views.handle_appointment_action, name='handle_appointment_action'),
    path('practitioner/appointment/schedule/', views.schedule_appointment, name='schedule_appointment'),
    path('practitioner/send-notification/', views.send_notification, name='send_notification'),
    path('notifications/mark-read/<int:notif_id>/', views.mark_notification_read, name='mark_notification_read'),
    path('appointments/<int:pk>/practitioner-approve/', views.practitioner_approve, name='practitioner_approve'),
    path('appointments/<int:appointment_id>/delete/', views.delete_appointment, name='delete_appointment'),
]


if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
