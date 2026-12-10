from django.urls import path
from . import views

app_name = "checker"

urlpatterns = [
    path("", views.index, name="index"),
    path("add/", views.add_file, name="add"),
    path("file/<int:pk>/", views.detail, name="detail"),
    path("file/<int:pk>/check/", views.check_file, name="check"),
    path("file/<int:pk>/rebaseline/", views.rebaseline, name="rebaseline"),
    path("file/<int:pk>/delete/", views.delete_file, name="delete"),
    path("check-all/", views.check_all, name="check_all"),
]
