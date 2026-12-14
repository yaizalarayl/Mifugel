# Cuadro de mando MIFUGEL · versión 4 (presentación del 14/12/2026)

Esta versión corrige lo que señalaron los tutores en `Cuadro_de_mando_revision.pdf`. Toma como fuente de verdad el Excel final `Diccionario_variables_Medical.xlsx`, con 77 variables y 37 indicadores. Todos los datos son ficticios y solo ilustrativos: es una muestra de 123 pacientes. No se añaden librerías nuevas.

## Cómo arrancar
```
streamlit run app.py
```
- **Acceso con correo:** al escribir el correo, la aplicación abre directamente la pantalla de ese usuario. No hay que elegir perfil. La contraseña es de demostración y no se comprueba. Las cuentas están en `data/usuarios.csv` y en el desplegable «Cuentas de demostración».
- **Modo presentación:** se activa con el botón de la pantalla de acceso, o abriendo la dirección con `?presentacion=1`. Muestra una barra con ← y → que recorre los 14 pasos en el orden del guion: formularios, dermatólogo, enfermería, paciente, Medical, gestor de datos e informes.

## Cambios principales
- **Dermatólogo y enfermería:** cada uno ve solo los pacientes de su centro.
  - Inicio del dermatólogo con semáforo, tratamiento actual y días desde la última visita.
  - Alertas agrupadas por tipo, con los umbrales del Excel.
  - Evolución del mSWAT con el nadir y las líneas de 1,10× y 1,25×.
  - Adherencia de las últimas 4 semanas.
- **Paciente:** los textos están en lenguaje sencillo. Incluye:
  - las citas y los cuestionarios pendientes;
  - el envío de fotos, con un aviso de que no es para urgencias;
  - los avisos que ha enviado y su estado.
- **Medical:**
  - En Inicio desaparece «Con MIFUGEL». La efectividad es la respuesta RC o RP confirmada a los 6 y 12 meses, por cohorte y tratamiento, y se rotula como descriptiva y sin ajustar. Las reacciones validadas se muestran por tratamiento.
  - Evidencia clínica incluye la tabla IND36.
  - «Uso del fármaco» y «Acceso» pasan a ser **Informe Comercial e Industrial** (trimestral) e **Informe de Acceso** (anual). Cada uno tiene el botón «Generar informe», que descarga un HTML que se imprime como PDF y se envía.
  - El Informe de Acceso añade el IND37 y los supuestos de precios de la hoja «Costes unitarios».
- **Gestor de datos:** tiene tres vistas:
  - Calidad por centro: IND24, más los pacientes incluidos frente a la previsión de 8 al año.
  - Consultas de calidad (CAL03): abrir y cerrar consultas en modo de demostración.
  - Datos registrados.
- **Ficha de cada indicador:** debajo de cada indicador se muestran el tipo (directo, automatizado o predictivo), la unidad, la frecuencia, la fecha de los datos y el origen. La fórmula aparece al pasar el ratón. Al pie de cada vista se indican la decisión que apoya y el objetivo (OP).
- **Formularios:**
  - Resumen por grupo del Excel con lo que el perfil registra, confirma y revisa. El dermatólogo registra 34 variables.
  - Bajo cada campo: unidad, momento de recogida y si es escala validada o pregunta propia.
  - Para el paciente, los textos de la columna «Pregunta en la app».

## Pendiente
Los 6 puntos están en el documento «Cuadro de mando: puntos pendientes para la siguiente presentación».
