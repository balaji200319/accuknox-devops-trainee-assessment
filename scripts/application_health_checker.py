#!/usr/bin/env python3
"""Application Health Checker Script.

Checks HTTP/HTTPS availability of a target application URL, measures response
time, detects UP/DOWN status, handles network/timeout exceptions, logs results,
and optionally repeats checks at a configurable interval.

Dependencies:
    pip install requests
"""

from __future__ import annotations

import argparse
import logging
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional
from urllib.parse import urlparse

try:
    import requests
except ImportError as exc:
    print(
        "ERROR: Missing required dependency 'requests'. "
        "Install it with: pip install requests",
        file=sys.stderr,
    )
    raise SystemExit(2) from exc


DEFAULT_TIMEOUT = 10.0
DEFAULT_LOG_FILE = Path("logs") / "application_health.log"


@dataclass
class CheckResult:
    """Outcome of a single HTTP health check."""

    url: str
    status: str  # "UP" or "DOWN"
    status_code: Optional[int]
    response_time: Optional[float]
    error: Optional[str] = None


def validate_url(url: str) -> str:
    """Validate that the supplied URL uses http or https and includes a host."""
    parsed = urlparse(url.strip())
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise ValueError(
            f"Invalid URL '{url}'. Expected an http:// or https:// URL with a hostname."
        )
    return url.strip()


def setup_logger(log_file: Path) -> logging.Logger:
    """Configure file logging for application health check results."""
    log_file.parent.mkdir(parents=True, exist_ok=True)
    logger = logging.getLogger("application_health_checker")
    logger.setLevel(logging.INFO)
    logger.handlers.clear()

    handler = logging.FileHandler(log_file, encoding="utf-8")
    formatter = logging.Formatter(
        fmt="%(asctime)s | %(levelname)-7s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )
    handler.setFormatter(formatter)
    logger.addHandler(handler)
    return logger


def check_application(
    url: str,
    timeout: float = DEFAULT_TIMEOUT,
    expected_status: Optional[int] = None,
    verify_tls: bool = True,
) -> CheckResult:
    """Send an HTTP GET request and determine whether the application is UP or DOWN."""
    start = time.perf_counter()
    try:
        response = requests.get(
            url,
            timeout=timeout,
            allow_redirects=True,
            verify=verify_tls,
            headers={"User-Agent": "Wisecow-HealthChecker/1.0"},
        )
        elapsed = time.perf_counter() - start
        code = response.status_code

        if expected_status is not None:
            is_up = code == expected_status
            error = None if is_up else f"Expected HTTP {expected_status}, got {code}"
        else:
            is_up = 200 <= code < 400
            error = None if is_up else f"Unhealthy HTTP status code: {code}"

        return CheckResult(
            url=url,
            status="UP" if is_up else "DOWN",
            status_code=code,
            response_time=elapsed,
            error=error,
        )
    except requests.exceptions.Timeout:
        elapsed = time.perf_counter() - start
        return CheckResult(
            url=url,
            status="DOWN",
            status_code=None,
            response_time=elapsed,
            error=f"Request timed out after {timeout:.2f} seconds",
        )
    except requests.exceptions.SSLError as exc:
        elapsed = time.perf_counter() - start
        return CheckResult(
            url=url,
            status="DOWN",
            status_code=None,
            response_time=elapsed,
            error=f"TLS/SSL error: {exc}",
        )
    except requests.exceptions.ConnectionError as exc:
        elapsed = time.perf_counter() - start
        return CheckResult(
            url=url,
            status="DOWN",
            status_code=None,
            response_time=elapsed,
            error=f"Connection error: {exc}",
        )
    except requests.exceptions.RequestException as exc:
        elapsed = time.perf_counter() - start
        return CheckResult(
            url=url,
            status="DOWN",
            status_code=None,
            response_time=elapsed,
            error=f"HTTP request failed: {exc}",
        )


def format_report(result: CheckResult) -> str:
    """Format a CheckResult into a human-readable console report."""
    status_code_display = (
        str(result.status_code) if result.status_code is not None else "N/A"
    )
    response_time_display = (
        f"{result.response_time:.2f} seconds"
        if result.response_time is not None
        else "N/A"
    )

    lines = [
        "APPLICATION HEALTH REPORT",
        "-------------------------",
        f"Application URL: {result.url}",
        f"HTTP Status Code: {status_code_display}",
        f"Response Time: {response_time_display}",
        f"Application Status: {result.status}",
    ]
    if result.error:
        lines.append(f"Reason: {result.error}")
    return "\n".join(lines)


def log_result(logger: logging.Logger, result: CheckResult) -> None:
    """Record a single check result in the log file."""
    code = str(result.status_code) if result.status_code is not None else "N/A"
    elapsed = f"{result.response_time:.3f}s" if result.response_time is not None else "N/A"
    message = (
        f"URL={result.url} | Status={result.status} | "
        f"HTTP={code} | ResponseTime={elapsed}"
    )
    if result.error:
        message = f"{message} | Reason={result.error}"
    if result.status == "UP":
        logger.info(message)
    else:
        logger.warning(message)


def build_parser() -> argparse.ArgumentParser:
    """Create the CLI argument parser."""
    parser = argparse.ArgumentParser(
        description="Check whether an HTTP/HTTPS application is UP or DOWN."
    )
    parser.add_argument(
        "url",
        help="Target application URL (e.g., https://example.com).",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=DEFAULT_TIMEOUT,
        help=f"Request timeout in seconds (default: {DEFAULT_TIMEOUT}).",
    )
    parser.add_argument(
        "--interval",
        type=float,
        default=0.0,
        help="Repeat check interval in seconds (0 runs once, default: 0).",
    )
    parser.add_argument(
        "--count",
        type=int,
        default=1,
        help="Number of checks when --interval > 0 (0 runs indefinitely, default: 1).",
    )
    parser.add_argument(
        "--expected-status",
        type=int,
        default=None,
        help="Optional exact HTTP status code required for UP status (default: 200-399).",
    )
    parser.add_argument(
        "--log-file",
        type=Path,
        default=DEFAULT_LOG_FILE,
        help=f"Path to log file (default: {DEFAULT_LOG_FILE}).",
    )
    parser.add_argument(
        "--insecure",
        action="store_true",
        help="Disable TLS certificate verification (use only for local self-signed testing).",
    )
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    """CLI entry point."""
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        target_url = validate_url(args.url)
    except ValueError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2

    if args.timeout <= 0:
        parser.error("--timeout must be greater than 0.")
    if args.interval < 0:
        parser.error("--interval must be non-negative.")
    if args.count < 0:
        parser.error("--count must be non-negative.")

    try:
        logger = setup_logger(args.log_file)
    except OSError as exc:
        print(f"ERROR: Could not open log file '{args.log_file}': {exc}", file=sys.stderr)
        return 2

    iteration = 0
    last_exit_code = 0

    try:
        while True:
            iteration += 1
            result = check_application(
                url=target_url,
                timeout=args.timeout,
                expected_status=args.expected_status,
                verify_tls=not args.insecure,
            )
            print(format_report(result))
            log_result(logger, result)

            last_exit_code = 0 if result.status == "UP" else 1

            if args.interval <= 0 or (args.count != 0 and iteration >= args.count):
                break

            print()
            time.sleep(args.interval)
    except KeyboardInterrupt:
        print("\nHealth checking stopped by user.")
        logger.info("Health checking stopped by user (KeyboardInterrupt).")
        return last_exit_code

    return last_exit_code


if __name__ == "__main__":
    raise SystemExit(main())
