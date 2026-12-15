/* 乡愁后台：选择视频后在浏览器读取时长，超过 15 秒当场拦下并清空选择。
   格式与体积由后端校验；时长这里做上传前预校验，避免大文件传到服务器才退回。 */
(function () {
    var MAX_SECONDS = 15;

    function checkDuration(input) {
        if (!input || !input.files || !input.files.length) {
            return;
        }
        var file = input.files[0];
        var url = URL.createObjectURL(file);
        var video = document.createElement("video");
        video.preload = "metadata";
        video.muted = true;

        video.onloadedmetadata = function () {
            URL.revokeObjectURL(url);
            var secs = video.duration;
            if (isFinite(secs) && secs > MAX_SECONDS) {
                window.alert(
                    "视频时长 " + secs.toFixed(1) + " 秒，超过 " + MAX_SECONDS +
                    " 秒，请截取短片段后再上传。"
                );
                input.value = "";
            }
        };
        video.onerror = function () {
            URL.revokeObjectURL(url);
        };
        video.src = url;
    }

    document.addEventListener("DOMContentLoaded", function () {
        var input = document.getElementById("id_video");
        if (input) {
            input.addEventListener("change", function () {
                checkDuration(input);
            });
        }
    });
})();
