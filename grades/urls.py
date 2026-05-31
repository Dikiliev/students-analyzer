from django.urls import path
from . import views

app_name = 'grades'

urlpatterns = [
    # Оценочные листы
    path('', views.record_list, name='list'),
    path('create/', views.record_create, name='create'),
    path('<int:pk>/edit/', views.record_edit, name='edit'),
    path('<int:pk>/delete/', views.record_delete, name='delete'),
    # Посещаемость
    path('attendance/', views.attendance_list, name='attendance'),
    path('attendance/create/', views.attendance_create, name='attendance-create'),
    path('attendance/<int:pk>/edit/', views.attendance_edit, name='attendance-edit'),
    path('attendance/<int:pk>/delete/', views.attendance_delete, name='attendance-delete'),
    # Предметы
    path('subjects/', views.subject_list, name='subjects'),
    path('subjects/create/', views.subject_create, name='subject-create'),
    path('subjects/<int:pk>/edit/', views.subject_edit, name='subject-edit'),
]
