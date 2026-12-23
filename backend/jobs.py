"""Optional ARQ background jobs (Redis) with in-process fallback.

When ``REDIS_URL`` is set and ``arq`` is installed, analysis can run
in a worker process::

    arq backend.jobs.WorkerSettings

Without Redis/arq, :func:`enqueue_analysis` runs the same analysis
in-process and labels the result ``mode="in-process (fallback...)"``
— no fake queueing is claimed. The HTTP API does not depend on this
module; it is an operational option for long-running deployments
(not serverless, where in-process execution is the correct mode).
"""

from __future__ import annotations

import os
from typing import Any, Optional
from urllib.parse import urlparse


async def analyze_job(ctx: dict[str, Any], request_text: str) -> dict[str, Any]:
    """ARQ job: run the full LangGraph analysis for one request."""
    from . import agents

    return await agents.run_analysis(request_text)


async def enqueue_analysis(request_text: str) -> dict[str, Any]:
    """Enqueue via ARQ when Redis is configured, else run in-process."""
    redis_url = os.environ.get("REDIS_URL", "").strip()
    if redis_url:
        try:
            from arq import create_pool
            from arq.connections import RedisSettings

            pool = await create_pool(RedisSettings.from_dsn(redis_url))
            try:
                job = await pool.enqueue_job("analyze_job", request_text)
                if job is not None:
                    return {"mode": "arq", "job_id": job.job_id,
                            "result": None}
            finally:
                await pool.close()
        except Exception:
            pass  # fall through to the labelled in-process mode
    from . import agents

    result = await agents.run_analysis(request_text)
    return {
        "mode": "in-process (fallback: REDIS_URL/arq unavailable)",
        "job_id": None,
        "result": result,
    }


def _redis_settings() -> Optional[Any]:
    redis_url = os.environ.get("REDIS_URL", "").strip()
    if not redis_url:
        return None
    try:
        from arq.connections import RedisSettings

        return RedisSettings.from_dsn(redis_url)
    except Exception:
        parsed = urlparse(redis_url)
        try:
            from arq.connections import RedisSettings

            return RedisSettings(
                host=parsed.hostname or "localhost",
                port=parsed.port or 6379,
                password=parsed.password,
            )
        except Exception:
            return None


class WorkerSettings:
    """ARQ worker configuration: ``arq backend.jobs.WorkerSettings``."""

    functions = [analyze_job]
    redis_settings = _redis_settings()
    max_jobs = 4
    job_timeout = 180
