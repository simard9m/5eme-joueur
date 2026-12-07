import os
import time
import json

from pathlib import Path
from copy import deepcopy
from functools import lru_cache

from dotenv import load_dotenv

from langchain_groq import ChatGroq
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.output_parsers import StrOutputParser

from .llm_context import build_llm_context
from .commentary_prompts import SYSTEM_PROMPT


BASE = Path(__file__).resolve().parent.parent

load_dotenv(BASE / ".env")


MAX_COMMENT_WORDS = 40


# Initialize the language model and chain
@lru_cache(maxsize=1)
def get_chain():

    api_key = os.getenv("GROQ_API_KEY")

    if not api_key:
        raise RuntimeError("GROQ_API_KEY manquante.")

    model = os.getenv(
        "LLM_MODEL",
        "openai/gpt-oss-120b"
    )

    llm = ChatGroq(
        model=model,
        api_key=api_key,
        temperature=0.7,
        reasoning_effort="low",
        max_tokens=512,
        timeout=15.0,
        max_retries=0
    )

    prompt = ChatPromptTemplate.from_messages([
        ("system", "{system_prompt}"),
        ("human", "{context}")
    ])

    return prompt | llm


parser = StrOutputParser()


# Generate commentary from the current game
def generate_commentary(
    store,
    include_transcripts=False,
    context=None
):
    if context is None:
        context = build_llm_context(store)

    context = deepcopy(context)
    
    context.pop("game_id", None)

    model = os.getenv(
        "LLM_MODEL",
        "openai/gpt-oss-120b"
    )

    # Exclude speech unless explicitly authorized
    if not include_transcripts:

        context["observations"][
            "recent_transcripts"
        ] = []

    # Check for available activity
    has_activity = bool(
        context["official_state"]["recent_events"]
        or context["observations"]["recent_transcripts"]
    )

    context["has_recent_activity"] = has_activity

    # Avoid unnecessary API calls
    if not has_activity:

        return {
            "comment": None,
            "silent": True,
            "reason": "no_recent_activity",
            "framework": "LangChain",
            "model": model,
            "latency": 0,
            "input_tokens": 0,
            "output_tokens": 0,
            "total_tokens": 0,
            "word_count": 0
        }

    chain = get_chain()

    # Execute the LangChain pipeline
    start = time.perf_counter()

    response = chain.invoke({
        "system_prompt": SYSTEM_PROMPT,
        "context": json.dumps(
            context,
            ensure_ascii=False
        )
    })

    # Extract the generated commentary
    comment = parser.invoke(response).strip()

    elapsed = time.perf_counter() - start

    # Extract performance metadata
    metadata = response.response_metadata

    usage = metadata.get("token_usage", {})

    finish_reason = metadata.get("finish_reason")

    if not comment:
        raise RuntimeError("Commentaire vide.")

    if finish_reason != "stop":
        raise RuntimeError(
            f"Réponse incomplète : {finish_reason}"
        )

    # Handle silence
    silent = comment == "SILENCE"

    reason = (
        "model_selected_silence"
        if silent
        else None
    )

    word_count = (
        0 if silent else len(comment.split())
    )

    # Reject comments exceeding the word limit
    if word_count > MAX_COMMENT_WORDS:

        silent = True
        reason = "word_limit_exceeded"

    # Build the final result
    result = {
        "comment": None if silent else comment,
        "silent": silent,
        "reason": reason,
        "framework": "LangChain",
        "model": model,
        "latency": elapsed,
        "input_tokens": usage.get("prompt_tokens", 0),
        "output_tokens": usage.get("completion_tokens", 0),
        "total_tokens": usage.get("total_tokens", 0),
        "word_count": word_count,
        "finish_reason": finish_reason
    }

    # Display performance information
    print("\n--- COMMENTARY ---")

    print("Framework : LangChain")
    print("Modèle :", model)
    print(f"Latence : {elapsed:.3f} s")
    print("Tokens :", result["total_tokens"])
    print("Silence :", silent)
    print("Raison :", reason)

    if not silent:
        print("Commentaire :", comment)

    return result