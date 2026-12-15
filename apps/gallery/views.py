from django.core.paginator import Paginator
from django.db.models import Count, F, Q
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from apps.member.models import MemberRegistration, MemberVerification

from .forms import CommentForm, VerifyForm, WallCommentForm, WallPostForm
from .models import (
    GalleryComment,
    GalleryCommentLike,
    GalleryPostLike,
    SceneryPhoto,
    WallComment,
    WallCommentLike,
    WallPost,
    WallPostLike,
)

PER_PAGE = 12
VERIFY_SESSION_KEY = "gallery_verified"


def gallery_index(request):
    """乡愁页：顶部保留乡愁封面背景与文案，下方为实名学子交流墙。

    原乡愁影像帖（SceneryPhoto）数据保留在库，前台列表与详情不再展示；
    交流墙上下文由 _wall_context 提供，分页参数独立为 wpage，避免与影像分页串扰。
    """
    context = _wall_context(request, page_param="wpage")
    return render(request, "gallery/index.html", context)


def _verified_member(request):
    """从会话读取已核验通过的会员身份；结构不完整时视为未核验。"""
    member = request.session.get(VERIFY_SESSION_KEY)
    if isinstance(member, dict) and member.get("member_no") and member.get("name"):
        return member
    return None


def _restore_verified_from_session(request):
    """会话身份丢失时的兜底：本会话提交过且已审核通过的编号，凭台账回填身份。

    认证状态以数据库 MemberVerification 为准；编号必须能在在籍台账对上姓名，
    才回填会话，避免仅凭编号冒认。
    """
    for no in request.session.get("verify_nos", []):
        reg = MemberRegistration.objects.filter(member_no__iexact=no).first()
        if reg is None or reg.status != "active":
            continue
        if not MemberVerification.is_approved(reg.member_no):
            continue
        request.session[VERIFY_SESSION_KEY] = {
            "member_no": reg.member_no, "name": reg.name,
        }
        return {
            "member_no": reg.member_no,
            "name": reg.name,
            "school": reg.school,
            "major_grade": reg.major_grade,
            "town": reg.town,
            "gender": reg.gender,
        }
    return None


def photo_detail(request, pk):
    """旧乡愁影像详情已前台下线：数据保留在库，不再开放页面，直连返回 404。"""
    raise Http404("影像内容已下线")


def _like_member(request):
    """返回通过台账核对且在籍的会员；会话失效、查无台账、姓名不符或已毕业/退会均视为不可点赞。"""
    member = _verified_member(request)
    if not member:
        return None
    member_no = (member.get("member_no") or "").strip().lower()
    name = (member.get("name") or "").strip()
    if not member_no or not name:
        return None
    reg = MemberRegistration.objects.filter(member_no__iexact=member_no).first()
    if reg is None or reg.name != name or reg.status != "active":
        return None
    return {"member_no": member_no, "name": name}


def _toggle_like(model, target, member_no):
    """对指定目标切换点赞：已赞则取消，未赞则点赞；返回 (是否已赞, 剩余赞数)。"""
    if model is GalleryPostLike:
        like, created = model.objects.get_or_create(photo=target, member_no=member_no)
    else:
        like, created = model.objects.get_or_create(comment=target, member_no=member_no)
    if created:
        return True, target.likes.count()
    like.delete()
    return False, target.likes.count()


@require_POST
def like_post(request, pk):
    """主帖点赞 / 取消点赞，AJAX 切换。"""
    photo = get_object_or_404(SceneryPhoto, pk=pk, is_published=True)
    member = _like_member(request)
    if member is None:
        return JsonResponse({"error": "请先核验会员身份后再点赞"}, status=403)

    liked, count = _toggle_like(GalleryPostLike, photo, member["member_no"])
    return JsonResponse({"liked": liked, "count": count})


@require_POST
def like_comment(request, comment_id):
    """跟帖点赞 / 取消点赞，AJAX 切换；禁止给自己的留言点赞。"""
    comment = get_object_or_404(GalleryComment, pk=comment_id, is_removed=False)
    member = _like_member(request)
    if member is None:
        return JsonResponse({"error": "请先核验会员身份后再点赞"}, status=403)
    if comment.member_no == member["member_no"]:
        return JsonResponse({"error": "不能给自己的留言点赞"}, status=403)

    liked, count = _toggle_like(GalleryCommentLike, comment, member["member_no"])
    return JsonResponse({"liked": liked, "count": count})


# ===================== 万能墙 =====================

WALL_PER_PAGE = 12


def _authed_member(request):
    """会话核验通过、台账在籍且完成实名认证的会员；否则返回 None。

    返回字典附带学校、专业年级、镇街快照，供发帖与作者卡片使用。
    """
    member = _verified_member(request)
    if not member:
        member = _restore_verified_from_session(request)
    if not member:
        return None
    member_no = (member.get("member_no") or "").strip().lower()
    name = (member.get("name") or "").strip()
    if not member_no or not name:
        return None
    reg = MemberRegistration.objects.filter(member_no__iexact=member_no).first()
    if reg is None or reg.name != name or reg.status != "active":
        return None
    if not MemberVerification.is_approved(member_no):
        return None
    return {
        "member_no": member_no,
        "name": name,
        "school": reg.school,
        "major_grade": reg.major_grade,
        "town": reg.town,
        "gender": reg.gender,
    }


def _wall_section_tabs(base_qs):
    counts = {"all": base_qs.count()}
    for row in base_qs.values("section").annotate(n=Count("id")):
        counts[row["section"]] = row["n"]
    tabs = [{"key": "all", "label": "全部", "count": counts["all"]}]
    for key, label in WallPost.SECTION_CHOICES:
        tabs.append({"key": key, "label": label, "count": counts.get(key, 0)})
    return tabs


def _wall_context(request, page_param="page"):
    """交流墙列表上下文：分区 tabs、最新/最热排序、分页与认证状态。

    page_param 指定分页查询参数名；乡愁同页内嵌段用 ``wpage``，独立墙页用 ``page``。
    """
    section = (request.GET.get("sec") or "all").strip()
    sort = request.GET.get("sort") or "latest"
    base = WallPost.objects.filter(is_hidden=False)

    tabs = _wall_section_tabs(base)
    valid = {t["key"] for t in tabs}
    if section not in valid:
        section = "all"

    posts = base if section == "all" else base.filter(section=section)
    # 列表卡片的点赞数、评论数在 SQL 层一次性聚合，避免逐帖触发 COUNT（N+1）
    posts = posts.annotate(
        ann_likes=Count("likes", distinct=True),
        ann_comments=Count(
            "comments", filter=Q(comments__is_removed=False), distinct=True,
        ),
    )
    if sort == "hot":
        posts = posts.order_by("-ann_likes", "-created_at")
    else:
        sort = "latest"
        posts = posts.order_by("-is_pinned", "-created_at")

    page_obj = Paginator(posts, WALL_PER_PAGE).get_page(request.GET.get(page_param))
    authed = _authed_member(request)

    return {
        "wall_page_obj": page_obj,
        "wall_tabs": tabs,
        "current_section": section,
        "current_sort": sort,
        "wall_total": page_obj.paginator.count,
        "authed": authed,
    }


def wall_index(request):
    """旧独立墙列表页已并入乡愁主页，统一 302 到主页，保留筛选与排序参数。"""
    target = reverse("gallery:index")
    params = request.GET.urlencode()
    if params:
        target = f"{target}?{params}"
    return redirect(target)


def wall_detail(request, pk):
    post = get_object_or_404(WallPost, pk=pk, is_hidden=False)
    WallPost.objects.filter(pk=post.pk).update(view_count=F("view_count") + 1)

    authed = _authed_member(request)
    placeholder = {"member_no": "", "name": ""}
    comment_form = WallCommentForm(post, authed or placeholder)
    comment_message = ""

    if request.method == "POST" and request.POST.get("action") == "comment":
        if authed is None:
            comment_message = "请先完成实名认证，再进行留言"
        else:
            form = WallCommentForm(post, authed, request.POST)
            if form.is_valid():
                form.save()
                return redirect(f"{post.get_absolute_url()}#comments")
            comment_form = form

    comments = list(
        WallComment.objects.filter(post=post, is_removed=False)
        .annotate(like_count=Count("likes")).order_by("created_at", "id")
    )
    member_no = (authed or {}).get("member_no", "")
    liked_comment_ids = set()
    if member_no and comments:
        liked_comment_ids = set(
            WallCommentLike.objects.filter(
                comment__in=comments, member_no=member_no,
            ).values_list("comment_id", flat=True)
        )
    for c in comments:
        c.liked = c.pk in liked_comment_ids
        c.can_like = bool(member_no) and c.member_no != member_no

    replies_map = {}
    top_level = []
    for c in comments:
        if c.parent_id:
            replies_map.setdefault(c.parent_id, []).append(c)
        else:
            top_level.append(c)
    comment_tree = [(c, replies_map.get(c.pk, [])) for c in top_level]

    post_liked = bool(member_no) and WallPostLike.objects.filter(
        post=post, member_no=member_no,
    ).exists()

    related = (
        WallPost.objects.filter(is_hidden=False, section=post.section)
        .exclude(pk=post.pk).order_by("-created_at")[:3]
    )

    return render(request, "gallery/wall_detail.html", {
        "post": post,
        "related": related,
        "comments": comments,
        "comment_tree": comment_tree,
        "comment_count": len(comments),
        "authed": authed,
        "comment_form": comment_form,
        "comment_message": comment_message,
        "post_liked": post_liked,
    })


def wall_new(request):
    authed = _authed_member(request)
    if authed is None:
        return render(request, "gallery/wall_new.html", {"authed": None, "form": None})

    if request.method == "POST":
        form = WallPostForm(authed, request.POST, request.FILES)
        if form.is_valid():
            post = form.save()
            return redirect(post.get_absolute_url())
    else:
        form = WallPostForm(authed)

    return render(request, "gallery/wall_new.html", {"authed": authed, "form": form})


@require_POST
def wall_like_post(request, pk):
    post = get_object_or_404(WallPost, pk=pk, is_hidden=False)
    member = _authed_member(request)
    if member is None:
        return JsonResponse({"error": "请先完成实名认证后再点赞"}, status=403)

    like, created = WallPostLike.objects.get_or_create(
        post=post, member_no=member["member_no"],
    )
    if created:
        return JsonResponse({"liked": True, "count": post.likes.count()})
    like.delete()
    return JsonResponse({"liked": False, "count": post.likes.count()})


@require_POST
def wall_like_comment(request, comment_id):
    comment = get_object_or_404(WallComment, pk=comment_id, is_removed=False)
    member = _authed_member(request)
    if member is None:
        return JsonResponse({"error": "请先完成实名认证后再点赞"}, status=403)
    if comment.member_no == member["member_no"]:
        return JsonResponse({"error": "不能给自己的留言点赞"}, status=403)

    like, created = WallCommentLike.objects.get_or_create(
        comment=comment, member_no=member["member_no"],
    )
    if created:
        return JsonResponse({"liked": True, "count": comment.likes.count()})
    like.delete()
    return JsonResponse({"liked": False, "count": comment.likes.count()})


@require_POST
def wall_delete_post(request, pk):
    """作者本人彻底删除自己的墙帖；连带删除其评论、跟帖点赞与主帖点赞。

    物理删除、不可恢复；非本人或未实名认证一律拒绝。
    """
    post = get_object_or_404(WallPost, pk=pk, is_hidden=False)
    member = _authed_member(request)
    if member is None:
        return JsonResponse({"error": "请先完成实名认证后再操作"}, status=403)
    if post.member_no != member["member_no"]:
        return JsonResponse({"error": "只能删除自己发布的墙帖"}, status=403)
    post.delete()
    return redirect("gallery:index")


@require_POST
def wall_delete_comment(request, comment_id):
    """作者本人彻底删除自己的跟帖；连带删除该留言的点赞记录。

    物理删除、不可恢复；非本人或未实名认证一律拒绝。
    """
    comment = get_object_or_404(WallComment, pk=comment_id, is_removed=False)
    member = _authed_member(request)
    if member is None:
        return JsonResponse({"error": "请先完成实名认证后再操作"}, status=403)
    if comment.member_no != member["member_no"]:
        return JsonResponse({"error": "只能删除自己发布的留言"}, status=403)
    post_pk = comment.post_id
    # 删除顶层留言时，连带删除其下全部回复；回复本身直接删除
    if comment.parent_id is None:
        WallComment.objects.filter(parent_id=comment.pk).delete()
    comment.delete()
    return redirect(f"{reverse('gallery:wall_detail', args=[post_pk])}#comments")
