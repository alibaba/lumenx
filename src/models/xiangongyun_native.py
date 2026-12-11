"""Native H3 (SGLang Ref2VA) HTTP boundary; not registered in Studio yet.

Protocol source: MiniMax-AI/MiniMax-H3 at 199b7d0e1fd95e7b3eafa8c15eca692534142427,
scripts/readme/reproducible-768p-ref2va-request.sh. The upstream submit route
is not assumed to be idempotent. A caller must persist the returned ID or
leave the attempt unresolved, never resubmit after an ambiguous response.
"""
from __future__ import annotations

import re
from urllib.parse import urlsplit

import requests


class NativeH3Error(RuntimeError):
    pass


class NativeH3SubmissionUnconfirmed(NativeH3Error):
    """The backend may have accepted the request; do not submit it again."""


_ID = re.compile(r"[A-Za-z0-9_-]{1,128}")
_INSTANCE = re.compile(r"[a-z0-9][a-z0-9-]{0,49}")
_RATIOS = frozenset({"16:9", "9:16"})


def ref2va_payload(*, prompt: str, image_urls: list[str], seconds: int,
                   aspect_ratio: str, allowed_media_hosts: frozenset[str], seed: int | None = None) -> dict:
    """First slice: 768p, image-reference R2V; reject unsupported input, never clamp."""
    if not isinstance(prompt, str) or not prompt.strip():
        raise ValueError("Ref2VA requires a prompt")
    if type(seconds) is not int or not 4 <= seconds <= 15:
        raise ValueError("Ref2VA duration must be an integer from 4 to 15 seconds")
    if aspect_ratio not in _RATIOS:
        raise ValueError("Unsupported Ref2VA aspect ratio")
    if not 1 <= len(image_urls) <= 9:
        raise ValueError("Ref2VA requires 1–9 reference images")
    conditions = []
    for uri in image_urls:
        parsed = urlsplit(uri)
        if (parsed.scheme != "https" or parsed.hostname not in allowed_media_hosts
                or parsed.username is not None or parsed.password is not None
                or parsed.port not in (None, 443) or parsed.fragment):
            raise ValueError("Ref2VA reference must be from approved media storage")
        conditions.append({"type": "image", "role": "reference", "uri": uri})
    payload = {
        "task": "ref2va", "prompt": prompt, "conditions": conditions,
        "target": {"short_edge": 768, "aspect_ratio": aspect_ratio, "duration_seconds": seconds},
    }
    if seed is not None:
        if type(seed) is not int or not 0 <= seed < 2**32:
            raise ValueError("Invalid Ref2VA seed")
        payload["seed"] = seed
    return payload


class NativeH3Client:
    """Connect only to an explicitly selected Xiangongyun service mapping."""

    def __init__(self, *, instance_id: str, application_port: int, inference_token: str,
                 session: requests.Session | None = None):
        if not _INSTANCE.fullmatch(instance_id) or type(application_port) is not int or not 1 <= application_port <= 65535:
            raise ValueError("Invalid Xiangongyun application mapping")
        if not inference_token.strip():
            raise ValueError("Native H3 requires a dedicated inference token")
        self.base_url = f"https://{instance_id}-{application_port}.container.x-gpu.com"
        self._headers = {"Authorization": f"Bearer {inference_token}"}
        self._session = session if session is not None else requests.Session()

    def submit(self, payload: dict) -> str:
        try:
            response = self._session.post(self.base_url + "/v1/videos", json=payload,
                                          headers=self._headers, timeout=(5, 30), allow_redirects=False)
            if not 200 <= response.status_code < 300:
                raise NativeH3SubmissionUnconfirmed(f"提交未确认（HTTP {response.status_code}），不得自动重发")
            return self._validated_id(response.json().get("id"))
        except (requests.RequestException, ValueError, AttributeError):
            raise NativeH3SubmissionUnconfirmed("提交未确认，未取得可查询的推理任务 ID；不得自动重发") from None

    @staticmethod
    def _validated_id(video_id: str) -> str:
        if not isinstance(video_id, str) or not _ID.fullmatch(video_id):
            raise ValueError("Invalid native H3 video ID")
        return video_id

    def _result(self, video_id: str, *, content: bool = False) -> requests.Response:
        path = "/v1/videos/" + self._validated_id(video_id) + ("/content" if content else "")
        try:
            response = self._session.get(self.base_url + path, headers=self._headers,
                                         timeout=(5, 60 if content else 15),
                                         allow_redirects=False, stream=content)
        except requests.RequestException:
            raise NativeH3Error("无法读取原推理任务，请保留任务 ID") from None
        if response.status_code != 200:
            response.close()
            raise NativeH3Error(f"无法读取原推理任务（HTTP {response.status_code}）")
        return response

    def query(self, video_id: str) -> str:
        with self._result(video_id) as response:
            try:
                status = response.json().get("status")
            except (ValueError, AttributeError):
                raise NativeH3Error("原推理任务状态响应无效") from None
        if not isinstance(status, str) or not status:
            raise NativeH3Error("原推理任务状态缺失")
        return status

    def open_video(self, video_id: str) -> requests.Response:
        """Caller closes the stream and validates actual video media before publishing."""
        return self._result(video_id, content=True)
