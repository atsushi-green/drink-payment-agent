import os
from typing import Optional

from langchain.chat_models import init_chat_model
from langchain_core.language_models import BaseChatModel


def get_llm_client(
    model: Optional[str] = None,
    provider: Optional[str] = None,
    **model_kwargs,
) -> BaseChatModel:
    """LangChainのinit_chat_modelを使用してLLMクライアントを初期化します。

    Args:
        model: モデル名。省略時は環境変数 ``LLM_MODEL`` を参照
            （デフォルト: ``gpt-4o-mini``）。
        provider: プロバイダー名。省略時は環境変数
            ``LLM_MODEL_PROVIDER`` を参照（デフォルト: ``azure_openai``）。
        **model_kwargs: temperature など init_chat_model に渡す追加パラメータ。
    """
    model = model or os.environ.get("LLM_MODEL", "gpt-4o-mini")
    provider = provider or os.environ.get("LLM_MODEL_PROVIDER", "azure_openai")

    kwargs: dict = {}
    if provider == "azure_openai":
        kwargs["api_key"] = os.environ.get("AZURE_OPENAI_API_KEY", "")
        kwargs["base_url"] = os.environ.get("AZURE_OPENAI_ENDPOINT", "")
        kwargs.update(model_kwargs)
        return init_chat_model(model=model, model_provider="openai", **kwargs)
    else:
        if "OPENAI_API_KEY" in os.environ:
            kwargs["api_key"] = os.environ["OPENAI_API_KEY"]

    kwargs.update(model_kwargs)
    return init_chat_model(model=model, model_provider=provider, **kwargs)
