from django.core.management.base import BaseCommand
from store.models import Category, Product

class Command(BaseCommand):
    help = 'Seed database with sample data'

    def handle(self, *args, **kwargs):
        # Create categories
        categories = [
            {'name': 'Elektronik', 'slug': 'elektronik'},
            {'name': 'Fashion', 'slug': 'fashion'},
            {'name': 'Makanan', 'slug': 'makanan'},
        ]
        
        for cat in categories:
            Category.objects.get_or_create(**cat)
        
        # Create products
        products = [
            {'name': 'Smartphone', 'slug': 'smartphone', 'price': 5000000, 'stock': 10},
            {'name': 'Laptop', 'slug': 'laptop', 'price': 15000000, 'stock': 5},
            {'name': 'Headphone', 'slug': 'headphone', 'price': 500000, 'stock': 20},
        ]
        
        electronics = Category.objects.get(slug='elektronik')
        for prod in products:
            Product.objects.get_or_create(
                category=electronics,
                name=prod['name'],
                defaults={
                    'slug': prod['slug'],
                    'price': prod['price'],
                    'stock': prod['stock'],
                    'description': f'Product {prod["name"]}'
                }
            )
        
        self.stdout.write(self.style.SUCCESS('Data seeded successfully!'))