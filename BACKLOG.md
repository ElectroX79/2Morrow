# Backlog de producto · Kairos

**Estado:** propuesta de trabajo. No es un sprint único.
**Revisión:** diciembre 2026, a partir de la revisión del backlog y del código actual.

Criterio de triage:

- **Ahora:** cambio pequeño, reversible y sin decisiones clínicas, de datos o de auth.
- **Diseño previo:** hace falta decidir UX, semántica o modelo de datos antes de tocar código.
- **Datos / seguridad:** requiere migración, RLS, Storage, tokens o revisión legal. No se hace “de paso”.

---

## 0. Bloqueo conocido

- [x] **Salto de scroll al pulsar chips/filtros.** Se recreaba el contenedor con scroll en cada render y volvía a 0. Ahora cada vista conserva el mismo `ft.Column` con scroll y solo cambia sus `controls`:
  `patient_page/checkin.py`, `patient_page/patterns.py`, `patient_page/expenses.py`, `patient_page/my_people.py`, `patient_page/onboarding.py`.
  Pendiente: validación visual en navegador y móvil.

---

## 1. Seguro ahora

- [x] **Guard en “Demà”.** `MorningPatient.build()` ya no puede tumbar la pestaña: si falla la previsión,
  muestra un aviso y un botón para reintentar. `patient_page/morning.py`.
- [x] **“Van registrar ahir o avui” con porcentaje.** Ahora muestra `X/Y (Z %)`, no solo el recuento.
  `doctor_page/traffic_light.py`.
- [x] **Renombrar “Adherència” por “Dies registrats”.** En el semáforo y en el informe de visita; el texto
  del resumen también habla de “dies registrats”. No se cambia el cálculo.
  `doctor_page/traffic_light.py`, `doctor_page/visit.py`, `kairos_service.py`.
- [ ] **Aclarar el denominador de “Dies registrats”.** Hoy es `días registrados / días del periodo`
  (`prediction_models/kpis.py`). Un paciente nuevo puede parecer de baja adherencia. Decidir si el periodo
  debe empezar en el alta del paciente o en el primer registro.
- [ ] **Responsive del semáforo médico.** `traffic_light._row()` usa anchos fijos (190/130/140/120/expande).
  Pasar a `ft.ResponsiveRow`/`wrap` y probar en móvil y tablet.
- [ ] **Gráfica de evolución en “Patrons”.** Hoy hay calendario + barras, pero no una línea temporal.
  Añadir evolución del cansancio (y, si cabe, sueño) sin cifras para el paciente.
- [ ] **Calendario clicable en “Patrons”.** Hoy cada celda solo tiene tooltip. Al pulsar, mostrar el detalle
  del día. **Decisión:** ¿solo el registro propio (cansancio, sueño, síntomas) o también notas compartidas?
  No existen notas médicas por día; no inventarlas.
- [x] **Despeses dinámicas.** El resumen ahora distingue mes actual, mes anterior, media mensual y total;
  añade comparación porcentual, media por movimiento y evolución de los últimos seis meses. El informe médico
  usa el gasto del último mes y la media del periodo. La demo genera seis meses de gastos variables.
- [ ] **Feedback de impacto.** Los botones “Faltar a la feina” / “Cancel·lar un pla” ya guardan y ya salen en
  el informe médico. Falta confirmación visible e historial para el paciente. No rehacer la persistencia.
- [ ] **Referencia SEN.** Ya está etiquetada como referencia de la Sociedad Española de Neurología. Mantener
  la fuente visible; no presentarla como dato del paciente.

---

## 2. Diseño previo

- [ ] **Paleta HMRIB.** Hay ~112 colores hex repartidos por los módulos. No es cambiar 4 variables.
  - Fuente oficial consultada: el SVG del logo de `researchmar.net` usa **`#0033A1`**; su CSS usa azules
    `#006CB7`, `#0061B3`, `#004980`, `#E7F0F9` y naranjas de acento `#F26A0F`/`#F27C22`.
  - Propuesta de tokens: `BRAND #0033A1`, `BRAND_MID #006CB7`, `BRAND_DARK #004980`,
    `BRAND_LIGHT #E7F0F9`, `ACCENT #F26A0F`.
  - Mantener verde/ámbar/rojo **solo** para estado clínico; no usar coral para alertas suaves.
  - Validar contraste AA; los pasteles no valen para texto sobre blanco.
  - Primer paso hecho: tokens `BRAND`/`BRAND_MID`/`BRAND_DARK`/`BRAND_LIGHT`/`ACCENT` en `theme_kairos.py`,
    cabecera y login en azul `#0033A1`, naranja `#F26A0F` como acento, y PDF/gráficas alineados.
    Queda el reemplazo fino de los hex restantes y la revisión visual de las 3 vistas.
- [ ] **Detalle diario del calendario.** Definir el modelo: registro propio, mensajes, notas compartidas o
  una nota diaria nueva por rol. Si se añade nota médica diaria, es un modelo de datos nuevo.
- [ ] **“Brote activo”.** No es un checkbox. El sistema ya tiene `sintomas_persisten_24h` y
  `Ficha.episodios` que confirma la unidad. Si se hace, llamarlo **“sospecha de brote / síntomas nuevos”**
  y seguir el flujo de aviso; nunca diagnosticar.
- [ ] **Vista familiar compartida.** El familiar no debe ver el dashboard completo: solo previsión, avisos
  y notas compartidas. Si en real no ve algo, revisar RLS y vínculo, no ampliar la UI.
- [ ] **Renombrar 2Morrow → Kairos.** La UI ya dice Kairos; quedan repo, README y docs. Renombrar el repo o
  el servicio de Render puede romper URLs/CI. Hacerlo como bloque aparte, no con el rediseño.

---

## 3. Datos / auth / seguridad

- [ ] **Invitación por enlace o código.** Cambio de autenticación y autorización. Necesita tokens de un solo
  uso, caducidad, rate limiting, migración, RLS y pruebas de que un código no puede asignar rol de médico
  ni vincular a un paciente ajeno.
- [ ] **Foto en “Nota d'avui” y gestor documental.** No existe infraestructura de subida hoy.
  Necesita bucket privado, RLS, URLs firmadas, límites de tamaño/tipo, borrado y consentimiento.
  Son datos clínicos y financieros sensibles; no es “un FilePicker”.
- [ ] **Parella única por paciente.** Un índice parcial único es factible, pero antes hay que decidir la
  regla de negocio (¿una pareja? ¿varios cuidadores?) y limpiar duplicados existentes.
- [ ] **Métricas de “Despeses”.** Separar “mes en curso” de “últimos 30 días” en la UI y, si se quiere,
  añadir comparativa. Bajo riesgo, pero es producto, no bug.

---

## Correcciones al documento original

1. **La adherencia no está “estática al 100 %”.** `kpis.py` calcula días registrados / días del periodo.
   El 100 % viene del dataset demo de 90 días completos. El problema real es el denominador y el nombre.
2. **Los botones de impacto ya son funcionales.** Guardan `impacto` y salen en el informe. Falta feedback.
3. **Familiar ↔ Paciente ya funciona en demo.** Si falla en real, es RLS/vínculo. No ampliar a dashboard
   completo: rompe la privacidad declarada.
4. **El “brote activo” no existe como booleano.** Hay regla > 24 h y episodios confirmados por la unidad.
5. **No hay notas médicas por día.** Hay Ficha (notas globales) y mensajes. Decidir antes de implementar.
6. **“Twomorrow → Kairos” está casi hecho en UI.** Lo que queda es repo/deploy/docs y es un cambio de
   infraestructura, no de producto.

---

## Orden recomendado

1. Reproducir y arreglar el salto de scroll.
2. Quick wins de la lane 1 (algunos ya hechos).
3. Paleta HMRIB como bloque aislado, con tokens y QA visual.
4. Features con modelo de datos: detalle de calendario, foto/nota, brote.
5. Epics de seguridad: invitaciones, Storage, unicidad de pareja.
