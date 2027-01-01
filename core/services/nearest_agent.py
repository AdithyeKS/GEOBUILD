"""Nearest Verified Agent discovery using Haversine + heapq Priority Queue.

Retrieves top-K nearest verified agents in O(N log K) time using Python's heapq,
paired with Django ORM aggregate queries for average star ratings.
"""
import heapq
from django.db.models import Avg, Count
from core.models import AgentProfile
from core.services.geo_utils import haversine_km


def find_verified_agents(lat=None, lng=None, sort_by="distance", top_k=10):
    """Return list of verified agents enriched with distance_km, avg_rating, review_count."""
    agents_qs = (
        AgentProfile.objects.filter(verification_status="APPROVED", user__is_active=True)
        .select_related("user")
        .annotate(
            avg_rating=Avg("reviews__rating"),
            review_count=Count("reviews", distinct=True),
            active_plot_count=Count("plots", distinct=True),
        )
    )

    records = []
    use_coords = lat is not None and lng is not None

    if use_coords:
        # Min-heap keyed by (distance_km, agent_id) — retrieve top-K in O(N log K)
        min_heap = []
        for agent in agents_qs:
            dist_km = round(
                haversine_km(lat, lng, agent.service_lat, agent.service_lng), 2
            )
            heapq.heappush(min_heap, (dist_km, agent.agent_id, agent))

        limit = min(len(min_heap), max(int(top_k), 1))
        for _ in range(limit):
            dist_km, _, agent = heapq.heappop(min_heap)
            records.append(
                {
                    "agent": agent,
                    "distance_km": dist_km,
                    "avg_rating": round(float(agent.avg_rating), 2) if agent.avg_rating else None,
                    "review_count": agent.review_count,
                    "active_plot_count": agent.active_plot_count,
                }
            )
    else:
        for agent in agents_qs:
            records.append(
                {
                    "agent": agent,
                    "distance_km": None,
                    "avg_rating": round(float(agent.avg_rating), 2) if agent.avg_rating else None,
                    "review_count": agent.review_count,
                    "active_plot_count": agent.active_plot_count,
                }
            )

    if sort_by == "rating":
        records.sort(
            key=lambda r: (
                -(r["avg_rating"] or 0.0),
                -r["review_count"],
                r["distance_km"] if r["distance_km"] is not None else 9999.0,
            )
        )
    elif use_coords:
        records.sort(key=lambda r: r["distance_km"])

    return records
