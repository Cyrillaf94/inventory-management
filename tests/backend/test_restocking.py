"""
Tests for restocking API endpoints.
"""
from datetime import datetime, timedelta

import pytest

import main


TREND_PRIORITY = {"increasing": 0, "stable": 1, "decreasing": 2}


@pytest.fixture(autouse=True)
def reset_restocking_orders():
    """Submitted restocking orders are kept in memory; isolate each test."""
    main.restocking_orders.clear()
    yield
    main.restocking_orders.clear()


class TestRestockingRecommendations:
    """Test suite for the restocking recommendation endpoint."""

    def test_get_recommendations_structure(self, client):
        """Test the recommendation response shape."""
        response = client.get("/api/restocking/recommendations?budget=20000")
        assert response.status_code == 200

        data = response.json()
        for field in ["budget", "items", "total_cost", "remaining_budget", "max_budget"]:
            assert field in data
        assert len(data["items"]) > 0

        item = data["items"][0]
        for field in ["sku", "name", "trend", "quantity_needed", "recommended_quantity",
                      "unit_cost", "line_total", "lead_time_days"]:
            assert field in item

    @pytest.mark.parametrize("budget", [0, 100, 5000, 20000, 50000, 1_000_000])
    def test_recommendation_never_exceeds_budget(self, client, budget):
        """Test that the recommended total never exceeds the budget."""
        data = client.get(f"/api/restocking/recommendations?budget={budget}").json()

        assert data["total_cost"] <= budget
        assert data["remaining_budget"] == pytest.approx(budget - data["total_cost"])
        assert data["total_cost"] == pytest.approx(sum(i["line_total"] for i in data["items"]))
        for item in data["items"]:
            assert 0 < item["recommended_quantity"] <= item["quantity_needed"]
            assert item["line_total"] == pytest.approx(item["recommended_quantity"] * item["unit_cost"])

    def test_zero_budget_recommends_nothing(self, client):
        """Test that a zero budget yields no items."""
        data = client.get("/api/restocking/recommendations?budget=0").json()
        assert data["items"] == []
        assert data["total_cost"] == 0

    def test_default_budget_covers_all_demand(self, client):
        """Test that omitting the budget uses the full restock cost and covers every gap."""
        data = client.get("/api/restocking/recommendations").json()

        assert data["budget"] == data["max_budget"]
        assert data["total_cost"] == pytest.approx(data["max_budget"])
        for item in data["items"]:
            assert item["recommended_quantity"] == item["quantity_needed"]

    def test_full_budget_ranked_by_priority(self, client):
        """Test items are ranked by trend, then by gap cost (largest first)."""
        items = client.get("/api/restocking/recommendations").json()["items"]

        keys = [(TREND_PRIORITY[i["trend"]], -i["line_total"]) for i in items]
        assert keys == sorted(keys)

    def test_stocked_items_reduce_demand_gap(self, client):
        """Test that stock on hand is subtracted from forecasted demand."""
        # PSU-501 has 420 units on hand vs. 252 forecasted, so it needs no restock.
        items = client.get("/api/restocking/recommendations").json()["items"]
        assert "PSU-501" not in {i["sku"] for i in items}

    def test_negative_budget_rejected(self, client):
        """Test that a negative budget is a validation error."""
        response = client.get("/api/restocking/recommendations?budget=-1")
        assert response.status_code == 422


class TestRestockingOrders:
    """Test suite for submitting and listing restocking orders."""

    def test_no_orders_initially(self, client):
        """Test that the order list starts empty."""
        response = client.get("/api/restocking/orders")
        assert response.status_code == 200
        assert response.json() == []

    def test_create_order(self, client):
        """Test submitting an order stores the budget's recommendation."""
        recommendation = client.get("/api/restocking/recommendations?budget=20000").json()

        before = datetime.now().replace(microsecond=0)
        response = client.post("/api/restocking/orders", json={"budget": 20000})
        assert response.status_code == 201

        order = response.json()
        assert order["status"] == "Submitted"
        assert order["order_number"].startswith("RST-")
        assert order["items"] == recommendation["items"]
        assert order["total_cost"] == recommendation["total_cost"]

        # The order arrives when its slowest item arrives.
        assert order["lead_time_days"] == max(i["lead_time_days"] for i in order["items"])
        order_date = datetime.fromisoformat(order["order_date"])
        assert order_date >= before
        assert datetime.fromisoformat(order["expected_delivery"]) == order_date + timedelta(days=order["lead_time_days"])

    def test_created_orders_listed_newest_first(self, client):
        """Test submitted orders appear in the list, newest first."""
        first = client.post("/api/restocking/orders", json={"budget": 10000}).json()
        second = client.post("/api/restocking/orders", json={"budget": 30000}).json()

        orders = client.get("/api/restocking/orders").json()
        assert [o["id"] for o in orders] == [second["id"], first["id"]]
        assert first["order_number"] != second["order_number"]

    def test_create_order_with_insufficient_budget(self, client):
        """Test that a budget too small for any item returns 400 and stores nothing."""
        response = client.post("/api/restocking/orders", json={"budget": 0})
        assert response.status_code == 400
        assert client.get("/api/restocking/orders").json() == []

    def test_create_order_requires_budget(self, client):
        """Test that the budget is required."""
        response = client.post("/api/restocking/orders", json={})
        assert response.status_code == 422
