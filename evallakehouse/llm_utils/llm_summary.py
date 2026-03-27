"""
LLM-based cluster summary generation.
Swap out generate_cluster_summary() to plug in a different backend.
"""
from __future__ import annotations


def generate_cluster_summary(texts: list[str], model: str, api_key: str) -> str:
    import os
    provider = os.environ.get("INFERENCE_PROVIDER", "openai").lower()
    sample = "\n".join(f"- {t[:300]}" for t in texts[:10])
    prompt = "You summarise clusters of failing LLM evaluation cases in one concise sentence.\n\nFailing cases:\n" + sample + "\n\nSummarise the common failure pattern:"
    if provider == "gemini":
        from google import genai
        from google.genai import types
        client = genai.Client(api_key=api_key)
        response = client.models.generate_content(
            model=model,
            contents=prompt,
            config=types.GenerateContentConfig(max_output_tokens=100, temperature=0.3),
        )
        return response.text.strip()
    from openai import OpenAI
    response = OpenAI(api_key=api_key).chat.completions.create(
        model=model,
        messages=[{"role": "user", "content": prompt}],
        max_tokens=100,
        temperature=0.3,
    )
    return response.choices[0].message.content.strip()
