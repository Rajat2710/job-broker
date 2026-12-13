from django.urls import path

from broker import api

urlpatterns = [
    path("api/jobs", api.jobs),
    path("api/jobs/<int:job_id>", api.job_detail),
    path("api/jobs/<int:job_id>/cancel", api.cancel),
]
