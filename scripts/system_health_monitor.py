#!/usr/bin/env python3
"""System Health Monitoring Script.

Monitors CPU usage, memory usage, disk space usage, and running process count.
Alerts are displayed to the console and recorded in a log file whenever any
monitored resource exceeds its configured threshold.

Dependencies:
    pip install psutil
"""

from __future__ import annotations

import argparse
import logging
import os
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional

try:
    import psutil
except ImportError as exc:
    print(
        "ERROR: Missing required dependency 'psutil'. "
        "Install it with: pip install psutil",
        file=sys.stderr,
    )
    raise SystemExit(2) from exc


DEFAULT_THRESHOLD = 80.0
DEFAULT_LOG_FILE = Path("logs") / "system_health.log"


@dataclass
class SystemMetrics:
    """Snapshot of key host resource metrics."""

    cpu_percent: float
    memory_percent: float
    disk_percent: float
    disk_path: str
    process_count: int


@dataclass
class HealthEvaluation:
    """Evaluated health statuses and generated alert messages."""

    metrics: SystemMetrics
    statuses: Dict[str, str]
    alerts: List[str]
    overall_status: str


def default_disk_path() -> str:
    """Return the root filesystem path for the current operating system."""
    if os.name == "nt":
        return os.environ.get("SystemDrive", "C:") + "\\"
    return "/"


def setup_logger(log_file: Path) -> logging.Logger:
    """Configure file logging for health reports and threshold alerts."""
    log_file.parent.mkdir(parents=True, exist_ok=True)
    logger = logging.getLogger("system_health_monitor")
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


def collect_metrics(
    cpu_sample_interval: float = 1.0,
    disk_path: Optional[str] = None,
) -> SystemMetrics:
    """Collect CPU, memory, disk usage, and running process count."""
    target_disk = disk_path or default_disk_path()
    cpu_percent = float(psutil.cpu_percent(interval=cpu_sample_interval))
    memory_percent = float(psutil.virtual_memory().percent)
    disk_percent = float(psutil.disk_usage(target_disk).percent)
    process_count = len(psutil.pids())

    return SystemMetrics(
        cpu_percent=cpu_percent,
        memory_percent=memory_percent,
        disk_percent=disk_percent,
        disk_path=target_disk,
        process_count=process_count,
    )


def evaluate_health(
    metrics: SystemMetrics,
    cpu_threshold: float = DEFAULT_THRESHOLD,
    memory_threshold: float = DEFAULT_THRESHOLD,
    disk_threshold: float = DEFAULT_THRESHOLD,
) -> HealthEvaluation:
    """Evaluate collected metrics against configured warning thresholds."""
    checks = [
        ("cpu", "CPU Usage", metrics.cpu_percent, cpu_threshold),
        ("memory", "Memory Usage", metrics.memory_percent, memory_threshold),
        ("disk", f"Disk Usage ({metrics.disk_path})", metrics.disk_percent, disk_threshold),
    ]

    statuses: Dict[str, str] = {}
    alerts: List[str] = []

    for key, label, value, threshold in checks:
        if value > threshold:
            statuses[key] = "WARNING"
            alerts.append(
                f"WARNING: {label} is {value:.1f}%, exceeding threshold of {threshold:.1f}%"
            )
        else:
            statuses[key] = "NORMAL"

    overall_status = "WARNING" if alerts else "HEALTHY"
    return HealthEvaluation(
        metrics=metrics,
        statuses=statuses,
        alerts=alerts,
        overall_status=overall_status,
    )


def format_report(evaluation: HealthEvaluation) -> str:
    """Format the system health evaluation into a human-readable report."""
    m = evaluation.metrics
    lines = [
        "SYSTEM HEALTH REPORT",
        "-------------------------",
        f"CPU Usage: {m.cpu_percent:.1f}% - {evaluation.statuses['cpu']}",
        f"Memory Usage: {m.memory_percent:.1f}% - {evaluation.statuses['memory']}",
        f"Disk Usage: {m.disk_percent:.1f}% - {evaluation.statuses['disk']}",
        f"Running Processes: {m.process_count}",
        "",
        f"Overall Status: {evaluation.overall_status}",
    ]
    if evaluation.alerts:
        lines.append("")
        lines.extend(evaluation.alerts)
    return "\n".join(lines)


def log_evaluation(logger: logging.Logger, evaluation: HealthEvaluation) -> None:
    """Write summary status and any threshold violation alerts to the log file."""
    m = evaluation.metrics
    summary = (
        f"Status={evaluation.overall_status} | "
        f"CPU={m.cpu_percent:.1f}% ({evaluation.statuses['cpu']}) | "
        f"Memory={m.memory_percent:.1f}% ({evaluation.statuses['memory']}) | "
        f"Disk={m.disk_percent:.1f}% ({evaluation.statuses['disk']}) | "
        f"Processes={m.process_count}"
    )
    if evaluation.alerts:
        logger.warning(summary)
        for alert in evaluation.alerts:
            logger.warning(alert)
    else:
        logger.info(summary)


def validate_threshold(value: str) -> float:
    """Parse and validate a percentage threshold argument (0-100)."""
    try:
        parsed = float(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"Invalid threshold value: {value}") from exc
    if not 0.0 <= parsed <= 100.0:
        raise argparse.ArgumentTypeError("Threshold must be between 0 and 100.")
    return parsed


def build_parser() -> argparse.ArgumentParser:
    """Create the CLI argument parser."""
    parser = argparse.ArgumentParser(
        description="Monitor CPU, memory, disk usage, and running processes."
    )
    parser.add_argument(
        "--cpu-threshold",
        type=validate_threshold,
        default=DEFAULT_THRESHOLD,
        help="CPU usage warning threshold percentage (default: 80).",
    )
    parser.add_argument(
        "--memory-threshold",
        type=validate_threshold,
        default=DEFAULT_THRESHOLD,
        help="Memory usage warning threshold percentage (default: 80).",
    )
    parser.add_argument(
        "--disk-threshold",
        type=validate_threshold,
        default=DEFAULT_THRESHOLD,
        help="Disk usage warning threshold percentage (default: 80).",
    )
    parser.add_argument(
        "--disk-path",
        default=None,
        help="Filesystem path to check disk usage (default: '/' on Linux, SystemDrive on Windows).",
    )
    parser.add_argument(
        "--log-file",
        type=Path,
        default=DEFAULT_LOG_FILE,
        help=f"Path to log file (default: {DEFAULT_LOG_FILE}).",
    )
    parser.add_argument(
        "--interval",
        type=float,
        default=0.0,
        help="Optional repeat interval in seconds (0 runs once, default: 0).",
    )
    parser.add_argument(
        "--count",
        type=int,
        default=1,
        help="Number of checks when --interval > 0 (0 runs indefinitely, default: 1).",
    )
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    """CLI entry point."""
    parser = build_parser()
    args = parser.parse_args(argv)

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
            metrics = collect_metrics(disk_path=args.disk_path)
            evaluation = evaluate_health(
                metrics,
                cpu_threshold=args.cpu_threshold,
                memory_threshold=args.memory_threshold,
                disk_threshold=args.disk_threshold,
            )
            report = format_report(evaluation)
            print(report)
            log_evaluation(logger, evaluation)

            last_exit_code = 0 if evaluation.overall_status == "HEALTHY" else 1

            if args.interval <= 0 or (args.count != 0 and iteration >= args.count):
                break

            print()
            time.sleep(args.interval)
    except KeyboardInterrupt:
        print("\nMonitoring stopped by user.")
        logger.info("Monitoring stopped by user (KeyboardInterrupt).")
        return last_exit_code
    except (psutil.Error, FileNotFoundError, PermissionError, OSError) as exc:
        message = f"ERROR: Failed to collect system health metrics: {exc}"
        print(message, file=sys.stderr)
        logger.error(message)
        return 2
    except Exception as exc:
        message = f"ERROR: Unexpected failure during system monitoring: {exc}"
        print(message, file=sys.stderr)
        logger.exception(message)
        return 2

    return last_exit_code


if __name__ == "__main__":
    raise SystemExit(main())
