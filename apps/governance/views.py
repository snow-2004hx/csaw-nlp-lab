from django.shortcuts import redirect, render
from django.urls import reverse

from .forms import SuggestionForm
from .models import REPLY_WORKDAYS, Suggestion, normalize_number

# 六类建议方向：图标 / 一句话解释 / 两个示例，供首页卡片与提交页文案复用
CATEGORIES = [
    {
        "key": "activity",
        "label": "活动建议",
        "icon": "💡",
        "desc": "想办什么活动，或者现有活动怎么改更好",
        "examples": ["希望寒假多办几场返乡实践", "建议把志愿服务安排在周末"],
        "prompt": "想办的活动、时间地点、面向哪些人、为什么值得办",
    },
    {
        "key": "operation",
        "label": "组织运行",
        "icon": "🏛",
        "desc": "流程、制度、部门配合上的堵点",
        "examples": ["报名表格式反复变动，希望固定模板", "部门交接不清，材料总是重做"],
        "prompt": "哪个环节出的问题、影响到谁、希望怎么定规矩",
    },
    {
        "key": "resource",
        "label": "资源对接",
        "icon": "🤝",
        "desc": "场地、经费、导师、实习岗位等资源需求",
        "examples": ["可对接某企业的实习岗位", "活动需要借用学校会议室"],
        "prompt": "需要什么资源、什么时间用、能提供什么交换",
    },
    {
        "key": "relation",
        "label": "成员相处",
        "icon": "👥",
        "desc": "沟通协作、氛围建设、分工与矛盾调解",
        "examples": ["希望跨部门多组织团建", "存在分工不均的情况"],
        "prompt": "什么情况下发生的、涉及哪些人（可不写姓名）、期待怎样",
    },
    {
        "key": "growth",
        "label": "个人发展",
        "icon": "🌱",
        "desc": "培训、技能、骨干培养等方面的诉求",
        "examples": ["希望开办公文写作培训", "想参与项目锻炼但没有入口"],
        "prompt": "想学什么、想参与什么、希望组织提供什么支持",
    },
    {
        "key": "other",
        "label": "其他",
        "icon": "✍️",
        "desc": "不属于以上方向的想法都可以写在这里",
        "examples": ["对平台功能的使用建议", "其他想对组织说的话"],
        "prompt": "想反映的情况、期望的结果",
    },
]

CATEGORY_MAP = {item["key"]: item for item in CATEGORIES}


def index(request):
    """共治建议首页：六类方向卡片 + 建议进度查询。"""
    keyword = (request.GET.get("no") or "").strip()
    context = {
        "categories": CATEGORIES,
        "reply_workdays": REPLY_WORKDAYS,
        "no": keyword,
    }
    if keyword:
        key = normalize_number(keyword)
        suggestion = (
            Suggestion.objects.filter(number_key=key).first() if len(key) >= 10 else None
        )
        context["suggestion"] = suggestion
        context["tracked"] = True
        context["not_found"] = suggestion is None
    return render(request, "governance/index.html", context)


def create(request):
    """提交建议：从方向卡片进入（?c=类别）时方向固定，不再让用户重选；直接访问则保留方向选择。"""
    fixed = (request.GET.get("c") or request.POST.get("c") or "").strip()
    if fixed not in CATEGORY_MAP:
        fixed = ""

    if request.method == "POST":
        data = request.POST.copy()
        if fixed:
            # 方向由进入路径锁定，避免前端被改或隐藏字段缺失时落到错误板块
            data["category"] = fixed
        form = SuggestionForm(data)
        if form.is_spam:
            # 蜜罐命中：不落库，也不给机器任何提示
            request.session["suggest_last"] = ""
            return redirect("governance:success")
        if form.is_valid():
            suggestion = form.save()
            request.session["suggest_last"] = suggestion.number
            return redirect("governance:success")
    else:
        form = SuggestionForm(initial={"category": fixed} if fixed else None)

    return render(request, "governance/create.html", {
        "form": form,
        "categories": CATEGORIES,
        "category_map": CATEGORY_MAP,
        "reply_workdays": REPLY_WORKDAYS,
        "preset": fixed,
        "preset_cat": CATEGORY_MAP.get(fixed),
    })


def success(request):
    """提交成功页：突出建议编号，提醒保存，并给出查进度入口。"""
    number = (request.session.get("suggest_last") or "").strip()
    if not number:
        return redirect("governance:index")
    suggestion = Suggestion.objects.filter(number=number).first()
    if suggestion is None:
        return redirect("governance:index")
    return render(request, "governance/success.html", {
        "suggestion": suggestion,
        "reply_workdays": REPLY_WORKDAYS,
        "track_url": "{}?no={}#track".format(
            reverse("governance:index"), suggestion.number
        ),
    })