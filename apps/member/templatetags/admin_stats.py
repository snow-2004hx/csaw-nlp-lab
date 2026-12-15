"""管理端仪表盘用的小工具标签：统计数量、当前积分周期。"""

from datetime import date

from django import template
from django.apps import apps as django_apps
from django.utils import timezone

register = template.Library()


def _cycle_year(today=None):
    today = today or timezone.localdate()
    return today.year if today.month >= 9 else today.year - 1


@register.simple_tag
def model_count(app_label, model_name):
    """返回某个模型的总条数，模型不存在时返回 0。"""
    try:
        model = django_apps.get_model(app_label, model_name)
    except LookupError:
        return 0
    return model.objects.count()


@register.simple_tag
def cycle_label():
    """当前积分周期，如 2026-2027 学年。"""
    year = _cycle_year()
    return f"{year}-{year + 1} 学年"


@register.simple_tag
def cycle_range():
    """当前积分周期起止日期，如 2026.09.01 — 2027.08.31。"""
    year = _cycle_year()
    return f"{year}.09.01 — {year + 1}.08.31"


@register.simple_tag
def cycle_points_count():
    """本学年录入的积分记录条数。"""
    from apps.member.models import PointsRecord

    year = _cycle_year()
    return PointsRecord.objects.filter(
        happened_on__gte=date(year, 9, 1), happened_on__lte=date(year + 1, 8, 31)
    ).count()


@register.simple_tag
def verify_pending_count():
    """待审核的墙友认证申请条数。"""
    from apps.member.models import MemberVerification, VERIFY_STATUS_PENDING

    return MemberVerification.objects.filter(status=VERIFY_STATUS_PENDING).count()
