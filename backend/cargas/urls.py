from django.urls import path

from . import views

urlpatterns = [
    path('cargas', views.Cargas.as_view()),
    path('cargas/', views.Cargas.as_view()),          # la interfaz envía a /cargas/ (docs/api-contrato.md)
    path('cargas/<str:id>', views.DetalleCarga.as_view()),
    path('cargas/<str:id>/geojson', views.VistaPrevia.as_view()),
]
