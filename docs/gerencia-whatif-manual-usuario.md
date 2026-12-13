# Manual de usuario — What-If · Proyecciones 2027

**Centro Gerencial · wcg.lol**  
Versión orientada a gerencia y equipos con acceso a la sección What-If.

---

## Para qué existe este módulo

Toda organización necesita decidir con datos, no solo con intuición. El What-If del Centro Gerencial responde una pregunta concreta: **si el desempeño real hasta diciembre de 2026 es el punto de partida, ¿qué cierre anual podríamos alcanzar en diciembre de 2027 al mover pocas palancas — crecimiento de cartera, fondeo, tasas y gastos administrativos?**

No es un simulador mes a mes de toda la empresa. Es una **mesa de trabajo anual**: usted define escenarios, recalcula y compara. Sirve para preparar conversaciones de dirección, probar hipótesis (“¿qué pasa si la cartera de factoraje crece un punto más?”) y dejar constancia de variantes con nombre y código, sin perder el escenario de referencia **BASE**.

Las cifras se muestran en **miles de dólares (USD)**. El cierre de 2026 es el contable conocido; la columna de 2027 es la proyección que produce el motor del sistema con los parámetros que usted elija.

---

## La sección completa en pocas palabras

Al entrar en **Proyecciones 2027** (interruptor What-If en la barra superior) verá tres pestañas: **Parámetros**, **Resultados** y **Compara escenarios**. El flujo natural es lineal:

1. Ajuste supuestos y recalcule en **Parámetros**.
2. Revise el cuadro histórico y la proyección 2027 del escenario activo en **Resultados**.
3. Guarde las variantes que quiera conservar y contrástelas en **Compara escenarios**.

En la parte inferior de las tres pantallas aparece el panel **Escenarios**: ahí vuelve al **BASE**, carga un escenario guardado o elimina los que ya no necesite.

Puede alternar con **2026 mes a mes** (vista narrativa y gráfica del año en curso) mediante el interruptor What-If; esa vista es complementaria. **Proyecciones 2027** es el espacio para el análisis anual hacia diciembre de 2027.

---

## Pantalla 1 — Parámetros

**Ruta:** Centro Gerencial → What-If → Proyecciones 2027 → **Parámetros**

Aquí vive el escenario **activo**: el conjunto de supuestos que el sistema usa para calcular diciembre de 2027. Piense en esta pantalla como el tablero de mandos de su hipótesis.

### Identidad del escenario

| Campo | Para qué sirve |
|--------|----------------|
| **Código** | Abreviatura de hasta 7 caracteres (letras y números). Aparece en las columnas al comparar escenarios. Ejemplo: `BASE`, `CART+10`. |
| **Nombre del escenario** | Título legible para usted y su equipo. |
| **Notas (opcional)** | Contexto: quién lo planteó, reunión, supuesto clave. Se muestran en el icono de información (ℹ) al comparar. |

### Bloque Crecimiento

Todos los porcentajes son **anuales de diciembre 2026 a diciembre 2027**:

- **Cartera Factoraje** y **Cartera Leasing** — ritmo de colocación.
- **Inversiones · Factoraje / Leasing** — crecimiento del fondeo con inversionistas.
- **Deuda con bancos · Factoraje / Leasing** — endeudamiento bancario asociado a cada línea.
- **Gastos de administración** (Factoraje, Leasing, Inversiones) y **Servicios** — presión de costos fijos y estructura.

Los campos resaltados en amarillo son entradas editables; escriba el número y el símbolo % ya está contemplado.

### Bloque Tasas

Tasas **activas y pasivas** aplicadas sobre el saldo promedio entre diciembre 2026 y diciembre 2027:

- Activas en Factoraje y Leasing.
- Pasivas con inversionistas y con bancos, por línea.

### Botones

- **Recalcular 2027** — Guarda los parámetros en su sesión y actualiza todos los cuadros ligados a este escenario. Úselo cada vez que cambie un supuesto.
- **Guardar escenario** — Persiste el escenario activo con su código, nombre, notas y parámetros. Queda disponible en **Compara escenarios** y en el panel **Escenarios**. El sistema permite un número limitado de escenarios guardados por usuario (12); si alcanza el tope, elimine los que ya no use.

### Panel Escenarios (debajo)

- **BASE · Escenario base** — Restaura los parámetros por defecto del modelo (referencia institucional). No borra los escenarios guardados.
- Lista de guardados — **Cargar** deja ese escenario como activo en Parámetros; puede marcar filas y **Eliminar seleccionados** para limpiar.

---

## Pantalla 2 — Resultados

**Ruta:** … → **Resultados**

Aquí se **lee** el escenario activo. No hace falta cambiar números para entender; si necesita otro supuesto, use Parámetros o expanda el bloque de parámetros en esta misma página.

### Parámetros colapsados

El encabezado **+ Parámetros · [nombre del escenario]** abre el mismo formulario de la pantalla Parámetros, por si quiere un ajuste rápido sin cambiar de pestaña.

### Tablas por bloque de negocio

Para cada área (Factoraje, Leasing, Insurance, Inversiones, Servicios, **Consolidado**) verá filas como colocaciones, productos, gastos, utilidad, según corresponda al bloque.

| Columna | Significado |
|---------|-------------|
| **2023 – 2025** | Historial del modelo de referencia. |
| **2026** | Cierre contable de referencia (punto de partida). |
| **2027 sim.** | Proyección a diciembre 2027 con el escenario activo. |
| **Δ vs 2026** | Variación porcentual de la proyección 2027 frente a 2026 en esa fila. |

La columna 2027 resaltada es la que responde a su pregunta what-if actual. El resto da contexto: no solo “cuánto”, sino “desde dónde partimos”.

### Panel Escenarios

Igual que en Parámetros: cambie de escenario activo o elimine guardados. Al **Cargar** otro escenario, las tablas de Resultados se actualizan para reflejarlo.

---

## Pantalla 3 — Compara escenarios

**Ruta:** … → **Compara escenarios**

Aquí el trabajo es **comparar**, no editar supuestos. Es la vista para reuniones: misma fila, varias columnas de diciembre 2027.

### Escenarios a comparar

Marque con casilla:

- **BASE · Escenario base** — Siempre disponible; parámetros por defecto, aunque en Parámetros esté otro escenario activo.
- Cada **escenario guardado** (código y nombre).

Pulse **Actualizar tabla** para refrescar la selección.

**Importante:** solo aparecen el BASE y los escenarios **guardados**. Si está probando cambios en Parámetros y aún no ha pulsado **Guardar escenario**, esa variante no estará en la lista hasta que la guarde.

### Tablas de comparación

Cada bloque (Factoraje, Leasing, …, Consolidado) muestra:

**Encabezado en dos filas**

1. **Año** — Columna **2026** (única) y **2027** (agrupa todas las proyecciones).
2. **Escenario** — Bajo 2026: **contable** (cierre real de referencia). Bajo 2027: un código por escenario marcado (BASE, u otros). El icono ℹ junto al código muestra nombre y notas del escenario.

**Cuerpo**

- Primera columna: concepto (utilidad, productos, etc.).
- **2026 / contable:** mismo valor para todas las filas; es el año base.
- Columnas de códigos: proyección a diciembre 2027 de ese escenario.

Así puede alinear la mirada: un año fijo a la izquierda, varias historias posibles a la derecha.

### Panel Escenarios

Mismo comportamiento que en las otras pestañas: volver a BASE, cargar un guardado para seguir editándolo en Parámetros, o eliminar escenarios obsoletos.

---

## Buenas prácticas breves

1. **Nombre y código claros** — En seis meses “Escenario 3” no dirá nada; “Cartera +10 % / tasas flat” sí.
2. **Un cambio, un escenario** — Guarde variantes separadas en lugar de sobrescribir mentalmente el anterior.
3. **BASE como ancla** — Inclúyalo casi siempre en la comparación; es la referencia común.
4. **Recalcular antes de confiar** — Tras mover varios campos, **Recalcular 2027** en Parámetros evita sorpresas en Resultados y Compara.

---

## Acceso

El módulo What-If y Proyecciones 2027 requieren permisos de **gerencia** o **riesgo** en wcg.lol. Si no ve el menú, solicite acceso al administrador del sistema.

---

*Documento preparado para acompañarse con capturas de pantalla por el equipo interno. Rutas canónicas: `/gerencia/sensibilidad/parametros/`, `/gerencia/sensibilidad/resultados/`, `/gerencia/sensibilidad/compara/`.*