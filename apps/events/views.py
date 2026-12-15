from django.core.paginator import Paginator
from django.shortcuts import get_object_or_404, redirect, render

from .forms import SignupForm
from .models import Enrollment, Event


def event_list(request):
    """青年活动列表：五大分类固定筛选，按发布时间倒序分页。"""
    cat = (request.GET.get("cat") or "").strip()
    qs = Event.objects.filter(is_published=True)
    if cat in Event.CATEGORY_MAP:
        qs = qs.filter(category=cat)

    page_obj = Paginator(qs, 9).get_page(request.GET.get("page"))
    return render(request, "events/list.html", {
        "page_obj": page_obj,
        "categories": Event.CATEGORY_CHOICES,
        "active_cat": cat if cat in Event.CATEGORY_MAP else "",
    })


def event_detail(request, pk):
    """活动详情与报名：核验通过后落库，报名数据绑定会员编号。"""
    event = get_object_or_404(Event, pk=pk, is_published=True)
    form = SignupForm(event)

    if request.method == "POST":
        form = SignupForm(event, request.POST)
        # 蜜罐命中：静默按成功处理，不落库也不给机器提示
        if form.is_spam:
            return redirect("events:success")
        if not event.can_signup:
            if event.is_full:
                form.add_error(None, "报名名额已满，请关注后续活动")
            else:
                form.add_error(None, "当前活动已不可报名")
        elif form.is_valid():
            enrollment = form.save()
            request.session["events_last"] = enrollment.pk
            return redirect("events:success")

    return render(request, "events/detail.html", {"event": event, "form": form})


def signup_success(request):
    """报名成功页：回显活动与报名人信息。"""
    pk = request.session.get("events_last")
    enrollment = Enrollment.objects.filter(pk=pk).first() if pk else None
    return render(request, "events/success.html", {"enrollment": enrollment})
