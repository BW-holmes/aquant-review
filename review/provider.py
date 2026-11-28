import json
import os

import numpy as np

from .settings import EMBEDDING_MODEL, MODEL


class ModelError(RuntimeError):
    """可向界面展示的上游错误，不包含认证信息和响应正文。"""


def _sdk():
    import dashscope

    key = os.getenv("DASHSCOPE_API_KEY")
    if not key:
        raise ModelError("实时调用需要在后端 .env 中配置 DASHSCOPE_API_KEY。")
    if os.getenv("DASHSCOPE_NATIVE_BASE_URL"):
        dashscope.base_http_api_url = os.environ["DASHSCOPE_NATIVE_BASE_URL"]
    return dashscope, key


def _check(response):
    if getattr(response, "status_code", 0) != 200 or not getattr(response, "output", None):
        status = getattr(response, "status_code", "无状态码")
        code = getattr(response, "code", None) or "EmptyResponse"
        raise ModelError(f"百炼服务返回 {status}（{code}）。请检查账号权限、额度和区域。")


def generate_json(system, user):
    sdk, key = _sdk()
    try:
        response = sdk.Generation.call(
            model=MODEL, api_key=key, temperature=0.01, result_format="message",
            messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
            response_format={"type": "json_object"}, max_tokens=380, timeout=30,
        )
    except Exception as exc:
        raise ModelError("无法连接百炼文本生成服务。请检查网络和服务地址。") from exc
    _check(response)
    try:
        value = json.loads(response.output.choices[0].message.content)
        if not isinstance(value, dict):
            raise ValueError
        return value
    except (ValueError, TypeError, KeyError, AttributeError, IndexError) as exc:
        raise ModelError("模型返回的数据不符合约定的 JSON 对象格式。") from exc


def get_embeddings(texts, text_type="document"):
    sdk, key = _sdk()
    try:
        response = sdk.TextEmbedding.call(
            model=EMBEDDING_MODEL, input=texts, text_type=text_type, api_key=key, timeout=30,
        )
    except Exception as exc:
        raise ModelError("无法连接百炼向量服务。请检查网络和服务地址。") from exc
    _check(response)
    try:
        items = sorted(response.output["embeddings"], key=lambda item: item["text_index"])
        if [item["text_index"] for item in items] != list(range(len(texts))):
            raise ValueError
        matrix = np.asarray([item["embedding"] for item in items], dtype=np.float32)
        if matrix.ndim != 2 or not np.isfinite(matrix).all() or (np.linalg.norm(matrix, axis=1) == 0).any():
            raise ValueError
        return matrix
    except (ValueError, TypeError, KeyError) as exc:
        raise ModelError("百炼返回了不完整或无效的向量。") from exc
