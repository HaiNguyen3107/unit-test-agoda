"""
Lệnh fix role cho tất cả superuser đang có role = "customer".
Cách dùng: python manage.py fix_admin_role
"""

from django.core.management.base import BaseCommand
from accounts.models import CustomUser


class Command(BaseCommand):
    help = 'Đặt role="admin" cho tất cả superuser đang có role="customer"'

    def handle(self, *args, **options):
        updated = CustomUser.objects.filter(
            is_superuser=True, role="customer"
        ).update(role="admin")

        if updated:
            self.stdout.write(
                self.style.SUCCESS(f"✅ Đã cập nhật {updated} superuser(s) thành role='admin'.")
            )
        else:
            self.stdout.write(
                self.style.WARNING("⚠️ Không tìm thấy superuser nào cần cập nhật.")
            )

