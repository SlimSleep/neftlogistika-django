from django.contrib import admin
from django.urls import path, include

handler403 = 'core.views.handler403'

urlpatterns = [
    path('admin/', admin.site.urls),
    path('', include('core.urls')),
]
