from datetime import date
from pathlib import Path

from django.conf import settings
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone

from .forms import ClaimForm, MemberRegistrationForm, VerifyUploadForm
from .models import (
    CLAIM_TYPE_MAP,
    VERIFY_STATUS_APPROVED,
    MemberRegistration,
    MemberVerification,
    PointsClaim,
    PointsRecord,
)

# 交流墙墙友会话身份键，与 apps.gallery.views 保持一致
WALL_VERIFY_SESSION_KEY = "gallery_verified"

# 五个加分版块（与《会员积分管理办法》第五条一致）+ 行为规范扣分
SECTION_LABELS = [
    ("thought", "思想素养"),
    ("volunteer", "志愿公益"),
    ("arts", "文艺素养"),
    ("health", "身心健康"),
    ("hometown", "情系家乡"),
]
DISCIPLINE_LABEL = ("discipline", "行为规范")

# 积分兑换档位（第十一条）
TIERS = [
    (20, "武大联定制纪念品 1 份"),
    (30, "价值 50-80 元奖品 1 份"),
    (40, "价值 80-150 元奖品 1 份"),
    (50, "价值 150-200 元奖品 1 份"),
]


def register(request):
    """会员信息登记表单：GET 展示空表单，POST 校验入库后跳转到成功页。"""
    if request.method == "POST":
        form = MemberRegistrationForm(request.POST)
        # 蜜罐命中：静默按成功处理，不落库也不给机器任何提示
        if form.is_spam:
            return redirect("member:success")
        if form.is_valid():
            form.save()
            return redirect("member:success")
    else:
        form = MemberRegistrationForm()

    return render(request, "member/register.html", {"form": form})


def success(request):
    """提交成功提示页。"""
    return render(request, "member/success.html")


def _current_cycle(today=None):
    """积分周期：每年 9 月 1 日至次年 8 月 31 日，9 月 1 日清零重计。"""
    today = today or timezone.localdate()
    year = today.year if today.month >= 9 else today.year - 1
    return date(year, 9, 1), date(year + 1, 8, 31), year


def points_query(request):
    """会员积分查询：按会员编号或姓名查询本人积分与加分明细。"""
    keyword = (request.GET.get("q") or "").strip()
    start, end, year = _current_cycle()
    context = {
        "q": keyword,
        "cycle_label": f"{year}-{year + 1} 学年",
        "cycle_start": start,
        "cycle_end": end,
        "tiers": TIERS,
        "section_labels": SECTION_LABELS,
        "discipline_label": DISCIPLINE_LABEL,
    }
    if not keyword:
        return render(request, "member/points.html", context)

    # 先按会员编号精确匹配，其次按姓名精确匹配（不做模糊匹配，避免被批量试探）
    records_qs = PointsRecord.objects.filter(member_no__iexact=keyword)
    if not records_qs.exists():
        records_qs = PointsRecord.objects.filter(name=keyword)

    # 注意：Meta.ordering 会污染 distinct 的 SELECT，必须先 order_by() 清空排序
    member_nos = list(records_qs.order_by().values_list("member_no", flat=True).distinct())
    if not member_nos:
        context["not_found"] = True
        return render(request, "member/points.html", context)

    if len(member_nos) > 1:
        # 同名会员：列出编号让本人再确认一次
        options = []
        for no in member_nos:
            rows = records_qs.filter(member_no=no)
            options.append({
                "member_no": no,
                "name": rows.first().name,
                "total": sum(r.points for r in rows if start <= r.happened_on <= end),
            })
        context["matches"] = options
        return render(request, "member/points.html", context)

    records = list(records_qs.order_by("-happened_on", "-id"))
    current = [r for r in records if start <= r.happened_on <= end]
    total = sum(r.points for r in current)
    total_all = sum(r.points for r in records)
    earn = sum(r.points for r in current if r.points > 0)
    deduct = sum(r.points for r in current if r.points < 0)
    discipline = sum(r.points for r in current if r.section == "discipline")

    section_stats = []
    max_value = max([earn] + [1])
    for key, label in SECTION_LABELS:
        value = sum(r.points for r in current if r.section == key)
        section_stats.append({
            "key": key,
            "label": label,
            "value": value,
            "count": len([r for r in current if r.section == key]),
            "percent": round(max(value, 0) / max_value * 100),
        })

    next_tier = next(((score, gift) for score, gift in TIERS if total < score), None)
    reached = [(score, gift) for score, gift in TIERS if total >= score]
    next_gap = next_tier[0] - total if next_tier else 0
    if next_tier:
        prev_score = max([0] + [s for s, _ in reached])
        span = next_tier[0] - prev_score
        progress = round((total - prev_score) / span * 100) if span else 100
    else:
        progress = 100

    context.update({
        "member": {"member_no": member_nos[0], "name": records[0].name},
        "records": current,
        "history_count": len(records) - len(current),
        "total": total,
        "total_all": total_all,
        "earn": earn,
        "deduct": deduct,
        "discipline": discipline,
        "section_stats": section_stats,
        "next_tier": next_tier,
        "next_gap": next_gap,
        "reached": reached,
        "progress": max(0, min(progress, 100)),
        "discipline_percent": round(abs(discipline) / max_value * 100) if discipline else 0,
        "can_promote": total >= 20,
    })
    return render(request, "member/points.html", context)


# 积分管理办法下载：用响应头指定中文文件名，避免浏览器按 URL 存成英文名
POINTS_POLICY_FILENAME = "重庆市武隆区大学生联谊会会员积分管理办法.docx"
POINTS_POLICY_PATH = Path(settings.BASE_DIR) / "static" / "docs" / "member-points-policy.docx"


def points_policy_download(request):
    if not POINTS_POLICY_PATH.exists():
        raise Http404("积分管理办法文件不存在")
    # 直接传路径，FileResponse 内部自行打开并在响应结束后关闭句柄，避免句柄依赖回收
    return FileResponse(
        POINTS_POLICY_PATH,
        as_attachment=True,
        filename=POINTS_POLICY_FILENAME,
        content_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    )


def _remember_claim(request, member_no):
    """把提交过的会员编号记入会话，便于本人回看申报记录（免登录）。"""
    nos = request.session.get("claim_nos", [])
    if member_no not in nos:
        nos.append(member_no)
        request.session["claim_nos"] = nos


def claims(request):
    """积分申报：提交加分材料，下方展示本人全部申报记录与审核状态。"""
    form = ClaimForm()
    my_claims = PointsClaim.objects.none()
    not_found = False
    queried = False

    if request.method == "POST":
        form = ClaimForm(request.POST, request.FILES)
        if form.is_spam:
            return redirect("member:claims")
        if form.is_valid():
            claim = form.save()
            _remember_claim(request, claim.member_no)
            return redirect(f"{reverse('member:claims')}?done={claim.number}")
    else:
        q_no = (request.GET.get("q_no") or "").strip().lower()
        q_name = (request.GET.get("q_name") or "").strip()
        session_nos = request.session.get("claim_nos", [])
        if q_no and q_name:
            queried = True
            member = MemberRegistration.objects.filter(member_no__iexact=q_no).first()
            if member and member.name == q_name:
                my_claims = PointsClaim.objects.filter(member_no=q_no)
            else:
                not_found = True
        elif session_nos:
            my_claims = PointsClaim.objects.filter(member_no__in=session_nos)

    return render(request, "member/claims.html", {
        "form": form,
        "claims": my_claims,
        "not_found": not_found,
        "queried": queried,
        "type_map": CLAIM_TYPE_MAP,
        "done": (request.GET.get("done") or "").strip(),
    })


def claim_edit(request, pk):
    """驳回的申报可修改后重新提交；仅本人会话内可进入编辑。"""
    claim = get_object_or_404(PointsClaim, pk=pk)
    if claim.status != "rejected":
        return redirect("member:claims")
    if claim.member_no not in request.session.get("claim_nos", []):
        raise Http404("申报记录不存在或无权访问")

    if request.method == "POST":
        form = ClaimForm(instance=claim, data=request.POST, files=request.FILES)
        if form.is_spam:
            return redirect("member:claims")
        if form.is_valid():
            claim = form.save()
            _remember_claim(request, claim.member_no)
            return redirect(f"{reverse('member:claims')}?done={claim.number}")
    else:
        form = ClaimForm(instance=claim)

    return render(request, "member/claim_edit.html", {"form": form, "claim": claim})


# ---- 万能墙实名认证 ----


def _restore_approved_identity(request):
    """会话丢失后，凭本次填写的编号姓名恢复已认证身份。

    编号须对上在籍台账、姓名一致，且数据库已是已认证，才承认身份；
    其余情况返回 None，交回正常提交流程。不重传截图、不重置审核状态。
    """
    member_no = (request.POST.get("member_no") or "").strip().lower()
    name = (request.POST.get("name") or "").strip()
    if not member_no or not name:
        return None
    reg = MemberRegistration.objects.filter(member_no__iexact=member_no).first()
    if reg is None or reg.name != name or reg.status != "active":
        return None
    if not MemberVerification.is_approved(reg.member_no):
        return None
    return {"member_no": reg.member_no, "name": reg.name}


def verify(request):
    """墙友认证：提交学信网截图；凭会话内已记编号回显本人审核状态。"""
    form = VerifyUploadForm()
    verification = None
    not_found = False

    if request.method == "POST":
        # 已认证用户会话丢失/换设备：编号姓名对上在籍台账且已通过认证，
        # 直接回填墙友身份，不要求重传截图、不改回待审核、不进后台重审。
        restored = _restore_approved_identity(request)
        if restored is not None:
            request.session[WALL_VERIFY_SESSION_KEY] = {
                "member_no": restored["member_no"],
                "name": restored["name"],
            }
            nos = request.session.get("verify_nos", [])
            if restored["member_no"] not in nos:
                nos.append(restored["member_no"])
            request.session["verify_nos"] = nos
            return redirect(reverse("member:verify"))

        form = VerifyUploadForm(request.POST, request.FILES)
        if form.is_spam:
            return redirect(reverse("member:verify"))
        if form.is_valid():
            obj = form.save()
            nos = request.session.get("verify_nos", [])
            if obj.member_no not in nos:
                nos.append(obj.member_no)
            request.session["verify_nos"] = nos
            return redirect(f"{reverse('member:verify')}?done={obj.member_no}")
    else:
        q_no = (request.GET.get("q_no") or "").strip().lower()
        q_name = (request.GET.get("q_name") or "").strip()
        session_nos = request.session.get("verify_nos", [])
        if q_no and q_name:
            member = MemberRegistration.objects.filter(member_no__iexact=q_no).first()
            if member and member.name == q_name:
                verification = MemberVerification.objects.filter(member_no=q_no).first()
            else:
                not_found = True
        elif session_nos:
            verification = MemberVerification.objects.filter(
                member_no__in=session_nos,
            ).first()

    # 已通过认证且台账在籍：回填墙友会话身份，进入交流墙即可发帖、留言、点赞
    if verification and verification.status == VERIFY_STATUS_APPROVED:
        reg = MemberRegistration.objects.filter(
            member_no__iexact=verification.member_no,
        ).first()
        if reg and reg.name == verification.name and reg.status == "active":
            request.session[WALL_VERIFY_SESSION_KEY] = {
                "member_no": reg.member_no,
                "name": reg.name,
            }

    return render(request, "member/verify.html", {
        "form": form,
        "verification": verification,
        "not_found": not_found,
        "done": (request.GET.get("done") or "").strip(),
    })
