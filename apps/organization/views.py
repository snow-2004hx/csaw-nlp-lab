from django.db import models
from django.shortcuts import get_object_or_404, render

from .models import Department, DepartmentMember, Officer

CENTERS = [
    ("practice", "实践活动中心"),
    ("general", "综合职能中心"),
    ("public", "公共关系中心"),
]


def _department_nav(active_slug=None, departments=None):
    """左侧部门导航：按中心分组，标记当前部门。

    ``departments`` 传入调用方已取出的在编部门列表时不再重复查库。
    """
    if departments is None:
        departments = list(Department.objects.filter(is_active=True))
    nav = []
    for code, label in CENTERS:
        items = [
            {
                "name": d.name,
                "slug": d.slug,
                "brief": d.brief,
                "active": d.slug == active_slug,
            }
            for d in departments
            if d.center == code
        ]
        if items:
            nav.append({"name": label, "departments": items})
    return nav


def index(request):
    """组织架构：主席团 + 三大中心（中心主任 → 各部门成员）。

    一次性取出全部干部后在内存中分组，避免按中心、部门反复查询数据库。
    """
    officers = list(Officer.objects.all())

    presidium = [o for o in officers if o.role == "presidium"]

    # 部门专栏信息按名称对齐到干部名单中的部门；同一份列表复用到左侧导航
    active_departments = list(Department.objects.filter(is_active=True))
    dept_meta = {d.name: d for d in active_departments}

    centers = []
    for code, label in CENTERS:
        center_officers = [o for o in officers if o.center == code]
        head = next(
            (o for o in center_officers if o.role == "center_head"), None
        )
        members = [o for o in center_officers if o.role != "center_head"]

        # 按部门分组，保留数据库中的排序顺序。
        dept_map = {}
        dept_order = []
        for member in members:
            dept = member.department or "未分配部门"
            if dept not in dept_map:
                dept_map[dept] = []
                dept_order.append(dept)
            dept_map[dept].append(member)

        departments = []
        for dept in dept_order:
            meta = dept_meta.get(dept)
            departments.append({
                "name": dept,
                "members": dept_map[dept],
                "slug": meta.slug if meta else "",
                "brief": meta.brief if meta else "",
            })

        centers.append({
            "code": code,
            "name": label,
            "head": head,
            "departments": departments,
        })

    dept_nav = _department_nav(departments=active_departments)
    staff_counts = {
        row["department__name"]: row["n"]
        for row in DepartmentMember.objects.filter(is_active=True)
        .values("department__name")
        .annotate(n=models.Count("id"))
    }
    # 给入口卡片补上部长姓名，避免与下方名单完全重复。
    dept_info = {
        d["slug"]: d
        for c in centers
        for d in c["departments"]
        if d.get("slug")
    }
    for group in dept_nav:
        for item in group["departments"]:
            info = dept_info.get(item["slug"])
            members = info["members"] if info else []
            head = next((m.name for m in members if m.role == "dept_head"), "")
            item["head"] = head
            item["count"] = len(members)
            item["staff_count"] = staff_counts.get(item["name"], 0)

    return render(request, "organization/index.html", {
        "presidium": presidium,
        "presidium_heads": [
            {
                "o": c["head"],
                "label": (
                    f"联谊会负责人（{c['head'].presidium_title or '主席团成员'}）"
                    f"兼{c['head'].post}"
                ),
            }
            for c in centers
            if c["head"]
        ],
        "centers": centers,
        "dept_nav": dept_nav,
        "dept_total": len(dept_info),
        "staff_total": len(officers),
    })


def dept_detail(request, slug):
    """部门专栏：部门简介、主要职责与本部门成员。"""
    department = get_object_or_404(Department, slug=slug, is_active=True)

    members = list(Officer.objects.filter(department=department.name))
    members.sort(key=lambda o: (0 if o.role == "dept_head" else 1, o.sort, o.id))
    for m in members:
        # 部门页内只显示“部长 / 副部长”，避免与页面标题重复。
        m.short_post = (m.post or "").replace(department.name, "").strip() or m.post

    center_head = (
        Officer.objects.filter(center=department.center, role="center_head").first()
    )

    staff = list(
        DepartmentMember.objects.filter(department=department, is_active=True)
    )
    # 值班表：只取填了排班信息的干事，按值班字段排序，便于对照。
    duty_rows = [s for s in staff if s.duty]

    return render(request, "organization/dept_detail.html", {
        "department": department,
        "duties": department.duty_list(),
        "members": members,
        "center_head": center_head,
        "staff": staff,
        "duty_rows": duty_rows,
        "dept_nav": _department_nav(active_slug=slug),
    })
