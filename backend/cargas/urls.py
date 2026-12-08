from django.urls import path

from . import views

urlpatterns = [
    path('cargas', views.Cargas.as_view()),
    path('cargas/', views.Cargas.as_view()),          # la interfaz envía a /cargas/ (docs/api-contrato.md)
    path('cargas/<str:id>', views.DetalleCarga.as_view()),
    path('cargas/<str:id>/geojson', views.VistaPrevia.as_view()),
    path('cargas/<str:id>/estado', views.EstadoCarga.as_view()),
    path('capas', views.Capas.as_view()),
    path('capas/<str:id>.geojson', views.GeometriaCapa.as_view()),
    path('capas/<str:id>/estilo', views.EstiloCapa.as_view()),
]
