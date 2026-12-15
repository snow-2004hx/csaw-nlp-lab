from django.db import models

from csaw_web.validators import validate_image_size


class Department(models.Model):
    """部门专栏：每个部门一个独立页面，用于介绍职能并展示本部门成员。"""

    CENTER_CHOICES = [
        ("practice", "实践活动中心"),
        ("general", "综合职能中心"),
        ("public", "公共关系中心"),
    ]

    slug = models.SlugField("网址标识", max_length=40, unique=True)
    name = models.CharField("部门名称", max_length=30)
    center = models.CharField("所属中心", max_length=16, choices=CENTER_CHOICES)
    brief = models.CharField("一句话定位", max_length=60, blank=True, help_text="显示在部门名称下方，如“返乡实践 · 专题调研”")
    intro = models.TextField("部门简介", blank=True)
    duties = models.TextField("主要职责", blank=True, help_text="每行一条职责，自动显示为列表")
    sort = models.IntegerField("排序", default=0)
    is_active = models.BooleanField("启用", default=True)

    class Meta:
        ordering = ["sort", "id"]
        verbose_name = "部门"
        verbose_name_plural = "部门专栏"

    def __str__(self):
        return self.name

    @property
    def center_label(self):
        return dict(self.CENTER_CHOICES).get(self.center, "")

    def duty_list(self):
        return [line.strip() for line in (self.duties or "").splitlines() if line.strip()]


class DepartmentMember(models.Model):
    """部门干事：部门专栏中的成员名单，同时承载值班（排班）信息。"""

    department = models.ForeignKey(
        Department,
        verbose_name="所属部门",
        related_name="staff",
        on_delete=models.CASCADE,
    )
    name = models.CharField("姓名", max_length=20)
    post = models.CharField(
        "岗位与分工",
        max_length=30,
        blank=True,
        default="干事",
        help_text="默认「干事」，也可填写「干事 · 材料组」等具体分工",
    )
    political = models.CharField(
        "政治面貌",
        max_length=20,
        blank=True,
        help_text="可选：中共党员、中共预备党员、共青团员、群众、民主党派/其他；留空则前台不显示。",
    )
    school = models.CharField("所属学校", max_length=100, blank=True)
    major = models.CharField("专业", max_length=100, blank=True)
    grade = models.CharField("学历年级", max_length=20, blank=True)
    duty = models.CharField(
        "值班安排",
        max_length=60,
        blank=True,
        help_text="如「周四 14:00–17:00 · 办公室」；留空表示暂未排班",
    )
    photo = models.ImageField(
        "一寸照",
        upload_to="staff/%Y/",
        blank=True,
        validators=[validate_image_size],
        help_text="选填，建议竖版 3:4，不超过 2MB；未上传时显示姓氏首字。",
    )
    honors = models.TextField(
        "个人荣誉",
        blank=True,
        help_text="每行一条，前台按条显示，建议 2 条以内。",
    )
    sort = models.IntegerField("排序", default=0)
    is_active = models.BooleanField("启用", default=True)

    class Meta:
        ordering = ["sort", "id"]
        verbose_name = "干事"
        verbose_name_plural = "干事名单"

    def __str__(self):
        return f"{self.name}·{self.department.name}"

    @property
    def display_post(self):
        return self.post or "干事"

    @property
    def meta_text(self):
        parts = [p for p in (self.school, self.major, self.grade) if p]
        return " · ".join(parts)

    def honor_list(self):
        """把「个人荣誉」按行拆成列表，去掉空行和行首的符号。"""
        lines = []
        for raw in (self.honors or "").splitlines():
            text = raw.strip().lstrip("·•-—*　 ").strip()
            if text:
                lines.append(text)
        return lines


class Officer(models.Model):
    """联谊会干部：用于组织架构展示与后台维护。"""

    ROLE_CHOICES = [
        ("presidium", "主席团"),
        ("center_head", "中心主任"),
        ("dept_head", "部长"),
        ("deputy", "副部长"),
    ]

    CENTER_CHOICES = [
        ("", "—"),
        ("practice", "实践活动中心"),
        ("general", "综合职能中心"),
        ("public", "公共关系中心"),
    ]

    name = models.CharField("姓名", max_length=20)
    gender = models.CharField("性别", max_length=4, blank=True)
    political = models.CharField("政治面貌", max_length=20, blank=True)
    school = models.CharField("所属学校", max_length=100, blank=True)
    major = models.CharField("专业", max_length=100, blank=True)
    grade = models.CharField("学历年级", max_length=20, blank=True)
    post = models.CharField("拟选岗位", max_length=100, blank=True)
    presidium_title = models.CharField(
        "主席团职务称谓",
        max_length=20,
        blank=True,
        help_text="兼任中心主任时括号内的职务，如“副主席”；留空显示“主席团成员”",
    )
    role = models.CharField("层级", max_length=16, choices=ROLE_CHOICES)
    center = models.CharField("所属中心", max_length=16, choices=CENTER_CHOICES, blank=True)
    department = models.CharField("所属部门", max_length=30, blank=True)
    sort = models.IntegerField("排序", default=0)
    photo = models.ImageField(
        "一寸照",
        upload_to="officers/%Y/",
        blank=True,
        validators=[validate_image_size],
        help_text="免冠正装一寸照，竖版 3:4 左右（如 600×800），不超过 2MB；未上传时显示姓氏首字。",
    )
    honors = models.TextField(
        "个人荣誉",
        blank=True,
        help_text="每行一条，前台按条显示，建议 2 条以内。",
    )

    class Meta:
        ordering = ["sort", "id"]
        verbose_name = "干部"
        verbose_name_plural = "干部名单"

    def __str__(self):
        return f"{self.name}·{self.post}"

    def honor_list(self):
        """把「个人荣誉」按行拆成列表，去掉空行和行首的符号。"""
        lines = []
        for raw in (self.honors or "").splitlines():
            text = raw.strip().lstrip("·•-—*　 ").strip()
            if text:
                lines.append(text)
        return lines
