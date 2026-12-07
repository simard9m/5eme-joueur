import os
import time
import json

from dotenv import load_dotenv

from langchain_groq import ChatGroq
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.output_parsers import StrOutputParser

from test_llm import SYSTEM_PROMPT, TESTS


load_dotenv()

API_KEY = os.getenv("GROQ_API_KEY")
MODEL = os.getenv("LLM_MODEL", "openai/gpt-oss-120b")


if not API_KEY:
    raise RuntimeError("GROQ_API_KEY manquante.")


# Configure the language model
llm = ChatGroq(
    model=MODEL,
    api_key=API_KEY,
    temperature=0.7,
    reasoning_effort="low",
    max_tokens=512,
    timeout=15.0,
    max_retries=0
)


# Build the prompt template
prompt = ChatPromptTemplate.from_messages([
    ("system", "{system_prompt}"),
    ("human", "{context}")
])


# Initialize the output parser
parser = StrOutputParser()


# Compose the LangChain pipeline
chain = prompt | llm


def generate_comment(context):

    start = time.perf_counter()

    # Execute the chain
    response = chain.invoke({
        "system_prompt": SYSTEM_PROMPT,
        "context": json.dumps(
            context,
            ensure_ascii=False
        )
    })

    # Extract the final text
    comment = parser.invoke(response).strip()

    elapsed = time.perf_counter() - start

    # Retrieve response metadata
    metadata = response.response_metadata

    usage = metadata.get("token_usage", {})

    finish_reason = metadata.get("finish_reason")

    if not comment:
        raise RuntimeError(
            "Le LLM a retourné une réponse vide."
        )

    if finish_reason != "stop":
        raise RuntimeError(
            f"Réponse incomplète : {finish_reason}"
        )

    return {
        "comment": comment,
        "latency": elapsed,
        "input_tokens": usage.get("prompt_tokens", 0),
        "output_tokens": usage.get("completion_tokens", 0),
        "total_tokens": usage.get("total_tokens", 0),
        "word_count": len(comment.split()),
        "silent": comment == "SILENCE",
        "finish_reason": finish_reason
    }


if __name__ == "__main__":

    results = []

    for name, context in TESTS:

        print("\n" + "=" * 60)
        print("TEST :", name)

        result = generate_comment(context)

        result["test"] = name
        result["model"] = MODEL
        result["framework"] = "LangChain"

        results.append(result)

        print("\n--- COMMENTAIRE FINAL ---")
        print(result["comment"])

        print("\n--- PERFORMANCE ---")

        print("Framework : LangChain")
        print("Modèle :", MODEL)
        print("RAG activé :", True)
        print("Nombre d'appels :", 1)

        print(
            f"Latence : {result['latency']:.3f} s"
        )

        print(
            "Tokens entrée :",
            result["input_tokens"]
        )

        print(
            "Tokens sortie :",
            result["output_tokens"]
        )

        print(
            "Tokens totaux :",
            result["total_tokens"]
        )

        print(
            "Nombre de mots :",
            result["word_count"]
        )

        print(
            "Limite respectée :",
            result["word_count"] <= 40
        )

        print("Silence :", result["silent"])
        print("Fin :", result["finish_reason"])

        time.sleep(1)


    # Calculate average metrics for Beast Within
    beast_results = results[:3]

    avg_latency = sum(
        r["latency"] for r in beast_results
    ) / len(beast_results)

    avg_tokens = sum(
        r["total_tokens"] for r in beast_results
    ) / len(beast_results)


    print("\n" + "=" * 60)
    print("RÉSUMÉ — LANGCHAIN")

    print(
        f"Latence moyenne : {avg_latency:.3f} s"
    )

    print(
        f"Tokens moyens : {avg_tokens:.1f}"
    )

    print(
        "Consommation totale des quatre tests :",
        sum(r["total_tokens"] for r in results)
    )


    # Save experimental results
    with open(
        "langchain_experiment_results.json",
        "w",
        encoding="utf-8"
    ) as file:

        json.dump(
            results,
            file,
            indent=4,
            ensure_ascii=False
        )

    print("\nRésultats sauvegardés.")