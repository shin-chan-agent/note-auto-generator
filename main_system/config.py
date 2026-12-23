# ========================================
# Gemini model settings
# ========================================

GEMINI_MODEL_ARTICLE = "gemini-3.5-flash-lite"
GEMINI_MODEL_EVALUATION = "gemini-3.5-flash-lite"
GEMINI_MODEL_REWRITE = "gemini-3.5-flash-lite"
GEMINI_MODEL_LATEST = "gemini-3.5-flash-lite"


# ========================================
# Retry settings
# ========================================

# General transient errors and 429 rate limits.
GEMINI_RETRY_WAIT = 30
EVALUATION_RETRY_WAIT = 5

# 503 UNAVAILABLE retry schedule. The third consecutive 503 opens
# the run-wide circuit breaker and prevents any further Gemini calls.
GEMINI_503_RETRY_WAITS = (30, 60)
GEMINI_503_FAILURE_LIMIT = 3


# ========================================
# Knowledge database settings
# ========================================

KNOWLEDGE_UPDATE_INTERVAL_DAYS = 7
MAX_KNOWLEDGE_AGE_DAYS = 14
MISSING_LIMIT = 2
