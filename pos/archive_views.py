"""Архив заказов для кассира и владельца: по каждому столу за 7 дней, навынос и доставка за 3 дня, по дням."""
from datetime import datetime, time, timedelta

from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, render
from django.utils import timezone

from accounts.permissions import PAYMENT_ROLES, role_required

from .models import Hall, Order, Table

TABLE_DAYS = 7
TAKEAWAY_DAYS = 3


def _since(days):
    """Начало дня (days - 1) дней назад: «7 дней» — это сегодня и 6 предыдущих."""
    first_day = timezone.localdate() - timedelta(days=days - 1)
    return timezone.make_aware(datetime.combine(first_day, time.min))


def _archived(queryset, days):
    """Заказы за период без пустых черновиков (стол открыли и ничего не заказали)."""
    return (
        queryset.filter(created_at__gte=_since(days))
        .annotate(n_items=Count("items"))
        .filter(n_items__gt=0)
        .select_related("table__hall", "waiter")
        .prefetch_related("items__modifiers", "items__dish")
        .order_by("-created_at")
    )


def _by_day(orders):
    """[(дата, [заказы], сумма оплаченных)] — от сегодняшнего дня к старым."""
    days = {}
    for order in orders:
        days.setdefault(timezone.localtime(order.created_at).date(), []).append(order)
    result = []
    for day, day_orders in days.items():
        paid = sum((o.total for o in day_orders if o.status == Order.Status.PAID), 0)
        result.append((day, day_orders, paid))
    return result


@role_required(PAYMENT_ROLES)
def archive(request):
    tab = "takeaway" if request.GET.get("tab") == "takeaway" else "tables"
    context = {"tab": tab, "table_days": TABLE_DAYS, "takeaway_days": TAKEAWAY_DAYS}
    if tab == "tables":
        counts = {}
        for table_id in _archived(Order.objects.filter(order_type=Order.OrderType.DINE_IN).exclude(table=None),
                                  TABLE_DAYS).values_list("table_id", flat=True):
            counts[table_id] = counts.get(table_id, 0) + 1
        halls = list(Hall.objects.prefetch_related("tables"))
        for hall in halls:
            for table in hall.tables.all():
                table.archive_count = counts.get(table.id, 0)
        context["halls"] = halls
    else:
        orders = _archived(Order.objects.filter(~Q(order_type=Order.OrderType.DINE_IN) | Q(table=None)), TAKEAWAY_DAYS)
        context["days"] = _by_day(orders)
    return render(request, "pos/archive.html", context)


@role_required(PAYMENT_ROLES)
def archive_table(request, table_id):
    table = get_object_or_404(Table.objects.select_related("hall"), id=table_id)
    orders = _archived(Order.objects.filter(table=table, order_type=Order.OrderType.DINE_IN), TABLE_DAYS)
    return render(request, "pos/archive_table.html", {
        "table": table, "days": _by_day(orders), "table_days": TABLE_DAYS,
    })
