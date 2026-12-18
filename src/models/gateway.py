"""Model Gateway – cổng duy nhất cho mọi lệnh gọi LLM, VLM, embedding, ASR (đặc tả mục 11.9, 11.10, 19.6).

Chuỗi xử lý một lệnh gọi (11.9):
1. Nạp cấu hình tác vụ; `live` chỉ cho tác vụ `qualified`, `allow_trial` mở cho `trial`.
2. Kiểm năng lực (ảnh → model phải có vision).
3. Dựng prompt Jinja2; `prompt_version` = tên file.
4. Ước tính token; vượt `num_ctx − max_tokens` → rút gọn (`shrink`) → vẫn vượt thì `context_overflow`.
5. Gọi provider kèm JSON schema gốc.
6. Kiểm Pydantic; sai → gửi lại kèm lỗi tối đa `retries` lần.
7. Hết lần → model kế tiếp trong `fallback`; hết danh sách → `failed` (bản ghi nghiệp vụ gắn `review_required`).
8. Mỗi lần gọi một dòng `model_calls`.
9. Cache theo task_id + model_ref + prompt_version + input_hash.
"""

from __future__ import annotations

import hashlib
import json
import math
import sqlite3
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel

from src.models.config import REPO_ROOT, ModelResult, ModelsConfig, ModelSpec, TaskConfig
from src.models.prompts import render
from src.models.providers.base import Provider, ProviderRequest, ProviderResponse
from src.models.repair import OutputInvalid, parse_output, repair_prompt
from src.models.secrets import get_api_key
from src.models.usage_log import ResultCache, UsageLog, input_hash

# Mặc định khi runtime trong models.yaml không khai (giá trị gốc nằm ở configs/models.yaml).
DEFAULT_CHARS_PER_TOKEN = 3.0
DEFAULT_IMAGE_TOKENS = 800

Shrink = Callable[[dict[str, Any]], dict[str, Any] | None]
CostGuard = Callable[[str, str, float], None]


class ConfigError(RuntimeError):
    """Cấu hình không cho phép lệnh gọi (thiếu vision, thiếu prompt, provider lạ…)."""


class SourceTextLeak(RuntimeError):
    """REF-06: prompt của tác vụ viết chứa lời thoại nguồn hoặc mã băm khung hình của video gốc."""


DEFAULT_SOURCE_GUARD_PATH = REPO_ROOT / "configs" / "evaluation.yaml"


def load_source_guard(path: Path = DEFAULT_SOURCE_GUARD_PATH) -> dict[str, Any] | None:
    import yaml

    if not path.is_file():
        return None
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    guard = data.get("source_guard")
    if not isinstance(guard, dict):
        return None
    out = dict(guard)
    # D-036: cùng danh sách cụm được phép với anti_copy (tên sản phẩm/danh mục trong DB thêm lúc kiểm)
    anti = data.get("anti_copy")
    anti = anti if isinstance(anti, dict) else {}
    if "allow_phrases" in out:
        raise ConfigError("source_guard không khai allow_phrases riêng; dùng anti_copy.allow_phrases (D-036)")
    out["allow_phrases"] = list(anti.get("allow_phrases") or [])
    return out


class TrialNotAllowed(RuntimeError):
    """`--live` gọi tác vụ chưa `qualified` mà không có `--allow-trial` (mục 11.9 bước 1, MODEL-05)."""


def build_provider(name: str, cfg: dict[str, Any], env_file: Path | None = None) -> Provider:
    """Dựng provider theo `kind` trong `providers.<name>` của models.yaml."""
    kind = cfg.get("kind")
    env = cfg.get("api_key_env")
    key = get_api_key(env, env_file) if env else None

    def _dir(value: Any) -> Path | None:
        if not value:
            return None
        p = Path(value)
        return p if p.is_absolute() else REPO_ROOT / p

    if kind == "fake":
        from src.models.providers.fake import FakeProvider

        d = _dir(cfg.get("fixtures_dir")) or REPO_ROOT / "tests" / "fixtures" / "model_responses"
        return FakeProvider(d)
    if kind == "ollama":
        from src.models.providers.ollama import OllamaProvider

        return OllamaProvider(cfg.get("base_url") or "http://localhost:11434")
    if kind == "openai_compatible":
        from src.models.providers.openai_compatible import OpenAICompatibleProvider

        return OpenAICompatibleProvider(cfg.get("base_url"), key)
    if kind == "anthropic":
        from src.models.providers.anthropic import AnthropicProvider

        return AnthropicProvider(key, cfg.get("base_url"))
    if kind == "gemini":
        from src.models.providers.gemini import GeminiProvider

        return GeminiProvider(key, cfg.get("base_url"))
    if kind == "local_embedding":
        from src.models.providers.local_embedding import LocalEmbeddingProvider

        return LocalEmbeddingProvider(cfg.get("device", "auto"), _dir(cfg.get("models_dir")))
    if kind == "local_asr":
        from src.models.providers.local_asr import LocalASRProvider

        return LocalASRProvider(
            cfg.get("device", "cuda"), cfg.get("compute_type", "int8_float16"), _dir(cfg.get("models_dir"))
        )
    raise ConfigError(f"provider '{name}': kind '{kind}' không hỗ trợ")


class ModelGateway:
    def __init__(
        self,
        config: ModelsConfig,
        conn: sqlite3.Connection | None = None,
        *,
        live: bool = False,
        allow_trial: bool = False,
        providers: dict[str, Any] | None = None,
        cache_dir: Path | None = None,
        prompts_root: Path | None = None,
        env_file: Path | None = None,
        cost_guard: CostGuard | None = None,
        source_guard: dict[str, Any] | Literal["default"] | None = "default",
    ) -> None:
        self.config = config
        # REF-06: mặc định đọc configs/evaluation.yaml; None = tắt (chỉ dùng trong test riêng)
        self.source_guard = load_source_guard() if source_guard == "default" else source_guard
        if source_guard == "default" and self.source_guard is None:
            # fail-closed: thiếu cấu hình source_guard thì không chạy (REF-06)
            raise ConfigError(f"thiếu khối source_guard trong {DEFAULT_SOURCE_GUARD_PATH} (REF-06)")
        self.conn = conn
        self.live = live
        self.allow_trial = allow_trial
        self._providers: dict[str, Any] = dict(providers or {})
        self.cache = ResultCache(cache_dir)
        self.prompts_root = prompts_root or REPO_ROOT
        self.env_file = env_file
        self.cost_guard = cost_guard
        self.log = UsageLog(conn)
        rt = config.runtime
        self.chars_per_token = float(rt.get("chars_per_token") or DEFAULT_CHARS_PER_TOKEN)
        self.image_tokens = int(rt.get("image_tokens") or DEFAULT_IMAGE_TOKENS)
        self.keep_alive: str | None = rt.get("keep_alive")

    # ------------------------------------------------------------------ tra cứu

    @property
    def calls_log(self) -> list[dict[str, Any]]:
        return self.log.entries

    def task(self, task_id: str) -> TaskConfig:
        if task_id not in self.config.tasks:
            raise ConfigError(f"tác vụ '{task_id}' chưa khai trong models.yaml")
        return self.config.tasks[task_id]

    def spec(self, model_key: str) -> ModelSpec:
        return self.config.models[model_key]

    def model_ref(self, model_key: str) -> str:
        """`<provider>/<model>@<digest>` (mục 18.2)."""
        s = self.spec(model_key)
        return f"{s.provider}/{s.model}@{s.digest or 'none'}"

    def provider(self, name: str) -> Any:
        if name not in self._providers:
            self._providers[name] = build_provider(name, self.config.providers[name], self.env_file)
        return self._providers[name]

    def prompt_path(self, task_id: str) -> Path | None:
        prompt = self.task(task_id).prompt
        if not prompt:
            return None
        p = Path(prompt)
        return p if p.is_absolute() else self.prompts_root / p

    def prompt_version(self, task_id: str) -> str | None:
        p = self.prompt_path(task_id)
        return p.stem if p else None

    # ------------------------------------------------------------------ kiểm định (11.10)

    def effective_status(self, task_id: str) -> Literal["trial", "qualified"]:
        """`qualified` chỉ khi yaml ghi qualified và có dòng kiểm định đạt, đã duyệt, khớp model/digest/prompt."""
        task = self.task(task_id)
        if task.status != "qualified" or self.conn is None:
            return "trial"
        row = self.conn.execute(
            "SELECT 1 FROM model_qualifications WHERE task_id = ? AND model_key = ? AND model_ref = ?"
            " AND prompt_version = ? AND passed = 1 AND approved_by IS NOT NULL LIMIT 1",
            (task_id, task.model, self.model_ref(task.model), self.prompt_version(task_id) or "none"),
        ).fetchone()
        return "qualified" if row else "trial"

    def model_status(self, task_id: str) -> Literal["trial", "qualified"]:
        """Giá trị ghi vào manifest (`model_status`)."""
        return self.effective_status(task_id)

    def _check_allowed(self, task_id: str) -> None:
        if self.live and not self.allow_trial and self.effective_status(task_id) == "trial":
            raise TrialNotAllowed(
                f"{task_id} đang ở trạng thái trial: chạy `models qualify` rồi `models approve`, "
                "hoặc thêm --allow-trial"
            )

    # ------------------------------------------------------------------ token

    def estimate_tokens(self, prompt: str, n_images: int) -> int:
        return math.ceil(len(prompt) / self.chars_per_token) + n_images * self.image_tokens

    def context_limit(self, task_id: str) -> int:
        task = self.task(task_id)
        num_ctx = task.num_ctx or self.spec(task.model).capabilities.max_ctx
        return num_ctx - task.max_tokens

    # ------------------------------------------------------------------ dựng prompt

    def _render(self, task_id: str, variables: dict[str, Any]) -> tuple[str, str | None]:
        path = self.prompt_path(task_id)
        if path is None:
            return json.dumps(variables, ensure_ascii=False, sort_keys=True, default=str), None
        if not path.is_file():
            raise ConfigError(f"{task_id}: thiếu file prompt {path} (tạo ở task dùng tác vụ này)")
        return render(path, variables)

    def _source_leak(self, task_id: str, prompt: str) -> str | None:
        """Trả đoạn trùng nếu prompt của tác vụ viết chứa transcript_text hoặc frame_phashes_json (REF-06)."""
        guard = self.source_guard
        if not guard or self.conn is None or task_id not in set(guard.get("tasks") or []):
            return None
        from src.evaluation.anti_copy import allowed_phrases, compile_allow, first_overlap, source_ngrams

        if "min_words" not in guard:
            raise ConfigError("source_guard thiếu min_words (REF-06)")
        n = int(guard["min_words"])
        rows = self.conn.execute(
            "SELECT transcript_text, frame_phashes_json FROM discovered_videos "
            "WHERE transcript_text IS NOT NULL OR frame_phashes_json IS NOT NULL"
        ).fetchall()
        texts: list[str] = []
        lowered = prompt.lower()
        for row in rows:
            raw = row["transcript_text"]
            if raw:
                try:
                    segs = json.loads(raw)
                    texts.append(
                        " ".join(str(s.get("text", "")) for s in segs if isinstance(s, dict))
                        if isinstance(segs, list)
                        else str(segs)
                    )
                except json.JSONDecodeError:
                    texts.append(str(raw))
            if row["frame_phashes_json"]:
                try:
                    hashes = json.loads(row["frame_phashes_json"])
                except json.JSONDecodeError:
                    hashes = []
                for h in hashes if isinstance(hashes, list) else []:
                    value = h.get("phash") if isinstance(h, dict) else h
                    if value and str(value).lower() in lowered:
                        return str(value)
        if not texts:
            return None
        allow = compile_allow(allowed_phrases(self.conn, guard.get("allow_phrases") or []))
        return first_overlap(prompt, source_ngrams(texts, n, allow), n, allow)

    def is_paid(self, model_key: str) -> bool:
        """Model trả phí: provider dùng khóa API hoặc có đơn giá > 0 (giá 0 vẫn tính là trả phí nếu có khóa)."""
        spec = self.spec(model_key)
        has_key = bool(self.config.providers[spec.provider].get("api_key_env"))
        return has_key or sum(spec.price_usd_per_mtok.values()) > 0

    def _cost(self, model_key: str, tokens_in: int | None, tokens_out: int | None) -> float:
        price = self.spec(model_key).price_usd_per_mtok
        return (tokens_in or 0) / 1e6 * price.get("in", 0.0) + (tokens_out or 0) / 1e6 * price.get("out", 0.0)

    # ------------------------------------------------------------------ gọi chung

    def _run(
        self,
        task_id: str,
        variables: dict[str, Any],
        *,
        schema: type[BaseModel] | None,
        subject_ref: str | None,
        images: list[bytes] | None,
        shrink: Shrink | None,
        inline_prompt: str | None = None,
        overrides: dict[str, Any] | None = None,
    ) -> ModelResult:
        self._check_allowed(task_id)
        task = self.task(task_id)
        if overrides:
            task = task.model_copy(update=overrides)
        if task.mode == "batch":
            raise ConfigError(f"{task_id}: mode batch (Batch API) chưa dựng; đặt mode: sync trong models.yaml")
        images = list(images or [])
        if images:
            for key in [task.model, *task.fallback]:
                if not self.spec(key).capabilities.vision:
                    raise ConfigError(f"{task_id}: gửi ảnh nhưng model '{key}' không có vision")
            max_images = self.config.runtime.get("max_images_per_call")
            if max_images and len(images) > int(max_images):
                raise ConfigError(f"{task_id}: {len(images)} ảnh vượt max_images_per_call = {max_images}")

        prompt, pv = (inline_prompt, "inline") if inline_prompt is not None else self._render(task_id, variables)
        limit = self.context_limit(task_id)
        # prompt dựng sẵn: chưa chặn theo ước tính ngữ cảnh (các lô hiện tại được cỡ theo provider)
        check_context = inline_prompt is None
        while check_context and self.estimate_tokens(prompt, len(images)) > limit and shrink is not None:
            smaller = shrink(variables)
            if smaller is None:
                break
            variables = smaller
            prompt, pv = self._render(task_id, variables)
        schema_json = schema.model_json_schema() if schema is not None else None
        ihash = input_hash(
            {
                "prompt": prompt,
                "images": [hashlib.sha256(i).hexdigest() for i in images],
                "schema": schema_json,
            }
        )
        primary_ref = self.model_ref(task.model)
        if check_context and self.estimate_tokens(prompt, len(images)) > limit:
            self.log.record(
                task_id=task_id,
                model_ref=primary_ref,
                prompt_version=pv,
                input_hash=ihash,
                subject_ref=subject_ref,
                status="context_overflow",
                error=f"ước tính {self.estimate_tokens(prompt, len(images))} token > giới hạn {limit}",
            )
            return ModelResult(
                task_id=task_id,
                output=None,
                model_ref=primary_ref,
                prompt_version=pv,
                latency_ms=0,
                status="context_overflow",
            )

        leak = self._source_leak(task_id, prompt)
        if leak is not None:
            self.log.record(
                task_id=task_id,
                model_ref=primary_ref,
                prompt_version=pv,
                input_hash=ihash,
                subject_ref=subject_ref,
                status="failed",  # enum model_calls.status (mục 18.1) không có giá trị riêng
                error="blocked_source_text: prompt chứa lời thoại nguồn hoặc mã băm khung hình (REF-06)",
            )
            raise SourceTextLeak(f"{task_id}: prompt chứa lời thoại nguồn hoặc mã băm khung hình (REF-06)")

        total_cost = 0.0
        last_ref = primary_ref
        statuses: list[str] = []
        for idx, key in enumerate([task.model, *task.fallback]):
            spec = self.spec(key)
            ref = self.model_ref(key)
            last_ref = ref
            cached = self.cache.get(task_id, ref, pv, ihash)
            if cached is not None:
                return ModelResult(
                    task_id=task_id,
                    output=cached,
                    model_ref=ref,
                    prompt_version=pv,
                    latency_ms=0,
                    fallback_used=idx > 0,
                    status="ok",
                )
            provider = self.provider(spec.provider)
            cur_prompt = prompt
            for attempt in range(1, task.retries + 2):
                req = ProviderRequest(
                    task_id=task_id,
                    model=spec.model or "",
                    prompt=cur_prompt,
                    images=images,
                    json_schema=schema_json,
                    temperature=task.temperature,
                    max_tokens=task.max_tokens,
                    num_ctx=task.num_ctx,
                    think=task.think,
                    timeout_s=task.timeout_s,
                    keep_alive=self.keep_alive,
                    subject_ref=subject_ref,
                )
                if self.cost_guard is not None and self.is_paid(key):
                    est = self._cost(key, self.estimate_tokens(cur_prompt, len(images)), task.max_tokens)
                    self.cost_guard(task_id, ref, est)
                t0 = time.monotonic()
                status = "failed"
                error: str | None = None
                repair_error: str | None = None
                output: Any = None
                resp = ProviderResponse(text="")
                try:
                    resp = provider.generate(req)
                    output = parse_output(resp.text, schema) if schema is not None else resp.text
                    status = "ok" if attempt == 1 else "repaired"
                except OutputInvalid as e:
                    error = e.log_message  # ghi log: không chứa giá trị đầu ra
                    repair_error = str(e)
                except TimeoutError as e:
                    status, error = "timeout", f"timeout: {e}"
                except Exception as e:  # lỗi provider: ghi lại, thử lần kế
                    error = f"{type(e).__name__}: {e}"
                latency = int((time.monotonic() - t0) * 1000)
                statuses.append(status)
                cost = self._cost(key, resp.tokens_in, resp.tokens_out)
                total_cost += cost
                self.log.record(
                    task_id=task_id,
                    model_ref=ref,
                    prompt_version=pv,
                    input_hash=ihash,
                    subject_ref=subject_ref,
                    attempt=attempt,
                    is_fallback=idx > 0,
                    status=status,
                    tokens_in=resp.tokens_in,
                    tokens_out=resp.tokens_out,
                    latency_ms=latency,
                    cost_usd=cost,
                    error=error,
                )
                if status in ("ok", "repaired"):
                    if status == "ok":  # bước 9: chỉ dùng lại kết quả ok
                        self.cache.put(task_id, ref, pv, ihash, output)
                    return ModelResult(
                        task_id=task_id,
                        output=output,
                        model_ref=ref,
                        prompt_version=pv,
                        tokens_in=resp.tokens_in,
                        tokens_out=resp.tokens_out,
                        latency_ms=latency,
                        cost_usd=total_cost,
                        attempts=attempt,
                        fallback_used=idx > 0,
                        status=status,
                    )
                if schema is not None and repair_error and status == "failed":
                    cur_prompt = repair_prompt(prompt, repair_error)
        return ModelResult(
            task_id=task_id,
            output=None,
            model_ref=last_ref,
            prompt_version=pv,
            latency_ms=0,
            cost_usd=total_cost,
            attempts=task.retries + 1,
            fallback_used=bool(task.fallback),
            status="timeout" if statuses and all(x == "timeout" for x in statuses) else "failed",
        )

    # ------------------------------------------------------------------ API công khai

    def json(
        self,
        task_id: str,
        schema: type[BaseModel],
        variables: dict[str, Any],
        *,
        subject_ref: str | None = None,
        images: list[bytes] | None = None,
        shrink: Shrink | None = None,
    ) -> ModelResult:
        """Tác vụ JSON: `output` là dict đã kiểm schema, hoặc None khi failed/context_overflow."""
        return self._run(task_id, variables, schema=schema, subject_ref=subject_ref, images=images, shrink=shrink)

    def json_prompt(
        self,
        task_id: str,
        schema: type[BaseModel],
        prompt: str,
        *,
        subject_ref: str | None = None,
        images: list[bytes] | None = None,
        temperature: float,
        max_tokens: int,
        num_ctx: int | None,
        timeout_s: int,
    ) -> ModelResult:
        """Tác vụ JSON với prompt do module tự dựng. Cùng chuỗi kiểm với `json`: trial, REF-06, cost guard,
        `model_calls`. Gọi một lần, không tự thử lại (nơi gọi có fallback riêng)."""
        overrides = {
            "temperature": temperature,
            "max_tokens": max_tokens,
            "num_ctx": num_ctx,
            "timeout_s": timeout_s,
            "think": False,
            "retries": 0,
        }
        return self._run(
            task_id,
            {},
            schema=schema,
            subject_ref=subject_ref,
            images=images,
            shrink=None,
            inline_prompt=prompt,
            overrides=overrides,
        )

    def contains_source_text(self, task_id: str, text: str) -> bool:
        """True nếu `text` sẽ bị REF-06 chặn khi nằm trong prompt của `task_id` (để nơi dựng prompt lược trước)."""
        return self._source_leak(task_id, text) is not None

    def text(
        self,
        task_id: str,
        variables: dict[str, Any],
        subject_ref: str | None = None,
        images: list[bytes] | None = None,
    ) -> ModelResult:
        """Tác vụ văn bản (L3…): `output` là chuỗi."""
        return self._run(task_id, variables, schema=None, subject_ref=subject_ref, images=images, shrink=None)

    def _simple_call(self, task_id: str, ihash: str, subject_ref: str | None, fn: Callable[[Any, str], Any]) -> Any:
        """E1/S1: một dòng model_calls cho mỗi lần gọi, kể cả khi lỗi (prompt_version 'none')."""
        self._check_allowed(task_id)
        key = self.task(task_id).model
        spec = self.spec(key)
        t0 = time.monotonic()
        fields: dict[str, Any] = {
            "task_id": task_id,
            "model_ref": self.model_ref(key),
            "prompt_version": "none",
            "input_hash": ihash,
            "subject_ref": subject_ref,
        }
        try:
            result = fn(self.provider(spec.provider), spec.model or "")
        except TimeoutError as e:
            self.log.record(**fields, status="timeout", error=str(e), latency_ms=int((time.monotonic() - t0) * 1000))
            raise
        except Exception as e:
            self.log.record(
                **fields,
                status="failed",
                error=f"{type(e).__name__}: {e}",
                latency_ms=int((time.monotonic() - t0) * 1000),
            )
            raise
        self.log.record(**fields, status="ok", latency_ms=int((time.monotonic() - t0) * 1000))
        return result

    def embed(self, texts: list[str], task_id: str = "E1") -> list[list[float]]:
        vecs: list[list[float]] = self._simple_call(task_id, input_hash(texts), None, lambda p, m: p.embed(m, texts))
        return vecs

    def transcribe(self, audio_path: str | Path, task_id: str = "S1", subject_ref: str | None = None) -> Any:
        path = Path(audio_path)
        digest = hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else path.name
        return self._simple_call(task_id, input_hash(digest), subject_ref, lambda p, m: p.transcribe(m, path))
