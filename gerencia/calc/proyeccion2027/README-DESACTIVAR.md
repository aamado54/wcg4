# Desactivar Proyecciones 2027

1. Quitar en `gerencia/urls.py`: ruta `whatif/proyeccion-2027/`.
2. Quitar en `gerencia/views.py`: función `whatif_proyeccion2027`.
3. Quitar includes en `templates/gerencia/_whatif_subnav.html` y la línea en `whatif.html`.
4. Borrar esta carpeta `gerencia/calc/proyeccion2027/`.
5. Quitar exports en `gerencia/calc/__init__.py` (`board_proyeccion2027`, etc.).
6. Borrar `templates/gerencia/whatif_proyeccion2027.html`.

No toca `gerencia/calc/whatif.py` ni la pantalla Sensibilidad 12 meses.