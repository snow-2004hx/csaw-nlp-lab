from django.core.management.base import BaseCommand

from apps.organization.models import Officer

# 2026-2027 学年干部名单
# 字段：姓名, 性别, 政治面貌, 学校, 专业, 年级, 岗位, 层级, 所属中心, 所属部门, 排序
OFFICERS = [
    # 主席团
    ("田钦元", "男", "共青团员", "重庆科技大学", "勘查技术与工程", "本科2025级", "联谊会负责人（执行主席）", "presidium", "", "", 1),
    ("张文字", "男", "共青团员", "重庆科技大学", "劳动与社会保障", "本科2024级", "联谊会负责人（副主席）", "presidium", "", "", 2),
    # 中心主任
    ("李钦涵", "女", "中共党员", "重庆城市科技学院", "计算机科学与技术", "本科2024级", "实践活动中心主任", "center_head", "practice", "", 3),
    ("贺雪烽", "男", "中共党员", "重庆财经学院", "智能科学与技术", "本科2024级", "综合职能中心主任", "center_head", "general", "", 4),
    ("杨盈盈", "女", "共青团员", "南京特殊教育师范学院", "特殊教育（师范）", "本科2024级", "公共关系中心主任", "center_head", "public", "", 5),
    # 实践活动中心
    ("陈禹含", "女", "共青团员", "武汉生物工程学院", "电子商务", "专科2025级", "社会实践部部长", "dept_head", "practice", "社会实践部", 6),
    ("廖小满", "女", "中共党员", "重庆工商大学派斯学院", "汉语言文学", "本科2023级", "社会实践部副部长", "deputy", "practice", "社会实践部", 7),
    ("邵雨", "女", "群众", "重庆移通学院", "数据科学与大数据技术", "本科2024级", "志愿服务部部长", "dept_head", "practice", "志愿服务部", 8),
    ("徐静雯", "女", "中共党员", "重庆邮电大学", "软件工程", "本科2024级", "志愿服务部副部长", "deputy", "practice", "志愿服务部", 9),
    # 综合职能中心
    ("柳金杉", "男", "中共党员", "西南交通大学", "载运工具运用工程", "研究生2026级", "组织部部长", "dept_head", "general", "组织部", 10),
    ("张雲靖", "女", "共青团员", "重庆外语外事学院", "网络与新媒体", "本科2024级", "组织部副部长", "deputy", "general", "组织部", 11),
    ("王唯希", "女", "", "重庆工商职业学院", "全媒体广告策划与营销", "专科2024级", "组织部副部长", "deputy", "general", "组织部", 12),
    ("王译聆", "女", "共青团员", "四川外国语大学", "新闻学", "本科2025级", "宣传部部长", "dept_head", "general", "宣传部", 13),
    ("李京芸", "女", "共青团员", "重庆交通大学", "新闻传播学类", "本科2025级", "宣传部副部长", "deputy", "general", "宣传部", 14),
    ("吴思洁", "女", "共青团员", "重庆青年职业技术学院", "大数据与会计", "专科2025级", "宣传部副部长", "deputy", "general", "宣传部", 15),
    # 公共关系中心
    ("舒子益", "女", "共青团员", "重庆外语外事学院", "音乐表演", "本科2024级", "文体部部长", "dept_head", "public", "文体部", 16),
    ("丁摇摇", "女", "共青团员", "广西师范大学", "音乐学", "本科2024级", "文体部副部长", "deputy", "public", "文体部", 17),
    ("陈敉荷", "女", "群众", "四川师范大学", "音乐学", "本科2024级", "文体部副部长", "deputy", "public", "文体部", 18),
    ("杨洋", "男", "中共党员", "重庆移通学院", "机械设计制造及其自动化", "本科2023级", "高校部部长", "dept_head", "public", "高校部", 19),
    ("李彦谚", "女", "共青团员", "重庆第二师范学院", "商务经济学", "本科2025级", "高校部副部长", "deputy", "public", "高校部", 20),
    ("冉佳蕊", "女", "共青团员", "四川师范大学", "特殊教育", "本科2025级", "高校部副部长", "deputy", "public", "高校部", 21),
]


class Command(BaseCommand):
    help = "初始化 2026-2027 学年联谊会干部名单（可重复执行，按姓名+岗位去重）"

    def handle(self, *args, **options):
        created = 0
        for row in OFFICERS:
            (name, gender, political, school, major, grade,
             post, role, center, department, sort) = row
            _, was_created = Officer.objects.get_or_create(
                name=name,
                post=post,
                defaults={
                    "gender": gender,
                    "political": political,
                    "school": school,
                    "major": major,
                    "grade": grade,
                    "role": role,
                    "center": center,
                    "department": department,
                    "sort": sort,
                },
            )
            if was_created:
                created += 1
        self.stdout.write(self.style.SUCCESS(f"完成：新增 {created} 人，共 {Officer.objects.count()} 人。"))
