"""
Tests for reports API endpoints.
"""
import pytest

import main


def orders_matching(**filters):
    return main.get_filtered_orders(**filters)


class TestQuarterlyReports:
    """Test suite for the quarterly report endpoint."""

    def test_get_quarterly_reports(self, client):
        """Test the unfiltered quarterly report."""
        response = client.get("/api/reports/quarterly")
        assert response.status_code == 200

        data = response.json()
        assert [q["quarter"] for q in data] == ["Q1-2025", "Q2-2025", "Q3-2025", "Q4-2025"]
        assert sum(q["total_orders"] for q in data) == len(main.orders)
        for q in data:
            for field in ["total_orders", "total_revenue", "delivered_orders",
                          "avg_order_value", "fulfillment_rate"]:
                assert field in q

    def test_quarterly_values_are_rounded(self, client):
        """Test that money values carry at most 2 decimals (no float artifacts)."""
        for q in client.get("/api/reports/quarterly").json():
            assert q["total_revenue"] == round(q["total_revenue"], 2)
            assert q["avg_order_value"] == round(q["avg_order_value"], 2)

    @pytest.mark.parametrize("params", [
        {"warehouse": "San Francisco"},
        {"category": "Sensors"},
        {"status": "Delivered"},
        {"month": "2025-01"},
        {"month": "Q2-2025"},
        {"warehouse": "Tokyo", "status": "Shipped", "month": "Q3-2025"},
    ])
    def test_quarterly_respects_filters(self, client, params):
        """Test that each global filter narrows the quarterly report."""
        data = client.get("/api/reports/quarterly", params=params).json()
        expected = orders_matching(**params)

        assert sum(q["total_orders"] for q in data) == len(expected)
        assert sum(q["total_revenue"] for q in data) == pytest.approx(
            sum(o["total_value"] for o in expected)
        )

    def test_quarterly_month_filter_limits_quarters(self, client):
        """Test that a single-month filter only yields that month's quarter."""
        data = client.get("/api/reports/quarterly?month=2025-05").json()
        assert [q["quarter"] for q in data] == ["Q2-2025"]

    def test_quarterly_all_means_no_filter(self, client):
        """Test that 'all' filter values behave like no filter."""
        unfiltered = client.get("/api/reports/quarterly").json()
        all_values = client.get(
            "/api/reports/quarterly?warehouse=all&category=all&status=all&month=all"
        ).json()
        assert all_values == unfiltered

    def test_quarterly_no_matches(self, client):
        """Test that a filter matching nothing returns an empty list."""
        response = client.get("/api/reports/quarterly?warehouse=Nowhere")
        assert response.status_code == 200
        assert response.json() == []


class TestMonthlyTrends:
    """Test suite for the monthly trends endpoint."""

    def test_get_monthly_trends(self, client):
        """Test the unfiltered monthly trends are sorted and complete."""
        data = client.get("/api/reports/monthly-trends").json()

        months = [m["month"] for m in data]
        assert months == sorted(months)
        assert len(months) == 12
        assert sum(m["order_count"] for m in data) == len(main.orders)

    @pytest.mark.parametrize("params", [
        {"warehouse": "London"},
        {"category": "Sensors", "status": "Processing"},
        {"month": "Q4-2025"},
    ])
    def test_monthly_respects_filters(self, client, params):
        """Test that the global filters narrow the monthly trends."""
        data = client.get("/api/reports/monthly-trends", params=params).json()
        expected = orders_matching(**params)

        assert sum(m["order_count"] for m in data) == len(expected)
        for m in data:
            assert m["revenue"] == round(m["revenue"], 2)

    def test_monthly_quarter_filter(self, client):
        """Test that a quarter filter returns exactly its three months."""
        data = client.get("/api/reports/monthly-trends?month=Q2-2025").json()
        assert [m["month"] for m in data] == ["2025-04", "2025-05", "2025-06"]
