import re
import time

from main_system.config import (
    GEMINI_RETRY_WAIT,
    GEMINI_503_RETRY_WAITS,
    GEMINI_503_FAILURE_LIMIT,
)
from user_config import MAX_RETRY

from utils.logger import log_warning, log_error


class GeminiDailyQuotaExceeded(Exception):
    """Gemini APIの日次クォータ超過。"""


class GeminiServiceUnavailableCircuitOpen(Exception):
    """連続した503エラーにより、この実行中のGemini呼び出しを停止した。"""


_consecutive_503_failures = 0
_circuit_open = False


DAILY_QUOTA_MARKERS = (
    "GenerateRequestsPerDayPerProject-FreeTier",
    "generate_content_free_tier_requests",
    "requests_per_day",
    "request_per_day",
    "perday",
    "per_day",
    "daily quota",
    "daily limit",
    "日次クォータ",
    "日次の上限",
)

TRANSIENT_RETRY_MARKERS = (
    "429",
    "RESOURCE_EXHAUSTED",
    "503",
    "UNAVAILABLE",
    "Gemini returned empty response",
    "RemoteProtocolError",
    "Server disconnected without sending a response",
    "temporarily unavailable",
    "timeout",
    "timed out",
)


def _is_daily_quota_error(error_text):
    normalized = error_text.lower().replace(" ", "")
    return any(
        marker.lower().replace(" ", "") in normalized
        for marker in DAILY_QUOTA_MARKERS
    )


def _is_503_error(error_text):
    upper = error_text.upper()
    return (
        "503" in upper
        or "UNAVAILABLE" in upper
        or "SERVICE UNAVAILABLE" in upper
    )


def _extract_retry_delay(error_text):
    """Google APIのretryDelay（例: 10s）を読み取る。"""
    patterns = (
        r"retryDelay\s*[:=]\s*[\"']?(\d+(?:\.\d+)?)s",
        r"retry[-_ ]after\s*[:=]\s*[\"']?(\d+(?:\.\d+)?)",
        r"retry in\s+(\d+(?:\.\d+)?)\s*seconds?",
    )

    for pattern in patterns:
        match = re.search(pattern, error_text, re.IGNORECASE)
        if match:
            try:
                return max(1, min(300, int(float(match.group(1)))))
            except (TypeError, ValueError):
                pass

    return GEMINI_RETRY_WAIT


def reset_gemini_circuit_breaker():
    """テスト用。通常のGitHub Actions実行では呼び出す必要はない。"""
    global _consecutive_503_failures, _circuit_open
    _consecutive_503_failures = 0
    _circuit_open = False


def call_gemini(
    client,
    *,
    model,
    contents,
    config=None,
    max_retry=MAX_RETRY,
    wait=GEMINI_RETRY_WAIT,
):
    """Gemini API共通呼び出し。日次429は即時終了し、503は全体で遮断する。"""
    global _consecutive_503_failures, _circuit_open

    if _circuit_open:
        raise GeminiServiceUnavailableCircuitOpen(
            "連続503エラーによりGemini APIのサーキットブレーカーが開いています。"
        )

    last_error = None

    for attempt in range(max(1, max_retry)):
        try:
            response = client.models.generate_content(
                model=model,
                contents=contents,
                config=config,
            )

            if not getattr(response, "text", None):
                raise RuntimeError("Gemini returned empty response")

            # 成功したため、503の連続回数をリセットする。
            _consecutive_503_failures = 0
            return response

        except GeminiDailyQuotaExceeded:
            raise
        except GeminiServiceUnavailableCircuitOpen:
            raise
        except Exception as exc:
            error_text = str(exc)
            last_error = exc

            # 日次上限はリトライしない。分単位の429とは区別する。
            if _is_daily_quota_error(error_text):
                log_warning(
                    "Gemini APIの日次クォータ超過を検出しました。"
                    "リトライせず呼び出しを終了します。"
                )
                raise GeminiDailyQuotaExceeded(error_text) from exc

            # 503はすべてのGemini呼び出しを横断して連続回数を管理する。
            if _is_503_error(error_text):
                _consecutive_503_failures += 1
                log_warning(
                    "Gemini API 503エラー "
                    f"({_consecutive_503_failures}/{GEMINI_503_FAILURE_LIMIT}回連続): "
                    f"{error_text}"
                )

                if _consecutive_503_failures >= GEMINI_503_FAILURE_LIMIT:
                    _circuit_open = True
                    message = (
                        "Gemini APIで503エラーが連続して発生したため、"
                        "この実行中の以降のGemini API呼び出しを停止します。"
                    )
                    log_error(message)
                    raise GeminiServiceUnavailableCircuitOpen(message) from exc

                if attempt < max(1, max_retry) - 1:
                    delay_index = min(
                        _consecutive_503_failures - 1,
                        len(GEMINI_503_RETRY_WAITS) - 1,
                    )
                    delay = GEMINI_503_RETRY_WAITS[delay_index]
                    log_warning(f"503エラーのため{delay}秒待機して再試行します。")
                    time.sleep(delay)
                    continue

                raise

            retryable = any(
                marker.lower() in error_text.lower()
                for marker in TRANSIENT_RETRY_MARKERS
            )

            if not retryable or attempt >= max(1, max_retry) - 1:
                raise

            # 429のretryDelayがあれば尊重し、なければ通常待機時間を使う。
            delay = _extract_retry_delay(error_text) if "429" in error_text or "RESOURCE_EXHAUSTED" in error_text else wait
            log_warning(
                f"Gemini APIリトライ ({attempt + 1}/{max_retry}) : {error_text}"
            )
            log_warning(f"{delay}秒待機します... ")
            time.sleep(delay)

    if last_error:
        raise last_error
    raise RuntimeError("Gemini API呼び出しに失敗しました。")
