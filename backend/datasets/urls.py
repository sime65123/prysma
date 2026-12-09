from django.urls import path

from . import analysis_views, chart_views, clean_views, combine_views, views

urlpatterns = [
    path("projects/", views.ProjectListView.as_view()),
    path("projects/<int:pk>/", views.ProjectDetailView.as_view()),
    path("projects/<int:pk>/datasets/", views.DatasetListView.as_view()),
    path("datasets/<uuid:pk>/", views.DatasetDetailView.as_view()),
    path("datasets/<uuid:pk>/preview/", views.DatasetPreviewView.as_view()),
    path("projects/<int:pk>/combine/", combine_views.CombineView.as_view()),
    path("projects/<int:pk>/combine/preview/", combine_views.CombinePreviewView.as_view()),
    path("datasets/<uuid:pk>/charts/", chart_views.ChartListView.as_view()),
    path("datasets/<uuid:pk>/charts/preview/", chart_views.ChartPreviewView.as_view()),
    path("datasets/<uuid:pk>/charts/suggestions/", chart_views.ChartSuggestionsView.as_view()),
    path("charts/<int:pk>/", chart_views.ChartDetailView.as_view()),
    path("projects/<int:pk>/dashboards/", chart_views.DashboardListView.as_view()),
    path("dashboards/<int:pk>/", chart_views.DashboardDetailView.as_view()),
    path("datasets/<uuid:pk>/analysis/", analysis_views.AnalysisView.as_view()),
    path("datasets/<uuid:pk>/clean/", clean_views.CleanStateView.as_view()),
    path("datasets/<uuid:pk>/clean/dry-run/", clean_views.DryRunView.as_view()),
    path("datasets/<uuid:pk>/clean/steps/", clean_views.StepsView.as_view()),
    path("datasets/<uuid:pk>/clean/steps/last/", clean_views.UndoLastView.as_view()),
    path("datasets/<uuid:pk>/clean/replay/", clean_views.ReplayView.as_view()),
    path("datasets/<uuid:pk>/export/", clean_views.ExportView.as_view()),
]
