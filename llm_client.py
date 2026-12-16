import os
import time
from typing import Any, Dict, List, Optional
from openai import OpenAI
from dotenv import load_dotenv

load_dotenv()

CHAOS_STATE = {
    "simulate_primary_llm_failure": False,
    "simulate_calendar_api_failure": False,
}


class ResilientLLMClient:
    """
    Wraps GitHub Models (https://models.github.ai/inference) with automatic circuit-breaker failover:
      Tier 1: openai/gpt-4o-mini
      Tier 2: meta/Llama-3.3-70B-Instruct
      Tier 3: Deterministic rule-based recovery responder
    """

    def __init__(self):
        self.base_url = os.getenv("GITHUB_MODELS_BASE_URL", "https://models.github.ai/inference")
        self.api_key = os.getenv("GITHUB_TOKEN", "")
        self.primary_model = os.getenv("PRIMARY_MODEL", "openai/gpt-4o-mini")
        self.fallback_model = os.getenv("FALLBACK_MODEL", "meta/Llama-3.3-70B-Instruct")
        self.client = OpenAI(base_url=self.base_url, api_key=self.api_key or "missing-token")

    def _estimate_cost(self, prompt_tokens: int, completion_tokens: int) -> float:
        return round((prompt_tokens * 0.15 + completion_tokens * 0.60) / 1_000_000, 6)

    def chat_completion(
        self,
        messages: List[Dict[str, Any]],
        tools: Optional[List[Dict[str, Any]]] = None,
        temperature: float = 0.2,
    ) -> Dict[str, Any]:
        start = time.perf_counter()
        active_key = os.getenv("GITHUB_TOKEN", "") or self.api_key
        if active_key and active_key != self.client.api_key:
            self.api_key = active_key
            self.client.api_key = active_key

        models_to_try = [self.primary_model, self.fallback_model]
        last_error = None

        for idx, model_name in enumerate(models_to_try):
            if idx == 0 and CHAOS_STATE["simulate_primary_llm_failure"]:
                last_error = "Simulated Primary LLM 503 Service Unavailable (Chaos Test)"
                continue

            if not active_key or active_key == "ghp_your_new_token_here":
                last_error = "GITHUB_TOKEN not configured"
                break

            try:
                kwargs: Dict[str, Any] = {
                    "model": model_name,
                    "messages": messages,
                    "temperature": temperature,
                    "timeout": 20.0,
                }
                if tools:
                    kwargs["tools"] = tools
                    kwargs["tool_choice"] = "auto"

                resp = self.client.chat.completions.create(**kwargs)
                latency_ms = round((time.perf_counter() - start) * 1000, 1)
                usage = resp.usage
                p_tok = usage.prompt_tokens if usage else 400
                c_tok = usage.completion_tokens if usage else 120
                msg = resp.choices[0].message

                return {
                    "message": msg,
                    "content": msg.content or "",
                    "tool_calls": msg.tool_calls or [],
                    "model_used": f"{model_name} (failover)" if idx > 0 else model_name,
                    "latency_ms": latency_ms,
                    "prompt_tokens": p_tok,
                    "completion_tokens": c_tok,
                    "cost_usd": self._estimate_cost(p_tok, c_tok),
                    "failover_triggered": idx > 0,
                    "error": last_error,
                }
            except Exception as exc:
                last_error = str(exc)
                continue

        latency_ms = round((time.perf_counter() - start) * 1000, 1)
        fallback_reply = (
            "I'm experiencing a brief connection delay with our primary AI engine, "
            "but your inquiry has been safely logged. Razorpay's standard domestic payment "
            "gateway fee is 2.00% + 18% GST with ₹0 setup fee and ₹0 AMC (plus 0% fee for "
            "the first 90 days up to ₹5L GMV for eligible new merchants). Would you like me "
            "to arrange a priority callback from a Razorpay specialist?"
        )
        return {
            "message": None,
            "content": fallback_reply,
            "tool_calls": [],
            "model_used": "offline-graceful-fallback",
            "latency_ms": latency_ms,
            "prompt_tokens": 0,
            "completion_tokens": 0,
            "cost_usd": 0.0,
            "failover_triggered": True,
            "error": last_error,
        }


llm_client = ResilientLLMClient()
