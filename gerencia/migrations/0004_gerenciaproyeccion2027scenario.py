import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ("gerencia", "0003_gerenciastressreport"),
    ]

    operations = [
        migrations.CreateModel(
            name="GerenciaProyeccion2027Scenario",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name="ID",
                    ),
                ),
                ("code", models.CharField(max_length=7)),
                ("title", models.CharField(max_length=200)),
                ("description", models.TextField(blank=True, default="")),
                ("drivers", models.JSONField(default=dict)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                (
                    "user",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="proyeccion2027_scenarios",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
            ],
            options={
                "verbose_name": "Escenario Proyección 2027",
                "verbose_name_plural": "Escenarios Proyección 2027",
                "ordering": ["-created_at"],
            },
        ),
        migrations.AddConstraint(
            model_name="gerenciaproyeccion2027scenario",
            constraint=models.UniqueConstraint(
                fields=("user", "code"),
                name="gerencia_proy2027_user_code_uniq",
            ),
        ),
    ]