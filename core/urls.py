"""Application URL routes for GeoBuild."""
from django.urls import path
from core.views import admin_views, agent_views, api_views, auth_views, user_views

urlpatterns = [
    # Live Interactive Map APIs (Overpass + OSRM route geometry + Elevation + Weather)
    path("api/location-insights/", api_views.api_location_insights, name="api_location_insights"),
    path("api/route/", api_views.api_route, name="api_route"),
    # Public Architectural GIS Studio Home & Live Explorer
    path("", user_views.home_map_view, name="home"),
    path("explore/", user_views.home_map_view, name="explore"),
    path("overview/", user_views.landing_view, name="landing"),
    path("plots/<int:plot_id>/", user_views.plot_detail_view, name="plot_detail"),
    path("plots/<int:plot_id>/pdf/", user_views.plot_pdf_report_view, name="plot_pdf_report"),
    path("compare/", user_views.compare_plots_view, name="compare_plots"),
    path("agents/", user_views.find_agents_view, name="find_agents"),
    path("my-enquiries/", user_views.my_enquiries_view, name="my_enquiries"),
    # Auth & Profile
    path("login/", auth_views.login_view, name="login"),
    path("logout/", auth_views.logout_view, name="logout"),
    path("register/", auth_views.register_user_view, name="register_user"),
    path("register/agent/", auth_views.register_agent_view, name="register_agent"),
    path("profile/", auth_views.edit_profile_view, name="edit_profile"),
    path("protected/id-proof/<int:agent_id>/", auth_views.protected_id_proof_view, name="protected_id_proof"),
    # Agent Dashboard & CRUD
    path("agent/dashboard/", agent_views.agent_dashboard_view, name="agent_dashboard"),
    path("agent/profile/", agent_views.agent_resubmit_profile_view, name="agent_edit_profile"),
    path("agent/plots/add/", agent_views.agent_add_plot_view, name="agent_add_plot"),
    path("agent/plots/<int:plot_id>/edit/", agent_views.agent_edit_plot_view, name="agent_edit_plot"),
    path("agent/plots/<int:plot_id>/status/", agent_views.agent_toggle_plot_status_view, name="agent_toggle_plot_status"),
    path("agent/plots/<int:plot_id>/reanalyze/", agent_views.agent_rerun_plot_analysis_view, name="agent_rerun_analysis"),
    path("agent/enquiries/", agent_views.agent_enquiries_view, name="agent_enquiries"),
    # Admin Dashboard & Management
    path("admin-panel/", admin_views.admin_dashboard_view, name="admin_dashboard"),
    path("admin-panel/users/", admin_views.admin_users_view, name="admin_users"),
    path("admin-panel/agents/", admin_views.admin_agents_view, name="admin_agents"),
    path("admin-panel/plots/", admin_views.admin_plots_view, name="admin_plots"),
    path("admin-panel/hazards/", admin_views.admin_hazard_layers_view, name="admin_hazards"),
    path("admin-panel/rules/", admin_views.admin_suitability_rules_view, name="admin_rules"),
    path("admin-panel/legal/", admin_views.admin_legal_records_view, name="admin_legal"),
    path("admin-panel/ml/retrain/", admin_views.admin_retrain_ml_view, name="admin_retrain_ml"),
    path("admin-panel/activity/", admin_views.admin_enquiries_reviews_view, name="admin_activity"),
]
