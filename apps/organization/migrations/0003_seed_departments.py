from django.db import migrations

DEPARTMENTS = [
    {
        "slug": "shijian",
        "name": "社会实践部",
        "center": "practice",
        "brief": "返乡实践 · 专题调研",
        "intro": "做响“青炬仙山”志愿服务品牌，与区青年志愿者协会、红十字会、社工机构等开展合作，组织大学生“返家乡”社会实践与专题调研。",
        "duties": "\n".join([
            "组织大学生“返家乡”社会实践与专题调研，做好项目策划、报名招募、行前培训与成果总结。",
            "对接区青年志愿者协会、红十字会、社工机构等单位，拓展实践岗位与合作项目。",
            "建设“青炬仙山”志愿服务品牌，沉淀活动案例、影像与成果材料。",
            "汇总实践时长与实践成果，配合组织部做好会员积分认定。",
        ]),
        "sort": 10,
    },
    {
        "slug": "zhiyuan",
        "name": "志愿服务部",
        "center": "practice",
        "brief": "青炬仙山 · 志愿同行",
        "intro": "深耕“青炬仙山”品牌，团结大学生党员开展返乡调研、志愿服务与基层建设，配合团区委及区青年志愿者协会工作安排。",
        "duties": "\n".join([
            "组织返乡志愿服务、基层建设与公益关爱活动，做好志愿者招募与分工。",
            "团结大学生党员、团员开展返乡调研，形成调研报告与建议。",
            "落实团区委、区青年志愿者协会交办的工作任务。",
            "维护志愿者队伍台账，记录服务时长与服务评价。",
        ]),
        "sort": 20,
    },
    {
        "slug": "zuzhi",
        "name": "组织部",
        "center": "general",
        "brief": "会籍档案 · 考核评优",
        "intro": "负责会员吸纳、会籍与档案管理，落实《会员积分管理办法》《会员活动黑名单管理制度》，承担先进评选、会务文件、材料归档与部门考核等工作。",
        "duties": "\n".join([
            "负责会员吸纳、会籍登记与档案管理，维护会员信息台账。",
            "落实《会员积分管理办法》《会员活动黑名单管理制度》。",
            "组织先进评选、干部考核与部门考核材料整理。",
            "承担会务文件起草、会议记录与材料归档。",
        ]),
        "sort": 30,
    },
    {
        "slug": "xuanchuan",
        "name": "宣传部",
        "center": "general",
        "brief": "内容制作 · 新媒体运营",
        "intro": "负责宣传方案与内容制作，包括海报设计、推文撰写、宣传手册编制，运营新媒体账号，制作活动短片、主题宣传片与短视频。",
        "duties": "\n".join([
            "制定活动宣传方案，负责海报、推文、手册等物料的设计与制作。",
            "运营联谊会新媒体账号，做好内容排期与日常更新。",
            "拍摄、剪辑活动短片、主题宣传片与短视频。",
            "归档宣传素材，维护品牌视觉与文字规范。",
        ]),
        "sort": 40,
    },
    {
        "slug": "gaoxiao",
        "name": "高校部",
        "center": "public",
        "brief": "助力高考 · 校地联络",
        "intro": "持续深化“助力高考”系列活动品牌，策划“思索沙龙”“朋辈沙龙”等专题访谈，发动武隆籍大学生组队开展暑期“三下乡”“返家乡”社会实践。",
        "duties": "\n".join([
            "组织“助力高考”系列活动，做好宣讲招募与流程对接。",
            "策划“思索沙龙”“朋辈沙龙”等专题访谈。",
            "发动武隆籍大学生组队参加暑期“三下乡”“返家乡”社会实践。",
            "建立与各高校武隆籍学生的联络机制，维护高校联络人名单。",
        ]),
        "sort": 50,
    },
    {
        "slug": "wenti",
        "name": "文体部",
        "center": "public",
        "brief": "文化艺术 · 体育赛事",
        "intro": "策划组织文艺类、体育类活动与竞赛，挖掘本地文化艺术与体育资源，建设管理文艺社团与大学生体育社团。",
        "duties": "\n".join([
            "策划组织文艺演出、体育竞赛等文体活动。",
            "挖掘本地文化艺术与体育资源，推动活动落地。",
            "建设与管理文艺社团、大学生体育社团。",
            "宣传文艺体育资讯，组织会员参与区内外赛事。",
        ]),
        "sort": 60,
    },
]


def seed(apps, schema_editor):
    Department = apps.get_model("organization", "Department")
    for item in DEPARTMENTS:
        Department.objects.update_or_create(
            slug=item["slug"],
            defaults={k: v for k, v in item.items() if k != "slug"},
        )


def unseed(apps, schema_editor):
    Department = apps.get_model("organization", "Department")
    Department.objects.filter(slug__in=[d["slug"] for d in DEPARTMENTS]).delete()


class Migration(migrations.Migration):

    dependencies = [
        ("organization", "0002_department"),
    ]

    operations = [
        migrations.RunPython(seed, unseed),
    ]
