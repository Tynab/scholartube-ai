from __future__ import annotations

import json
import logging
import re
from typing import TYPE_CHECKING, Any

from app.core.config import Settings
from app.models.video import TranscriptChunk

if TYPE_CHECKING:
    from langchain_core.language_models.chat_models import BaseChatModel

logger = logging.getLogger(__name__)


class LLMNotConfiguredError(RuntimeError):
    """The requested AI provider is unknown or has no API key."""


class LLMRequestError(RuntimeError):
    """The AI provider could not produce a response."""


def summarize_transcript(
    *,
    settings: Settings,
    chunks: list[TranscriptChunk],
    language: str,
    detail_level: str,
    provider: str | None,
    temperature: float,
    model_name: str | None,
) -> tuple[str, str]:
    selected_provider = _normalize_provider(provider or settings.ai_provider)
    model = model_name or settings.default_model_for(selected_provider)
    llm = _build_llm(settings=settings, provider=selected_provider, model=model, temperature=temperature)
    if not chunks:
        raise LLMRequestError("Video has no transcript chunks to summarize.")

    from langchain_core.output_parsers import StrOutputParser
    from langchain_core.prompts import ChatPromptTemplate

    language_name = "tiếng Việt" if language == "vi" else "English"

    chunk_instruction = (
        "Tóm tắt đoạn transcript sau thành 4-6 gạch đầu dòng, giữ đúng ý, không bịa."
        if language == "vi"
        else "Summarize the transcript chunk into 4-6 faithful bullet points. Do not invent facts."
    )
    final_instruction = (
        f"Tổng hợp các tóm tắt đoạn thành một bản tóm tắt học thuật mạch lạc bằng {language_name}."
        if language == "vi"
        else "Combine the chunk summaries into a coherent academic summary in English."
    )
    final_format = _summary_format(language=language, detail_level=detail_level)

    chunk_prompt = ChatPromptTemplate.from_messages(
        [
            (
                "system",
                "Bạn là trợ lý học thuật, tóm tắt trung thực theo nội dung được cung cấp."
                if language == "vi"
                else "You are an academic assistant. Summarize only the supplied content.",
            ),
            ("human", "{instruction}\n\nTRANSCRIPT CHUNK:\n{text}"),
        ]
    )
    chunk_chain = chunk_prompt | llm | StrOutputParser()

    inputs = [{"instruction": chunk_instruction, "text": chunk.text} for chunk in chunks]
    chunk_summaries = _run_llm(lambda: chunk_chain.batch(inputs))
    combined = "\n\n".join([f"- Chunk {index + 1}:\n{summary}" for index, summary in enumerate(chunk_summaries)])

    final_prompt = ChatPromptTemplate.from_messages(
        [
            (
                "system",
                "Bạn là trợ lý tóm tắt cấp cao, ưu tiên tính chính xác, có cấu trúc và hữu ích cho việc học."
                if language == "vi"
                else "You are a senior summarization assistant. Prioritize accuracy, structure, and study value.",
            ),
            ("human", "{instruction}\n\n{format}\n\nCHUNK SUMMARIES:\n{summaries}"),
        ]
    )
    final_chain = final_prompt | llm | StrOutputParser()
    result = _run_llm(
        lambda: final_chain.invoke(
            {
                "instruction": final_instruction,
                "format": final_format,
                "summaries": combined,
            }
        )
    )
    return result, model


def generate_study_artifact(
    *,
    settings: Settings,
    chunks: list[TranscriptChunk],
    artifact_type: str,
    language: str,
    provider: str | None,
    temperature: float,
    model_name: str | None,
) -> tuple[dict[str, Any], str]:
    selected_provider = _normalize_provider(provider or settings.ai_provider)
    model = model_name or settings.default_model_for(selected_provider)
    llm = _build_llm(settings=settings, provider=selected_provider, model=model, temperature=temperature)
    if not chunks:
        raise LLMRequestError("Video has no transcript chunks to build study material from.")

    from langchain_core.output_parsers import StrOutputParser
    from langchain_core.prompts import ChatPromptTemplate

    language_name = "tiếng Việt" if language == "vi" else "English"
    transcript = "\n\n".join([f"[Chunk {chunk.chunk_index + 1}]\n{chunk.text}" for chunk in chunks[:20]])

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
            "Tạo 10 câu quiz trắc nghiệm. Mỗi item có question, choices, answer, explanation."
            if language == "vi"
            else "Create 10 multiple-choice quiz questions. Each item has question, choices, answer, explanation."
        ),
        "outline": (
            "Tạo dàn ý học tập theo chủ đề. Mỗi section có title và bullets."
            if language == "vi"
            else "Create a topic-based study outline. Each section has title and bullets."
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
                "JSON schema gợi ý:\n"
                "{{\"type\":\"{artifact_type}\",\"items\":[...]}}\n\n"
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
                "transcript": transcript,
            }
        )
    )
    return _parse_json_object(raw), model


def _build_llm(*, settings: Settings, provider: str, model: str, temperature: float) -> BaseChatModel:
    # Provider SDKs are imported lazily so the API starts fast and tests do not need them.
    if provider == "openai":
        if not settings.openai_api_key:
            raise LLMNotConfiguredError("OPENAI_API_KEY is not configured.")
        from langchain_openai import ChatOpenAI

        return ChatOpenAI(model=model, temperature=temperature, api_key=settings.openai_api_key)

    if not settings.groq_api_key:
        raise LLMNotConfiguredError("GROQ_API_KEY is not configured.")
    from langchain_groq import ChatGroq

    return ChatGroq(model=model, temperature=temperature, api_key=settings.groq_api_key)


def _run_llm(call: Any) -> Any:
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
            "deep": "Output:\n1. Executive summary\n2. Structured outline\n3. Key terms and concepts\n4. Timeline if available\n5. Open research or study questions",
        }
    else:
        formats = {
            "brief": "Đầu ra:\n1. TL;DR (2-3 câu)\n2. 5 ý chính\n3. Một takeaway học tập",
            "standard": "Đầu ra:\n1. TL;DR (3-4 câu)\n2. Ý chính (8-12 bullet)\n3. Thuật ngữ quan trọng\n4. Câu hỏi ôn tập",
            "deep": "Đầu ra:\n1. Tóm tắt điều hành\n2. Dàn ý có cấu trúc\n3. Thuật ngữ/khái niệm chính\n4. Timeline nếu có\n5. Câu hỏi nghiên cứu hoặc học sâu",
        }
    return formats[detail_level]


def _parse_json_object(raw: str) -> dict[str, Any]:
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", raw, flags=re.DOTALL)
        if not match:
            return {"type": "raw", "items": [], "raw": raw}
        try:
            parsed = json.loads(match.group(0))
        except json.JSONDecodeError:
            return {"type": "raw", "items": [], "raw": raw}

    if isinstance(parsed, dict):
        return parsed
    return {"type": "list", "items": parsed if isinstance(parsed, list) else [parsed]}
