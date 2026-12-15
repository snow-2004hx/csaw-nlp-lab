"""全站通用校验器。"""
import os

from django.core.exceptions import ValidationError

# 单张图片上限（MB）：后台误传原图是磁盘和首屏变慢的最常见原因
MAX_IMAGE_MB = 2

# 单个视频上限（MB）：乡愁视频帖为短片段，控制体积避免拖慢站点
MAX_VIDEO_MB = 20
VIDEO_EXTENSIONS = ("mp4", "mov")


def validate_image_size(image):
    """限制上传图片的体积，超过上限时在表单上直接提示。"""
    if not image:
        return
    size = getattr(image, "size", 0)
    if size > MAX_IMAGE_MB * 1024 * 1024:
        raise ValidationError(
            f"图片请控制在 {MAX_IMAGE_MB}MB 以内（当前 {size / 1024 / 1024:.1f}MB）。"
            "可以先用系统自带画图或在线工具压缩后再上传。"
        )


def validate_video(video):
    """限制上传视频的格式与体积；时长由后台前端在选择文件时读取校验。"""
    if not video:
        return
    size = getattr(video, "size", 0)
    if size > MAX_VIDEO_MB * 1024 * 1024:
        raise ValidationError(
            f"视频请控制在 {MAX_VIDEO_MB}MB 以内（当前 {size / 1024 / 1024:.1f}MB）。"
        )
    ext = os.path.splitext(getattr(video, "name", ""))[1].lower().lstrip(".")
    if ext not in VIDEO_EXTENSIONS:
        raise ValidationError("仅支持 mp4、mov 格式的视频，其他格式请先转换后再上传。")
