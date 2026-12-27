"""
OTP-based passwordless login views for the user_admin dashboard.

Exports:
  otp_request — email form → generates OTP → sends email → redirects to verify
  otp_verify  — code form → validates token → logs user in
"""
import logging

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import get_user_model, login
from django.core.cache import cache
from django.core.mail import BadHeaderError, send_mail
from django.shortcuts import redirect, render
from django.template.loader import render_to_string

from apps.db.models import OTPToken

logger = logging.getLogger(__name__)

User = get_user_model()


def otp_request(request):
    """
    Display an email form (GET) or generate and send an OTP (POST).

    On POST: validates the email, enforces a rate limit of 5 attempts per
    IP+email in 10 minutes, auto-creates the user if new, generates an
    OTPToken, sends the code via email, stores the user PK in the session,
    and redirects to the verify page.
    """
    if request.method == 'POST':
        email = request.POST.get('email', '').strip().lower()
        if not email:
            messages.error(request, 'Please enter your email address.')
            return render(request, 'user_admin/otp_request.html')

        ip = request.META.get(
            'HTTP_X_FORWARDED_FOR', request.META.get('REMOTE_ADDR', ''),
        ).split(',')[0].strip()
        rate_key = f'otp_rate_{ip}_{email}'
        attempts = cache.get(rate_key, 0)
        if attempts >= 5:
            messages.error(request, 'Too many attempts. Please wait 10 minutes before trying again.')
            return render(request, 'user_admin/otp_request.html')
        cache.set(rate_key, attempts + 1, 600)

        user, created = User.objects.get_or_create(
            email=email,
            defaults={'username': email, 'is_staff': False},
        )
        if created:
            user.set_unusable_password()
            user.save()

        otp = OTPToken.objects.create(user=user)
        try:
            html_body = render_to_string('user_admin/otp_email.html', {
                'token': otp.token,
                'site_url': getattr(settings, 'SITE_URL', ''),
            })
            send_mail(
                subject='Your InvoLab sign-in code',
                message=f'Your sign-in code is: {otp.token}\nIt expires in 10 minutes.',
                from_email=settings.DEFAULT_FROM_EMAIL,
                recipient_list=[email],
                html_message=html_body,
                fail_silently=False,
            )
        except (BadHeaderError, OSError, Exception) as e:
            logger.error('OTP email failed for %s: %s', email, e)
            otp.delete()
            if created:
                user.delete()
            messages.error(request, 'Could not send the code. Please try again in a moment.')
            return render(request, 'user_admin/otp_request.html')

        request.session['otp_user_id'] = user.pk
        return redirect('otp_verify')

    return render(request, 'user_admin/otp_request.html')


def otp_verify(request):
    """
    Display the OTP code form (GET) or verify a submitted code (POST).

    Requires otp_user_id in the session (set by otp_request). On valid token:
    marks the token used, logs the user in via EmailBackend, and redirects
    superusers to settings.SUPERUSER_HOME_URL and everyone else to /user_admin/.
    """
    user_id = request.session.get('otp_user_id')
    if not user_id:
        return redirect('otp_request')

    if request.method == 'POST':
        ip = request.META.get(
            'HTTP_X_FORWARDED_FOR', request.META.get('REMOTE_ADDR', ''),
        ).split(',')[0].strip()
        verify_key = f'otp_verify_{ip}_{user_id}'
        attempts = cache.get(verify_key, 0)
        if attempts >= 10:
            messages.error(request, 'Too many attempts. Please request a new code.')
            return render(request, 'user_admin/otp_verify.html')
        cache.set(verify_key, attempts + 1, 600)

        token = request.POST.get('token', '').strip()
        otp = OTPToken.objects.filter(
            user_id=user_id, token=token, is_used=False,
        ).last()

        if otp and otp.is_valid():
            otp.is_used = True
            otp.save()
            user = otp.user
            login(request, user, backend='apps.db.backends.EmailBackend')
            request.session.pop('otp_user_id', None)
            if user.is_superuser:
                return redirect(settings.SUPERUSER_HOME_URL)
            return redirect('/user_admin/')
        else:
            messages.error(request, 'Invalid or expired OTP.')

    return render(request, 'user_admin/otp_verify.html')
