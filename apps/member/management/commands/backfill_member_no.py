"""从积分流水回填登记表会员编号。

背景：会员编号最初只录在积分流水（PointsRecord）里，登记表
（MemberRegistration）补齐编号字段后，需要把历史编号回填到台账。

匹配规则：按「姓名」精确对应积分流水里的编号；
- 姓名唯一对应一个编号：直接回填；
- 同名对应多个编号（重名/编号不一致）：列入待人工核对，不自动写；
- 积分流水查无此人：列入缺记录清单，由组织部后台补录。

用法：
    python manage.py backfill_member_no            # 实际回填
    python manage.py backfill_member_no --dry-run  # 只预览，不写库
"""
from collections import defaultdict

from django.core.management.base import BaseCommand

from apps.member.models import MemberRegistration, PointsRecord


class Command(BaseCommand):
    help = "从积分流水按姓名回填登记表会员编号，重名或缺记录列入待核对清单"

    def add_arguments(self, parser):
        parser.add_argument(
            "--dry-run", action="store_true",
            help="只输出匹配结果，不写回数据库",
        )

    def handle(self, *args, **options):
        dry_run = options["dry_run"]

        name_to_nos = defaultdict(set)
        for no, name in PointsRecord.objects.values_list("member_no", "name"):
            if no and name:
                name_to_nos[name.strip()].add(no.strip().lower())

        # 已被台账占用的编号，避免回填时撞唯一约束
        taken = {
            m.member_no for m in MemberRegistration.objects.exclude(member_no__isnull=True)
        }

        filled, ambiguous, missing, conflict = [], [], [], []

        for member in MemberRegistration.objects.all().order_by("id"):
            if member.member_no:
                continue
            nos = name_to_nos.get(member.name.strip(), set())
            if not nos:
                missing.append(member)
                continue
            if len(nos) > 1:
                ambiguous.append((member, sorted(nos)))
                continue
            target = next(iter(nos))
            if target in taken:
                conflict.append((member, target))
                continue
            if not dry_run:
                member.member_no = target
                member.save(update_fields=["member_no"])
                taken.add(target)
            filled.append((member, target))

        def line(member):
            return f"{member.name}｜{member.school}｜{member.phone}"

        self.stdout.write(self.style.SUCCESS(
            f"回填 {len(filled)} 条" + ("（预览未写库）" if dry_run else "")
        ))
        for member, no in filled:
            self.stdout.write(f"  ✓ {no}  {line(member)}")

        if ambiguous:
            self.stdout.write(self.style.WARNING(f"\n待核对·重名/编号不一致 {len(ambiguous)} 条："))
            for member, nos in ambiguous:
                self.stdout.write(f"  ! {line(member)} 候选编号：{', '.join(nos)}")

        if conflict:
            self.stdout.write(self.style.WARNING(f"\n待核对·编号已被占用 {len(conflict)} 条："))
            for member, no in conflict:
                self.stdout.write(f"  ! {line(member)} 编号 {no} 已在其他登记记录上")

        if missing:
            self.stdout.write(self.style.WARNING(f"\n缺积分记录 {len(missing)} 条（需后台补录编号）："))
            for member in missing:
                self.stdout.write(f"  · {line(member)}")
