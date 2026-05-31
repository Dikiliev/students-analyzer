from django.urls import path
from . import views

app_name = 'predictions'

urlpatterns = [
    path('', views.prediction_list, name='list'),
    path('run/', views.run_predictions, name='run'),
]
