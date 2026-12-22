from django.contrib.auth.views import LoginView, LogoutView
from django.urls import path
from records import deletion, desk, monitor, sharing
from records import views as v

urlpatterns = [
    path("appearance/", desk.appearance),
    path("sharing/", sharing.sharing),
    path("pair/", sharing.pair),
    path("system/readings/", monitor.readings),
    path("system/", desk.system),
    path("calendar/", desk.calendar),
    path("password/", desk.password),
    path("batch/", desk.batch),
    path("guide/", desk.guide),
    path("guide/<str:slug>/", desk.picture),
    path("delete/<str:kind>/<int:pk>/", deletion.review),
    path("faculty/", v.faculty),
    path("faculty/<int:pk>/remove/", v.remove_teacher),
    path("faculty/<int:pk>/restore/", v.faculty, {"restore": True}),
    path("faculty/<int:pk>/reset/", v.faculty),
    path("imports/", v.imports),
    path("health/", v.health),
    path("settings/", v.settings_page),
    path("manage/<int:pk>/", v.manage),
    path("recovery/", v.recovery),
    path("login/", LoginView.as_view(template_name="login.html"), name="login"),
    path("logout/", LogoutView.as_view()),
    path("", v.home),
    path("courses/", v.catalog),
    path("courses/new/", v.courses),
    path("live/", v.live),
    path("courses/<int:pk>/", v.courses),
    path("apply/", v.apply),
    path("import/", v.bulk),
    path("log/", v.log),
    path("record/<int:pk>/", v.record),
    path("export/", v.export),
]
