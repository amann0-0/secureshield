from django.contrib import admin
from .models import LoginAttempt, LoginActivity

admin.site.register(LoginAttempt)
admin.site.register(LoginActivity)