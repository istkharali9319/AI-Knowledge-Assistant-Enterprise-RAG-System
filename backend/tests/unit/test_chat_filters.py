from __future__ import annotations

from datetime import datetime

import pytest
from pydantic import ValidationError

from schemas.chat import ChatFilters


def test_empty_filters_produce_no_metadata_filter():
    assert ChatFilters().to_metadata_filter() is None


def test_content_types_translate_to_type_in_filter():
    result = ChatFilters(content_types=["image", "table"]).to_metadata_filter()
    assert result == {"type": {"$in": ["image", "table"]}}


def test_file_types_translate_to_file_type_in_filter():
    result = ChatFilters(file_types=["pdf", "docx"]).to_metadata_filter()
    assert result == {"file_type": {"$in": ["pdf", "docx"]}}


def test_date_range_translates_to_created_at_filter():
    date_from = datetime(2026, 1, 1)
    date_to = datetime(2026, 6, 1)
    result = ChatFilters(date_from=date_from, date_to=date_to).to_metadata_filter()
    assert result == {"created_at": {"$gte": date_from, "$lte": date_to}}


def test_only_date_from_omits_lte():
    date_from = datetime(2026, 1, 1)
    result = ChatFilters(date_from=date_from).to_metadata_filter()
    assert result == {"created_at": {"$gte": date_from}}


def test_combines_all_filter_kinds():
    result = ChatFilters(
        content_types=["text"], file_types=["pdf"], date_from=datetime(2026, 1, 1)
    ).to_metadata_filter()
    assert result == {
        "type": {"$in": ["text"]},
        "file_type": {"$in": ["pdf"]},
        "created_at": {"$gte": datetime(2026, 1, 1)},
    }


def test_rejects_unknown_content_type():
    with pytest.raises(ValidationError):
        ChatFilters(content_types=["video"])
