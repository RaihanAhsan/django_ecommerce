import json
import logging
import uuid
import requests
from django.shortcuts import render, get_object_or_404, redirect
from django.http import JsonResponse, HttpResponse
from django.views.decorators.csrf import csrf_exempt
from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required

from store.models import Order, OrderItem
from .models import PaymentLog

logger = logging.getLogger(__name__)

XENDIT_API_URL = "https://api.xendit.co"
XENDIT_SECRET_KEY = settings.XENDIT_SECRET_API_KEY

def initiate_payment(request, order_id):
    order = get_object_or_404(Order, id=order_id, user=request.user)
    
    if order.status != 'PENDING':
        messages.warning(request, 'This order is already processed')
        return redirect('store:product_list')
    
    # Buat Payment Request via Xendit API
    reference_id = f"order-{order.order_id}-{uuid.uuid4().hex[:8]}"
    
    payload = {
        "reference_id": reference_id,
        "type": "PAY",
        "country": "ID",
        "currency": "IDR",
        "request_amount": float(order.total_amount),
        "capture_method": "AUTOMATIC",
        "channel_code": "EWALLET",  # Ganti sesuai kebutuhan: OVO, DANA, LINKAJA, SHOPEEPAY, QRIS
        "channel_properties": {
            "success_return_url": settings.XENDIT_SUCCESS_URL,
            "failure_return_url": settings.XENDIT_FAILURE_URL,
        },
        "description": f"Payment for Order #{order.order_id}",
        "metadata": {
            "order_id": str(order.order_id),
            "user_id": str(order.user.id) if order.user else None
        }
    }
    
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Basic {XENDIT_SECRET_KEY}"
    }
    
    try:
        response = requests.post(
            f"{XENDIT_API_URL}/payment_requests",
            json=payload,
            headers=headers
        )
        response.raise_for_status()
        data = response.json()
        
        # Simpan log
        PaymentLog.objects.create(
            order=order,
            payment_request_id=data.get('payment_request_id', ''),
            status=data.get('status', 'PENDING'),
            amount=order.total_amount,
            payment_method=data.get('channel_code', ''),
            raw_response=data
        )
        
        order.payment_request_id = data.get('payment_request_id', '')
        order.payment_method = data.get('channel_code', '')
        order.save()
        
        # Cari redirect URL
        redirect_url = None
        for action in data.get('actions', []):
            if action.get('type') == 'REDIRECT_CUSTOMER':
                redirect_url = action.get('value')
                break
        
        if redirect_url:
            return redirect(redirect_url)
        else:
            return render(request, 'payment/payment_instructions.html', {
                'order': order,
                'payment_response': data
            })
            
    except requests.exceptions.RequestException as e:
        logger.error(f"Xendit API error: {e}")
        messages.error(request, f'Payment initialization failed: {str(e)}')
        return redirect('store:checkout')

def payment_success(request):
    payment_request_id = request.GET.get('payment_request_id')
    if payment_request_id:
        # Verifikasi status ke Xendit
        headers = {"Authorization": f"Basic {XENDIT_SECRET_KEY}"}
        try:
            resp = requests.get(
                f"{XENDIT_API_URL}/payment_requests/{payment_request_id}",
                headers=headers
            )
            if resp.status_code == 200:
                data = resp.json()
                status = data.get('status')
                order = Order.objects.filter(payment_request_id=payment_request_id).first()
                if order and status == 'SUCCEEDED':
                    order.status = 'PAID'
                    order.save()
                    PaymentLog.objects.filter(order=order, payment_request_id=payment_request_id).update(status='SUCCEEDED')
                    messages.success(request, 'Payment successful! Thank you for your order.')
                elif order:
                    messages.info(request, f'Payment status: {status}')
        except Exception as e:
            logger.error(f"Error verifying payment: {e}")
    
    return render(request, 'payment/success.html')

def payment_failure(request):
    payment_request_id = request.GET.get('payment_request_id')
    if payment_request_id:
        order = Order.objects.filter(payment_request_id=payment_request_id).first()
        if order:
            order.status = 'FAILED'
            order.save()
            PaymentLog.objects.filter(order=order, payment_request_id=payment_request_id).update(status='FAILED')
    messages.error(request, 'Payment was cancelled or failed. Please try again.')
    return render(request, 'payment/failure.html')

@csrf_exempt
def payment_webhook(request):
    if request.method != 'POST':
        return HttpResponse('Method not allowed', status=405)
    
    try:
        payload = json.loads(request.body)
        logger.info(f"Webhook received: {payload}")
        
        event_type = payload.get('event_type')
        data = payload.get('data', {})
        
        if event_type in ['PAYMENT_REQUEST.SUCCEEDED', 'PAYMENT_REQUEST.FAILED', 'PAYMENT_REQUEST.EXPIRED']:
            payment_request_id = data.get('id') or data.get('payment_request_id')
            status = data.get('status')
            
            if payment_request_id:
                order = Order.objects.filter(payment_request_id=payment_request_id).first()
                if order:
                    if status == 'SUCCEEDED':
                        order.status = 'PAID'
                    elif status == 'FAILED':
                        order.status = 'FAILED'
                    elif status == 'EXPIRED':
                        order.status = 'EXPIRED'
                    order.save()
                    PaymentLog.objects.filter(order=order, payment_request_id=payment_request_id).update(status=status)
                    logger.info(f"Order {order.order_id} updated to {order.status}")
        
        return JsonResponse({'status': 'ok'})
        
    except json.JSONDecodeError:
        logger.error("Invalid JSON payload")
        return JsonResponse({'status': 'error', 'message': 'Invalid JSON'}, status=400)
    except Exception as e:
        logger.error(f"Webhook error: {e}")
        return JsonResponse({'status': 'error', 'message': str(e)}, status=500)