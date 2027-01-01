"""Deterministic LangChain fakes shared by backend tests."""

from typing import Any

from langchain_core.callbacks import CallbackManagerForLLMRun
from langchain_core.embeddings import Embeddings
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from langchain_core.runnables import RunnableLambda
from pydantic import BaseModel


class FakeGeminiChatModel(BaseChatModel):
    """Minimal LangChain chat model returning deterministic content + real usage_metadata."""

    response_text: str = 'Deterministic lesson notes covering key concepts clearly.'
    structured_payloads: dict[str, Any] = {}
    input_tokens: int = 42
    output_tokens: int = 24
    should_raise: Exception | None = None

    @property
    def _llm_type(self) -> str:
        return 'fake-google-gemini'

    def _generate(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: CallbackManagerForLLMRun | None = None,
        **kwargs: Any,
    ) -> ChatResult:
        if self.should_raise is not None:
            raise self.should_raise
        msg = AIMessage(
            content=self.response_text,
            usage_metadata={
                'input_tokens': self.input_tokens,
                'output_tokens': self.output_tokens,
                'total_tokens': self.input_tokens + self.output_tokens,
            },
        )
        return ChatResult(generations=[ChatGeneration(message=msg)])

    def with_structured_output(self, schema: type[BaseModel], **kwargs: Any):
        name = schema.__name__
        payload = self.structured_payloads.get(name)
        err = self.should_raise
        inp = self.input_tokens
        out = self.output_tokens

        def _run(_input, config=None):
            if err is not None:
                raise err
            # Fire callbacks manually so UsageTrackingCallbackHandler records telemetry
            raw_cbs = (config or {}).get('callbacks')
            if raw_cbs is None:
                callbacks = []
            elif hasattr(raw_cbs, 'handlers'):
                callbacks = list(raw_cbs.handlers)
            elif isinstance(raw_cbs, (list, tuple)):
                callbacks = list(raw_cbs)
            else:
                callbacks = []
            from langchain_core.outputs import LLMResult
            import uuid
            rid = uuid.uuid4()
            llm_res = LLMResult(
                generations=[[ChatGeneration(message=AIMessage(
                    content='',
                    usage_metadata={'input_tokens': inp, 'output_tokens': out, 'total_tokens': inp + out},
                ))]],
            )
            for cb in callbacks:
                if hasattr(cb, 'on_chat_model_start'):
                    cb.on_chat_model_start({}, [], run_id=rid)
                if hasattr(cb, 'on_llm_end'):
                    cb.on_llm_end(llm_res, run_id=rid)
            if payload is None:
                raise AssertionError(f'No fake structured payload configured for schema {name}')
            return schema.model_validate(payload)

        from langchain_core.runnables import RunnableConfig
        def _run_with_config(_input, config: RunnableConfig):
            return _run(_input, config)

        return RunnableLambda(_run_with_config)


class FakeEmbeddings(Embeddings):
    """Deterministic bag-of-keywords 4D embeddings for repeatable RAG tests."""

    @staticmethod
    def _embed(text: str) -> list[float]:
        low = (text or '').lower()
        vec = [
            1.0 if ('linear' in low or 'mse' in low or 'regression' in low) else 0.01,
            1.0 if ('logistic' in low or 'sigmoid' in low or 'binary' in low) else 0.01,
            1.0 if ('tree' in low or 'entropy' in low or 'gini' in low) else 0.01,
            1.0 if ('secret' in low or 'vault' in low or 'private' in low) else 0.01,
        ]
        return vec

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [self._embed(t) for t in texts]

    def embed_query(self, text: str) -> list[float]:
        return self._embed(text)
