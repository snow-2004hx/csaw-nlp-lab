from django.core.paginator import Paginator
from django.shortcuts import get_object_or_404, render

from .models import Activity


def activity_list(request):
    """活动列表：按活动日期倒序，每页 9 个。"""
    activities = Activity.objects.filter(is_published=True)
    page_obj = Paginator(activities, 9).get_page(request.GET.get("page"))
    return render(request, "activity/list.html", {"page_obj": page_obj})


def activity_detail(request, pk):
    """活动详情：附带上一篇 / 下一篇与其他活动推荐。"""
    activity = get_object_or_404(Activity, pk=pk, is_published=True)
    base = Activity.objects.filter(is_published=True).exclude(pk=pk)

    # 上一篇 = 日期更早的最近一场；下一篇 = 日期更晚的最近一场
    prev_activity = (
        base.filter(start_date__lt=activity.start_date)
        .order_by("-start_date", "-id")
        .first()
    )
    next_activity = (
        base.filter(start_date__gt=activity.start_date)
        .order_by("start_date", "id")
        .first()
    )
    others = base.exclude(pk__in=[a.pk for a in (prev_activity, next_activity) if a])[:3]

    return render(request, "activity/detail.html", {
        "activity": activity,
        "prev_activity": prev_activity,
        "next_activity": next_activity,
        "others": others,
    })
