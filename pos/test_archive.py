"""Архив: столы за 7 дней и навынос за 3 дня, по дням. Кнопка «Архив» в панели профиля кассира и владельца."""
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from menu.models import Category, Dish

from .models import Hall, Order, OrderItem, Table

User = get_user_model()


class ArchiveTests(TestCase):
    def setUp(self):
        self.cashier = User.objects.create_user(username="kassa_ar", password="pass12345", role="cashier")
        self.waiter = User.objects.create_user(username="ofi_ar", password="pass12345", role="waiter")
        self.table = Table.objects.create(hall=Hall.objects.create(name="Kabina"), number="2")
        self.dish = Dish.objects.create(category=Category.objects.create(name="Taom"), name="Plov", price=30000)

    def order(self, days_ago=0, **kwargs):
        kwargs.setdefault("table", self.table)
        order = Order.objects.create(waiter=self.waiter, **kwargs)
        OrderItem.objects.create(order=order, dish=self.dish, quantity=1)
        Order.objects.filter(id=order.id).update(
            created_at=timezone.now() - timedelta(days=days_ago), status=Order.Status.PAID)
        return order

    def test_profile_menu_has_archive_for_cashier_not_waiter(self):
        self.client.force_login(self.cashier)
        page = self.client.get(reverse("table_map")).content.decode()
        self.assertIn(reverse("archive"), page[page.index('id="app-drawer"'):])
        self.client.force_login(self.waiter)
        self.assertEqual(self.client.get(reverse("archive")).status_code, 403)

    def test_table_archive_shows_seven_days_by_day(self):
        recent, older, too_old = self.order(0), self.order(3), self.order(8)
        Order.objects.create(table=self.table, waiter=self.waiter)  # пустой черновик не показывается
        self.client.force_login(self.cashier)
        tiles = self.client.get(reverse("archive")).content.decode()
        self.assertIn(reverse("archive_table", args=[self.table.id]), tiles)
        response = self.client.get(reverse("archive_table", args=[self.table.id]))
        days = response.context["days"]
        self.assertEqual([[o.id for o in orders] for _day, orders, _paid in days], [[recent.id], [older.id]])
        self.assertNotIn(reverse("order_view", args=[too_old.id]), response.content.decode())

    def test_takeaway_archive_shows_three_days(self):
        fresh = self.order(1, table=None, order_type=Order.OrderType.TAKEAWAY)
        stale = self.order(4, table=None, order_type=Order.OrderType.TAKEAWAY)
        at_table = self.order(0)
        self.client.force_login(self.cashier)
        page = self.client.get(reverse("archive") + "?tab=takeaway").content.decode()
        self.assertIn(reverse("order_view", args=[fresh.id]), page)
        self.assertNotIn(reverse("order_view", args=[stale.id]), page)
        self.assertNotIn(reverse("order_view", args=[at_table.id]), page)

    def test_tables_screen_has_no_takeaway_list(self):
        self.order(5, table=None, order_type=Order.OrderType.TAKEAWAY)
        self.client.force_login(self.cashier)
        self.assertEqual(self.client.get(reverse("table_map")).context["counter_orders"], [])
