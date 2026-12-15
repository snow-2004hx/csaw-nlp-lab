from django.contrib import admin

from .models import GalleryComment, SceneryPhoto, WallComment, WallPost

# 旧乡愁影像帖 / 跟帖（SceneryPhoto / GalleryComment）：数据保留在库，
# 前台与后台入口已收起，管理端只保留交流墙帖与墙帖跟帖。
# 如需恢复旧影像管理，重新为下面两个类加回 @admin.register(...) 装饰器即可。


# @admin.register(SceneryPhoto)
class SceneryPhotoAdmin(admin.ModelAdmin):
    list_display = ("title", "category", "media_kind", "author", "published_at", "likes_count", "sort", "is_published")
    list_filter = ("category", "is_published")
    list_editable = ("category", "sort", "is_published")
    search_fields = ("title", "author", "description", "content")
    date_hierarchy = "published_at"
    ordering = ("sort", "-id")
    list_per_page = 30
    fields = (
        "title", "category", "image", "video", "cover", "description", "content",
        "author", "published_at", "sort", "is_published",
    )

    class Media:
        js = ("js/gallery-admin-video.js",)

    @admin.display(description="类型")
    def media_kind(self, obj):
        return "视频" if obj.is_video else "图片"

    @admin.display(description="点赞")
    def likes_count(self, obj):
        return obj.likes.count()


# @admin.register(GalleryComment)
class GalleryCommentAdmin(admin.ModelAdmin):
    list_display = ("photo_title", "name", "member_no", "body_short", "likes_count", "is_removed", "created_at")
    list_filter = ("is_removed", "created_at")
    list_editable = ("is_removed",)
    search_fields = ("name", "member_no", "body", "photo__title")
    date_hierarchy = "created_at"
    ordering = ("-created_at", "-id")
    list_per_page = 50
    raw_id_fields = ("photo",)
    readonly_fields = ("photo", "member_no", "name", "body", "created_at")
    actions = ("mark_removed", "restore")

    def has_add_permission(self, request):
        # 跟帖只能由前台核验后的会员提交，后台不手工新增
        return False

    @admin.display(description="点赞")
    def likes_count(self, obj):
        return obj.likes.count()

    @admin.action(description="隐藏选中的违规评论")
    def mark_removed(self, request, queryset):
        queryset.update(is_removed=True)

    @admin.action(description="恢复选中的评论")
    def restore(self, request, queryset):
        queryset.update(is_removed=False)


# ---- 万能墙 ----


@admin.register(WallPost)
class WallPostAdmin(admin.ModelAdmin):
    list_display = (
        "post_title", "section_label", "name", "school", "comment_count",
        "likes_count", "is_pinned", "is_featured", "is_hidden", "created_at",
    )
    list_filter = ("section", "is_hidden", "is_pinned", "is_featured")
    list_editable = ("is_pinned", "is_featured", "is_hidden")
    search_fields = ("title", "body", "name", "member_no", "school")
    date_hierarchy = "created_at"
    ordering = ("-created_at",)
    list_per_page = 30
    readonly_fields = (
        "member_no", "name", "school", "major_grade", "town",
        "view_count", "created_at", "updated_at",
    )
    fields = (
        "title", "section", "body", "image", "video", "cover",
        "member_no", "name", "school", "major_grade", "town",
        "is_pinned", "is_featured", "is_hidden", "view_count",
        "created_at", "updated_at",
    )

    def has_add_permission(self, request):
        # 墙帖由前台实名认证会员发布，后台不手工新增
        return False

    @admin.display(description="标题")
    def post_title(self, obj):
        return obj.display_title

    @admin.display(description="分区", ordering="section")
    def section_label(self, obj):
        return obj.section_label

    @admin.display(description="评论")
    def comment_count(self, obj):
        return obj.comment_count

    @admin.display(description="点赞")
    def likes_count(self, obj):
        return obj.like_count


@admin.register(WallComment)
class WallCommentAdmin(admin.ModelAdmin):
    list_display = ("post_title", "name", "member_no", "body_short", "likes_count", "is_removed", "created_at")
    list_filter = ("is_removed", "created_at")
    list_editable = ("is_removed",)
    search_fields = ("name", "member_no", "body", "post__title")
    date_hierarchy = "created_at"
    ordering = ("-created_at", "-id")
    list_per_page = 50
    list_select_related = ("post",)
    raw_id_fields = ("post",)
    readonly_fields = ("post", "member_no", "name", "body", "created_at")
    actions = ("mark_removed", "restore")

    def has_add_permission(self, request):
        return False

    @admin.display(description="点赞")
    def likes_count(self, obj):
        return obj.likes.count()

    @admin.display(description="所属墙帖")
    def post_title(self, obj):
        return obj.post.display_title

    @admin.display(description="留言摘要")
    def body_short(self, obj):
        return obj.body if len(obj.body) <= 30 else f"{obj.body[:30]}…"

    @admin.action(description="隐藏选中的违规评论")
    def mark_removed(self, request, queryset):
        queryset.update(is_removed=True)

    @admin.action(description="恢复选中的评论")
    def restore(self, request, queryset):
        queryset.update(is_removed=False)
