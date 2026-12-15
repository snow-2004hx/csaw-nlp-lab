"""积分申报：身份核验、材料校验、审核入账与权限隔离。"""

from unittest.mock import Mock

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.files.storage import default_storage
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse

from apps.member.admin import PointsClaimAdmin
from apps.member.models import (
    MemberRegistration,
    PointsClaim,
    PointsClaimAttachment,
    PointsRecord,
)


def make_pdf(name="cert.pdf"):
    return SimpleUploadedFile(name, b"%PDF-1.4 mock certificate", content_type="application/pdf")


class ClaimSubmitTests(TestCase):
    def setUp(self):
        MemberRegistration.objects.create(
            name="测试同学", member_no="wdl00001", phone="13800000001",
            school="测试大学", status="active", gender="male", town="武隆",
            graduation_year=2028, political="league", join_return="yes",
        )
        MemberRegistration.objects.create(
            name="毕业学长", member_no="wdl00002", phone="13800000002",
            school="示例学院", status="graduated", gender="female", town="白马",
            graduation_year=2024, political="league", join_return="no",
        )
        self.url = reverse("member:claims")

    def post(self, **data):
        payload = {
            "name": "", "member_no": "", "claim_type": "contest_first",
            "item": "校园歌手大赛一等奖", "happened_on": "2026-11-01", "note": "",
        }
        payload.update(data)
        return self.client.post(self.url, payload, format="multipart")

    def test_valid_submission_succeeds(self):
        resp = self.post(name="测试同学", member_no="wdl00001", attachments=[make_pdf()])
        self.assertEqual(PointsClaim.objects.count(), 1)
        claim = PointsClaim.objects.first()
        self.assertEqual(claim.status, "pending")
        self.assertEqual(claim.member_no, "wdl00001")
        self.assertEqual(claim.attachments.count(), 1)
        self.assertTrue(claim.number.startswith("WDL"))
        self.assertRedirects(resp, f"{self.url}?done={claim.number}")

    def test_name_number_mismatch_rejected(self):
        resp = self.post(name="陌生人", member_no="wdl00001", attachments=[make_pdf()])
        self.assertContains(resp, "姓名与会员编号不匹配")
        self.assertEqual(PointsClaim.objects.count(), 0)

    def test_inactive_status_rejected(self):
        resp = self.post(name="毕业学长", member_no="wdl00002", attachments=[make_pdf()])
        self.assertContains(resp, "会籍状态不可申报")
        self.assertEqual(PointsClaim.objects.count(), 0)

    def test_attachment_required(self):
        resp = self.post(name="测试同学", member_no="wdl00001")
        self.assertFalse(resp.context["form"].is_valid())
        self.assertEqual(PointsClaim.objects.count(), 0)


class ClaimReviewTests(TestCase):
    def setUp(self):
        MemberRegistration.objects.create(
            name="测试同学", member_no="wdl00001", phone="13800000001",
            school="测试大学", status="active", gender="male", town="武隆",
            graduation_year=2028, political="league", join_return="yes",
        )
        self.claim = PointsClaim.objects.create(
            name="测试同学", member_no="wdl00001", claim_type="contest_first",
            item="校园歌手大赛一等奖", happened_on="2026-11-01",
        )
        self.admin_user = get_user_model().objects.create_superuser(
            username="reviewer", password="reviewer-pass",
        )

    def _save(self, claim):
        ma = PointsClaimAdmin(PointsClaim, None)
        request = Mock()
        request.user = self.admin_user
        ma.save_model(request, claim, None, True)

    def test_approval_creates_traceable_record(self):
        self.claim.status = "approved"
        self.claim.section = "arts"
        self.claim.award_points = 6
        self._save(self.claim)

        self.assertEqual(PointsRecord.objects.count(), 1)
        record = PointsRecord.objects.first()
        self.assertEqual(record.member_no, "wdl00001")
        self.assertEqual(record.points, 6)
        self.assertEqual(record.section, "arts")
        self.assertIn(self.claim.number, record.item)
        self.claim.refresh_from_db()
        self.assertIsNotNone(self.claim.linked_record)
        self.assertEqual(self.claim.linked_record, record)

    def test_approval_does_not_duplicate_record(self):
        self.claim.status = "approved"
        self.claim.section = "arts"
        self.claim.award_points = 6
        self._save(self.claim)
        self._save(self.claim)  # 重复保存不应再次入账
        self.assertEqual(PointsRecord.objects.count(), 1)

    def test_rejection_without_note_invalid(self):
        from apps.member.admin import PointsClaimAdminForm

        form = PointsClaimAdminForm(
            data={"status": "rejected", "section": "", "award_points": 0,
                  "review_note": ""},
            instance=self.claim,
        )
        self.assertFalse(form.is_valid())
        self.assertIn("review_note", form.errors)

    def test_rejection_does_not_create_record(self):
        self.claim.status = "rejected"
        self.claim.review_note = "材料模糊，无法辨识赛事名称"
        self._save(self.claim)
        self.assertEqual(PointsRecord.objects.count(), 0)
        self.assertIsNone(self.claim.linked_record)

    def test_attachment_file_removed_when_record_deleted(self):
        att = PointsClaimAttachment.objects.create(
            claim=self.claim, file=make_pdf(), original_name="cert.pdf",
        )
        self.assertTrue(default_storage.exists(att.file.name))
        # 删除附件行（或申报记录 CASCADE 级联）时，磁盘文件应一并清理
        att.delete()
        self.assertFalse(default_storage.exists(att.file.name))


class ClaimPermissionTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("setup_sub_admins", verbosity=0)

    def test_org_sees_claims_volunteer_does_not(self):
        User = get_user_model()
        zzb = User.objects.get(username="ZZB")
        zyfwb = User.objects.get(username="ZYFWB")
        self.assertTrue(zzb.has_perm("member.view_pointsclaim"))
        self.assertTrue(zzb.has_perm("member.change_pointsclaim"))
        self.assertFalse(zzb.has_perm("member.add_pointsclaim"))
        self.assertFalse(zyfwb.has_perm("member.view_pointsclaim"))

        self.client.force_login(zzb)
        self.assertEqual(self.client.get("/admin/member/pointsclaim/").status_code, 200)
        self.client.logout()

        self.client.force_login(zyfwb)
        self.assertEqual(self.client.get("/admin/member/pointsclaim/").status_code, 403)
