/* 乡愁主帖 / 跟帖点赞：AJAX 切换点赞状态与计数，页面不刷新。 */
(function () {
    "use strict";

    function csrfToken() {
        var input = document.querySelector("[name=csrfmiddlewaretoken]");
        if (input && input.value) {
            return input.value;
        }
        var match = document.cookie.match(/(?:^|;\s*)csrftoken=([^;]+)/);
        return match ? decodeURIComponent(match[1]) : "";
    }

    function flash(btn) {
        btn.classList.add("like-flash");
        setTimeout(function () {
            btn.classList.remove("like-flash");
        }, 600);
    }

    document.addEventListener("click", function (event) {
        var btn = event.target.closest(".like-btn[data-like-url]");
        if (!btn || btn.disabled) {
            return;
        }
        if (btn.dataset.busy === "1") {
            return;
        }
        btn.dataset.busy = "1";

        fetch(btn.dataset.likeUrl, {
            method: "POST",
            headers: {
                "X-CSRFToken": csrfToken(),
                "X-Requested-With": "XMLHttpRequest"
            },
            credentials: "same-origin"
        })
            .then(function (resp) {
                return resp.json().then(function (data) {
                    return { status: resp.status, data: data };
                });
            })
            .then(function (res) {
                if (res.status === 200) {
                    var count = btn.querySelector(".like-count");
                    if (count) {
                        count.textContent = res.data.count;
                    }
                    btn.classList.toggle("is-liked", Boolean(res.data.liked));
                } else {
                    flash(btn);
                }
            })
            .catch(function () {
                flash(btn);
            })
            .finally(function () {
                btn.dataset.busy = "0";
            });
    });
})();
