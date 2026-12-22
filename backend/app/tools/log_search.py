import json
import re
import uuid
from datetime import datetime
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.core.config import get_settings

LogSeverity = Literal["debug", "info", "warning", "error", "critical"]


class LogEntry(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    timestamp: datetime
    severity: LogSeverity
    service: str = Field(min_length=1, max_length=120)
    message: str = Field(min_length=1, max_length=4000)
    attributes: dict[str, str | int | float | bool | None] = Field(default_factory=dict)
    source_file: str
    line_number: int = Field(ge=1)

    @field_validator("timestamp")
    @classmethod
    def require_timezone(cls, value: datetime) -> datetime:
        if value.utcoffset() is None:
            raise ValueError("Log entry timestamps must include a timezone.")
        return value


class LogParseIssue(BaseModel):
    source_file: str
    line: int
    error: str


class LogSearchRequest(BaseModel):
    service: str | None = Field(default=None, max_length=120)
    severity: LogSeverity | None = None
    query: str | None = Field(default=None, max_length=200)
    start_time: datetime | None = None
    end_time: datetime | None = None
    limit: int = Field(default=20, ge=1, le=100)

    @field_validator("start_time", "end_time")
    @classmethod
    def require_timezone(cls, value: datetime | None) -> datetime | None:
        if value is not None and value.utcoffset() is None:
            raise ValueError("Log search timestamps must include a timezone.")
        return value

    @model_validator(mode="after")
    def validate_time_range(self) -> "LogSearchRequest":
        if self.start_time and self.end_time and self.start_time > self.end_time:
            raise ValueError("start_time must be earlier than or equal to end_time.")
        return self


class RepeatedLogError(BaseModel):
    service: str
    severity: LogSeverity
    message: str
    count: int
    first_seen: datetime
    last_seen: datetime
    evidence_ids: list[str]


class LogPattern(BaseModel):
    pattern_type: Literal[
        "repeated_error",
        "retry_budget_exhausted",
        "connection_pool_saturation",
        "authentication_rejection",
        "high_latency",
    ]
    description: str
    evidence_ids: list[str] = Field(min_length=1)


class LogSearchResponse(BaseModel):
    entries: list[LogEntry]
    total_matches: int
    parse_issues: list[LogParseIssue]
    repeated_errors: list[RepeatedLogError]
    patterns: list[LogPattern]


class LogSourceError(RuntimeError):
    pass


def search_application_logs(
    filters: LogSearchRequest,
    *,
    log_directory: Path | None = None,
) -> LogSearchResponse:
    directory = log_directory or get_settings().resolve_path(
        get_settings().investigation_log_directory
    )
    if not directory.is_dir():
        raise LogSourceError("Configured application log directory is unavailable.")

    matches: list[LogEntry] = []
    parse_issues: list[LogParseIssue] = []
    total_bytes = 0
    for path in sorted(directory.glob("*.jsonl")):
        if path.is_symlink() or not path.is_file():
            raise LogSourceError("Configured log source contains a non-regular file.")
        total_bytes += path.stat().st_size
        if total_bytes > get_settings().investigation_log_max_bytes:
            raise LogSourceError("Application log sources exceed the configured size limit.")
        try:
            content = path.read_text(encoding="utf-8")
        except (OSError, UnicodeError) as error:
            raise LogSourceError(f"Could not read log source {path.name}.") from error

        for line_number, raw_line in enumerate(content.splitlines(), start=1):
            if not raw_line.strip():
                continue
            try:
                record = json.loads(raw_line)
                entry = LogEntry.model_validate(
                    {
                        **record,
                        "id": str(
                            uuid.uuid5(
                                uuid.NAMESPACE_URL,
                                f"{path.name}:{line_number}:{record.get('timestamp', '')}",
                            )
                        ),
                        "source_file": path.name,
                        "line_number": line_number,
                    }
                )
            except (json.JSONDecodeError, AttributeError, TypeError, ValueError) as error:
                parse_issues.append(
                    LogParseIssue(
                        source_file=path.name,
                        line=line_number,
                        error=type(error).__name__,
                    )
                )
                continue

            if filters.service and entry.service != filters.service:
                continue
            if filters.severity and entry.severity != filters.severity:
                continue
            if filters.query and filters.query.casefold() not in entry.message.casefold():
                continue
            if filters.start_time and entry.timestamp < filters.start_time:
                continue
            if filters.end_time and entry.timestamp > filters.end_time:
                continue
            matches.append(entry)

    matches.sort(key=lambda entry: entry.timestamp, reverse=True)
    repeated_errors = _group_repeated_errors(matches)
    patterns = _detect_patterns(matches, repeated_errors)
    return LogSearchResponse(
        entries=matches[: filters.limit],
        total_matches=len(matches),
        parse_issues=parse_issues,
        repeated_errors=repeated_errors,
        patterns=patterns,
    )


def _group_repeated_errors(entries: list[LogEntry]) -> list[RepeatedLogError]:
    groups: dict[tuple[str, str, str], list[LogEntry]] = {}
    for entry in entries:
        if entry.severity == "error":
            normalized = re.sub(r"\s+", " ", entry.message).strip().casefold()
            groups.setdefault((entry.service, entry.severity, normalized), []).append(entry)
    repeated: list[RepeatedLogError] = []
    for (service, severity, _normalized), records in groups.items():
        if len(records) < 2:
            continue
        ordered = sorted(records, key=lambda entry: entry.timestamp)
        repeated.append(
            RepeatedLogError(
                service=service,
                severity=severity,
                message=ordered[0].message,
                count=len(ordered),
                first_seen=ordered[0].timestamp,
                last_seen=ordered[-1].timestamp,
                evidence_ids=[entry.id for entry in ordered],
            )
        )
    return repeated


def _detect_patterns(
    entries: list[LogEntry],
    repeated_errors: list[RepeatedLogError],
) -> list[LogPattern]:
    patterns = [
        LogPattern(
            pattern_type="repeated_error",
            description=(
                f"{item.service} recorded the same error {item.count} times "
                f"between {item.first_seen.isoformat()} and {item.last_seen.isoformat()}."
            ),
            evidence_ids=item.evidence_ids,
        )
        for item in repeated_errors
    ]
    for entry in entries:
        attributes = entry.attributes
        attempt = attributes.get("attempt")
        max_attempts = attributes.get("max_attempts")
        if (
            attributes.get("dead_lettered") is True
            or (
                isinstance(attempt, (int, float))
                and isinstance(max_attempts, (int, float))
                and attempt >= max_attempts
            )
        ):
            patterns.append(
                LogPattern(
                    pattern_type="retry_budget_exhausted",
                    description=f"{entry.service} reached the configured retry attempt limit.",
                    evidence_ids=[entry.id],
                )
            )
        waiting = attributes.get("waiting_requests")
        idle = attributes.get("idle_connections")
        if (
            isinstance(waiting, (int, float))
            and waiting > 0
            and isinstance(idle, (int, float))
            and idle == 0
        ):
            patterns.append(
                LogPattern(
                    pattern_type="connection_pool_saturation",
                    description=f"{entry.service} has waiting requests and no idle database connections.",
                    evidence_ids=[entry.id],
                )
            )
        error_code = attributes.get("error_code")
        if error_code in {"invalid_audience", "invalid_issuer"}:
            patterns.append(
                LogPattern(
                    pattern_type="authentication_rejection",
                    description=f"{entry.service} rejected a token due to {error_code}.",
                    evidence_ids=[entry.id],
                )
            )
        p95 = attributes.get("p95_ms")
        if (
            isinstance(p95, (int, float))
            and p95 > get_settings().investigation_slow_latency_threshold_ms
        ):
            patterns.append(
                LogPattern(
                    pattern_type="high_latency",
                    description=(
                        f"{entry.service} reported p95 latency of {p95:g} ms, above the "
                        f"configured {get_settings().investigation_slow_latency_threshold_ms} ms threshold."
                    ),
                    evidence_ids=[entry.id],
                )
            )
    unique: dict[tuple[str, tuple[str, ...]], LogPattern] = {}
    for pattern in patterns:
        unique[(pattern.pattern_type, tuple(pattern.evidence_ids))] = pattern
    return list(unique.values())
