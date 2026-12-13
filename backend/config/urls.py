from django.urls import path

from broker import api

urlpatterns = [
    path("api/jobs", api.jobs),
    path("api/jobs/<int:job_id>", api.job_detail),
    path("api/jobs/<int:job_id>/cancel", api.cancel),
    path("api/queue", api.queue),
    path("api/nodes", api.nodes),
    path("api/sim", api.sim),
    path("api/sim/advance", api.advance),
    path("api/sim/run", api.run),
    path("api/sim/reset", api.reset),
    path("api/sim/load-trace", api.load),
    path("api/costs", api.cost_report),
]
