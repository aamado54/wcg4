from django.urls import path

from . import views
from . import views_sensibilidad

app_name = "gerencia"

urlpatterns = [
    path("", views.home, name="home"),
    path("intermediacion/", views.intermediacion, name="intermediacion"),
    path("liquidez/", views.liquidez, name="liquidez"),
    path("estructura/", views.estructura, name="estructura"),
    path("escenarios/", views.escenarios, name="escenarios"),
    path("escenarios/nov-2026/", views.escenario_nov2026, name="escenario_nov2026"),
    path(
        "escenarios/nov-2026/precaucion/<slug>/",
        views.escenario_nov2026_precaucion,
        name="escenario_nov2026_precaucion",
    ),
    path(
        "escenarios/reportes/<slug>/pdf/",
        views.escenario_reporte_pdf,
        name="escenario_reporte_pdf",
    ),
    path("comando/", views.comando, name="comando"),
    path("indices/", views.indices, name="indices"),
    path("whatif/", views.whatif, name="whatif"),
    path("sensibilidad/", views_sensibilidad.sensibilidad_home, name="sensibilidad"),
    path("sensibilidad/parametros/", views_sensibilidad.sensibilidad_parametros, name="sensibilidad_parametros"),
    path("sensibilidad/resultados/", views_sensibilidad.sensibilidad_resultados, name="sensibilidad_resultados"),
    path("sensibilidad/compara/", views_sensibilidad.sensibilidad_compara, name="sensibilidad_compara"),
    path("sensibilidad/grafico/", views_sensibilidad.sensibilidad_grafico, name="sensibilidad_grafico"),
    path("sensibilidad/escenarios/", views_sensibilidad.sensibilidad_escenarios, name="sensibilidad_escenarios"),
    path("sensibilidad/referencia/", views_sensibilidad.sensibilidad_referencia, name="sensibilidad_referencia"),
    path(
        "whatif/proyeccion-2027/",
        views_sensibilidad.sensibilidad_parametros,
        name="whatif_proyeccion2027",
    ),
    path(
        "whatif/proyeccion-2027-legacy/",
        views.whatif_proyeccion2027,
        name="whatif_proyeccion2027_legacy",
    ),
    path("whatif/escenario/<int:pk>/", views.load_scenario, name="load_scenario"),
    path("detalle/", views.detalle, name="detalle"),
    path("ccy/", views.set_ccy, name="set_ccy"),
    path("ajustes/", views.config, name="config"),
]
