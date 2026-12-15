from django.contrib import admin, messages

from .models import NewsArticle


@admin.register(NewsArticle)
class NewsArticleAdmin(admin.ModelAdmin):
    list_display = ("title", "is_pinned", "is_published", "published_at")
    list_filter = ("is_pinned", "is_published")
    list_editable = ("is_pinned", "is_published")
    search_fields = ("title", "summary", "content")
    date_hierarchy = "published_at"
    ordering = ("-is_pinned", "-published_at")
    list_per_page = 30
    actions = ("generate_summary",)
    fieldsets = (
        ("内容", {"fields": ("title", "summary", "cover", "content")}),
        ("发布设置", {"fields": ("published_at", "is_pinned", "is_published")}),
    )

    @admin.action(description="用 TextRank 自动生成摘要（覆盖原摘要字段）")
    def generate_summary(self, request, queryset):
        """后台一键生成摘要：TextRank 抽取关键句，写入「摘要」字段。

        摘要字段限长 200，超出部分按句号截断，保证与列表页样式兼容。
        """
        from apps.nlp.tfidf import textrank_summary

        updated = 0
        for article in queryset:
            result = textrank_summary(f"{article.title}。{article.content}", max_sentences=2)
            summary = (result.get("summary") or "").strip()
            if not summary:
                continue
            if len(summary) > 200:
                summary = summary[:200].rsplit("。", 1)[0] + "。"
            article.summary = summary
            article.save(update_fields=["summary"])
            updated += 1

        self.message_user(
            request,
            f"已为 {updated} 篇资讯生成摘要，可在列表页核对后发布。",
            messages.SUCCESS,
        )
