from django.urls import path
from . import views

app_name = 'payment'

urlpatterns = [
    path('initiate/<int:order_id>/', views.initiate_payment, name='initiate'),
    path('success/', views.payment_success, name='success'),
    path('failure/', views.payment_failure, name='failure'),
    path('webhook/', views.payment_webhook, name='webhook'),
]