from django.urls import path

from . import views

urlpatterns = [
    path("projects/", views.ProjectListView.as_view()),
    path("projects/<int:pk>/", views.ProjectDetailView.as_view()),
    path("projects/<int:pk>/datasets/", views.DatasetListView.as_view()),
    path("datasets/<uuid:pk>/", views.DatasetDetailView.as_view()),
    path("datasets/<uuid:pk>/preview/", views.DatasetPreviewView.as_view()),
]
