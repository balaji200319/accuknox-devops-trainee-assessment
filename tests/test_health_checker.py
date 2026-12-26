"""Unit tests for system_health_monitor.py and application_health_checker.py."""

from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest
import requests

SCRIPTS_DIR = Path(__file__).resolve().parent.parent / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))

import application_health_checker as app_checker  # noqa: E402
import system_health_monitor as sys_monitor  # noqa: E402


# ---------------------------------------------------------------------------
# Application Health Checker Tests
# ---------------------------------------------------------------------------


def test_validate_url_accepts_http_and_https() -> None:
    assert app_checker.validate_url("https://example.com") == "https://example.com"
    assert app_checker.validate_url("http://localhost:4499/health") == "http://localhost:4499/health"


@pytest.mark.parametrize("bad_url", ["example.com", "ftp://example.com", "http://", ""])
def test_validate_url_rejects_invalid_urls(bad_url: str) -> None:
    with pytest.raises(ValueError):
        app_checker.validate_url(bad_url)


def test_check_application_up_on_200() -> None:
    mock_response = MagicMock(status_code=200)
    with patch.object(app_checker.requests, "get", return_value=mock_response) as mock_get:
        result = app_checker.check_application("https://example.com", timeout=5.0)

    mock_get.assert_called_once()
    assert result.status == "UP"
    assert result.status_code == 200
    assert result.response_time is not None and result.response_time >= 0
    assert result.error is None

    report = app_checker.format_report(result)
    assert "APPLICATION HEALTH REPORT" in report
    assert "HTTP Status Code: 200" in report
    assert "Application Status: UP" in report


def test_check_application_down_on_503() -> None:
    mock_response = MagicMock(status_code=503)
    with patch.object(app_checker.requests, "get", return_value=mock_response):
        result = app_checker.check_application("https://example.com")

    assert result.status == "DOWN"
    assert result.status_code == 503
    assert "503" in (result.error or "")

    report = app_checker.format_report(result)
    assert "Application Status: DOWN" in report


def test_check_application_expected_status_override() -> None:
    mock_response = MagicMock(status_code=200)
    with patch.object(app_checker.requests, "get", return_value=mock_response):
        result = app_checker.check_application("https://example.com", expected_status=204)

    assert result.status == "DOWN"
    assert "Expected HTTP 204" in (result.error or "")


def test_check_application_handles_timeout() -> None:
    with patch.object(
        app_checker.requests,
        "get",
        side_effect=requests.exceptions.Timeout("timed out"),
    ):
        result = app_checker.check_application("https://example.com", timeout=2.0)

    assert result.status == "DOWN"
    assert result.status_code is None
    assert "timed out" in (result.error or "").lower()


def test_check_application_handles_connection_error() -> None:
    with patch.object(
        app_checker.requests,
        "get",
        side_effect=requests.exceptions.ConnectionError("refused"),
    ):
        result = app_checker.check_application("http://127.0.0.1:59999")

    assert result.status == "DOWN"
    assert result.status_code is None
    assert "connection error" in (result.error or "").lower()


def test_check_application_handles_ssl_error() -> None:
    with patch.object(
        app_checker.requests,
        "get",
        side_effect=requests.exceptions.SSLError("certificate verify failed"),
    ):
        result = app_checker.check_application("https://self-signed.local")

    assert result.status == "DOWN"
    assert "tls/ssl" in (result.error or "").lower()


def test_application_checker_cli_repeated_checks_and_logging(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    log_file = tmp_path / "app.log"
    mock_response = MagicMock(status_code=200)
    with (
        patch.object(app_checker.requests, "get", return_value=mock_response),
        patch.object(app_checker.time, "sleep") as mock_sleep,
    ):
        exit_code = app_checker.main(
            [
                "https://example.com",
                "--interval",
                "0.5",
                "--count",
                "2",
                "--log-file",
                str(log_file),
            ]
        )

    assert exit_code == 0
    assert mock_sleep.call_count == 1
    out = capsys.readouterr().out
    assert out.count("APPLICATION HEALTH REPORT") == 2
    assert log_file.exists()
    log_content = log_file.read_text(encoding="utf-8")
    assert log_content.count("Status=UP") == 2


def test_application_checker_cli_invalid_url_returns_2(tmp_path: Path) -> None:
    exit_code = app_checker.main(["not-a-url", "--log-file", str(tmp_path / "app.log")])
    assert exit_code == 2


# ---------------------------------------------------------------------------
# System Health Monitor Tests
# ---------------------------------------------------------------------------


def test_evaluate_health_all_normal() -> None:
    metrics = sys_monitor.SystemMetrics(
        cpu_percent=45.0,
        memory_percent=60.0,
        disk_percent=75.0,
        disk_path="/",
        process_count=120,
    )
    evaluation = sys_monitor.evaluate_health(metrics)

    assert evaluation.overall_status == "HEALTHY"
    assert evaluation.alerts == []
    report = sys_monitor.format_report(evaluation)
    assert "CPU Usage: 45.0% - NORMAL" in report
    assert "Memory Usage: 60.0% - NORMAL" in report
    assert "Disk Usage: 75.0% - NORMAL" in report
    assert "Running Processes: 120" in report
    assert "Overall Status: HEALTHY" in report


def test_evaluate_health_threshold_exceeded() -> None:
    metrics = sys_monitor.SystemMetrics(
        cpu_percent=92.5,
        memory_percent=85.0,
        disk_percent=50.0,
        disk_path="/",
        process_count=200,
    )
    evaluation = sys_monitor.evaluate_health(metrics)

    assert evaluation.overall_status == "WARNING"
    assert evaluation.statuses["cpu"] == "WARNING"
    assert evaluation.statuses["memory"] == "WARNING"
    assert evaluation.statuses["disk"] == "NORMAL"
    assert len(evaluation.alerts) == 2

    report = sys_monitor.format_report(evaluation)
    assert "Overall Status: WARNING" in report
    assert "CPU Usage: 92.5% - WARNING" in report
    assert "Memory Usage: 85.0% - WARNING" in report


def test_system_monitor_cli_logs_warning_and_returns_1(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    log_file = tmp_path / "sys.log"
    with (
        patch.object(sys_monitor.psutil, "cpu_percent", return_value=88.0),
        patch.object(sys_monitor.psutil, "virtual_memory", return_value=SimpleNamespace(percent=40.0)),
        patch.object(sys_monitor.psutil, "disk_usage", return_value=SimpleNamespace(percent=55.0)),
        patch.object(sys_monitor.psutil, "pids", return_value=[1, 2, 3]),
    ):
        exit_code = sys_monitor.main(["--log-file", str(log_file)])

    assert exit_code == 1
    out = capsys.readouterr().out
    assert "Overall Status: WARNING" in out
    assert "Running Processes: 3" in out
    assert log_file.exists()
    content = log_file.read_text(encoding="utf-8")
    assert "WARNING" in content
    assert "CPU Usage" in content


def test_system_monitor_cli_healthy_returns_0(tmp_path: Path) -> None:
    log_file = tmp_path / "sys_ok.log"
    with (
        patch.object(sys_monitor.psutil, "cpu_percent", return_value=12.0),
        patch.object(sys_monitor.psutil, "virtual_memory", return_value=SimpleNamespace(percent=30.0)),
        patch.object(sys_monitor.psutil, "disk_usage", return_value=SimpleNamespace(percent=40.0)),
        patch.object(sys_monitor.psutil, "pids", return_value=[1, 2]),
    ):
        exit_code = sys_monitor.main(["--log-file", str(log_file)])

    assert exit_code == 0
    assert "Status=HEALTHY" in log_file.read_text(encoding="utf-8")
