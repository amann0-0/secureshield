from django.shortcuts import render, redirect
import random
from datetime import timedelta

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.core.mail import send_mail
from django.utils import timezone

from .forms import RegisterForm
from .models import LoginAttempt, LoginActivity


# 🔍 Get client IP
def get_client_ip(request):
    x_forwarded_for = request.META.get('HTTP_X_FORWARDED_FOR')
    if x_forwarded_for:
        return x_forwarded_for.split(',')[0]
    return request.META.get('REMOTE_ADDR')


# 📝 Register
def register_view(request):
    if request.method == 'POST':
        form = RegisterForm(request.POST)
        if form.is_valid():
            form.save()
            messages.success(request, "Registration successful. Please log in.")
            return redirect('login')
    else:
        form = RegisterForm()
    return render(request, 'accounts/register.html', {'form': form})


# 🔐 Login with OTP generation
def login_view(request):
    error = None

    if request.method == 'POST':
        username = request.POST.get('username', '').strip()
        password = request.POST.get('password', '')

        attempt, _ = LoginAttempt.objects.get_or_create(username=username)

        # Block check
        if attempt.blocked_until and attempt.blocked_until > timezone.now():
            error = f"Account blocked until {attempt.blocked_until.strftime('%H:%M:%S')}"
            return render(request, 'accounts/login.html', {'error': error})

        user = authenticate(request, username=username, password=password)

        if user is not None:
            # Reset attempts
            attempt.failed_attempts = 0
            attempt.blocked_until = None
            attempt.last_ip = get_client_ip(request)
            attempt.last_user_agent = request.META.get('HTTP_USER_AGENT', '')
            attempt.save()

            # Generate OTP
            otp = str(random.randint(100000, 999999))

            # Save in session
            request.session['otp'] = otp
            request.session['otp_user_id'] = user.id
            request.session['otp_expires_at'] = (timezone.now() + timedelta(minutes=5)).timestamp()
            request.session.set_expiry(600)

            print("OTP (for testing):", otp)  # 👈 shows in terminal

            # Send OTP (console or email)
            send_mail(
                subject='Your OTP for Smart Secure Login',
                message=f'Your OTP is {otp}. It expires in 5 minutes.',
                from_email=settings.DEFAULT_FROM_EMAIL,
                recipient_list=[user.email],
                fail_silently=True,
            )

            # Log activity
            LoginActivity.objects.create(
                user=user,
                ip_address=get_client_ip(request),
                user_agent=request.META.get('HTTP_USER_AGENT', ''),
                status='otp_sent'
            )

            return redirect('verify_otp')

        else:
            # Failed login
            attempt.failed_attempts += 1
            attempt.last_ip = get_client_ip(request)
            attempt.last_user_agent = request.META.get('HTTP_USER_AGENT', '')

            if attempt.failed_attempts >= 3:
                attempt.blocked_until = timezone.now() + timedelta(minutes=5)

            attempt.save()

            error = "Invalid username or password."

    return render(request, 'accounts/login.html', {'error': error})


# 🔢 OTP Verification
def verify_otp_view(request):
    error = None

    if request.method == 'POST':
        entered_otp = request.POST.get('otp', '').strip()
        saved_otp = request.session.get('otp')
        otp_expires_at = request.session.get('otp_expires_at')
        user_id = request.session.get('otp_user_id')

        print("ENTERED OTP:", entered_otp)
        print("SAVED OTP:", saved_otp)

        # Session expired
        if not saved_otp or not otp_expires_at or not user_id:
            error = "Session expired. Please login again."
            return render(request, 'accounts/otp.html', {'error': error})

        # OTP expired
        if timezone.now().timestamp() > otp_expires_at:
            error = "OTP expired."
            return render(request, 'accounts/otp.html', {'error': error})

        # OTP match
        if str(entered_otp) == str(saved_otp):
            from django.contrib.auth.models import User
            user = User.objects.get(id=user_id)

            login(request, user)

            # Clear session
            request.session.pop('otp', None)
            request.session.pop('otp_user_id', None)
            request.session.pop('otp_expires_at', None)

            messages.success(request, "Login successful!")

            # Log success
            LoginActivity.objects.create(
                user=user,
                ip_address=get_client_ip(request),
                user_agent=request.META.get('HTTP_USER_AGENT', ''),
                status='login_success'
            )

            return redirect('dashboard')
        else:
            error = "Invalid OTP"

    return render(request, 'accounts/otp.html', {'error': error})


# 🏠 Dashboard
@login_required
def dashboard_view(request):
    return render(request, 'accounts/dashboard.html')


# 📜 Activity logs
@login_required
def activity_logs_view(request):
    logs = LoginActivity.objects.filter(user=request.user).order_by('-created_at')
    return render(request, 'accounts/logs.html', {'logs': logs})


# 🚪 Logout
def logout_view(request):
    logout(request)
    return redirect('login')