from django.urls import path
from . import views

app_name = 'students'

urlpatterns = [
    path('', views.student_list, name='list'),
    path('create/', views.student_create, name='create'),
    path('<int:pk>/', views.student_detail, name='detail'),
    path('<int:pk>/edit/', views.student_edit, name='edit'),
    path('<int:pk>/delete/', views.student_delete, name='delete'),
    # Groups
    path('groups/', views.group_list, name='groups'),
    path('groups/create/', views.group_create, name='group-create'),
    path('groups/<int:pk>/edit/', views.group_edit, name='group-edit'),
    # Faculties
    path('faculties/', views.faculty_list, name='faculties'),
    path('faculties/create/', views.faculty_create, name='faculty-create'),
]
