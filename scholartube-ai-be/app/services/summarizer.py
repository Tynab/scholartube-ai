from __future__ import annotations

import json
import logging
import math
import re
from collections.abc import Callable, Sequence
from typing import TYPE_CHECKING, Any, TypeVar

from pydantic import BaseModel, ValidationError

from app.core.config import Settings
from app.models.video import TranscriptChunk

if TYPE_CHECKING:
    from langchain_core.language_models.chat_models import BaseChatModel

logger = logging.getLogger(__name__)

T = TypeVar("T")

# Transcripts up to this size go to the study-material prompt as they are; longer ones are
# condensed first so that the whole video is covered instead of only its beginning.
DIRECT_TRANSCRIPT_CHAR_LIMIT = 24_000


class LLMNotConfiguredError(RuntimeError):
    """The requested AI provider is unknown or has no API key."""


class LLMModelNotAllowedError(ValueError):
    """The client asked for a model that the operator has not allowed."""


class LLMRequestError(RuntimeError):
    """The AI provider could not produce a usable response."""


class KeyConceptItem(BaseModel):
    term: str
    explanation: str
    why_it_matters: str = ""


class FlashcardItem(BaseModel):
    front: str
    back: str
    source_hint: str = ""


class QuizItem(BaseModel):
    question: str
    choices: list[str]
    answer: str
    explanation: str = ""


class OutlineItem(BaseModel):
    title: str
    bullets: list[str]


ARTIFACT_ITEM_MODELS: dict[str, type[BaseModel]] = {
    "key_concepts": KeyConceptItem,
    "flashcards": FlashcardItem,
    "quiz": QuizItem,
    "outline": OutlineItem,
}


def resolve_model(settings: Settings, provider: str | None, model_name: str | None) -> tuple[str, str]:
    """Return (provider, model) after checking both against what the operator configured."""
    selected_provider = _normalize_provider(provider or settings.ai_provider)
    allowed = settings.allowed_models_for(selected_provider)
    model = (model_name or "").strip() or allowed[0]
    if model not in allowed:
        raise LLMModelNotAllowedError(f"Model {model!r} is not allowed for {selected_provider}. Allowed: {', '.join(allowed)}.")
    return selected_provider, model


def ensure_provider_ready(settings: Settings, provider: str | None, model_name: str | None) -> tuple[str, str]:
    """Fail fast (before any transcript download or quota use) on a bad provider, model or missing key."""
    selected_provider, model = resolve_model(settings, provider, model_name)
    api_key = settings.openai_api_key if selected_provider == "openai" else settings.groq_api_key
    if not api_key:
        raise LLMNotConfiguredError(f"{selected_provider.upper()}_API_KEY is not configured.")
    return selected_provider, model


def summarize_transcript(
    *,
    settings: Settings,
    chunks: Sequence[TranscriptChunk],
    language: str,
    detail_level: str,
    provider: str | None,
    temperature: float,
    model_name: str | None,
) -> tuple[str, str]:
    selected_provider, model = resolve_model(settings, provider, model_name)
    llm = _build_llm(settings=settings, provider=selected_provider, model=model, temperature=temperature)
    groups = group_transcript(chunks, max_groups=settings.ai_max_map_calls)
    if not groups:
        raise LLMRequestError("Video has no transcript text to summarize.")

    from langchain_core.output_parsers import StrOutputParser
    from langchain_core.prompts import ChatPromptTemplate

    language_name = "tiếng Việt" if language == "vi" else "English"
    chunk_summaries = _map_summaries(llm, groups, language=language, max_concurrency=settings.ai_max_concurrency)
    combined = "\n\n".join(f"- Part {index + 1}:\n{summary}" for index, summary in enumerate(chunk_summaries))

    final_instruction = (
        f"Tổng hợp các tóm tắt đoạn thành một bản tóm tắt học thuật mạch lạc bằng {language_name}."
        if language == "vi"
        else "Combine the part summaries into a coherent academic summary in English."
    )
    final_prompt = ChatPromptTemplate.from_messages(
        [
            (
                "system",
                "Bạn là trợ lý tóm tắt cấp cao, ưu tiên tính chính xác, có cấu trúc và hữu ích cho việc học."
                if language == "vi"
                else "You are a senior summarization assistant. Prioritize accuracy, structure, and study value.",
            ),
            ("human", "{instruction}\n\n{format}\n\nPART SUMMARIES:\n{summaries}"),
        ]
    )
    final_chain = final_prompt | llm | StrOutputParser()
    result = _run_llm(
        lambda: final_chain.invoke(
            {
                "instruction": final_instruction,
                "format": _summary_format(language=language, detail_level=detail_level),
                "summaries": combined,
            }
        )
    )
    if not str(result).strip():
        raise LLMRequestError("The AI provider returned an empty summary.")
    return result, model


def generate_study_artifact(
    *,
    settings: Settings,
    chunks: Sequence[TranscriptChunk],
    artifact_type: str,
    language: str,
    provider: str | None,
    temperature: float,
    model_name: str | None,
) -> tuple[dict[str, Any], str]:
    if artifact_type not in ARTIFACT_ITEM_MODELS:
        raise LLMRequestError(f"Unsupported study artifact type: {artifact_type}")
    selected_provider, model = resolve_model(settings, provider, model_name)
    llm = _build_llm(settings=settings, provider=selected_provider, model=model, temperature=temperature)
    source = _study_source(llm, chunks, settings=settings, language=language)
    if not source:
        raise LLMRequestError("Video has no transcript text to build study material from.")

    from langchain_core.output_parsers import StrOutputParser
    from langchain_core.prompts import ChatPromptTemplate

    language_name = "tiếng Việt" if language == "vi" else "English"
    artifact_instruction = {
        "key_concepts": (
            "Trích xuất 10-15 khái niệm chính. Mỗi item có term, explanation, why_it_matters."
            if language == "vi"
            else "Extract 10-15 key concepts. Each item has term, explanation, why_it_matters."
        ),
        "flashcards": (
            "Tạo 12 flashcard học tập. Mỗi item có front, back, source_hint."
            if language == "vi"
            else "Create 12 study flashcards. Each item has front, back, source_hint."
        ),
        "quiz": (
            "Tạo 10 câu quiz trắc nghiệm. Mỗi item có question, choices (mảng chuỗi), answer, explanation."
            if language == "vi"
            else "Create 10 multiple-choice quiz questions. Each item has question, choices (array of strings), answer, explanation."
        ),
        "outline": (
            "Tạo dàn ý học tập theo chủ đề. Mỗi item có title và bullets (mảng chuỗi)."
            if language == "vi"
            else "Create a topic-based study outline. Each item has title and bullets (array of strings)."
        ),
    }[artifact_type]

    prompt = ChatPromptTemplate.from_messages(
        [
            (
                "system",
                "Bạn tạo học liệu từ transcript. Chỉ trả JSON hợp lệ, không markdown."
                if language == "vi"
                else "You create study materials from transcripts. Return valid JSON only, no markdown.",
            ),
            (
                "human",
                "Ngôn ngữ đầu ra: {language_name}\n"
                "Loại học liệu: {artifact_type}\n"
                "Yêu cầu: {instruction}\n\n"
                "JSON schema:\n"
                '{{"type":"{artifact_type}","items":[...]}}\n\n'
                "TRANSCRIPT:\n{transcript}",
            ),
        ]
    )
    chain = prompt | llm | StrOutputParser()
    raw = _run_llm(
        lambda: chain.invoke(
            {
                "language_name": language_name,
                "artifact_type": artifact_type,
                "instruction": artifact_instruction,
                "transcript": source,
            }
        )
    )
    return validate_artifact(artifact_type, parse_json_payload(raw)), model


def group_transcript(chunks: Sequence[TranscriptChunk], *, max_groups: int) -> list[str]:
    """Merge consecutive transcript chunks so that at most `max_groups` LLM calls are needed."""
    texts = [chunk.text.strip() for chunk in sorted(chunks, key=lambda item: item.chunk_index) if chunk.text and chunk.text.strip()]
    if len(texts) <= max_groups:
        return texts
    size = math.ceil(len(texts) / max_groups)
    return ["\n".join(texts[start : start + size]) for start in range(0, len(texts), size)]


def parse_json_payload(raw: str) -> Any:
    text = (raw or "").strip()
    fenced = re.match(r"^```(?:json)?\s*(.*?)\s*```$", text, flags=re.DOTALL)
    if fenced:
        text = fenced.group(1)
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass
    for pattern in (r"\{.*\}", r"\[.*\]"):
        match = re.search(pattern, text, flags=re.DOTALL)
        if match:
            try:
                return json.loads(match.group(0))
            except json.JSONDecodeError:
                continue
    raise LLMRequestError("The AI provider did not return valid JSON.")


def validate_artifact(artifact_type: str, payload: Any) -> dict[str, Any]:
    """Keep only items that match the schema of the artifact type."""
    model = ARTIFACT_ITEM_MODELS[artifact_type]
    raw_items = _extract_items(payload)
    items: list[dict[str, Any]] = []
    for raw_item in raw_items:
        try:
            items.append(model.model_validate(raw_item).model_dump())
        except ValidationError:
            continue
    if not items:
        raise LLMRequestError(f"The AI response did not contain valid {artifact_type} items.")
    return {"type": artifact_type, "items": items}


def _extract_items(payload: Any) -> list[Any]:
    if isinstance(payload, list):
        return payload
    if isinstance(payload, dict):
        if isinstance(payload.get("items"), list):
            return payload["items"]
        for value in payload.values():
            if isinstance(value, list):
                return value
    return []


def _study_source(llm: BaseChatModel, chunks: Sequence[TranscriptChunk], *, settings: Settings, language: str) -> str:
    ordered = [chunk for chunk in sorted(chunks, key=lambda item: item.chunk_index) if chunk.text and chunk.text.strip()]
    direct = "\n\n".join(f"[Part {chunk.chunk_index + 1}]\n{chunk.text.strip()}" for chunk in ordered)
    if len(direct) <= DIRECT_TRANSCRIPT_CHAR_LIMIT:
        return direct
    groups = group_transcript(ordered, max_groups=settings.ai_max_map_calls)
    summaries = _map_summaries(llm, groups, language=language, max_concurrency=settings.ai_max_concurrency)
    return "\n\n".join(f"[Part {index + 1}]\n{summary}" for index, summary in enumerate(summaries))


def _map_summaries(llm: BaseChatModel, groups: list[str], *, language: str, max_concurrency: int) -> list[str]:
    from langchain_core.output_parsers import StrOutputParser
    from langchain_core.prompts import ChatPromptTemplate

    instruction = (
        "Tóm tắt đoạn transcript sau thành 4-6 gạch đầu dòng, giữ đúng ý, không bịa."
        if language == "vi"
        else "Summarize the transcript part into 4-6 faithful bullet points. Do not invent facts."
    )
    prompt = ChatPromptTemplate.from_messages(
        [
            (
                "system",
                "Bạn là trợ lý học thuật, tóm tắt trung thực theo nội dung được cung cấp."
                if language == "vi"
                else "You are an academic assistant. Summarize only the supplied content.",
            ),
            ("human", "{instruction}\n\nTRANSCRIPT PART:\n{text}"),
        ]
    )
    chain = prompt | llm | StrOutputParser()
    inputs = [{"instruction": instruction, "text": text} for text in groups]
    return _run_llm(lambda: chain.batch(inputs, config={"max_concurrency": max_concurrency}))


def _build_llm(*, settings: Settings, provider: str, model: str, temperature: float) -> BaseChatModel:
    # Provider SDKs are imported lazily so the API starts fast and tests do not need them.
    if provider == "openai":
        if not settings.openai_api_key:
            raise LLMNotConfiguredError("OPENAI_API_KEY is not configured.")
        from langchain_openai import ChatOpenAI

        return ChatOpenAI(
            model=model,
            temperature=temperature,
            api_key=settings.openai_api_key,
            timeout=settings.ai_request_timeout_seconds,
            max_retries=2,
        )

    if not settings.groq_api_key:
        raise LLMNotConfiguredError("GROQ_API_KEY is not configured.")
    from langchain_groq import ChatGroq

    return ChatGroq(
        model=model,
        temperature=temperature,
        api_key=settings.groq_api_key,
        timeout=settings.ai_request_timeout_seconds,
        max_retries=2,
    )


def _run_llm(call: Callable[[], T]) -> T:
    try:
        return call()
    except Exception as exc:  # provider SDKs raise many different error types
        logger.exception("AI provider request failed")
        raise LLMRequestError(f"AI provider request failed: {exc.__class__.__name__}") from exc


def _normalize_provider(provider: str) -> str:
    normalized = provider.lower().strip()
    if normalized not in {"groq", "openai"}:
        raise LLMNotConfiguredError(f"Unsupported AI provider: {provider}")
    return normalized


def _summary_format(*, language: str, detail_level: str) -> str:
    if language == "en":
        formats = {
            "brief": "Output:\n1. TL;DR (2-3 sentences)\n2. 5 key points\n3. One study takeaway",
            "standard": "Output:\n1. TL;DR (3-4 sentences)\n2. Main points (8-12 bullets)\n3. Key terms\n4. Study questions",
            "deep": (
                "Output:\n1. Executive summary\n2. Structured outline\n3. Key terms and concepts\n"
                "4. Timeline if available\n5. Open research or study questions"
            ),
        }
    else:
        formats = {
            "brief": "Đầu ra:\n1. TL;DR (2-3 câu)\n2. 5 ý chính\n3. Một takeaway học tập",
            "standard": "Đầu ra:\n1. TL;DR (3-4 câu)\n2. Ý chính (8-12 bullet)\n3. Thuật ngữ quan trọng\n4. Câu hỏi ôn tập",
            "deep": (
                "Đầu ra:\n1. Tóm tắt điều hành\n2. Dàn ý có cấu trúc\n3. Thuật ngữ/khái niệm chính\n"
                "4. Timeline nếu có\n5. Câu hỏi nghiên cứu hoặc học sâu"
            ),
        }
    return formats[detail_level]
