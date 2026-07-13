"""Contract validation tests."""

from __future__ import annotations

import json

import pytest
from pydantic import ValidationError

from ai_frontend_builder.contracts.enums import ReviewSeverity
from ai_frontend_builder.contracts.models import (
    PageSpec,
    RequirementsSpec,
    ReviewFinding,
    to_json_dict,
)


def _page(**overrides: object) -> PageSpec:
    base = {
        "id": "home",
        "route": "/",
        "title_fa": "خانه",
        "purpose": "landing",
        "sections": ["hero"],
        "components": ["Hero"],
        "responsive_behavior": "mobile-first",
        "empty_state": "خالی",
        "loading_state": "بارگذاری",
        "error_state": "خطا",
    }
    base.update(overrides)
    return PageSpec.model_validate(base)


def test_requirements_spec_accepts_valid_payload() -> None:
    page = _page()
    spec = RequirementsSpec(
        product_name="نوآویژن",
        product_type="marketing-website",
        target_users=["کاربران فارسی"],
        goals=["معرفی"],
        pages=[page],
        functional_requirements=["دو صفحه"],
        non_functional_requirements=["RTL"],
        assumptions=["فونت محلی"],
        open_questions=["فرم تماس؟"],
    )
    dumped = to_json_dict(spec)
    assert dumped["product_name"] == "نوآویژن"
    assert dumped["direction"] == "rtl"
    text = json.dumps(dumped, ensure_ascii=False)
    assert "نوآویژن" in text


def test_page_spec_rejects_extra_fields() -> None:
    with pytest.raises(ValidationError):
        PageSpec.model_validate(
            {
                "id": "home",
                "route": "/",
                "title_fa": "خانه",
                "purpose": "x",
                "sections": [],
                "components": [],
                "responsive_behavior": "x",
                "empty_state": "x",
                "loading_state": "x",
                "error_state": "x",
                "unknown_field": True,
            }
        )


def test_review_finding_rejects_invalid_severity() -> None:
    with pytest.raises(ValidationError):
        ReviewFinding(
            id="f1",
            severity="critical",  # type: ignore[arg-type]
            category="a11y",
            file="app/page.tsx",
            message="bad",
            suggested_fix="fix",
        )


def test_review_finding_accepts_blocking() -> None:
    finding = ReviewFinding(
        id="f1",
        severity=ReviewSeverity.BLOCKING,
        category="rtl",
        file="app/layout.tsx",
        message="dir missing",
        suggested_fix='set dir="rtl"',
    )
    assert finding.severity == ReviewSeverity.BLOCKING.value
