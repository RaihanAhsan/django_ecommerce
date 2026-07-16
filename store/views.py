from django.shortcuts import render, get_object_or_404, redirect
from django.http import JsonResponse
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.views.decorators.http import require_POST
import uuid

from .models import Product, Category, Cart, CartItem, Order, OrderItem

def get_cart(request):
    """Get or create cart for current user/session"""
    if request.user.is_authenticated:
        cart, created = Cart.objects.get_or_create(user=request.user)
    else:
        session_key = request.session.session_key
        if not session_key:
            request.session.create()
            session_key = request.session.session_key
        cart, created = Cart.objects.get_or_create(session_key=session_key)
    return cart


def product_list(request):
    products = Product.objects.filter(is_active=True)
    categories = Category.objects.all()
    
    category_slug = request.GET.get('category')
    if category_slug:
        category = get_object_or_404(Category, slug=category_slug)
        products = products.filter(category=category)
    
    context = {
        'products': products,
        'categories': categories,
    }
    return render(request, 'store/product_list.html', context)


def product_detail(request, slug):
    product = get_object_or_404(Product, slug=slug, is_active=True)
    cart = get_cart(request)
    in_cart = cart.items.filter(product=product).exists()
    
    context = {
        'product': product,
        'in_cart': in_cart,
    }
    return render(request, 'store/product_detail.html', context)


@require_POST
def add_to_cart(request, product_id):
    product = get_object_or_404(Product, id=product_id, is_active=True)
    cart = get_cart(request)
    
    cart_item, created = CartItem.objects.get_or_create(
        cart=cart,
        product=product,
        defaults={'quantity': 1}
    )
    if not created:
        cart_item.quantity += 1
        cart_item.save()
    
    return JsonResponse({
        'success': True,
        'total_items': cart.get_total_items(),
        'message': f'{product.name} added to cart'
    })


@require_POST
def update_cart(request, item_id):
    cart_item = get_object_or_404(CartItem, id=item_id)
    # Verify cart belongs to user/session
    cart = get_cart(request)
    if cart_item.cart != cart:
        return JsonResponse({'success': False, 'message': 'Invalid cart item'})
    
    action = request.POST.get('action')
    if action == 'increase':
        cart_item.quantity += 1
    elif action == 'decrease':
        cart_item.quantity -= 1
        if cart_item.quantity <= 0:
            cart_item.delete()
            return JsonResponse({'success': True, 'removed': True})
    elif action == 'remove':
        cart_item.delete()
        return JsonResponse({'success': True, 'removed': True})
    
    cart_item.save()
    return JsonResponse({
        'success': True,
        'total': float(cart_item.get_total()),
        'cart_total': float(cart.get_total()),
        'total_items': cart.get_total_items(),
    })


def cart_detail(request):
    cart = get_cart(request)
    context = {'cart': cart}
    return render(request, 'store/cart.html', context)


@login_required
def checkout(request):
    cart = get_cart(request)
    
    if cart.items.count() == 0:
        messages.warning(request, 'Your cart is empty')
        return redirect('store:cart')
    
    if request.method == 'POST':
        # Create order
        order = Order.objects.create(
            user=request.user,
            email=request.POST.get('email'),
            phone=request.POST.get('phone'),
            address=request.POST.get('address'),
            city=request.POST.get('city'),
            postal_code=request.POST.get('postal_code'),
            total_amount=cart.get_total(),
            status='PENDING'
        )
        
        # Create order items
        for item in cart.items.all():
            OrderItem.objects.create(
                order=order,
                product=item.product,
                quantity=item.quantity,
                price=item.product.price
            )
        
        # Clear cart
        cart.items.all().delete()
        
        # Redirect to payment
        return redirect('payment:initiate', order_id=order.id)
    
    context = {'cart': cart}
    return render(request, 'store/checkout.html', context)