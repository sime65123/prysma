from django.urls import path

from . import views

urlpatterns = [
    path("datasets/<uuid:pk>/ml/plan/", views.PlanView.as_view()),
    path("datasets/<uuid:pk>/models/", views.ModelListView.as_view()),
    path("models/<uuid:pk>/", views.ModelDetailView.as_view()),
    path("models/<uuid:pk>/predict/", views.PredictView.as_view()),
    path("models/<uuid:pk>/predict/file/", views.PredictFileView.as_view()),
]
