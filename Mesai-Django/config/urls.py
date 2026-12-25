from django.contrib import admin
from django.urls import path, re_path
from tracking import views

urlpatterns = [path('', views.index), path('kiosk/', views.kiosk), path('health/', views.health), path('django-admin/', admin.site.urls), re_path(r'^api/(?P<endpoint>[a-z-]+)$', views.endpoint)]
