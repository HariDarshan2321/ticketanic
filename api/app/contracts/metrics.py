"""Ops metrics: case flow numbers and a live ClickHouse panel."""

from typing import Literal

from pydantic import Field

from app.contracts.common import Contract, Ts


class CardCount(Contract):
    card_id: str | None = Field(description="Null for cases opened without a playbook card.")
    cases: int = Field(ge=0)


class CaseFlowMetrics(Contract):
    as_of: Ts
    open: int = Field(ge=0)
    closed: int = Field(ge=0)
    prevented: int = Field(ge=0)
    guest_told: int = Field(ge=0, description="Cases where the guest has been told.")
    median_minutes_to_owner: float | None = Field(
        description="Signal (opened) to first assigned or accepted; null when no case has one."
    )
    median_minutes_to_fixed: float | None = Field(
        description="Signal (opened) to closed; null when no case is closed."
    )
    reported_total: int = Field(
        ge=0, description="Guest-reported cases (lane above) opened, including still open."
    )
    reported_same_day: int = Field(
        ge=0, description="Guest-reported cases closed on the Europe/Berlin day they opened."
    )
    reported_same_day_pct: float | None = Field(
        description="reported_same_day over reported_total, percent; null when none reported."
    )
    median_minutes_report_to_fix: float | None = Field(
        description="Guest-reported cases, opened to closed; null when none is closed."
    )
    prevented_below_water: int = Field(ge=0, description="Below-water cases closed as prevented.")
    below_water_open: int = Field(ge=0, description="Below-water cases still open.")
    by_card: list[CardCount]


class ClickHouseQuery(Contract):
    label: str
    sql: str
    rows: int = Field(ge=0, description="Rows the query returned.")
    read_rows: int | None = Field(description="Rows the server scanned, from the query summary.")
    elapsed_ms: float | None = Field(description="Server-side elapsed time from the query summary.")
    result: list[list[str]] = Field(description="First rows of the result, as text.")


class ClickHousePanel(Contract):
    status: Literal["connected", "not_connected"]
    queries: list[ClickHouseQuery] = Field(default_factory=list)


class OpsMetrics(Contract):
    cases: CaseFlowMetrics
    clickhouse: ClickHousePanel
