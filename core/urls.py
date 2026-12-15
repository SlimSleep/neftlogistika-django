from django.urls import path
from django.contrib.auth.views import LoginView
from . import views

# Каждая строка сопоставляет адрес в браузере с функцией-представлением.
urlpatterns = [
    path('', views.dashboard, name='dashboard'),
    path(
        'login/',
        LoginView.as_view(template_name='login.html', redirect_authenticated_user=True),
        name='login',
    ),
    path('logout/', views.user_logout, name='logout'),
    path('delivery/', views.delivery, name='delivery'),
    path('sale/', views.sale, name='sale'),
    path('cards/', views.cards, name='cards'),
    path('report/', views.report, name='report'),
    path('report/export/', views.report_export, name='report_export'),
    path('drivers/', views.drivers, name='drivers'),
    path('trucks/', views.trucks, name='trucks'),
    path('trips/', views.trips, name='trips'),
    path('sensors/', views.sensors, name='sensors'),
    path('delivery/delete/<int:pk>/', views.delete_delivery, name='delete_delivery'),
    path('sale/delete/<int:pk>/', views.delete_sale, name='delete_sale'),
    path('cards/delete/<int:pk>/', views.delete_card, name='delete_card'),
    path('drivers/delete/<int:pk>/', views.delete_driver, name='delete_driver'),
    path('trucks/delete/<int:pk>/', views.delete_truck, name='delete_truck'),
    path('trips/delete/<int:pk>/', views.delete_trip, name='delete_trip'),
    path('sensors/delete/<int:pk>/', views.delete_sensor, name='delete_sensor'),
    path('trucks/toggle/<int:pk>/', views.toggle_truck, name='toggle_truck'),
    path('drivers/toggle/<int:pk>/', views.toggle_driver, name='toggle_driver'),
    path('trips/status/<int:pk>/', views.set_trip_status, name='set_trip_status'),
]
