# =============================================================================
# CUADRO DE MANDOS · Plataforma de registro y seguimiento de la micosis fungoide
# Equipo Medical · MIFUGEL · TFM
#
# TODOS LOS DATOS SON FICTICIOS E ILUSTRATIVOS. NO HAY DATOS DE PACIENTES REALES.
#
# Estructura del archivo (cada bloque se puede tocar sin romper los demás):
#   0. CONFIGURACIÓN     -> umbrales y textos que se pueden cambiar a mano
#   1. CARGA DE DATOS    -> lee los CSV de la carpeta data/
#   2. CÁLCULO           -> una función por indicador (INDxx), mismos códigos que
#                           la hoja «Indicadores» del Diccionario
#   3. VISUALIZACIÓN     -> funciones de ayuda para gráficos y tarjetas
#   4. PANTALLAS         -> Dermatólogo (vista general, ficha y pacientes en sospecha), Paciente,
#                           Medical (cohortes España y Portugal), Gestor de datos (datos registrados)
#                           y Formularios por momento de recogida (demostración)
#   5. ARRANQUE          -> selector de perfil
#
# Versión 10/12/2026 (copia app_v2_cohortes): cohortes por país en Medical, IND34 e IND35,
# gestor de datos sin resultados, escalas validadas frente a medidas propias y decisión que apoya
# cada indicador. Datos ficticios ampliados (123 pacientes). Formularios con las preguntas reales del
# Diccionario, separados por momento (versión de la tarde del 10/12/2026).
#
# Ejecutar en local:  streamlit run app.py
# =============================================================================

import re
from datetime import date
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st


# =============================================================================
# COLORES DE LA APP (cambia aquí un valor y se aplica en toda la app)
# =============================================================================
# Si cambias COLOR_FONDO, COLOR_TEXTO, COLOR_PRIMARIO o COLOR_BORDE, copia el
# mismo valor en .streamlit/config.toml para que el tema nativo coincida.
# (El CSS de este archivo manda sobre el tema, así que la app ya se verá bien
# aunque se te olvide; el config.toml solo evita parpadeos al cargar.)
COLOR_FONDO = "#f4f8fd"          # fondo de la app (azul muy claro)
COLOR_CAJAS = COLOR_FONDO        # campos, selectores, desplegables, avisos st.info/st.warning
COLOR_TARJETAS = COLOR_FONDO     # tarjetas (contenedores con borde). Pon "#ffffff" para volver a blancas
COLOR_LATERAL = "#ffffff"        # fondo del panel lateral
COLOR_TEXTO = "#1f2328"          # texto principal (gris casi negro)
COLOR_TEXTO_SUAVE = "#4b5563"    # textos secundarios, etiquetas y placeholders (gris oscuro)
COLOR_BORDE = "#c9d1dc"          # borde fino de cajas y tarjetas (gris claro)
COLOR_FLECHA = "#1f2328"         # flecha que abre y cierra el panel lateral
COLOR_PRIMARIO = "#2f7be5"       # botón principal, opción elegida, etiquetas del filtro de país
COLOR_ICONO = "#2f6fca"          # todos los iconos de la app (Material Symbols), un único color
COLOR_PRIMARIO_CLARO = "#e8f1fd" # fondo de la opción elegida en el menú lateral
# Gravedad de las alertas (pestaña Alertas): (fondo suave, color del texto y del borde)
COLOR_GRAVEDAD_ALTA = ("#fdeced", "#b42332")    # rojo
COLOR_GRAVEDAD_MEDIA = ("#fff4e5", "#a85a00")   # naranja
COLOR_GRAVEDAD_BAJA = ("#fff9db", "#7a5d00")    # amarillo


# =============================================================================
# 0. CONFIGURACIÓN (valores PROVISIONALES: cámbialos aquí)
# =============================================================================

# Carpeta de datos, relativa a este archivo (funciona igual en local y en la nube)
CARPETA_DATOS = Path(__file__).parent / "data"

# Fecha de corte de los datos ficticios (fecha "de hoy" para los cálculos)
FECHA_CORTE = pd.Timestamp(2026, 11, 15)

# Medical y Acceso solo ven grupos con al menos este número de pacientes
# (Diccionario, hoja Indicadores, celda A2; DT 3.7 y 3.9)
MIN_PACIENTES_AGREGADO = 5

# IND08: por debajo de este % se muestra alerta (provisional, boceto ESQ diap. 11)
UMBRAL_ADHERENCIA_BAJA = 80

# IND11: días sin visita que activan la alerta (provisional, nota de la hoja Calendario)
DIAS_SIN_VISITA_ACTIVA = 42      # enfermedad activa: visitas cada 4 a 6 semanas
DIAS_SIN_VISITA_ESTABLE = 365    # enfermedad estable: visitas cada 6 a 12 meses

# IND25: alerta si el mSWAT actual es >= este factor × nadir (Olsen et al., 2011)
FACTOR_EMPEORAMIENTO_MSWAT = 1.25

# IND15: categorías de EFI05 que cuentan como "con respuesta" (decisión del grupo)
CATEGORIAS_RESPUESTA = ["Respuesta completa", "Respuesta parcial"]

# IND08 y TRA08: días que se descuentan tras una "Suspensión temporal" (SEG05).
# Provisional: el Diccionario no fija la duración de la pausa.
DIAS_PAUSA_SUSPENSION = 14

# --- PERMISOS DE CADA PERFIL (cambio de roles, 30/11/2026)
# Regla 1: introducen datos el dermatólogo, enfermería y el paciente. Medical solo usa
#          indicadores agregados (Documento de trabajo, tabla de actores). El gestor de datos
#          valida, por eso solo consulta: sin formularios, sin campos editables y sin fotos.
# Regla 2: quien recoge datos sin acceso (anatomía patológica, hematología, laboratorio,
#          radiología, farmacia...) entrega un informe y lo introduce DER o ENF.
# "codigo" = abreviatura de la columna «Registra» del Diccionario (hoja Instrucciones).
# Medical no tiene abreviatura en el Diccionario ni registra ninguna variable.
PERMISOS = {
    "Dermatólogo":     {"codigo": "DER", "introduce_datos": True,  "ve_fotos": True},
    "Enfermería":      {"codigo": "ENF", "introduce_datos": True,  "ve_fotos": True},
    "Paciente":        {"codigo": "PAC", "introduce_datos": True,  "ve_fotos": True},
    "Medical":         {"codigo": None,  "introduce_datos": False, "ve_fotos": False},   # solo indicadores agregados
    "Gestor de datos": {"codigo": "GD",  "introduce_datos": False, "ve_fotos": False},   # solo lectura
}


# Enfermería revisa las fotos que envía el paciente en este plazo (días laborables) y pasa las
# importantes o preocupantes al dermatólogo (Documento de trabajo y Esqueleto, decisión ya acordada)
PLAZO_REVISION_FOTOS = 2


def puede_introducir(perfil):
    """True si el perfil puede introducir datos (ve «Formularios»)."""
    return PERMISOS.get(perfil, {}).get("introduce_datos", False)


def ve_fotos(perfil):
    """True si el perfil puede ver fotos o datos de fotos del paciente."""
    return PERMISOS.get(perfil, {}).get("ve_fotos", False)

# Colores (paleta accesible; el estado siempre va con icono y texto)
COLOR_SERIE = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"]
COLOR_ESTADO = {"verde": "#0aac23", "ambar": "#fbb315", "rojo": "#dc3c3d", "gris": "#9c9c9c"}
ICONO_ESTADO = {"verde": "●", "ambar": "●", "rojo": "●", "gris": "●"}
COLOR_SEMAFORO = {"verde": "#15803d", "ambar": "#eab308", "rojo": "#b91c1c", "gris": "#8a94a3"}

AVISO_FICTICIO = (
    "⚠️ **Datos ficticios, solo ilustrativos.** Ningún dato corresponde a pacientes reales. "
    "Los valores marcados como *provisional* o *ficticio* deben sustituirse antes de usar el cuadro."
)


# =============================================================================
# 1. CARGA DE DATOS
# =============================================================================

def leer_csv(nombre, columnas_fecha=()):
    """Lee un CSV de data/ y convierte a fecha las columnas indicadas (formato DD-MM-AAAA)."""
    df = pd.read_csv(CARPETA_DATOS / nombre, dtype=str, keep_default_na=False)
    df = df.replace("", pd.NA)
    for col in columnas_fecha:
        df[col] = pd.to_datetime(df[col], format="%d-%m-%Y", errors="coerce")
    return df


def a_numero(df, columnas):
    """Convierte columnas a número. Un vacío sigue siendo vacío (nunca cero: DT 3.6)."""
    for col in columnas:
        df[col] = pd.to_numeric(df[col], errors="coerce")
    return df


@st.cache_data
def cargar_datos():
    """Carga todos los CSV. Devuelve un diccionario de tablas."""
    d = {}
    d["indicadores"] = pd.read_csv(CARPETA_DATOS / "indicadores.csv", dtype=str, keep_default_na=False)
    # Hoja «Diccionario» del Excel (Código, Grupo, Subgrupo, Variable, Aporta, Registra, Momento):
    # se usa solo para decir en «Formularios» qué perfil rellena cada bloque.
    d["variables"] = pd.read_csv(CARPETA_DATOS / "variables.csv", dtype=str, keep_default_na=False)

    # Hoja «Calendario» del Excel: qué se recoge en cada momento (pestañas de «Formularios»)
    d["calendario"] = pd.read_csv(CARPETA_DATOS / "calendario.csv", dtype=str, keep_default_na=False)
    # Texto de los ítems del Skindex-29 y del EQ-5D-5L (Excel «Datos.xlsx» de una compañera; provisional)
    d["escalas"] = pd.read_csv(CARPETA_DATOS / "escalas_items.csv", dtype=str, keep_default_na=False)

    pac = leer_csv("pacientes.csv", ["DEM07", "DIA02", "TRA05", "TRA06"])
    pac = a_numero(pac, ["DEM04", "DIA18"])
    # DIA03 viene como MM-AAAA: se toma el día 1 del mes (IND14, columna E)
    pac["DIA03"] = pd.to_datetime("01-" + pac["DIA03"], format="%d-%m-%Y", errors="coerce")
    # DIA01 (Sospecha / Confirmado / Descartado). El seguimiento empieza al confirmar (DT 3.1), así que
    # todas las vistas usan los confirmados; los pacientes en sospecha solo aparecen en IND35.
    d["sospecha"] = pac[pac["DIA01"] == "Sospecha"].reset_index(drop=True)
    d["pacientes"] = pac[pac["DIA01"] == "Confirmado"].reset_index(drop=True)

    vis = leer_csv("visitas.csv", ["EVO01", "EFI06"])
    d["visitas"] = a_numero(vis, ["EFI01", "EFI03", "TRA09"]).sort_values(["DEM01", "EVO01"])

    app = leer_csv("app_paciente.csv", ["fecha"])
    d["app"] = a_numero(app, ["EFI07"]).sort_values(["DEM01", "fecha"])

    cue = leer_csv("cuestionarios.csv", ["fecha"])
    num = [c for c in cue.columns if c.startswith(("CPE01_", "CPE02_"))] + ["CAS04", "CAS05", "CAS07", "CLA02", "CLA03"]
    d["cuestionarios"] = a_numero(cue, num).sort_values(["DEM01", "fecha"])

    rec = leer_csv("recursos.csv", ["fecha"])
    d["recursos"] = a_numero(rec, ["CAS01", "CAS02", "CAS03_urgencias", "CAS03_ingresos", "CAS03_dias"])

    d["adherencia"] = leer_csv("adherencia.csv", ["fecha"])
    d["dispensaciones"] = a_numero(leer_csv("dispensaciones.csv", ["fecha"]), ["ADH02"])
    d["predictivos"] = a_numero(leer_csv("predictivos_ficticios.csv"), ["IND13"])
    d["ind20"] = pd.read_csv(CARPETA_DATOS / "ind20_ficticio.csv")
    d["parametros"] = pd.read_csv(CARPETA_DATOS / "parametros.csv").set_index("parametro")["valor"].to_dict()
    # Hoja «Costes unitarios» del Excel (precios con su fuente y año): apartado de supuestos del informe de Acceso
    d["costes"] = pd.read_csv(CARPETA_DATOS / "costes_unitarios.csv", dtype=str, keep_default_na=False)
    # Cuentas de demostración (correo -> perfil, centro y paciente) y consultas de calidad (CAL03), ficticias
    d["usuarios"] = pd.read_csv(CARPETA_DATOS / "usuarios.csv", dtype=str, keep_default_na=False)
    d["consultas"] = leer_csv("consultas_calidad.csv", ["fecha_apertura", "fecha_cierre"])
    d["_clave"] = "todos"
    return d


# Tablas con una fila por paciente: se filtran por centro para el dermatólogo y enfermería
TABLAS_POR_PACIENTE = ["pacientes", "sospecha", "visitas", "app", "cuestionarios", "recursos", "adherencia",
                       "dispensaciones", "predictivos", "consultas"]
_CACHE_CENTRO = {}


def datos_del_centro(d, centro):
    """Copia de los datos con solo los pacientes de un centro (DEM02). El dermatólogo y enfermería
    ven solo su centro (revisión del cuadro de mando, 13/12/2026)."""
    if not centro:
        return d
    if centro not in _CACHE_CENTRO:
        ids = set(pd.concat([d["pacientes"], d["sospecha"]]).query("DEM02 == @centro")["DEM01"])
        nuevo = dict(d)
        for t in TABLAS_POR_PACIENTE:
            nuevo[t] = d[t][d[t]["DEM01"].isin(ids)].reset_index(drop=True)
        nuevo["_clave"] = centro
        _CACHE_CENTRO[centro] = nuevo
    return _CACHE_CENTRO[centro]


# =============================================================================
# 2. CÁLCULO DE INDICADORES (una función por código IND del Diccionario)
# =============================================================================

def visitas_de(d, pid):
    return d["visitas"][d["visitas"]["DEM01"] == pid]


def serie_cambio(df, col_fecha, col_valor, basal):
    """Devuelve fecha, valor, cambio absoluto y cambio % respecto al valor basal."""
    s = df[[col_fecha, col_valor]].dropna().rename(columns={col_fecha: "fecha", col_valor: "valor"})
    s["absoluto"] = s["valor"] - basal
    s["porcentual"] = (s["absoluto"] / basal * 100) if basal not in (0, None) and pd.notna(basal) else pd.NA
    return s


def basal_de(df, col_fecha, col_valor, fecha_basal):
    """Valor basal = primer valor registrado en la fecha basal (DEM07) o, si falta, el primero disponible."""
    s = df[[col_fecha, col_valor]].dropna()
    if s.empty:
        return None
    en_basal = s[s[col_fecha] == fecha_basal]
    return float((en_basal if not en_basal.empty else s).iloc[0][col_valor])


# --- IND01. Estadio y tratamiento actual (último valor registrado)
def ind01(d, pid):
    p = d["pacientes"].set_index("DEM01").loc[pid]
    v = visitas_de(d, pid)
    estadio = v["DIA16"].dropna().iloc[-1] if not v["DIA16"].dropna().empty else p["DIA16"]
    tratamiento = p["TRA02"] + (f" ({p['TRA03']})" if pd.notna(p["TRA03"]) else "")
    if pd.notna(p["TRA06"]):
        tratamiento += f" · finalizado el {p['TRA06']:%d-%m-%Y} ({p['TRA07']})"
    return estadio, tratamiento


# --- IND02, IND03 (mSWAT) e IND33, IND04 (%BSA): cambios respecto al basal
def cambios_escala(d, pid, columna):
    p = d["pacientes"].set_index("DEM01").loc[pid]
    v = visitas_de(d, pid)
    basal = basal_de(v, "EVO01", columna, p["DEM07"])
    return basal, serie_cambio(v, "EVO01", columna, basal)


# --- IND05. Respuesta global (última categoría registrada por el dermatólogo)
def ind05(d, pid):
    r = visitas_de(d, pid)[["EVO01", "EFI05"]].dropna()
    return (r.iloc[-1]["EFI05"], r.iloc[-1]["EVO01"]) if not r.empty else (None, None)


# --- IND06. Variación del prurito (actual − basal)
def ind06(d, pid):
    a = d["app"][d["app"]["DEM01"] == pid]
    basal = basal_de(a, "fecha", "EFI07", d["pacientes"].set_index("DEM01").loc[pid, "DEM07"])
    return basal, serie_cambio(a, "fecha", "EFI07", basal)


# --- IND07. Calidad de vida (Skindex-29 y EQ-5D-5L)
def skindex_global(fila):
    """PROVISIONAL (pendiente de verificar con el manual del cuestionario):
    cada ítem 1-5 pasa a 0-100 (1=0, 2=25, 3=50, 4=75, 5=100); global = media de los 29.
    Mayor puntuación = peor calidad de vida. Los dominios no se calculan porque
    el material no indica qué ítems forman cada dominio."""
    items = fila[[f"CPE01_{i:02d}" for i in range(1, 30)]]
    return ((items - 1) * 25).mean()


def eq5d_utilidad(fila, par):
    """Utilidad con una tarifa FICTICIA (data/parametros.csv). No es la tarifa española ni la portuguesa."""
    dec = {1: 0, 2: par["eq5d_decremento_nivel2"], 3: par["eq5d_decremento_nivel3"],
           4: par["eq5d_decremento_nivel4"], 5: par["eq5d_decremento_nivel5"]}
    dims = ["CPE02_MO", "CPE02_AC", "CPE02_UA", "CPE02_PD", "CPE02_AD"]
    if fila[dims].isna().any():
        return pd.NA
    return 1 - sum(dec[int(fila[c])] for c in dims)


def calidad_vida(d):
    return _calidad_vida(d, d.get("_clave", "todos"))


@st.cache_data
def _calidad_vida(_d, clave):
    """Tabla con Skindex-29 global, EVA y utilidad EQ-5D-5L por cuestionario."""
    d = _d
    c = d["cuestionarios"].copy()
    c["skindex_global"] = c.apply(skindex_global, axis=1)
    c["eq5d_eva"] = c["CPE02_EVA"]
    c["eq5d_utilidad"] = pd.to_numeric(c.apply(lambda f: eq5d_utilidad(f, d["parametros"]), axis=1), errors="coerce")
    return c


def ind07(d, pid, columna):
    c = calidad_vida(d)
    c = c[c["DEM01"] == pid]
    basal = basal_de(c, "fecha", columna, d["pacientes"].set_index("DEM01").loc[pid, "DEM07"])
    return basal, serie_cambio(c, "fecha", columna, basal)


# --- Días de pausa por "Suspensión temporal" (SEG05). Se usa en IND08 y TRA08 (IND26)
def dias_pausa(d, pid, inicio, fin):
    v = visitas_de(d, pid)
    fechas = v.loc[v["SEG05"] == "Suspensión temporal", "EVO01"]
    dias = set()
    for f in fechas:
        for k in range(DIAS_PAUSA_SUSPENSION):
            dia = f + pd.Timedelta(days=k)
            if inicio <= dia <= fin:
                dias.add(dia)
    return dias


# --- IND08. % de días con aplicación = días confirmados / días con aplicación prescrita × 100
def ind08(d, pid):
    p = d["pacientes"].set_index("DEM01").loc[pid]
    if p["TRA02"] != "MIFUGEL" or pd.isna(p["TRA04"]):
        return None
    inicio = p["TRA05"]
    fin = min(p["TRA06"], FECHA_CORTE) if pd.notna(p["TRA06"]) else FECHA_CORTE
    paso = {"1 vez al día": 1, "Cada 2 días": 2, "Cada 3 días": 3}[p["TRA04"]]
    pausa = dias_pausa(d, pid, inicio, fin)
    prescritos = [dia for dia in pd.date_range(inicio, fin, freq=f"{paso}D") if dia not in pausa]
    a = d["adherencia"]
    confirmados = a[(a["DEM01"] == pid) & (a["ADH01"] == "Sí")]["fecha"]
    confirmados = confirmados[(confirmados >= inicio) & (confirmados <= fin)].nunique()
    return round(confirmados / len(prescritos) * 100, 1) if prescritos else None


# --- IND08 con la ventana del semáforo: últimas 4 semanas (Diccionario, IND08). Solo MIFUGEL activo.
def ind08_4sem(d, pid):
    p = d["pacientes"].set_index("DEM01").loc[pid]
    if p["TRA02"] != "MIFUGEL" or pd.isna(p["TRA04"]):
        return None
    fin = min(p["TRA06"], FECHA_CORTE) if pd.notna(p["TRA06"]) else FECHA_CORTE
    inicio = max(p["TRA05"], FECHA_CORTE - pd.Timedelta(days=27))
    if fin < inicio:
        return None          # sin tratamiento con MIFUGEL en las últimas 4 semanas
    paso = {"1 vez al día": 1, "Cada 2 días": 2, "Cada 3 días": 3}[p["TRA04"]]
    pausa = dias_pausa(d, pid, inicio, fin)
    prescritos = [dia for dia in pd.date_range(inicio, fin, freq=f"{paso}D") if dia not in pausa]
    a = d["adherencia"]
    conf = a[(a["DEM01"] == pid) & (a["ADH01"] == "Sí")]["fecha"]
    conf = conf[(conf >= inicio) & (conf <= fin)].nunique()
    return round(min(conf / len(prescritos) * 100, 100), 1) if prescritos else None


# --- IND09. Reacciones adversas por tipo y gravedad (recuento) y semáforo
def ind09(d, pid):
    v = visitas_de(d, pid)
    ra = v[v["SEG03"].notna() & (v["SEG03"] != "Ninguna")][["EVO01", "SEG03", "SEG04", "SEG05"]]
    ultima = v[v["SEG04"].notna()].tail(1)
    grado = int(ultima["SEG04"].iloc[0].split()[-1]) if not ultima.empty else 0
    # Semáforo (Diccionario, IND09): verde = ninguna o grado 1; ámbar = grado 2; rojo = grado 3 o 4,
    # o aviso del paciente de úlcera o ampolla (SEG01 = «Ampollas o llagas») pendiente de revisar
    color = "verde" if grado <= 1 else ("ambar" if grado == 2 else "rojo")
    if (ind10(d, pid)["SEG01"] == "Ampollas o llagas").any():
        color = "rojo"
    return ra, grado, color


# --- IND10. Avisos y fotos del paciente pendientes de revisar
# Aviso SEG01 (distinto de «Ninguno») o SEG02 sin una SEG03 posterior registrada por el dermatólogo
def ind10(d, pid):
    a = d["app"][d["app"]["DEM01"] == pid]
    avisos = a[(a["SEG01"].notna() & (a["SEG01"] != "Ninguno")) | a["SEG02"].notna()]
    v = visitas_de(d, pid)
    ult_seg03 = v.loc[v["SEG03"].notna(), "EVO01"].max()
    if pd.notna(ult_seg03):
        avisos = avisos[avisos["fecha"] > ult_seg03]
    return avisos[["fecha", "SEG01", "SEG02"]]


# --- IND11. Datos pendientes y tiempo desde la última evaluación
# Obligatorios = variables previstas en el Calendario para cada momento.
# Con los datos de ejemplo se comprueban: basal (DEM02-DEM07, DIA02, DIA03, DIA16, TRA01)
# y cada visita (EFI01, EFI03, DIA07).
OBLIG_BASAL = ["DEM02", "DEM03", "DEM04", "DEM05", "DEM07", "DIA02", "DIA03", "DIA16", "TRA01"]
OBLIG_VISITA = ["EFI01", "EFI03", "DIA07"]


def ind11(d, pid):
    p = d["pacientes"].set_index("DEM01").loc[pid]
    v = visitas_de(d, pid)
    vacios = int(p[OBLIG_BASAL].isna().sum() + v[OBLIG_VISITA].isna().sum().sum())
    ultima = v["EVO01"].max()
    dias = (FECHA_CORTE - ultima).days
    resp = v["EFI05"].dropna()
    estable = (not resp.empty) and resp.iloc[-1] in ("Respuesta completa", "Enfermedad estable")
    limite = DIAS_SIN_VISITA_ESTABLE if estable else DIAS_SIN_VISITA_ACTIVA
    return vacios, dias, dias > limite, limite


# --- IND12 e IND13: valores FICTICIOS (el índice y el modelo no están desarrollados)
def ind12_13(d, pid):
    f = d["predictivos"].set_index("DEM01").loc[pid]
    return f["IND12"], f["IND13"]


# --- IND25. Alerta de empeoramiento del mSWAT (>= 1,25 × nadir)
def ind25(d, pid):
    s = visitas_de(d, pid)[["EVO01", "EFI03"]].dropna()
    if len(s) < 2:
        return None, None
    nadir = s["EFI03"].iloc[:-1].min()
    actual = s["EFI03"].iloc[-1]
    if nadir == 0:
        return None, nadir   # no calculable: se valora la recaída (EVO03)
    return actual >= FACTOR_EMPEORAMIENTO_MSWAT * nadir, nadir


# --- IND25 con los dos niveles del semáforo: rojo ≥ 1,25 × nadir; ámbar de 1,10 a 1,24 × nadir
FACTOR_AMBAR_MSWAT = 1.10


def ind25_nivel(d, pid):
    s_ = visitas_de(d, pid)[["EVO01", "EFI03"]].dropna()
    if len(s_) < 2:
        return None, None, None, None
    nadir = s_["EFI03"].iloc[:-1].min()
    actual = s_["EFI03"].iloc[-1]
    if nadir == 0:
        return None, None, actual, nadir
    r = actual / nadir
    color = "rojo" if r >= FACTOR_EMPEORAMIENTO_MSWAT else ("ambar" if r >= FACTOR_AMBAR_MSWAT else None)
    return color, round(r, 2), actual, nadir


# --- IND26. Duración del tratamiento (TRA08 = fin o corte − inicio, descontando pausas)
def ind26(d, pid):
    p = d["pacientes"].set_index("DEM01").loc[pid]
    fin = min(p["TRA06"], FECHA_CORTE) if pd.notna(p["TRA06"]) else FECHA_CORTE
    return (fin - p["TRA05"]).days - len(dias_pausa(d, pid, p["TRA05"], fin))


# --- IND28. Satisfacción con el tratamiento (última SAT01 y motivos SAT02)
def ind28(d, pid):
    c = d["cuestionarios"]
    c = c[(c["DEM01"] == pid) & c["SAT01"].notna()]
    return (c.iloc[-1]["SAT01"], c.iloc[-1]["SAT02"], c.iloc[-1]["fecha"]) if not c.empty else (None, None, None)


# --- IND29. Alerta de cambio de estadio o progresión (EVO02 = Sí o DIA16 superior al anterior)
ORDEN_ESTADIO = ["IA", "IB", "IIA", "IIB", "IIIA", "IIIB", "IVA1", "IVA2", "IVB"]


def ind29(d, pid):
    v = visitas_de(d, pid)
    if len(v) < 2:
        return False
    ult, ant = v.iloc[-1], v.iloc[-2]
    sube = ORDEN_ESTADIO.index(ult["DIA16"]) > ORDEN_ESTADIO.index(ant["DIA16"])
    return bool(ult["EVO02"] == "Sí" or sube)


# --- IND32. Consumo de MIFUGEL (tubos por paciente y mes)
def ind32_paciente(d, pid):
    p = d["pacientes"].set_index("DEM01").loc[pid]
    dsp = d["dispensaciones"][d["dispensaciones"]["DEM01"] == pid]
    if dsp.empty:
        return None
    meses = max(1, ((min(p["TRA06"], FECHA_CORTE) if pd.notna(p["TRA06"]) else FECHA_CORTE) - p["TRA05"]).days / 30.44)
    return round(dsp["ADH02"].sum() / meses, 2)


# --- Tabla resumen por paciente (vista general del dermatólogo; incluye IND30)
# Los nombres de columna son los que ve el usuario (sin códigos). Las columnas que
# empiezan por "_" son internas: se usan para ordenar y filtrar, no se muestran.
NIVEL_RIESGO = {"Bajo": 0, "Intermedio": 1, "Alto": 2}           # IND12 (ficticio)
ICONO_RIESGO = {"Bajo": "●", "Intermedio": "●", "Alto": "●"}
COLOR_RIESGO = {"Bajo": "verde", "Intermedio": "ambar", "Alto": "rojo"}


def nivel_abandono(prob):
    """IND13 (ficticio) pasado a semáforo con los mismos cortes que ya usaba la ficha: <25 %, 25-50 %, >=50 %."""
    return "Alto" if prob >= .5 else ("Intermedio" if prob >= .25 else "Bajo")


# --- Motor de alertas: un único semáforo (rojo, ámbar, verde) con los umbrales acordados (hoja «Indicadores»)
# IND25 mSWAT respecto al nadir · IND29 progresión · IND09 seguridad · IND06 prurito · IND08 adherencia ·
# IND10 fotos sin revisar · IND11 cuestionarios y visitas pendientes. Cada alerta lleva motivo, fecha,
# responsable y estado. El estado es siempre «Pendiente»: marcarla como revisada necesita una variable
# que el Diccionario no tiene (documento de puntos pendientes).
UMBRAL_ADHERENCIA_ROJO = 50          # IND08: rojo por debajo del 50 % en las últimas 4 semanas
PRURITO_SUBIDA, PRURITO_ALTO = 3, 7  # IND06: ámbar si sube 3 puntos o más o llega a 7
DIAS_CUESTIONARIO = 14               # IND11: ámbar si un cuestionario lleva más de 14 días sin responder
TIPOS_ALERTA = [
    # (código, nombre visible, icono)
    ("IND25", "Empeoramiento del mSWAT", "trending_up"),
    ("IND29", "Progresión o cambio de estadio", "warning"),
    ("IND09", "Seguridad: reacción adversa", "healing"),
    ("IND06", "Prurito en aumento", "sentiment_stressed"),
    ("IND08", "Adherencia baja", "medication"),
    ("IND10", "Fotos sin revisar", "photo_camera"),
    ("IND11", "Cuestionario o visita pendiente", "schedule"),
]
NOMBRE_ALERTA = {k: n for k, n, _ in TIPOS_ALERTA}
UMBRALES_TEXTO = [
    ("Empeoramiento del mSWAT", "≥ 1,25 × nadir", "1,10 a 1,24 × nadir"),
    ("Seguridad (CTCAE)", "grado 3 o 4, o aviso de úlcera o ampolla", "grado 2"),
    ("Progresión o cambio de estadio", "progresión registrada o estadio superior", "—"),
    ("Adherencia (últimas 4 semanas, solo MIFUGEL)", "< 50 % de días con aplicación", "50 a 79 %"),
    ("Prurito (0 a 10)", "—", "sube 3 puntos o más o llega a 7"),
    ("Fotos del paciente", "—", "más de 2 días laborables sin revisar"),
    ("Cuestionarios y visitas", "—", "cuestionario > 14 días sin responder o visita fuera de plazo"),
]
_CACHE_ALERTAS = {}


def cuestionario_retraso(d, pid):
    """Días de retraso del cuestionario periódico: trimestral el primer año y semestral después (Calendario)."""
    p = d["pacientes"].set_index("DEM01").loc[pid]
    c = d["cuestionarios"][d["cuestionarios"]["DEM01"] == pid]["fecha"]
    ultimo = c.max() if len(c) else p["DEM07"]
    intervalo = 91 if (ultimo - p["DEM07"]).days < 365 else 182
    retraso = (FECHA_CORTE - (ultimo + pd.Timedelta(days=intervalo))).days
    return retraso if retraso > DIAS_CUESTIONARIO else None


def alertas_paciente(d, pid):
    """Lista de alertas activas de un paciente: dict con Tipo, Semáforo, Motivo, Fecha, Responsable y Estado."""
    v = visitas_de(d, pid)
    ult = v["EVO01"].max()
    al = []

    def add(cod, color, motivo, fecha_, responsable="Dermatólogo"):
        al.append({"Código": cod, "Tipo": NOMBRE_ALERTA[cod], "Semáforo": color, "Motivo": motivo,
                   "Fecha": fecha_, "Responsable": responsable, "Estado": "Pendiente"})

    color, r, actual, nadir = ind25_nivel(d, pid)
    if color:
        add("IND25", color, f"mSWAT {fmt(actual)} = {fmt(r, 2)} veces su mejor valor previo ({fmt(nadir)})", ult)
    if ind29(d, pid):
        a, b = v.iloc[-2]["DIA16"], v.iloc[-1]["DIA16"]
        add("IND29", "rojo", f"Estadio de {a} a {b}" if a != b else "Progresión registrada en la última visita", ult)
    ra, grado, c9 = ind09(d, pid)
    if c9 in ("rojo", "ambar"):
        ulc = (ind10(d, pid)["SEG01"] == "Ampollas o llagas").any()
        add("IND09", c9, "Aviso del paciente: ampollas o llagas" if ulc and grado < 3 else f"Reacción adversa de grado {grado}",
            ult)
    b6, s6 = ind06(d, pid)
    if len(s6):
        ultv = s6["valor"].iloc[-1]
        sube = len(s6) > 1 and ultv - s6["valor"].iloc[-2] >= PRURITO_SUBIDA
        if sube or ultv >= PRURITO_ALTO:
            add("IND06", "ambar", f"Prurito {fmt(ultv, 0)}/10" + (" (sube 3 puntos o más)" if sube else ""), s6["fecha"].iloc[-1])
    adh = ind08_4sem(d, pid)
    if adh is not None and adh < UMBRAL_ADHERENCIA_BAJA:
        add("IND08", "rojo" if adh < UMBRAL_ADHERENCIA_ROJO else "ambar",
            f"{fmt(adh, 0, ' %')} de días con aplicación en las últimas 4 semanas", FECHA_CORTE)
    av = ind10(d, pid)
    fotos = av[av["SEG02"].notna()]
    if len(fotos):
        mas_antigua = fotos["fecha"].min()
        if dias_laborables(mas_antigua, FECHA_CORTE) > PLAZO_REVISION_FOTOS:
            add("IND10", "ambar", f"{len(fotos)} foto(s) sin revisar; la más antigua, {dias_laborables(mas_antigua, FECHA_CORTE)} días laborables",
                mas_antigua, "Enfermería")
    retraso = cuestionario_retraso(d, pid)
    vacios, dias, fuera, limite = ind11(d, pid)
    motivos = []
    if retraso:
        motivos.append(f"cuestionario sin responder desde hace {retraso} días")
    if fuera:
        motivos.append(f"{dias} días sin visita (plazo {limite})")
    if motivos:
        add("IND11", "ambar", "; ".join(motivos).capitalize(), FECHA_CORTE, "Dermatólogo y paciente")
    return al


def todas_las_alertas(d):
    clave = d.get("_clave", "todos")
    if clave not in _CACHE_ALERTAS:
        filas = []
        for pid in d["pacientes"]["DEM01"]:
            for a in alertas_paciente(d, pid):
                filas.append({"Paciente": pid, **a})
        t = pd.DataFrame(filas, columns=["Paciente", "Código", "Tipo", "Semáforo", "Motivo", "Fecha", "Responsable", "Estado"])
        t["_orden"] = t["Semáforo"].map({"rojo": 0, "ambar": 1})
        _CACHE_ALERTAS[clave] = t.sort_values(["_orden", "Fecha"], ascending=[True, False]).reset_index(drop=True)
    return _CACHE_ALERTAS[clave]


TEXTO_SEMAFORO = {"rojo": "● Rojo", "ambar": "● Amarillo", "verde": "● Verde"}


def tratamiento_texto(p, trat):
    """Tratamiento vigente o, si tiene fecha de fin, «último tratamiento» con su fecha (revisión, ficha)."""
    if pd.isna(p["TRA06"]) or p["TRA06"] > FECHA_CORTE:
        return trat
    return f"Último: {trat.split(' · ')[0]} (fin {fecha(p['TRA06'])})"


def tabla_pacientes(d):
    return _tabla_pacientes(d, d.get("_clave", "todos"))


@st.cache_data
def _tabla_pacientes(_d, clave):
    al = todas_las_alertas(_d)
    filas = []
    for pid in _d["pacientes"]["DEM01"]:
        estadio, trat = ind01(_d, pid)
        p = _d["pacientes"].set_index("DEM01").loc[pid]
        a = al[al["Paciente"] == pid]
        color = "rojo" if (a["Semáforo"] == "rojo").any() else ("ambar" if len(a) else "verde")
        r12, r13 = ind12_13(_d, pid)
        _, grado, c9 = ind09(_d, pid)
        v = visitas_de(_d, pid)
        filas.append({
            "Paciente": pid, "Centro": p["DEM02"], "Estadio": estadio,
            "Tratamiento actual": tratamiento_texto(p, trat), "Tratamiento activo": pd.isna(p["TRA06"]),
            "Semáforo": TEXTO_SEMAFORO[color], "Alertas": " · ".join(a["Tipo"]) if len(a) else "",
            "Última visita": v["EVO01"].max(), "Días desde la última visita": (FECHA_CORTE - v["EVO01"].max()).days,
            "% días con aplicación (4 semanas)": ind08_4sem(_d, pid),
            "Seguridad": f"● grado {grado}",
            "Riesgo de progresión": f"● {r12}",
            "Riesgo de abandono": f"● {nivel_abandono(r13)} ({r13 * 100:.0f} %)",
            "n_alertas": len(a), "_color": color, "_orden": {"rojo": 0, "ambar": 1, "verde": 2}[color],
            "_riesgo_prog": NIVEL_RIESGO[r12], "_riesgo_aband": r13,
        })
    return pd.DataFrame(filas).sort_values(["_orden", "n_alertas", "_riesgo_prog", "_riesgo_aband"],
                                           ascending=[True, False, False, False]).reset_index(drop=True)


def suprimir(tabla, col_n="n"):
    """Oculta los grupos con menos de MIN_PACIENTES_AGREGADO pacientes."""
    return tabla[tabla[col_n] >= MIN_PACIENTES_AGREGADO], int((tabla[col_n] < MIN_PACIENTES_AGREGADO).sum())


def grupo_estadio(est):
    return "IA a IIA (precoz)" if ORDEN_ESTADIO.index(est) <= 2 else "IIB o superior (avanzado)"


def pacientes_filtrados(d, paises):
    p = d["pacientes"].copy()
    p["grupo_estadio"] = p["DIA16"].map(grupo_estadio)
    return p[p["DEM03"].isin(paises)]


# IND14. Tiempo hasta el diagnóstico (meses; mediana)
def ind14(p):
    meses = (p["DIA02"] - p["DIA03"]).dt.days / 30.44
    return meses.median(), meses.notna().sum()


# IND34. Tiempo desde la sospecha hasta el diagnóstico (días) = DIA02 − DEM07, en los pacientes que
# entran con sospecha; mediana por centro.
# DEDUCCIÓN (no está en el Diccionario): DIA01 solo guarda el estado actual, así que «entró con
# sospecha» se identifica por una fecha de diagnóstico posterior a la inclusión (DIA02 > DEM07).
def ind34(p):
    s = p[p["DIA02"] > p["DEM07"]].copy()
    s["dias"] = (s["DIA02"] - s["DEM07"]).dt.days
    g = s.groupby(["DEM02", "DEM03"])["dias"].agg(n="size", mediana="median").reset_index()
    return g, s["dias"]


# IND35. Pacientes en sospecha: lista con la puntuación del algoritmo (DIA18) y los días desde la inclusión
def ind35(d, centros=None):
    s = d["sospecha"]
    if centros is not None:
        s = s[s["DEM02"].isin(centros)]
    t = pd.DataFrame({"Paciente": s["DEM01"], "Centro": s["DEM02"], "Fecha de inclusión": s["DEM07"],
                      "Días desde la inclusión": (FECHA_CORTE - s["DEM07"]).dt.days,
                      "Algoritmo (0 a 6)": s["DIA18"]})
    return t.sort_values("Días desde la inclusión", ascending=False).reset_index(drop=True)


# IND15. Tasa de respuesta = con respuesta / evaluables × 100, por estadio y tratamiento
# Evaluable = al menos una EFI05 registrada. Con respuesta = alguna EFI05 en CATEGORIAS_RESPUESTA.
def ind15(d, p):
    v = d["visitas"][d["visitas"]["DEM01"].isin(p["DEM01"])]
    eval_ = v.groupby("DEM01")["EFI05"].apply(lambda s: s.notna().any())
    resp = v.groupby("DEM01")["EFI05"].apply(lambda s: s.isin(CATEGORIAS_RESPUESTA).any())
    t = p.set_index("DEM01").join(pd.DataFrame({"evaluable": eval_, "respuesta": resp}))
    t = t[t["evaluable"] == True]
    if t.empty:   # sin evaluables (p. ej., un grupo vacío en la comparación de Acceso)
        return pd.DataFrame({"grupo_estadio": [], "TRA02": [], "n": pd.Series(dtype=int),
                             "con_respuesta": pd.Series(dtype=int), "tasa": pd.Series(dtype=float)})
    g = t.groupby(["grupo_estadio", "TRA02"]).agg(n=("respuesta", "size"), con_respuesta=("respuesta", "sum")).reset_index()
    g["tasa"] = (g["con_respuesta"] / g["n"] * 100).round(1)
    return g


# IND16. Cambio medio y mediano de mSWAT y de Skindex-29 (último valor − basal)
def ind16(d, p):
    filas = []
    for pid in p["DEM01"]:
        _, s = cambios_escala(d, pid, "EFI03")
        _, q = ind07(d, pid, "skindex_global")
        filas.append({"DEM01": pid, "mSWAT": s["absoluto"].iloc[-1] if len(s) > 1 else pd.NA,
                      "Skindex-29": q["absoluto"].iloc[-1] if len(q) > 1 else pd.NA})
    t = pd.DataFrame(filas).set_index("DEM01").join(p.set_index("DEM01")["grupo_estadio"])
    out = []
    for esc in ["mSWAT", "Skindex-29"]:
        for g, sub in t.groupby("grupo_estadio"):
            x = pd.to_numeric(sub[esc], errors="coerce").dropna()
            out.append({"escala": esc, "grupo_estadio": g, "n": len(x), "media": x.mean(), "mediana": x.median()})
    return pd.DataFrame(out)


# IND17. Seguridad agregada: % de pacientes con reacciones; por tipo; interrupciones
def ind17(d, p):
    v = d["visitas"][d["visitas"]["DEM01"].isin(p["DEM01"])]
    ra = v[v["SEG03"].notna() & (v["SEG03"] != "Ninguna")]
    n = len(p)
    pct_con = ra["DEM01"].nunique() / n * 100 if n else 0
    por_tipo = ra.groupby("SEG03")["DEM01"].nunique().reset_index(name="n")
    por_tipo["%"] = (por_tipo["n"] / n * 100).round(1)
    interr = v[v["SEG05"].isin(["Suspensión temporal", "Suspensión definitiva"])]["DEM01"].nunique()
    return pct_con, por_tipo, interr / n * 100 if n else 0, n


# Kaplan-Meier calculado a mano (sin librerías extra)
def kaplan_meier(tiempos, eventos):
    t = pd.DataFrame({"t": tiempos, "e": eventos}).dropna().sort_values("t")
    s, puntos, en_riesgo = 1.0, [(0, 1.0)], len(t)
    for tiempo, grupo in t.groupby("t"):
        ev = int(grupo["e"].sum())
        if ev:
            s *= (1 - ev / en_riesgo)
        puntos.append((tiempo, s))
        en_riesgo -= len(grupo)
    return pd.DataFrame(puntos, columns=["t", "s"])


def mediana_km(km):
    bajo = km[km["s"] <= 0.5]
    return bajo["t"].iloc[0] if not bajo.empty else None


# IND18. Persistencia (Kaplan-Meier hasta la suspensión) y motivos de suspensión
def ind18(p):
    fin = p["TRA06"].fillna(FECHA_CORTE)
    meses = (fin - p["TRA05"]).dt.days / 30.44
    evento = p["TRA06"].notna().astype(int)   # censurado si TRA06 está vacío
    motivos = p[p["TRA06"].notna()]["TRA07"].value_counts().reset_index()
    motivos.columns = ["motivo", "n"]
    return kaplan_meier(meses, evento), motivos


# IND27. Tiempo hasta la respuesta (Kaplan-Meier de EFI06 − TRA05, en semanas)
def ind27(d, p):
    v = d["visitas"]
    filas = []
    for _, f in p.iterrows():
        r = v[(v["DEM01"] == f["DEM01"]) & v["EFI05"].isin(CATEGORIAS_RESPUESTA)]
        if not r.empty:
            filas.append(((r["EFI06"].min() - f["TRA05"]).days / 7, 1))
        else:
            fin = f["TRA06"] if pd.notna(f["TRA06"]) else FECHA_CORTE
            filas.append(((fin - f["TRA05"]).days / 7, 0))
    t = pd.DataFrame(filas, columns=["t", "e"])
    return kaplan_meier(t["t"], t["e"]), len(t)


# IND19. Uso en combinación y por estadio (% de pacientes con MIFUGEL)
def ind19(p):
    m = p[p["TRA02"] == "MIFUGEL"]
    g = m.groupby(["grupo_estadio", "TRA03"]).size().reset_index(name="n")
    g["%"] = (g["n"] / g.groupby("grupo_estadio")["n"].transform("sum") * 100).round(1)
    return g, len(m)


# IND21. Coste sanitario directo por paciente y año (cantidad × coste unitario FICTICIO)
def ind21(d, p):
    par = d["parametros"]
    filas = []
    for _, f in p.iterrows():
        pid = f["DEM01"]
        r = d["recursos"][d["recursos"]["DEM01"] == pid]
        v = visitas_de(d, pid)
        dsp = d["dispensaciones"][d["dispensaciones"]["DEM01"] == pid]
        coste = (r["CAS01"].sum() * par["coste_consulta"] + r["CAS02"].sum() * par["coste_prueba"]
                 + r["CAS03_urgencias"].sum() * par["coste_urgencia"] + r["CAS03_dias"].sum() * par["coste_dia_ingreso"]
                 + v["TRA09"].sum() * par["coste_sesion_fototerapia"] + dsp["ADH02"].sum() * par["coste_tubo_mifugel"])
        anios = (FECHA_CORTE - f["DEM07"]).days / 365.25
        filas.append({"DEM01": pid, "grupo_estadio": f["grupo_estadio"], "TRA02": f["TRA02"],
                      "coste_anual": coste / anios if anios > 0 else pd.NA})
    t = pd.DataFrame(filas)
    g = t.groupby("grupo_estadio").agg(n=("coste_anual", "size"), media=("coste_anual", "mean"),
                                        mediana=("coste_anual", "median")).reset_index()
    return g


# IND22. Carga del paciente por paciente y año (cinco resultados separados + acompañante)
# Anualización: suma de lo declarado × 12 / meses cubiertos (cada cuestionario cubre 3 meses)
def ind22(d, p):
    c = d["cuestionarios"]
    c = c[c["DEM01"].isin(p["DEM01"]) & c["CAS04"].notna()].copy()
    c["horas_desplazamiento"] = c["CAS04"] * c["CAS05"] / 60
    g = c.groupby("DEM01").agg(n_cuest=("CAS04", "size"), desplazamientos=("CAS04", "sum"),
                               horas_desplazamiento=("horas_desplazamiento", "sum"), gastos=("CAS07", "sum"),
                               dias_baja=("CLA02", "sum"), horas_trabajo=("CLA03", "sum"),
                               acomp=("CAS06", lambda s: s.isin(["A veces", "Siempre"]).mean() * 100))
    factor = 12 / (g["n_cuest"] * 3)
    for col in ["desplazamientos", "horas_desplazamiento", "gastos", "dias_baja", "horas_trabajo"]:
        g[col] = g[col] * factor
    return g.join(p.set_index("DEM01")[["TRA02", "DEM03"]])


# IND23. Utilidad EQ-5D-5L (tarifa FICTICIA): media basal y última por grupo
def ind23(d, p):
    c = calidad_vida(d)
    c = c[c["DEM01"].isin(p["DEM01"])]
    basal = c.groupby("DEM01").first()["eq5d_utilidad"]
    ultima = c.groupby("DEM01").last()["eq5d_utilidad"]
    media_seg = c.groupby("DEM01")["eq5d_utilidad"].mean()
    t = pd.DataFrame({"basal": basal, "ultima": ultima, "avac_por_anio": media_seg}).join(p.set_index("DEM01")["DEM03"])
    return t


# IND24. Calidad de los datos por centro
def ind24(d, p):
    filas = []
    for centro, sub in p.groupby("DEM02"):
        v = d["visitas"][d["visitas"]["DEM01"].isin(sub["DEM01"])]
        esperados = len(sub) * len(OBLIG_BASAL) + len(v) * len(OBLIG_VISITA)
        vacios = sub[OBLIG_BASAL].isna().sum().sum() + v[OBLIG_VISITA].isna().sum().sum()
        # Seguimientos de la app: cuestionarios trimestrales el primer año y semestrales después
        previstos, recibidos = 0, 0
        for _, f in sub.iterrows():
            meses = (FECHA_CORTE - f["DEM07"]).days / 30.44
            previstos += 1 + min(4, int(meses // 3)) + max(0, int((meses - 12) // 6))
            recibidos += (d["cuestionarios"]["DEM01"] == f["DEM01"]).sum()
        filas.append({"Centro": centro, "País": sub["DEM03"].iloc[0], "n": len(sub),
                      "Campos obligatorios completados (%)": round((1 - vacios / esperados) * 100, 1),
                      "Seguimientos completados (%)": round(min(recibidos / previstos, 1) * 100, 1)})
    return pd.DataFrame(filas)


# =============================================================================
# 3. VISUALIZACIÓN: estilo (CSS) y piezas reutilizables
# =============================================================================
# El aspecto imita los bocetos de Canva: fondo azul muy claro, tarjetas blancas
# redondeadas, tarjetas KPI de colores suaves y menú lateral con el logo.
# Para cambiar colores, toca los COLOR_... del principio del archivo.

TEMA = {
    "fondo": COLOR_FONDO, "tarjeta": COLOR_TARJETAS, "cajas": COLOR_CAJAS, "lateral": COLOR_LATERAL,
    "borde": COLOR_BORDE, "texto": COLOR_TEXTO, "texto_suave": COLOR_TEXTO_SUAVE, "flecha": COLOR_FLECHA,
    "primario": COLOR_PRIMARIO, "primario_claro": COLOR_PRIMARIO_CLARO,
    # Tonos de las tarjetas KPI y etiquetas de estado: (fondo suave, color del texto)
    "azul": ("#eef5ff", "#1d5fbf"), "verde": ("#eaf7ef", "#0f7a3d"), "naranja": ("#fff4e5", "#a85a00"),
    "rojo": ("#fdeced", "#b42332"), "morado": ("#f4effe", "#6229c9"),
    "amarillo": ("#fef9c3", "#854d0e"),
}

CSS = f"""
<style>
.stApp {{ background: {TEMA['fondo']}; }}
.block-container {{ padding-top: 3.2rem; max-width: 1400px; }}
header[data-testid="stHeader"] {{ background: transparent; }}
span[data-baseweb="tag"] {{ background-color: {TEMA['primario']} !important; }}
section[data-testid="stSidebar"] label[data-testid="stRadioOption"] > div > div:first-child {{ display: none !important; }}
h1, h2, h3, h4, p, span, div, label {{ color: {TEMA['texto']}; }}
section[data-testid="stSidebar"] {{ background: {TEMA['lateral']}; border-right: 1px solid {TEMA['borde']}; }}
/* Menú lateral: los radio buttons se ven como opciones de menú */
section[data-testid="stSidebar"] div[role="radiogroup"] label {{
    padding: .55rem .8rem; border-radius: 10px; margin-bottom: .15rem; width: 100%; }}
section[data-testid="stSidebar"] div[role="radiogroup"] label[data-selected="true"] {{
    background: {TEMA['primario_claro']}; font-weight: 600; }}
section[data-testid="stSidebar"] div[role="radiogroup"] label > div:first-child {{ display: none; }}
/* Tarjetas: contenedores con borde */
div[data-testid="stVerticalBlockBorderWrapper"]:has(> div > div[data-testid="stVerticalBlock"]) {{
    background: {TEMA['tarjeta']}; border: 1px solid {TEMA['borde']} !important; border-radius: 16px;
    box-shadow: none; }}
.logo {{ display:flex; align-items:center; gap:.6rem; font-weight:800; font-size:1.45rem; color:{TEMA['texto']}; }}
.logo-circulo {{ width:34px; height:34px; border-radius:50%;
    background: conic-gradient(#16a34a, #2f7be5, #16a34a); position:relative; }}
.logo-circulo::after {{ content:""; position:absolute; inset:9px; background:{TEMA['lateral']}; border-radius:50%; }}
.saludo h1 {{ font-size:1.9rem; margin:0; padding:0; }}
.saludo p {{ color:{TEMA['texto_suave']}; margin:.1rem 0 .8rem 0; }}
.kpi {{ border-radius:16px; padding:1rem 1.1rem; display:flex; gap:.9rem; align-items:center; min-height:112px;
    border:1px solid rgba(0,0,0,.04); }}
.ms {{ font-family: 'Material Symbols Rounded'; font-weight: normal; font-style: normal; line-height: 1;
    display: inline-block; vertical-align: middle; letter-spacing: normal; text-transform: none; white-space: nowrap;
    font-feature-settings: 'liga'; -webkit-font-smoothing: antialiased; color: {COLOR_ICONO}; }}
.kpi-icono {{ width:54px; height:54px; border-radius:50%; display:flex; align-items:center; justify-content:center;
    font-size:1.6rem; background:rgba(255,255,255,.7); flex-shrink:0; }}
.kpi-titulo {{ font-size:.92rem; font-weight:600; }}
.kpi-valor {{ font-size:1.9rem; font-weight:800; line-height:1.15; }}
.kpi-sub {{ font-size:.8rem; color:{TEMA['texto_suave']}; }}
.titulo-tarjeta {{ font-size:1.08rem; font-weight:700; margin-bottom:.4rem; }}
.meta-ind {{ font-size:.78rem; color:{TEMA['texto_suave']}; margin:-.2rem 0 .6rem 0; line-height:1.6; }}
.finalidad {{ font-size:.95rem; color:{TEMA['texto_suave']}; border-left:3px solid {COLOR_ICONO}; padding:.2rem 0 .2rem .8rem;
    margin:.3rem 0 .8rem 0; }}
.badge {{ display:inline-block; padding:.18rem .7rem; border-radius:999px; font-size:.8rem; font-weight:600; }}
.tabla-pac {{ width:100%; border-collapse:collapse; font-size:.9rem; }}
.tabla-scroll {{ width:100%; overflow-x:auto; }}
.tabla-pac td, .tabla-pac th {{ white-space:nowrap; }}
.tabla-pac th {{ text-align:left; color:{TEMA['texto_suave']}; font-weight:500; padding:.45rem .4rem;
    border-bottom:1px solid {TEMA['borde']}; }}
.tabla-pac td {{ padding:.5rem .4rem; border-bottom:1px solid #f0f4fa; }}
.avatar {{ display:inline-flex; width:32px; height:32px; border-radius:50%; background:{TEMA['primario_claro']};
    color:{TEMA['primario']}; font-size:.72rem; font-weight:700; align-items:center; justify-content:center; margin-right:.5rem; }}
.alerta-fila {{ display:flex; gap:.7rem; padding:.55rem 0; border-bottom:1px solid #f0f4fa; }}
.alerta-fila .t {{ font-weight:600; }} .alerta-fila .s {{ font-size:.82rem; color:{TEMA['texto_suave']}; }}
.barra-fondo {{ background:#e6edf7; border-radius:999px; height:10px; width:100%; }}
.barra {{ background:{TEMA['primario']}; border-radius:999px; height:10px; }}
.dato-fila {{ display:flex; justify-content:space-between; padding:.25rem 0; font-size:.92rem; }}
.dato-fila span:first-child {{ color:{TEMA['texto_suave']}; }}
.grande {{ font-size:2.6rem; font-weight:800; line-height:1; }}
.aviso-ficticio {{ background:#fff8e6; border:1px solid #f6d58a; border-radius:12px; padding:.5rem .9rem;
    font-size:.85rem; margin-bottom:.9rem; }}
.usuario-lat {{ display:flex; align-items:center; gap:.6rem; padding:.6rem; border-top:1px solid {TEMA['borde']}; margin-top:1rem; }}
.stButton > button[kind="primary"] {{ background:{TEMA['primario']}; border-radius:10px; border:none; }}
.stButton > button[kind="primary"] p {{ color:#ffffff; font-weight:600; }}

/* ---------------------------------------------------------------------------
   CAJAS DEL COLOR DEL FONDO, TEXTO OSCURO, BORDES Y FLECHA DEL PANEL
   Los selectores con data-testid o data-baseweb son internos de Streamlit
   (probados con la versión 1.67). AVISO: pueden cambiar al actualizar
   Streamlit; si algo deja de verse bien, revisa estas reglas primero.
   --------------------------------------------------------------------------- */
/* Etiquetas de los campos (Usuario, Contraseña, País...) */
[data-testid="stWidgetLabel"] p, [data-testid="stWidgetLabel"] label {{ color: {TEMA['texto']} !important; font-weight: 600; }}
/* Campos de texto y contraseña (login, buscador). Depende de versión: data-baseweb="input" */
div[data-baseweb="input"], div[data-baseweb="base-input"] {{
    background: {TEMA['cajas']} !important; border-color: {TEMA['borde']} !important; }}
div[data-baseweb="input"] {{ border: 1px solid {TEMA['borde']} !important; border-radius: 10px; }}
div[data-baseweb="input"] input {{ background: {TEMA['cajas']} !important; color: {TEMA['texto']} !important;
    -webkit-text-fill-color: {TEMA['texto']} !important; }}
div[data-baseweb="input"] input::placeholder {{ color: {TEMA['texto_suave']} !important;
    -webkit-text-fill-color: {TEMA['texto_suave']} !important; opacity: 1; }}
/* Botón del ojo de la contraseña */
div[data-baseweb="input"] button {{ background: {TEMA['cajas']} !important; }}
div[data-baseweb="input"] button svg {{ fill: {TEMA['texto_suave']} !important; }}
/* Selectores: selectbox (perfil, paciente) y multiselect (país). Depende de versión: data-baseweb="select" */
div[data-baseweb="select"] > div {{ background: {TEMA['cajas']} !important; border: 1px solid {TEMA['borde']} !important;
    border-radius: 10px; color: {TEMA['texto']} !important; }}
div[data-baseweb="select"] input::placeholder {{ color: {TEMA['texto_suave']} !important; opacity: 1; }}
div[data-baseweb="select"] svg {{ fill: {TEMA['texto']} !important; color: {TEMA['texto']} !important; }}
/* Etiquetas del país elegido (España, Portugal): fondo azul y texto blanco */
span[data-baseweb="tag"] span, span[data-baseweb="tag"] {{ color: #ffffff !important; }}
span[data-baseweb="tag"] svg {{ fill: #ffffff !important; }}
/* Lista que se despliega al abrir un selector. Depende de versión: data-baseweb="popover" / "menu" */
div[data-baseweb="popover"] ul, div[data-baseweb="popover"] li, div[data-baseweb="menu"] {{
    background: {TEMA['cajas']} !important; color: {TEMA['texto']} !important; }}
div[data-baseweb="popover"] li:hover, div[data-baseweb="popover"] li[aria-selected="true"] {{
    background: {TEMA['primario_claro']} !important; }}
/* Ventana del botón ⓘ (definición del indicador). Depende de versión: stPopoverBody */
div[data-testid="stPopoverBody"] {{ background: {TEMA['cajas']} !important; border: 1px solid {TEMA['borde']} !important; }}
/* Botón ⓘ y botones secundarios (Cerrar sesión) */
div[data-testid="stPopover"] button, .stButton > button[kind="secondary"] {{
    background: {TEMA['cajas']} !important; border: 1px solid {TEMA['borde']} !important; color: {TEMA['texto']} !important; }}
.stButton > button[kind="secondary"] p, div[data-testid="stPopover"] button p {{ color: {TEMA['texto']} !important; }}
/* Botón ⓘ: se oculta la flechita para que el símbolo ⓘ no se corte en tarjetas estrechas (depende de versión) */
[data-testid="stPopoverButton"] [data-testid="stIconMaterial"] {{ display: none; }}
[data-testid="stPopoverButton"] {{ min-width: 2.6rem; padding-left: .3rem; padding-right: .3rem; }}
[data-testid="stPopoverButton"] div, [data-testid="stPopoverButton"] p {{ overflow: visible !important; text-overflow: clip !important; }}
/* Recuadros de aviso: st.info, st.warning... Depende de versión: stAlertContainer */
div[data-testid="stAlertContainer"] {{ background: {TEMA['cajas']} !important; border: 1px solid {TEMA['borde']} !important;
    border-radius: 12px; }}
div[data-testid="stAlertContainer"] p, div[data-testid="stAlertContainer"] div {{ color: {TEMA['texto']} !important; }}
/* Pestañas: texto oscuro y subrayado azul en la elegida */
div[data-testid="stTabs"] button[role="tab"] p {{ color: {TEMA['texto_suave']} !important; }}
div[data-testid="stTabs"] button[role="tab"][aria-selected="true"] p {{ color: {TEMA['texto']} !important; font-weight: 700; }}
/* Textos pequeños bajo los gráficos (st.caption) */
div[data-testid="stCaptionContainer"], div[data-testid="stCaptionContainer"] p {{ color: {TEMA['texto_suave']} !important; }}
/* Tablas (st.dataframe): borde fino */
div[data-testid="stDataFrame"] {{ border: 1px solid {TEMA['borde']}; border-radius: 10px; }}
/* Flecha del panel lateral. Depende de versión:
   stSidebarCollapseButton = flecha con el panel abierto,
   stExpandSidebarButton  = flecha con el panel cerrado (arriba a la izquierda) */
[data-testid="stSidebarCollapseButton"], [data-testid="stSidebarCollapseButton"] button {{
    visibility: visible !important; display: flex !important; opacity: 1 !important; }}
[data-testid="stSidebarCollapseButton"] button, [data-testid="stExpandSidebarButton"] {{
    background: {TEMA['cajas']} !important; border: 1px solid {TEMA['borde']} !important; border-radius: 8px; }}
[data-testid="stSidebarCollapseButton"] svg, [data-testid="stExpandSidebarButton"] svg,
[data-testid="stSidebarCollapseButton"] span, [data-testid="stExpandSidebarButton"] span {{
    color: {TEMA['flecha']} !important; fill: {TEMA['flecha']} !important; }}
/* M1. PANTALLA COMPLETA. Al ampliar una tabla o gráfico, el botón para salir
   («Close fullscreen») queda arriba a la derecha, DEBAJO de la barra superior de
   Streamlit (la del menú ⋮), que lo tapa y no deja pulsarlo. Solución: mientras
   haya algo ampliado, se oculta esa barra. También se puede salir con la tecla Esc.
   AVISO: depende de la versión de Streamlit (probado en 1.67): usa el texto en
   inglés del botón (aria-label) y el selector :has() del navegador. */
body:has(button[aria-label="Close fullscreen"]) header[data-testid="stHeader"] {{ display: none !important; }}
/* ---------------------------------------------------------------------------
   AJUSTE AL TAMAÑO DE LA VENTANA. Al estrechar la ventana, las columnas que ya no
   caben bajan a la fila siguiente en vez de aplastarse o montarse unas sobre otras.
   Se mantienen las proporciones de st.columns mientras haya sitio.
   Depende de versión (probado en 1.5x): stHorizontalBlock, stColumn.
   --------------------------------------------------------------------------- */
div[data-testid="stHorizontalBlock"] {{ flex-wrap: wrap !important; row-gap: 1rem !important; }}
div[data-testid="stHorizontalBlock"] > div[data-testid="stColumn"] {{ min-width: min(240px, 100%) !important; }}
div[data-testid="stColumn"], div[data-testid="stVerticalBlock"] {{ min-width: 0; }}
.kpi > div:last-child {{ min-width: 0; overflow-wrap: anywhere; }}
.kpi-valor {{ font-size: clamp(1.3rem, 1.2rem + .8vw, 1.9rem); }}
.alerta-fila > div {{ min-width: 0; overflow-wrap: anywhere; }}
.tipo-alerta {{ overflow-wrap: anywhere; }}
.js-plotly-plot, .plot-container {{ max-width: 100%; }}
@media (max-width: 1200px) {{
  .block-container {{ padding-left: 1.5rem; padding-right: 1.5rem; }}
  .kpi {{ padding: .8rem; gap: .6rem; min-height: 96px; }}
  .kpi-icono {{ width: 40px; height: 40px; }}
  .grande {{ font-size: 2rem; }}
  .saludo h1 {{ font-size: 1.6rem; }}
}}
.foto-hueco {{ background:#e9eef5; border:1px dashed {TEMA['borde']}; border-radius:12px; height:110px; display:flex;
    flex-direction:column; align-items:center; justify-content:center; text-align:center; font-size:.8rem; color:{TEMA['texto_suave']}; }}
/* Tarjetas de la pestaña Alertas */
.tipo-alerta {{ border-radius: 14px; padding: .8rem 1rem; border-left: 6px solid; min-height: 118px; }}
.tipo-alerta .num {{ font-size: 2rem; font-weight: 800; line-height: 1.1; }}
.tipo-alerta .nom {{ font-weight: 700; font-size: .95rem; }}
</style>
"""

def icono(nombre, tam="1.35rem"):
    """Icono de Material Symbols (la fuente que ya incluye Streamlit), siempre del mismo color."""
    return f'<span class="ms" style="font-size:{tam}" aria-hidden="true">{nombre}</span>'


# Semáforo (IND09, riesgos, estados, plazos): un punto ● cuyo color sale del texto
def color_semaforo(valor):
    s = str(valor)
    if not s.startswith("●"):
        return ""
    if any(k in s for k in ("Rojo", "Alto", "Alerta", "Fuera de plazo", "grado 3", "grado 4")):
        return f"color: {COLOR_SEMAFORO['rojo']}"
    if any(k in s for k in ("Amarillo", "Ámbar", "Intermedio", "Revisión pendiente", "grado 2")):
        return f"color: {COLOR_SEMAFORO['ambar']}"
    return f"color: {COLOR_SEMAFORO['verde']}"


def punto(color):
    """Punto de color para textos (Markdown/HTML)."""
    return f"<span style='color:{COLOR_SEMAFORO.get(color, COLOR_SEMAFORO['gris'])}'>●</span>"


AVISO_HTML = ('<div class="aviso-ficticio"><b>Datos ficticios, solo ilustrativos.</b> Ningún dato corresponde a '
              'pacientes reales. Los valores marcados como <i>provisional</i> o <i>ficticio</i> deben sustituirse.</div>')


def html(texto):
    """Pinta HTML. Se quitan los saltos de línea para que Markdown no lo trate como código."""
    st.markdown(" ".join(l.strip() for l in texto.splitlines()), unsafe_allow_html=True)


def logo():
    html('<div class="logo"><div class="logo-circulo"></div>MIFUGEL</div>')


def kpi(icono, titulo, valor, sub, tono="azul"):
    fondo, color = TEMA[tono]
    html(f"""<div class="kpi" style="background:{fondo}">
        <div class="kpi-icono">{globals()['icono'](icono)}</div>
        <div><div class="kpi-titulo" style="color:{color}">{titulo}</div>
        <div class="kpi-valor" style="color:{color if tono != 'azul' else TEMA['texto']};{'font-size:1.3rem' if len(str(valor)) > 14 else ''}">{valor}</div>
        <div class="kpi-sub">{sub}</div></div></div>""")


def badge(texto, tono="verde"):
    fondo, color = TEMA[tono]
    return f'<span class="badge" style="background:{fondo};color:{color}">{texto}</span>'


# --- Escalas validadas frente a medidas propias (petición del tutor: que se vea qué está validado).
# El Diccionario no tiene una columna «validado»: la clasificación sale de la columna «Fuente o
# justificación» y de los documentos del proyecto. Si el grupo añade esa columna, leerla de ahí.
INSTRUMENTOS = {
    "Skindex-29": ("Escala validada", "verde", "Skindex-29 completo; versión portuguesa validada (Diccionario, CPE01)"),
    "EQ-5D-5L": ("Escala validada", "verde", "Utilidad con la tarifa de cada país (Diccionario, CPE02)"),
    "mSWAT": ("Herramienta estándar", "verde", "Olsen et al., 2011 (Diccionario, EFI03 y EFI05)"),
    "%BSA": ("Herramienta estándar", "verde", "Palma con dedos = 1 % (Diccionario, EFI01)"),
    "CTCAE": ("Clasificación estándar", "verde", "NCI CTCAE v5.0: clasifica la gravedad; no es una escala (Diccionario, SEG04)"),
    "Prurito": ("Escala numérica 0-10", "azul", "Formato estándar; periodo de recuerdo pendiente de fijar (Diccionario, EFI07)"),
    "Adherencia": ("Medida propia, no validada", "naranja", "Confirmación diaria en la app (ADH01), contrastada con dispensaciones (ADH02)"),
    "Satisfacción": ("Pregunta propia, no validada", "naranja", "Diccionario, SAT01 y SAT02"),
    "Costes y carga": ("Preguntas propias, no validadas", "naranja", "Método MICADOS (Diccionario, CAS01 a CAS07 y CLA02, CLA03)"),
}


def instrumento(clave):
    """Etiqueta que dice si una medida es una escala validada o una medida propia."""
    texto, tono, nota = INSTRUMENTOS[clave]
    return f'<span title="{nota}">{badge(f"{clave}: {texto}", tono)}</span>'


def etiquetas_instrumento(*claves):
    html(" ".join(instrumento(c) for c in claves))


# -----------------------------------------------------------------------------
# DEFINICIONES DE LOS INDICADORES (copiadas de la hoja «Indicadores» del Diccionario).
# Son de uso interno: NO se muestran en la app. El código (INDxx) se pasa a
# titulo_tarjeta() solo para saber a qué indicador corresponde cada tarjeta.
# -----------------------------------------------------------------------------
# IND01 · Estadio y tratamiento actual (Dermatólogo; paciente). Fórmula: Último valor registrado.
#     Variables: DIA16, TRA02. Unidad: .
# IND02 · Cambio absoluto de mSWAT (Dermatólogo). Fórmula: mSWAT actual − mSWAT basal. Variables: EFI03,
#     EVO01, DEM07. Unidad: puntos.
# IND03 · Cambio porcentual de mSWAT (Dermatólogo; paciente). Fórmula: (actual − basal) / basal × 100; 'no
#     calculable' si el basal es 0. Variables: EFI03, EVO01, DEM07. Unidad: %.
# IND33 · Cambio absoluto de %BSA (Dermatólogo). Fórmula: %BSA  actual − %BSA basal. Variables: EFI01,
#     EVO01, DEM07. Unidad: puntos.
# IND04 · Cambio porcentual de %BSA (Dermatólogo; paciente). Fórmula: (%BSA actual − %BSA basal) / %BSA
#     basal × 100; 'no calculable' si el basal es 0. Variables: EFI01, EVO01, DEM07. Unidad: %.
# IND05 · Respuesta global (Dermatólogo; paciente). Fórmula: Categoría registrada por el dermatólogo.
#     Variables: EFI05. Unidad: texto.
# IND06 · Variación del prurito (Dermatólogo; paciente). Fórmula: Puntuación actual − basal, mismo periodo
#     de recuerdo. Variables: EFI07. Unidad: puntos.
# IND07 · Calidad de vida (Skindex-29 y EQ-5D-5L) (Dermatólogo; paciente). Fórmula: Puntuación por dominio
#     y global según las reglas del cuestionario; variación respecto al basal. EQ-5D-5L: escala visual 0-100 e
#     índice de utilidad (como en IND23); variación respecto al basal. Variables: CPE01, CPE02, DEM07. Unidad:
#     puntos (0 a 100).
# IND08 · Porcentaje de días con aplicación (Dermatólogo; paciente). Fórmula: Días confirmados / días con
#     aplicación prescrita × 100. «Días con aplicación prescrita = días entre TRA05 y TRA06 (o la fecha actual)
#     según la frecuencia de TRA04, descontando las suspensiones temporales de SEG05». Variables: ADH01, TRA04,
#     TRA05, TRA06, SEG05. Unidad: %.
# IND09 · Reacciones adversas por tipo y gravedad (Dermatólogo). Fórmula: Recuento por tipo y grado CTCAE.
#     Semaforo: verde: ninguna reacción o solo grado 1; ámbar: grado 2; rojo: grado 3 o 4 . Variables: SEG03,
#     SEG04. Unidad: número.
# IND10 · Avisos y fotos del paciente (Dermatólogo). Fórmula: Avisos pendientes de revisar. Avisos SEG01 o
#     SEG02 sin una SEG03 posterior registrada por el dermatólogo. Variables: SEG01, SEG02. Unidad: número.
# IND11 · Datos pendientes y tiempo desde la última evaluación (Dermatólogo). Fórmula: Campos obligatorios
#     vacíos; fecha actual − última visita. Obligatorios = variables previstas en el Calendario para cada
#     momento. Variables: Todas; EVO01. Unidad: número; días.
# IND12 · Riesgo de progresión (Dermatólogo). Fórmula: Índice pronóstico validado calculado automáticamente
#     (CLIPi; Benton et al., 2013) [verificar]. Variables: DEM04, DEM05, DIA07, DIA08, DIA13. Unidad: categoría
#     de riesgo.
# IND13 · Riesgo de abandono (Dermatólogo). Fórmula: Modelo con adherencia, avisos de reacciones y prurito
#     (desarrollo futuro). Variables: ADH01, SEG01, EFI07. Unidad: probabilidad.
# IND14 · Tiempo hasta el diagnóstico (Medical). Fórmula: Fecha del diagnóstico − fecha de inicio de
#     síntomas; mediana. DIA03 se toma como el día 1 del mes. Variables: DIA02, DIA03. Unidad: meses.
# IND15 · Tasa de respuesta (Medical). Fórmula: Pacientes con respuesta / pacientes evaluables × 100, por
#     estadio y tratamiento. Variables: EFI05, DIA16, TRA02, DEM03. Unidad: %.
# IND16 · Cambio medio de mSWAT y de calidad de vida (Medical). Fórmula: Media y mediana del cambio
#     respecto al basal. Variables: EFI03, CPE01, DEM03. Unidad: puntos.
# IND17 · Seguridad agregada (Medical). Fórmula: % de pacientes con reacciones; por tipo; interrupciones
#     por reacciones. Variables: SEG03, SEG04, SEG05, DEM03. Unidad: %.
# IND18 · Persistencia y motivos de suspensión (Medical). Fórmula: Kaplan-Meier del tiempo hasta la
#     suspensión; recuento por motivo. Variables: TRA05, TRA06, TRA07, DEM03. Unidad: meses; %.
# IND19 · Uso en combinación y por estadio (Medical (comercial/industrial)). Fórmula: % de pacientes con
#     MIFUGEL por régimen y estadio. Variables: TRA03, TRA02, DEM02, DEM03, DIA16. Unidad: %.
# IND20 · Comparación ajustada MIFUGEL frente a fototerapia (Medical (acceso)). Fórmula: Puntuación de
#     propensión con estadio, extensión y tratamientos previos. Variables: EFI05, EFI03, TRA01, TRA02, DIA16.
#     Unidad: diferencia de respuesta.
# IND21 · Coste sanitario directo por paciente y año (Medical (acceso)). Fórmula: Suma de la cantidad de
#     cada recurso por su coste unitario (método MICADOS). Variables: CAS01, CAS02, CAS03, TRA09, ADH02, DIA16.
#     Unidad: €.
# IND22 · Carga del paciente (Medical (acceso)). Fórmula: Por paciente y año, cinco resultados separados:
#     n.º de desplazamientos (CAS04); horas de desplazamiento = CAS04 × CAS05 / 60; gastos en € (CAS07); días
#     de baja (CLA02); horas de trabajo perdidas (CLA03); y % de cuestionarios con acompañante 'A veces' o
#     'Siempre' (CAS06). Variables: CAS04, CAS05, CAS06, CAS07, CLA02, CLA03. Unidad: número; horas; €; días;
#     %.
# IND23 · Utilidad (EQ-5D-5L) (Medical (acceso)). Fórmula: Índice con la tarifa española o portuguesa;
#     AVAC. Variables: CPE02. Unidad: utilidad.
# IND24 · Calidad de los datos (Medical). Fórmula: Campos obligatorios completados / esperados × 100;
#     seguimientos completados / previstos × 100, por centro. . Variables: Todas. Unidad: %.
# IND25 · Alerta de empeoramiento del mSWAT (Dermatólogo). Fórmula: Alerta si el mSWAT actual es ≥ 1,25 ×
#     el mSWAT más bajo registrado desde el basal (nadir), según Olsen et al., 2011. No calculable si el nadir
#     es 0 (en ese caso se valora la recaída, EVO03). Variables: EFI03, EVO01. Unidad: sí/ no.
# IND26 · Duración del tratamiento (Dermatólogo; Medical (Industrial)). Fórmula: Valor de TRA08; en
#     Medical, mediana por estadio. Variables: TRA08, DIA16. Unidad: días.
# IND27 · Tiempo hasta la respuesta (Medical). Fórmula: Kaplan-Meier de (EFI06 − TRA05), con censura en la
#     fecha de corte; comparar con las 26 semanas del estudio 201. Variables: EFI06, TRA05, EFI05. Unidad:
#     semanas.
# IND28 · Satisfacción con el tratamiento (Dermatólogo; paciente). Fórmula: Última respuesta de SAT01 y, si
#     está insatisfecho, motivos de SAT02. Variables: SAT01, SAT02. Unidad: categoría .
# IND29 · Alerta de cambio de estadio o progresión (Dermatólogo). Fórmula: Alerta si EVO02 = Sí o si DIA16
#     es superior al anterior. Variables: EVO02, DIA16. Unidad: sí/ no.
# IND30 · Resumen de la consulta (Dermatólogo). Fórmula: N.º de pacientes, n.º con tratamiento activo
#     (TRA06 vacío) y n.º con alguna alerta activa (IND08, IND10, IND11, IND25, IND29). Variables: DEM01,
#     TRA06. Unidad: número.
# IND31 · Adherencia agregada (Medical). Fórmula: Media y mediana de IND08 por estadio y país. Variables:
#     ADH01, TRA04, DIA16, DEM03. Unidad: %.
# IND32 · Consumo de Mifugel (Dermatólogo; Medical (Industrial)). Fórmula: Tubos dispensados por paciente y
#     mes; total por centro. Variables: ADH02, DEM02. Unidad: tubos.
# IND34 · Tiempo desde la sospecha hasta el diagnóstico (Dermatólogo; Medical). Fórmula: Fecha del
#     diagnóstico − fecha de inclusión, en pacientes que entran con sospecha; mediana por centro.
#     Variables: DIA01, DIA02, DEM07, DEM02. Unidad: días.
# IND35 · Pacientes en sospecha (Dermatólogo). Fórmula: Pacientes con DIA01 = Sospecha, con su puntuación
#     del algoritmo (DIA18) y los días desde la inclusión. Variables: DIA01, DIA18, DEM07. Unidad: número.


# Frecuencia de actualización por cliente (guion de la presentación del 14/12/2026: dermatólogo en cada visita,
# Medical cada mes con análisis a los 12, 24 y 36 meses, Comercial e Industrial cada trimestre, Acceso cada año;
# calidad de los datos: revisión mensual, CAL03)
FRECUENCIA_BLOQUE = {"DERMATÓLOGO": "cada visita y, entre visitas, con lo que envía el paciente",
                     "DERMATÓLOGO Y PACIENTE": "cada visita y, entre visitas, con lo que envía el paciente",
                     "MEDICAL": "mensual; análisis formales a los 12, 24 y 36 meses",
                     "ACCESO": "anual", "COMERCIAL E INDUSTRIAL": "trimestral", "GESTOR DE DATOS Y MEDICAL": "mensual"}
ORIGEN_CODIGO = {"DER": "dermatólogo", "PAC": "paciente", "ENF": "enfermería", "PLAT": "plataforma", "GD": "gestor de datos"}
OBJETIVOS = {"OP1": "plataforma digital que integra los datos y calcula escalas, indicadores y alertas",
             "OP2": "describir pacientes, respuesta, tolerabilidad y experiencia, y anticipar abandono y progresión",
             "OP3": "carga de la enfermedad y comparación con la fototerapia",
             "OP4": "vacíos de evidencia y estudio en Portugal", "OP5": "reducir el tiempo hasta el diagnóstico"}


@st.cache_data
def meta_indicadores():
    ind = pd.read_csv(CARPETA_DATOS / "indicadores.csv", dtype=str, keep_default_na=False).set_index("Código")
    var = pd.read_csv(CARPETA_DATOS / "variables.csv", dtype=str, keep_default_na=False).set_index("Código")
    meta = {}
    for cod, f in ind.iterrows():
        origen = []
        for v in [x.strip() for x in f["Variables de entrada"].split(",")]:
            if v in var.index:
                o = ORIGEN_CODIGO.get(var.loc[v, "Registra"].split(" ")[0].strip(";"), None)
                if o and o not in origen:
                    origen.append(o)
        meta[cod] = {"tipo": f["Tipo de resultado"].split(" (")[0], "unidad": f["Unidad"], "formula": f["Fórmula o método"],
                     "frecuencia": FRECUENCIA_BLOQUE.get(f["Bloque"], ""), "origen": ", ".join(origen),
                     "decision": f["Decisión que apoya"], "objetivo": f["Objetivo"], "nombre": f["Indicador"]}
    return meta


def titulo_tarjeta(texto, codigo=None, d=None):
    """Título de una tarjeta. Si lleva código de indicador, debajo va su ficha corta: tipo (directo, automatizado
    o predictivo), unidad, frecuencia de actualización, fecha de los datos y origen (revisión del 13/12/2026).
    La definición se ve al pasar el ratón por el icono de información."""
    html(f'<div class="titulo-tarjeta">{texto}</div>')
    m = meta_indicadores().get(codigo) if codigo else None
    if m is None or st.session_state.get("perfil") == "Paciente":
        return
    st.session_state.setdefault("_codigos_vista", [])
    if codigo not in st.session_state["_codigos_vista"]:
        st.session_state["_codigos_vista"].append(codigo)
    tono = {"Directo": "azul", "Automatizado": "verde", "Predictivo": "morado"}.get(m["tipo"], "azul")
    partes = [badge(m["tipo"], tono)]
    if m["unidad"]:
        partes.append(f"Unidad: {m['unidad']}")
    if m["frecuencia"]:
        partes.append(f"Se actualiza: {m['frecuencia']}")
    partes.append(f"Datos a {FECHA_CORTE:%d/%m/%Y}")
    if m["origen"]:
        partes.append(f"Origen: {m['origen']}")
    formula = m["formula"].replace("'", "’").replace('"', "”")
    html(f"<div class='meta-ind'>{' · '.join(partes)} <span title='{formula}'>{icono('info', '1rem')}</span></div>")


def pie_vista():
    """Pie de cada vista: decisión que apoya cada indicador mostrado y objetivo al que responde."""
    cods = st.session_state.get("_codigos_vista", [])
    if not cods or st.session_state.get("perfil") == "Paciente":
        return
    meta = meta_indicadores()
    t = pd.DataFrame([{"Indicador": f"{meta[c]['nombre']}", "Tipo": meta[c]["tipo"], "Decisión que apoya": meta[c]["decision"],
                       "Objetivo": meta[c]["objetivo"]} for c in cods if c in meta])
    with st.container(border=True):
        titulo_tarjeta(f"{icono('flag')} Decisiones que apoya esta vista")
        st.dataframe(t, hide_index=True, width="stretch")
        ops = sorted({o.strip() for x in t["Objetivo"] for o in x.split(",") if o.strip() in OBJETIVOS})
        st.caption(" · ".join(f"{o}: {OBJETIVOS[o]}" for o in ops))


def barra_progreso(pct, objetivo=None):
    pct_v = 0 if pct is None or pd.isna(pct) else max(0, min(pct, 100))
    obj = f'<div class="kpi-sub">Objetivo ≥ {objetivo} %</div>' if objetivo else ""
    html(f'<div class="barra-fondo"><div class="barra" style="width:{pct_v}%"></div></div>{obj}')


def dato_fila(etiqueta, valor):
    html(f'<div class="dato-fila"><span>{etiqueta}</span><span><b>{valor}</b></span></div>')


def estilo_figura(fig, alto=280):
    fig.update_layout(height=alto, margin=dict(l=8, r=8, t=8, b=8), template="plotly_white",
                      paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                      font=dict(color=TEMA["texto"]), legend=dict(orientation="h", y=1.15, x=0))
    fig.update_yaxes(gridcolor="#e9eef6", zeroline=False)
    fig.update_xaxes(showgrid=False)
    return fig


def grafico_linea(serie, columna, titulo_y, basal=None, linea_ref=None, texto_ref=None, color=0, alto=260):
    fig = go.Figure(go.Scatter(x=serie["fecha"], y=serie[columna], mode="lines+markers",
                               line=dict(width=2.5, color=COLOR_SERIE[color]), marker=dict(size=8),
                               hovertemplate="%{x|%d-%m-%Y}<br>%{y:.1f}<extra></extra>"))
    if basal is not None:
        fig.add_hline(y=basal, line=dict(color="#b8c4d6", dash="dot", width=1), annotation_text="basal",
                      annotation_position="top left")
    if linea_ref is not None:
        fig.add_hline(y=linea_ref, line=dict(color="#5b6b82", dash="dash", width=1), annotation_text=texto_ref,
                      annotation_position="bottom right")
    fig.update_layout(showlegend=False, yaxis_title=titulo_y, hovermode="x unified")
    return estilo_figura(fig, alto)


def grafico_barras(df, x, y, titulo_y, color_col=None, texto=None, apilado=False, alto=300):
    fig = go.Figure()
    grupos = df.groupby(color_col) if color_col else [(None, df)]
    for k, (nombre, sub) in enumerate(grupos):
        fig.add_trace(go.Bar(x=sub[x], y=sub[y], name=str(nombre) if nombre is not None else "",
                             marker=dict(color=COLOR_SERIE[k % 8], cornerradius=4),
                             text=sub[texto] if texto else None, textposition="outside",
                             hovertemplate="%{x}<br>%{y:.1f}<extra>" + (str(nombre) if nombre else "") + "</extra>"))
    fig.update_layout(barmode="stack" if apilado else "group", bargap=0.35, yaxis_title=titulo_y,
                      showlegend=color_col is not None)
    return estilo_figura(fig, alto)


def grafico_km(km, titulo_x, ref=None, texto_ref=None, titulo_y="Proporción"):
    fig = go.Figure(go.Scatter(x=km["t"], y=km["s"], mode="lines", line=dict(shape="hv", width=2.5, color=COLOR_SERIE[0]),
                               hovertemplate="%{x:.1f}<br>%{y:.2f}<extra></extra>"))
    if ref is not None:
        fig.add_vline(x=ref, line=dict(color="#5b6b82", dash="dash", width=1), annotation_text=texto_ref)
    fig.update_layout(xaxis_title=titulo_x, yaxis_title=titulo_y, yaxis_range=[0, 1.05], showlegend=False)
    return estilo_figura(fig, 300)


def grafico_km_cohortes(curvas, titulo_x, ref=None, texto_ref=None, titulo_y="Proporción"):
    """Varias curvas de Kaplan-Meier, una por cohorte: {cohorte: tabla km}."""
    fig = go.Figure()
    for c, km in curvas.items():
        fig.add_trace(go.Scatter(x=km["t"], y=km["s"], mode="lines", name=c,
                                 line=dict(shape="hv", width=2.5, color=COLOR_COHORTE.get(c, COLOR_SERIE[0])),
                                 hovertemplate="%{x:.1f}<br>%{y:.2f}<extra>" + c + "</extra>"))
    if ref is not None:
        fig.add_vline(x=ref, line=dict(color="#5b6b82", dash="dash", width=1), annotation_text=texto_ref)
    fig.update_layout(xaxis_title=titulo_x, yaxis_title=titulo_y, yaxis_range=[0, 1.05], showlegend=True)
    return estilo_figura(fig, 300)


def donut(valor, maximo=100, texto=None, color=None, alto=170):
    """Anillo de progreso con el valor en el centro."""
    v = 0 if valor is None or pd.isna(valor) else float(valor)
    fig = go.Figure(go.Pie(values=[v, max(maximo - v, 0)], hole=.72, sort=False, direction="clockwise",
                           marker=dict(colors=[color or TEMA["primario"], "#e6edf7"]), textinfo="none", hoverinfo="skip"))
    fig.add_annotation(text=texto or fmt(v, 0, " %"), showarrow=False, font=dict(size=20, color=TEMA["texto"]))
    fig.update_layout(showlegend=False)
    return estilo_figura(fig, alto)


def donut_segmentos(etiquetas, valores, texto_centro, alto=260):
    colores = ["#1f5fbf", "#5b9cf0", "#a9cdf8", "#dbe9fb"]
    fig = go.Figure(go.Pie(labels=etiquetas, values=valores, hole=.68, sort=False, marker=dict(colors=colores),
                           textinfo="none", hovertemplate="%{label}: %{value:.1f} %<extra></extra>"))
    fig.add_annotation(text=texto_centro, showarrow=False, font=dict(size=18, color=TEMA["texto"]))
    fig.update_layout(legend=dict(orientation="v", x=1, y=.5))
    return estilo_figura(fig, alto)


def fmt(x, dec=1, sufijo=""):
    """Formatea un número; si falta, lo muestra como ausencia (nunca como cero)."""
    return "sin dato" if x is None or pd.isna(x) else f"{x:.{dec}f}{sufijo}".replace(".", ",")


def fecha(x):
    return "sin dato" if x is None or pd.isna(x) else f"{x:%d/%m/%Y}"


def pie_agregado(n):
    st.caption(f"n = {n} pacientes · fecha de corte {FECHA_CORTE:%d/%m/%Y} · se ocultan grupos de menos de "
               f"{MIN_PACIENTES_AGREGADO} pacientes")


def decision(d, *codigos):
    """Las decisiones de cada indicador se muestran juntas en el pie de la vista (pie_vista)."""
    return
    ind = d["indicadores"].set_index("Código")
    textos = list(dict.fromkeys(ind.loc[c, "Decisión que apoya"] for c in codigos if c in ind.index))
    if textos:
        html(f"<div class='kpi-sub'>{icono('flag', '1rem')} <b>Decisión que apoya:</b> {' · '.join(textos)}</div>")


# --- Cohortes del registro (decisión del grupo tras la corrección del tutor: cohorte por país).
# DEM03 = país del centro (Diccionario): lo pone la plataforma según el centro del usuario que registra.
# La comparación entre cohortes solo la ve Medical.
COHORTES = ["España", "Portugal"]
COLOR_COHORTE = {"España": "#257de0", "Portugal": "#00a27a"}


def por_cohorte(funcion, p, *args):
    """Aplica una función de indicador a cada cohorte y une las tablas con la columna «Cohorte»."""
    partes = []
    for c in COHORTES:
        sub = p[p["DEM03"] == c]
        if len(sub):
            t = funcion(*args, sub) if args else funcion(sub)
            partes.append(t.assign(Cohorte=c))
    return pd.concat(partes, ignore_index=True) if partes else pd.DataFrame()


def grafico_cohortes(df, x, y, titulo_y, texto=None, alto=300, orden_x=None):
    """Barras agrupadas con un color por cohorte."""
    fig = go.Figure()
    for c in COHORTES:
        sub = df[df["Cohorte"] == c]
        if sub.empty:
            continue
        fig.add_trace(go.Bar(x=sub[x], y=sub[y], name=c, marker=dict(color=COLOR_COHORTE[c], cornerradius=4),
                             text=sub[texto] if texto else None, textposition="outside",
                             hovertemplate="%{x}<br>%{y:.1f}<extra>" + c + "</extra>"))
    fig.update_layout(barmode="group", bargap=0.3, yaxis_title=titulo_y, showlegend=True)
    if orden_x:
        fig.update_xaxes(categoryorder="array", categoryarray=orden_x)
    return estilo_figura(fig, alto)


def iniciales(pid):
    if not str(pid).startswith("PX-"):
        partes = [x for x in str(pid).replace(".", " ").split() if x[:1].isalpha()]
        return "".join(x[0] for x in partes[-2:]).upper() or "US"
    return pid.replace("PX-", "P")


# =============================================================================
# 4. PANTALLAS
# =============================================================================

# ------------------------------------------------------- Inicio de sesión
# Nombres de los perfiles según las abreviaturas del Diccionario (DER, ENF, PAC, GD) y el perfil Medical
PERFILES = {"Dermatólogo": "stethoscope", "Enfermería": "medical_services", "Paciente": "person", "Medical": "analytics",
            "Gestor de datos": "database"}


def entrar(correo):
    """Busca el correo en las cuentas de demostración y abre la sesión con su perfil, centro y paciente."""
    u = cargar_datos()["usuarios"]
    fila = u[u["correo"].str.lower() == correo.strip().lower()]
    if fila.empty:
        return False
    f = fila.iloc[0]
    st.session_state.update({"perfil": f["perfil"], "usuario": f["nombre"], "correo": f["correo"],
                             "centro": f["centro"] or None, "paciente": f["paciente"] or None})
    return True


# Modo presentación: recorrido de la web en el orden del guion (Guion_presentacion_web, 14/12/2026).
# (rótulo, correo de la cuenta, opción del menú)
PASOS_PRESENTACION = [
    ("Noelia · Formulario del dermatólogo", "dermatologia.a@mifugel.demo", "Formularios"),
    ("Noelia · Formulario del paciente", "paciente.px001@mifugel.demo", "Formularios"),
    ("Yaiza · Dermatólogo: inicio", "dermatologia.a@mifugel.demo", "Inicio"),
    ("Yaiza · Dermatólogo: alertas", "dermatologia.a@mifugel.demo", "Alertas"),
    ("Yaiza · Dermatólogo: ficha del paciente", "dermatologia.a@mifugel.demo", "Mis pacientes"),
    ("Natali · Enfermería: revisión de fotos", "enfermeria.a@mifugel.demo", "Revisión de fotos"),
    ("Natali · Paciente: inicio", "paciente.px001@mifugel.demo", "Inicio"),
    ("Natali · Paciente: mi evolución", "paciente.px001@mifugel.demo", "Mi evolución"),
    ("Jimena · Medical: inicio", "medical@mifugel.demo", "Inicio"),
    ("Jimena · Medical: evidencia clínica", "medical@mifugel.demo", "Evidencia clínica"),
    ("Jimena · Medical: seguridad", "medical@mifugel.demo", "Seguridad"),
    ("Jimena · Gestor de datos: calidad por centro", "gestor.datos@mifugel.demo", "Calidad por centro"),
    ("Guille · Informe anual de Acceso", "medical@mifugel.demo", "Informe de Acceso"),
    ("Guille · Informe trimestral de Comercial e Industrial", "medical@mifugel.demo", "Informe Comercial e Industrial"),
]


def ir_a_paso(i):
    i = max(0, min(i, len(PASOS_PRESENTACION) - 1))
    _, correo, seccion = PASOS_PRESENTACION[i]
    entrar(correo)
    st.session_state["menu"] = seccion
    st.session_state["paso"] = i
    st.session_state["presentacion"] = True
    st.session_state["sel_paso"] = PASOS_PRESENTACION[i][0]


def _paso_elegido():
    rotulos = [p[0] for p in PASOS_PRESENTACION]
    ir_a_paso(rotulos.index(st.session_state["sel_paso"]))


def barra_presentacion():
    """Barra fija arriba en el modo presentación: flechas para pasar de una vista a la siguiente."""
    i = st.session_state.get("paso", 0)
    # Solo las dos flechas (14/12/2026): sin el nombre de quien presenta ni el paso
    c1, c2, _ = st.columns([0.5, 0.5, 6], vertical_alignment="center")
    with c1:
        st.button("", icon=":material/arrow_back:", key="paso_ant", on_click=ir_a_paso, args=(i - 1,),
                  disabled=i == 0, help="Vista anterior", width="stretch")
    with c2:
        st.button("", icon=":material/arrow_forward:", key="paso_sig", on_click=ir_a_paso, args=(i + 1,),
                  disabled=i == len(PASOS_PRESENTACION) - 1, help="Vista siguiente", width="stretch")


def pantalla_login():
    # Sin barra lateral en la pantalla de acceso
    html("<style>section[data-testid='stSidebar']{display:none;} .stApp{background:linear-gradient(160deg,#eef5ff,#f8fbff);}</style>")
    _, centro, _ = st.columns([1, 1.4, 1])
    with centro:
        html('<div style="display:flex;justify-content:center;margin-top:1rem;"><div class="logo" style="font-size:2.3rem;">'
             '<div class="logo-circulo" style="width:46px;height:46px;"></div>MIFUGEL</div></div>'
             '<h2 style="text-align:center;margin-bottom:0;">Bienvenido a MIFUGEL</h2>'
             '<p style="text-align:center;color:#5b6b82;">Entra con tu correo: la plataforma reconoce tu perfil y te lleva a tu pantalla</p>')
        with st.container(border=True):
            correo = st.text_input("Correo electrónico", placeholder="nombre@hospital.es")
            st.text_input("Contraseña", type="password", placeholder="Introduce tu contraseña")
            if st.button("Iniciar sesión", icon=":material/login:", type="primary", width="stretch"):
                if entrar(correo):
                    st.session_state["menu"] = None
                    st.rerun()
                else:
                    st.error("No hay ninguna cuenta con ese correo.")
            st.button("Modo presentación", icon=":material/slideshow:", width="stretch", on_click=ir_a_paso, args=(0,),
                      help="Recorre las vistas en el orden del guion, con flechas para cambiar de usuario sin volver a entrar.")
        with st.expander("Cuentas de demostración"):
            u = cargar_datos()["usuarios"][["correo", "perfil", "centro"]].rename(
                columns={"correo": "Correo", "perfil": "Perfil", "centro": "Centro"})
            st.dataframe(u, hide_index=True, width="stretch")
        st.caption("Acceso de demostración: el perfil lo asigna la cuenta y no se comprueban contraseñas. "
                   "Perfiles: dermatólogo, enfermería, paciente o cuidador, gestor de datos y Medical. Datos ficticios, solo ilustrativos.")


# ------------------------------------------------------- Barra lateral común
def barra_lateral(opciones, iconos):
    with st.sidebar:
        logo()
        st.write("")
        if st.session_state.get("menu") not in opciones:
            st.session_state["menu"] = opciones[0]
        eleccion = st.radio("Menú", opciones, format_func=lambda o: f":material/{iconos[o]}:  {o}", label_visibility="collapsed",
                            key="menu")
        st.write("")
        st.caption("Datos ficticios, solo ilustrativos. " f"Fecha de corte: {FECHA_CORTE:%d/%m/%Y}")
        perfil, usuario = st.session_state["perfil"], st.session_state["usuario"]
        centro = st.session_state.get("centro")
        html(f'<div class="usuario-lat"><span class="avatar">{iniciales(usuario)}</span>'
             f'<div><b>{usuario}</b><br><span class="kpi-sub">{"Paciente o cuidador" if perfil == "Paciente" else perfil}'
             f'{" · " + centro if centro else ""}<br>{st.session_state.get("correo", "")}</span></div></div>')
        if perfil == "Medical":
            html(badge(f"{icono('lock', '1rem')} Solo lectura: no introduce datos", "azul"))
        if st.button("Cerrar sesión", width="stretch"):
            st.session_state.clear()
            st.rerun()
    return eleccion


def saludo(titulo, subtitulo="", aviso=True):
    """Cabecera de cada pantalla. aviso=False solo donde no se muestran datos (formularios en blanco)."""
    html(f'<div class="saludo"><h1>{titulo}</h1>' + (f'<p>{subtitulo}</p>' if subtitulo else '<p></p>') + '</div>')
    if aviso:
        pass   # recuadro de datos ficticios retirado (14/12/2026); la nota queda en la barra lateral


# ------------------------------------------------------- Dermatólogo
def tabla_con_estado(d):
    """Tabla de pacientes ordenada por semáforo (rojo, ámbar, verde), número de alertas y riesgo."""
    return tabla_pacientes(d)


def tarjeta_umbrales():
    """Leyenda del semáforo con los umbrales acordados (hoja «Indicadores»)."""
    filas = "".join(f"<tr><td>{n}</td><td>{punto('rojo')} {r}</td><td>{punto('ambar')} {a}</td></tr>" for n, r, a in UMBRALES_TEXTO)
    html(f"<div class='tabla-scroll'><table class='tabla-pac'><tr><th>Alerta</th><th>Rojo</th><th>Amarillo</th></tr>{filas}</table></div>")
    st.caption(f"Verde: ninguna alerta. Umbrales de la hoja «Indicadores» del Diccionario (IND06, IND08, IND09, IND10, IND11, IND25, IND29).")


def pantalla_derm_inicio(d):
    centro = st.session_state.get("centro") or "todos los centros"
    saludo(f"Hola, {st.session_state['usuario']}", f"Resumen de los pacientes de {centro}.")
    tabla = tabla_con_estado(d)
    n = len(tabla)
    activos = int(tabla["Tratamiento activo"].sum())
    rojos, ambar = int((tabla["_color"] == "rojo").sum()), int((tabla["_color"] == "ambar").sum())
    k1, k2, k3, k4 = st.columns(4)
    with k1:
        kpi("group", "Pacientes del centro", n, f"con diagnóstico confirmado · {len(d['sospecha'])} más en sospecha", "azul")
    with k2:
        # IND30: tratamiento activo = TRA06 vacío; el denominador son los pacientes confirmados del centro
        kpi("check_circle", "En tratamiento activo", f"{activos} <span style='font-size:1rem'>de {n} ({fmt(activos / n * 100, 0, ' %')})</span>",
            "sin fecha de fin de tratamiento", "verde")
    with k3:
        kpi("error", "Con alerta roja", rojos, "mSWAT ≥ 1,25 × nadir, progresión, grado ≥ 3 o adherencia < 50 %", "rojo")
    with k4:
        kpi("warning", "Con alerta amarilla", ambar, "sin ninguna roja", "amarillo")
    st.write("")

    c1, c2 = st.columns([1.35, 1])
    with c1, st.container(border=True):
        titulo_tarjeta("Mis pacientes", "IND30")
        busca = st.text_input("Buscar paciente", placeholder="Buscar paciente…", icon=":material/search:", label_visibility="collapsed")
        t = tabla[tabla["Paciente"].str.contains(busca.strip(), case=False)] if busca else tabla
        filas = "".join(
            f"<tr><td>{punto(f['_color'])}</td><td><span class='avatar'>{iniciales(f['Paciente'])}</span>{f['Paciente']}</td>"
            f"<td>{f['Estadio']}</td><td>{f['Tratamiento actual']}</td><td>{fecha(f['Última visita'])}</td>"
            f"<td>{f['Días desde la última visita']}</td><td>{fmt(f['% días con aplicación (4 semanas)'], 0, ' %')}</td></tr>"
            for _, f in t.head(10).iterrows())
        html(f"<div class='tabla-scroll'><table class='tabla-pac'><tr><th>Semáforo</th><th>Paciente</th><th>Estadio</th>"
             f"<th>Tratamiento actual</th><th>Última visita</th><th>Días desde la visita</th><th>Adherencia (4 sem.)</th></tr>{filas}</table></div>")
        st.caption(f"Mostrando {min(10, len(t))} de {len(t)}, primero los de semáforo rojo. Próxima revisión: el Diccionario no tiene "
                   "todavía una variable de cita; se muestran los días desde la última visita. Lista completa en «Mis pacientes».")
    with c2:
        with st.container(border=True):
            titulo_tarjeta("Alertas activas")
            al = todas_las_alertas(d)
            html(" ".join(badge(f"{icono(ic, '1rem')} {nom}: {int((al['Código'] == k).sum())}", "azul") for k, nom, ic in TIPOS_ALERTA
                          if (al["Código"] == k).any()))
            st.write("")
            filas = "".join(f"<div class='alerta-fila'><div>{punto(r['Semáforo'])}</div><div style='flex:1'>"
                            f"<div class='t'>{r['Paciente']} · {r['Tipo']}</div><div class='s'>{r['Motivo']}</div></div>"
                            f"<div class='s'>{fecha(r['Fecha'])}</div></div>" for _, r in al.head(6).iterrows())
            html(filas or "<p>No hay alertas activas.</p>")
            st.caption(f"{len(al)} alertas en {al['Paciente'].nunique()} pacientes. Umbrales y detalle en «Alertas».")
        with st.container(border=True):
            titulo_tarjeta("Pacientes en sospecha", "IND35")
            t35 = ind35(d)
            if t35.empty:
                st.markdown("Ningún paciente en sospecha.")
            else:
                st.dataframe(t35[["Paciente", "Días desde la inclusión", "Algoritmo (0 a 6)"]].rename(
                    columns={"Días desde la inclusión": "Días desde la sospecha"}), hide_index=True, width="stretch")
            st.caption("Algoritmo ISCL/EORTC: 4 puntos o más apoyan el diagnóstico; decide el dermatólogo. Detalle en «Pacientes en sospecha».")

    with st.container(border=True):
        titulo_tarjeta("Riesgo predictivo de mis pacientes", "IND12")
        a_, b_ = st.columns(2)
        with a_:
            st.markdown("**Riesgo de progresión** (CLIPi; Benton et al., 2013)")
            cnt = tabla["Riesgo de progresión"].str.replace("● ", "").value_counts()
            html(" · ".join(f"{punto(COLOR_RIESGO[k])} {k}: <b>{int(cnt.get(k, 0))}</b>" for k in ["Alto", "Intermedio", "Bajo"]))
        with b_:
            st.markdown("**Riesgo de abandono** (modelo, desarrollo futuro)")
            cnt = tabla["Riesgo de abandono"].str.split(" ").str[1].value_counts()
            html(" · ".join(f"{punto(COLOR_RIESGO[k])} {k}: <b>{int(cnt.get(k, 0))}</b>" for k in ["Alto", "Intermedio", "Bajo"]))
        html(badge(f"{icono('psychology', '1rem')} Predictivo · la plataforma propone y decide el médico", "morado"))
        st.caption("Valores ficticios hasta tener el índice calculado y el modelo entrenado con los datos del registro.")


# --- D3. Filtros por columna (con st.columns, sin librerías nuevas).
# st.dataframe no filtra por columna: los filtros van en una fila justo encima de la tabla.
# Para ordenar, se puede pinchar en la cabecera de cualquier columna.
COLUMNAS_LISTA = ["Semáforo", "Paciente", "Alertas", "Estadio", "Tratamiento actual", "Última visita",
                  "Días desde la última visita", "% días con aplicación (4 semanas)", "Seguridad",
                  "Riesgo de progresión", "Riesgo de abandono"]


def inyectar_css(reglas):
    """Añade reglas CSS a la página (mismo método que el bloque CSS general del apartado 3)."""
    etiqueta = "style"
    html(f"<{etiqueta}>{reglas}</{etiqueta}>")


def css_ancho_desplegables(opciones_por_filtro):
    """FALLO 1. Ajusta el ancho del desplegable de cada filtro a su opción más larga.
    opciones_por_filtro = {clave_del_filtro: [opciones]}. El ancho se calcula a ojo:
    unos 7 px por letra + 70 px para la casilla y los márgenes.
    AVISO: depende de la versión de Streamlit (probado en 1.67): usa el data-testid
    "stMultiSelectDropdown", la clase "st-key-<clave>" que Streamlit pone al widget y
    el atributo aria-expanded del campo cuando el desplegable está abierto."""
    reglas = []
    for clave, opciones in opciones_por_filtro.items():
        ancho = max((len(str(o)) for o in opciones), default=10) * 7 + 70
        # Si no cabe a la derecha, Streamlit ya lo desplaza solo hacia la izquierda para que no se salga.
        reglas.append(f'body:has(.st-key-{clave} input[aria-expanded="true"]) [data-testid="stMultiSelectDropdown"] '
                      f'{{ width: {ancho}px !important; max-width: 95vw !important; }}')
    inyectar_css(" ".join(reglas) + """
        /* La lista interna tenía el ancho de la caja fijado: ahora ocupa todo el desplegable */
        [data-testid="stMultiSelectDropdown"] div[role="presentation"],
        [data-testid="stMultiSelectDropdown"] [role="listbox"] { width: 100% !important; }
        /* El texto de cada opción, en una línea y sin «...» */
        [data-testid="stMultiSelectDropdown"] [role="option"] div { white-space: nowrap !important;
            overflow: visible !important; text-overflow: clip !important; }
        """)


def filtros_tabla(t):
    """Una fila de filtros encima de la tabla. Vacío = sin filtrar."""
    tipos = [nombre for _, nombre, _ in TIPOS_ALERTA]
    op = {
        "f_semaforo": ["● Rojo", "● Amarillo", "● Verde"],
        "f_tipo": tipos,
        "f_riesgo_prog": ["● Alto", "● Intermedio", "● Bajo"],
        "f_estadio": sorted(t["Estadio"].unique(), key=lambda e: ORDEN_ESTADIO.index(e) if e in ORDEN_ESTADIO else 99),
        "f_tratamiento": sorted(t["Tratamiento actual"].unique()),
    }
    css_ancho_desplegables(op)
    f = st.columns(6)
    sel = {}
    with f[0]:
        sel["Semáforo"] = st.multiselect("Semáforo", op["f_semaforo"], placeholder="Todos", key="f_semaforo")
    with f[1]:
        sel["_tipo"] = st.multiselect("Tipo de alerta", op["f_tipo"], placeholder="Todas", key="f_tipo")
    with f[2]:
        sel["Riesgo de progresión"] = st.multiselect("Riesgo de progresión", op["f_riesgo_prog"], placeholder="Todos", key="f_riesgo_prog")
    with f[3]:
        sel["Estadio"] = st.multiselect("Estadio", op["f_estadio"], placeholder="Todos", key="f_estadio")
    with f[4]:
        sel["Tratamiento actual"] = st.multiselect("Tratamiento", op["f_tratamiento"], placeholder="Todos", key="f_tratamiento")
    with f[5]:
        sel["_texto"] = st.text_input("Paciente", placeholder="Buscar…")
    for col in ["Semáforo", "Riesgo de progresión", "Estadio", "Tratamiento actual"]:
        if sel[col]:
            t = t[t[col].isin(sel[col])]
    if sel["_tipo"]:
        t = t[t["Alertas"].apply(lambda x: any(n in x for n in sel["_tipo"]))]
    if sel["_texto"]:
        t = t[t["Paciente"].str.contains(sel["_texto"].strip(), case=False)]
    return t


def pantalla_derm_pacientes(d):
    saludo("Mis pacientes", "Primero el semáforo rojo, después el amarillo y el verde. Filtra con la fila de arriba y "
           "pincha en una cabecera para ordenar.")
    tabla = tabla_con_estado(d)

    # ---- D3. Lista completa con filtros
    with st.container(border=True):
        titulo_tarjeta("Lista de pacientes")
        t = filtros_tabla(tabla)
        vista = t[COLUMNAS_LISTA].copy()
        vista.insert(0, "Nº", range(1, len(vista) + 1))
        config = {"% días con aplicación (4 semanas)": st.column_config.NumberColumn(format="%.0f %%"),
                  "Última visita": st.column_config.DateColumn(format="DD/MM/YYYY")}
        for col in ["Alertas", "Riesgo de progresión", "Riesgo de abandono", "Tratamiento actual", "Seguridad"]:
            largo = max([len(str(x)) for x in vista[col]] + [len(col)])
            config[col] = st.column_config.TextColumn(width=int(min(largo, 60) * 7.5 + 24))
        config["Nº"] = st.column_config.NumberColumn(pinned=True, width=50)
        config["Semáforo"] = st.column_config.TextColumn(pinned=True)
        config["Paciente"] = st.column_config.TextColumn(pinned=True)
        semaforo = [c for c in ["Semáforo", "Seguridad", "Riesgo de progresión", "Riesgo de abandono"] if c in vista.columns]
        st.dataframe(vista.style.map(color_semaforo, subset=semaforo), hide_index=True, width="stretch", height=380,
                     column_config=config)
        st.caption(f"{len(t)} de {len(tabla)} pacientes. Si la tabla no cabe, desplázala en horizontal (barra inferior "
                   "o Mayús + rueda del ratón). Riesgo de progresión y de abandono: predictivos, valores ficticios; "
                   "la plataforma propone y decide el médico.")
        
    # ---- Ficha del paciente elegido
    st.write("")
    opciones = list(t["Paciente"]) or list(tabla["Paciente"])
    pid = st.selectbox("Ficha del paciente", opciones, key="pid_ficha",
                       help="Se puede elegir entre los pacientes que quedan tras los filtros.")
    pantalla_ficha(d, tabla, pid)


def pantalla_ficha(d, tabla, pid):
    """Ficha de un paciente. Los gráficos de evolución están SOLO en la pestaña «Evolución»."""
    p = d["pacientes"].set_index("DEM01").loc[pid]
    estadio, trat = ind01(d, pid)
    fila = tabla.set_index("Paciente").loc[pid]
    est, tono = fila["Semáforo"].replace("● ", "Semáforo "), {"rojo": "rojo", "ambar": "amarillo", "verde": "verde"}[fila["_color"]]
    html(f"""<div style="display:flex;align-items:center;gap:1rem;margin:.4rem 0 .6rem 0;">
        <span class="avatar" style="width:56px;height:56px;font-size:1rem;">{iniciales(pid)}</span>
        <div><div style="font-size:1.3rem;font-weight:700">{pid}</div>
        <div class="kpi-sub">{int(p['DEM04'])} años · {p['DEM05']} · MF estadio {estadio} · {p['DEM02']}</div></div>
        <div>{badge(est, tono)}</div></div>""")

    tabs = st.tabs(["Resumen", "Evolución", "Síntomas", "Calidad de vida", "Tratamiento", "Datos clínicos"])
    adh = ind08_4sem(d, pid)

    # ---- Resumen (sin gráficos de evolución: solo valores actuales).
    # Petición del tutor: que se vea qué llega de la app del paciente y qué registra el dermatólogo.
    with tabs[0]:
        html(f"<div class='titulo-tarjeta'>{icono('stethoscope')} Registrado en consulta</div>")
        c1, c2, c3, c4 = st.columns(4)
        with c1, st.container(border=True):
            titulo_tarjeta("Resumen clínico", "IND01")
            v = visitas_de(d, pid)
            dato_fila("Última visita", fecha(v["EVO01"].max()))
            dato_fila("Visita basal", fecha(p["DEM07"]))
            if pd.isna(p["TRA06"]):
                dato_fila("Tratamiento actual", f"{trat} · desde {fecha(p['TRA05'])}")
            else:
                dato_fila("Último tratamiento", f"{trat.split(' · ')[0]} · fin {fecha(p['TRA06'])}")
            dato_fila("Estadio actual", f"<b>{estadio}</b>")
            resp, conf, f_resp = respuesta_confirmada(d, pid)
            dato_fila("Respuesta global (Olsen)", f"{resp or 'sin valorar'}" + (f" · {conf}" if resp else ""))
            st.caption("CAILS de lesiones índice: se registra al final de cada ciclo (dato secundario).")
            html(f"{punto('rojo')} <b>Progresión o cambio de estadio</b>" if ind29(d, pid) else f"{punto('verde')} Sin progresión")
        with c2, st.container(border=True):
            b, s = cambios_escala(d, pid, "EFI03")
            titulo_tarjeta("mSWAT", "IND02")
            html(f"<span class='grande'>{fmt(s['valor'].iloc[-1] if len(s) else None)}</span> "
                 f"<span class='kpi-sub'>actual · basal {fmt(b)}</span>")
            dato_fila("Cambio desde el inicio", fmt(s["absoluto"].iloc[-1] if len(s) else None, 1, " puntos"))
            etiquetas_instrumento("mSWAT")
        with c3, st.container(border=True):
            b, s = cambios_escala(d, pid, "EFI01")
            titulo_tarjeta("%BSA (superficie corporal afectada)", "IND33")
            html(f"<span class='grande'>{fmt(s['valor'].iloc[-1] if len(s) else None, 1, ' %')}</span> "
                 f"<span class='kpi-sub'>actual · basal {fmt(b, 1, ' %')}</span>")
            dato_fila("Cambio desde el inicio", fmt(s["absoluto"].iloc[-1] if len(s) else None, 1, " puntos"))
            etiquetas_instrumento("%BSA")
        with c4, st.container(border=True):
            titulo_tarjeta("Efectos adversos", "IND09")
            ra, grado, color = ind09(d, pid)
            if ra.empty:
                html(f"<b style='color:{TEMA['verde'][1]}'>Ninguno registrado</b>")
            else:
                html(f"{punto(color)} Última visita: <b>grado {grado}</b>")
                st.caption(f"{len(ra)} reacción(es) registradas desde el inicio")
            etiquetas_instrumento("CTCAE")
        st.caption("La evolución en el tiempo está en la pestaña «Evolución».")

        html(f"<div class='titulo-tarjeta' style='margin-top:.5rem'>{icono('smartphone')} Recibido desde la app del paciente</div>")
        c1, c2, c3, c4 = st.columns(4)
        with c1, st.container(border=True):
            titulo_tarjeta("Prurito (0–10)", "IND06")
            b, s = ind06(d, pid)
            ult = s["valor"].iloc[-1] if len(s) else None
            html(f"<span class='grande'>{fmt(ult, 0)}</span> <span class='kpi-sub'>/ 10 · basal {fmt(b, 0)}</span>")
            barra_progreso((ult or 0) * 10)
            st.caption(f"Último registro: {fecha(s['fecha'].iloc[-1] if len(s) else None)}")
            etiquetas_instrumento("Prurito")
        with c2, st.container(border=True):
            titulo_tarjeta("Calidad de vida (Skindex-29)", "IND07")
            b, s = ind07(d, pid, "skindex_global")
            ult = s["valor"].iloc[-1] if len(s) else None
            st.plotly_chart(donut(ult, 100, fmt(ult, 0), "#d97706", alto=140), width="stretch", config={"displayModeBar": False}, key="r_q")
            st.caption(f"de 100 · menos es mejor · basal {fmt(b, 0)} · provisional")
            etiquetas_instrumento("Skindex-29")
        with c3, st.container(border=True):
            titulo_tarjeta("Días con aplicación (últimas 4 semanas)", "IND08")
            if adh is None:
                st.markdown("No aplica (solo con MIFUGEL en curso).")
            else:
                html(f"<span class='grande'>{fmt(adh, 0, ' %')}</span>")
                barra_progreso(adh, UMBRAL_ADHERENCIA_BAJA)
            etiquetas_instrumento("Adherencia")
        with c4, st.container(border=True):
            titulo_tarjeta("Satisfacción y avisos", "IND28")
            sat, mot, fsat = ind28(d, pid)
            st.markdown(f"**{sat}**  \n<span class='kpi-sub'>{fecha(fsat)}</span>" if sat else "Sin respuesta",
                        unsafe_allow_html=True)
            if sat and pd.notna(mot):
                st.caption(f"Motivo: {mot}")
            dato_fila("Avisos sin revisar", len(ind10(d, pid)))
            etiquetas_instrumento("Satisfacción")

        c1, c2 = st.columns([2, 1])
        with c1, st.container(border=True):
            titulo_tarjeta("Riesgo predictivo (valores ficticios)", "IND12")   # IND12 e IND13
            r12, r13 = ind12_13(d, pid)
            a, b_ = st.columns(2)
            with a:
                html(f"{punto(COLOR_RIESGO[r12])} Riesgo de progresión <b>{r12}</b>")
            with b_:
                html(f"{punto(COLOR_RIESGO[nivel_abandono(r13)])} Riesgo de abandono <b>{fmt(r13 * 100, 0, ' %')}</b>")
            html(badge(f"{icono('psychology', '1rem')} Predictivo · la plataforma propone y decide el médico", "morado"))
            st.caption("Progresión: CLIPi (Benton et al., 2013). Abandono: modelo que se entrenará con los datos del registro.")
        with c2, st.container(border=True):
            titulo_tarjeta("Alertas")
            al = alertas_paciente(d, pid)
            if not al:
                st.markdown("No hay alertas activas para este paciente.")
            for x in al:
                html(f"<div class='alerta-fila'><div>{punto(x['Semáforo'])}</div><div style='flex:1'><div class='t'>{x['Tipo']}</div>"
                     f"<div class='s'>{x['Motivo']} · {fecha(x['Fecha'])} · {x['Responsable']} · {x['Estado']}</div></div></div>")

    # ---- Evolución: ÚNICO sitio con gráficos de evolución
    with tabs[1]:
        with st.container(border=True):
            titulo_tarjeta("mSWAT respecto a su mejor valor (nadir)", "IND25")
            st.plotly_chart(grafico_mswat_nadir(d, pid), width="stretch", config={"displayModeBar": False}, key="e0")
            st.caption("Línea gris: nadir (mSWAT más bajo desde el basal). Amarillo: 1,10 × nadir. Rojo: 1,25 × nadir (progresión según Olsen et al., 2011).")
        c1, c2 = st.columns(2)
        b_m, s_m = cambios_escala(d, pid, "EFI03")
        b_b, s_b = cambios_escala(d, pid, "EFI01")
        with c1, st.container(border=True):
            titulo_tarjeta("Cambio absoluto de mSWAT", "IND02")
            st.plotly_chart(grafico_linea(s_m, "absoluto", "puntos", 0), width="stretch", config={"displayModeBar": False}, key="e1")
            titulo_tarjeta("Cambio porcentual de mSWAT", "IND03")
            if b_m:
                st.plotly_chart(grafico_linea(s_m, "porcentual", "%", 0, -50, "−50 %"), width="stretch", config={"displayModeBar": False}, key="e2")
            else:
                st.markdown("No calculable: mSWAT basal 0.")
        with c2, st.container(border=True):
            titulo_tarjeta("Cambio absoluto de %BSA", "IND33")
            st.plotly_chart(grafico_linea(s_b, "absoluto", "puntos porcentuales", 0, color=1), width="stretch", config={"displayModeBar": False}, key="e3")
            titulo_tarjeta("Cambio porcentual de %BSA", "IND04")
            if b_b:
                st.plotly_chart(grafico_linea(s_b, "porcentual", "%", 0, color=1), width="stretch", config={"displayModeBar": False}, key="e4")
            else:
                st.markdown("No calculable: %BSA basal 0.")
        c1, c2, c3 = st.columns(3)
        with c1, st.container(border=True):
            titulo_tarjeta("Prurito (0 a 10)", "IND06")
            b, s = ind06(d, pid)
            st.plotly_chart(grafico_linea(s, "valor", "Prurito (0 a 10)", b, color=2), width="stretch", config={"displayModeBar": False}, key="s1")
        with c2, st.container(border=True):
            titulo_tarjeta("Skindex-29 global (menos es mejor)", "IND07")
            b, s = ind07(d, pid, "skindex_global")
            st.plotly_chart(grafico_linea(s, "valor", "0 a 100", b, color=3), width="stretch", config={"displayModeBar": False}, key="q1")
        with c3, st.container(border=True):
            titulo_tarjeta("EQ-5D-5L, escala visual (más es mejor)", "IND07")
            b, s = ind07(d, pid, "eq5d_eva")
            st.plotly_chart(grafico_linea(s, "valor", "0 a 100", b, color=4), width="stretch", config={"displayModeBar": False}, key="q2")
        with st.container(border=True):
            titulo_tarjeta("Respuesta global", "IND05")
            r = visitas_de(d, pid)[["EVO01", "EFI05"]].dropna()
            st.dataframe(r.rename(columns={"EVO01": "Fecha", "EFI05": "Respuesta global"}), hide_index=True,
                         column_config={"Fecha": st.column_config.DateColumn(format="DD/MM/YYYY")})

    # ---- Síntomas (sin gráfico: el gráfico está en «Evolución»)
    with tabs[2], st.container(border=True):
        titulo_tarjeta("Variación del prurito", "IND06")
        b, s = ind06(d, pid)
        dato_fila("Valor actual (0 a 10)", fmt(s["valor"].iloc[-1] if len(s) else None, 0))
        dato_fila("Valor basal", fmt(b, 0))
        dato_fila("Cambio (actual − basal)", fmt(s["absoluto"].iloc[-1] if len(s) else None, 0, " puntos"))
        st.caption("Escala de 0 a 10 con recuerdo de los últimos 7 días (Phan et al., 2012); semanal los meses 1 a 6 y mensual "
                   "después. La evolución está en la pestaña «Evolución».")

    # ---- Calidad de vida (sin gráficos: están en «Evolución»)
    with tabs[3]:
        c1, c2 = st.columns(2)
        with c1, st.container(border=True):
            titulo_tarjeta("Skindex-29 global (menos es mejor)", "IND07")
            b, s = ind07(d, pid, "skindex_global")
            dato_fila("Valor actual (0 a 100)", fmt(s["valor"].iloc[-1] if len(s) else None, 0))
            dato_fila("Valor basal", fmt(b, 0))
            st.caption("De 0 a 100; una puntuación menor es mejor. Basal, meses 6 y 12 y después anual.")
        with c2, st.container(border=True):
            titulo_tarjeta("EQ-5D-5L, escala visual (más es mejor)", "IND07")
            b, s = ind07(d, pid, "eq5d_eva")
            dato_fila("Valor actual (0 a 100)", fmt(s["valor"].iloc[-1] if len(s) else None, 0))
            dato_fila("Valor basal", fmt(b, 0))

    # ---- Tratamiento
    with tabs[4]:
        c1, c2, c3 = st.columns(3)
        with c1, st.container(border=True):
            titulo_tarjeta("Tratamiento", "IND26")
            st.markdown(f"**{trat}**")
            dato_fila("Duración (sin pausas)", f"{ind26(d, pid)} días")
            dato_fila("Días con aplicación (4 semanas)", fmt(adh, 0, " %") if adh is not None else "no aplica")
            if adh is not None:
                barra_progreso(adh, UMBRAL_ADHERENCIA_BAJA)
        with c2, st.container(border=True):
            titulo_tarjeta("Satisfacción", "IND28")
            sat, mot, fsat = ind28(d, pid)
            st.markdown(f"**{sat}** ({fecha(fsat)})" + (f"  \nMotivo: {mot}" if pd.notna(mot) else "") if sat else "Sin respuesta")
            titulo_tarjeta("Consumo de MIFUGEL", "IND32")
            cons = ind32_paciente(d, pid)
            st.markdown(f"**{fmt(cons, 2)} tubos al mes**" if cons is not None else "Sin dispensaciones")
        with c3, st.container(border=True):
            titulo_tarjeta("Reacciones adversas", "IND09")
            ra, grado, color = ind09(d, pid)
            html(f"{punto(color)} Última visita: grado {grado}<br>"
                 f"<span class='kpi-sub'>{punto('verde')} ninguna o grado 1 · {punto('ambar')} grado 2 · {punto('rojo')} grado 3 o 4</span>")
            if not ra.empty:
                st.dataframe(ra.rename(columns={"EVO01": "Fecha", "SEG03": "Reacción", "SEG04": "Gravedad", "SEG05": "Acción"}),
                             hide_index=True, column_config={"Fecha": st.column_config.DateColumn(format="DD/MM/YYYY")})

    # ---- Datos clínicos
    with tabs[5], st.container(border=True):
        titulo_tarjeta("Datos pendientes y avisos", "IND11")
        vacios, dias, alerta, limite = ind11(d, pid)
        dato_fila("Días desde la última visita", f"{dias} (límite provisional {limite})")
        dato_fila("Campos obligatorios vacíos", vacios)
        av = ind10(d, pid)   # IND10: avisos sin revisar
        if not ve_fotos(st.session_state.get("perfil")):
            av = av.drop(columns=["SEG02"])   # el gestor de datos no ve nada de las fotos del paciente
        if len(av):
            st.dataframe(av.rename(columns={"fecha": "Fecha", "SEG01": "Aviso del paciente", "SEG02": "Foto: motivo"}),
                         hide_index=True, column_config={"Fecha": st.column_config.DateColumn(format="DD/MM/YYYY")})
        else:
            st.markdown("Sin avisos pendientes de revisar.")
        st.caption(f"Datos basales: {p['DEM02']} · diagnóstico {fecha(p['DIA02'])} · variante {p['DIA08']} · "
                   f"N {p['DIA13']} · tratamientos previos: {p['TRA01']}")
    if ve_fotos(st.session_state.get("perfil")):
        with tabs[5], st.container(border=True):
            titulo_tarjeta("Fotos por visita")
            v = visitas_de(d, pid).tail(4)
            fotos_pac = d["app"][(d["app"]["DEM01"] == pid) & d["app"]["SEG02"].notna()].tail(4)
            cols = st.columns(4)
            for col, (_, r) in zip(cols, v.iterrows()):
                with col:
                    html(f"<div class='foto-hueco'>{icono('photo_camera', '1.6rem')}<br>Consulta · {fecha(r['EVO01'])}</div>")
            if len(fotos_pac):
                st.markdown("**Enviadas por el paciente**")
                cols = st.columns(4)
                for col, (_, r) in zip(cols, fotos_pac.iterrows()):
                    with col:
                        html(f"<div class='foto-hueco'>{icono('photo_camera', '1.6rem')}<br>{r['SEG02']} · {fecha(r['fecha'])}</div>")
            st.caption("Fotos estandarizadas de consulta (EFI08, enfermería) y del paciente (SEG02). Los datos ficticios no traen imágenes.")


# --- D4. Pestaña Alertas: una tabla por tipo, con contador y color de gravedad
def pantalla_derm_alertas(d):
    saludo("Alertas", "Un único semáforo con los umbrales acordados. Dentro de cada tipo, primero las rojas y las más recientes.")
    al = todas_las_alertas(d)
    with st.container(border=True):
        titulo_tarjeta("Umbrales del semáforo")
        tarjeta_umbrales()
    cols = st.columns(len(TIPOS_ALERTA))
    for col, (k, nombre, ic) in zip(cols, TIPOS_ALERTA):
        sub = al[al["Código"] == k]
        r_, a_ = int((sub["Semáforo"] == "rojo").sum()), int((sub["Semáforo"] == "ambar").sum())
        fondo, color = (COLOR_GRAVEDAD_ALTA if r_ else COLOR_GRAVEDAD_MEDIA if a_ else ("#eef6ef", "#15803d"))
        with col:
            html(f"<div class='tipo-alerta' style='background:{fondo};border-color:{color}'>"
                 f"<div class='nom' style='color:{color}'>{icono(ic, '1.15rem')} {nombre}</div>"
                 f"<div class='num' style='color:{color}'>{len(sub)}</div>"
                 f"<div class='kpi-sub'>{punto('rojo')} {r_} · {punto('ambar')} {a_}</div></div>")
    st.write("")
    formato = {"Fecha": st.column_config.DateColumn(format="DD/MM/YYYY"), "Nº": st.column_config.NumberColumn(width=50)}
    for k, nombre, ic in TIPOS_ALERTA:
        sub = al[al["Código"] == k][["Paciente", "Semáforo", "Motivo", "Fecha", "Responsable", "Estado"]].copy()
        with st.container(border=True):
            titulo_tarjeta(f"{icono(ic, '1.2rem')} {nombre} · {len(sub)} paciente(s)", k)
            if sub.empty:
                st.markdown("Sin pacientes con esta alerta.")
                continue
            sub["Semáforo"] = sub["Semáforo"].map(TEXTO_SEMAFORO)
            sub.insert(0, "Nº", range(1, len(sub) + 1))
            st.dataframe(sub.style.map(color_semaforo, subset=["Semáforo"]), hide_index=True, width="stretch", column_config=formato)
    st.caption("Estado: todas pendientes. Marcar una alerta como revisada necesita una variable que el Diccionario todavía no tiene.")


def respuesta_confirmada(d, pid):
    """IND05 y criterio de respondedor (EFI05): respuesta completa o parcial confirmada en la visita siguiente.
    DEDUCCIÓN: se da por confirmada si la visita siguiente mantiene RC/RP o el mSWAT sigue ≤ 50 % del basal."""
    v = visitas_de(d, pid).reset_index(drop=True)
    b, _ = cambios_escala(d, pid, "EFI03")
    r = v[v["EFI05"].notna()]
    if r.empty:
        return None, None, None
    i = r.index[-1]
    resp = v.loc[i, "EFI05"]
    if resp not in CATEGORIAS_RESPUESTA:
        return resp, "no aplica", v.loc[i, "EVO01"]
    if i + 1 >= len(v):
        return resp, "pendiente de confirmar en la visita siguiente", v.loc[i, "EVO01"]
    sig = v.loc[i + 1]
    ok = sig["EFI05"] in CATEGORIAS_RESPUESTA or (b and pd.notna(sig["EFI03"]) and sig["EFI03"] <= 0.5 * b)
    return resp, "confirmada en la visita siguiente" if ok else "no confirmada", v.loc[i, "EVO01"]


def grafico_mswat_nadir(d, pid):
    s_ = visitas_de(d, pid)[["EVO01", "EFI03"]].dropna()
    fig = go.Figure(go.Scatter(x=s_["EVO01"], y=s_["EFI03"], mode="lines+markers", name="mSWAT",
                               line=dict(color=COLOR_SERIE[0], width=2.5)))
    if len(s_) >= 2:
        nadir = s_["EFI03"].iloc[:-1].min()
        for y, col, txt in [(nadir, "#6b7280", "nadir"), (nadir * FACTOR_AMBAR_MSWAT, COLOR_SEMAFORO["ambar"], "1,10 × nadir"),
                            (nadir * FACTOR_EMPEORAMIENTO_MSWAT, COLOR_SEMAFORO["rojo"], "1,25 × nadir")]:
            fig.add_hline(y=y, line=dict(color=col, dash="dash", width=1.4), annotation_text=txt, annotation_position="top left")
    fig.update_layout(yaxis_title="mSWAT (puntos)", showlegend=False)
    return estilo_figura(fig, 280)


# ------------------------------------------------------- Paciente
TEXTO_RESPUESTA = {
    "Respuesta completa": "Las lesiones han desaparecido.",
    "Respuesta parcial": "Sus lesiones se han reducido al menos a la mitad.",
    "Enfermedad estable": "Las lesiones se mantienen parecidas.",
    "Progresión": "Las lesiones han aumentado. Su dermatólogo lo comentará con usted.",
    "Recaída": "Las lesiones han vuelto a aparecer. Su dermatólogo lo comentará con usted.",
}


def pantalla_paciente(d, seccion):
    pid = st.session_state.get("paciente") or d["pacientes"]["DEM01"].iloc[0]   # cada paciente ve solo sus datos
    p = d["pacientes"].set_index("DEM01").loc[pid]
    estadio, trat = ind01(d, pid)
    resp, f_resp = ind05(d, pid)
    adh = ind08_4sem(d, pid)
    v = visitas_de(d, pid)
    saludo("Hola", "Aquí puede consultar cómo evoluciona y cómo va su tratamiento.")

    k1, k2, k3, k4 = st.columns(4)
    with k1:
        kpi("person", "Mi estado actual", f"Estadio {estadio}", f"Última revisión: {fecha(v['EVO01'].max())}", "azul")
    with k2:
        kpi("medication", "Tratamiento actual", p["TRA02"], f"Desde: {fecha(p['TRA05'])}", "verde")
    with k3:
        corto = {"Respuesta completa": "Sin lesiones", "Respuesta parcial": "Mejoría clara", "Enfermedad estable": "Estable",
                 "Progresión": "Han aumentado", "Recaída": "Han reaparecido"}
        kpi("stethoscope", "Última valoración", corto.get(resp, "Pendiente"),
            f"{TEXTO_RESPUESTA.get(resp, '')} {fecha(f_resp)}" if resp else "Aún no hay valoración", "morado")
    with k4:
        kpi("calendar_month", "Días con aplicación", fmt(adh, 0, " %") if adh is not None else "—",
            "en las últimas 4 semanas" if adh is not None else "Solo para el gel MIFUGEL", "naranja")

    st.write("")
    if seccion == "Inicio":
        c1, c2 = st.columns([1.3, 1])
        with c1, st.container(border=True):
            titulo_tarjeta("¿Cómo me encuentro?")
            b, s = ind06(d, pid)
            # Para el paciente se muestra la media de cada mes (los registros semanales oscilan mucho)
            s_mes = s.set_index("fecha")["valor"].resample("MS").mean().dropna().reset_index()
            g, n_ = st.columns([2.2, 1])
            with g:
                st.caption("Intensidad del picor de 0 (nada) a 10 (el peor), en los últimos 7 días. El gráfico muestra la media de cada mes.")
                st.plotly_chart(grafico_linea(s_mes, "valor", "Picor", b, color=0, alto=240), width="stretch", config={"displayModeBar": False}, key="p1")
            with n_:
                ult = s.iloc[-1] if len(s) else None
                html(f"<div class='kpi' style='background:{TEMA['azul'][0]};flex-direction:column;align-items:flex-start'>"
                     f"<div><span class='grande'>{fmt(ult['valor'] if ult is not None else None, 0)}</span> / 10</div>"
                     f"<div class='kpi-sub'>Último registro ({fecha(ult['fecha'] if ult is not None else None)})</div></div>")
                st.write("")
                dif = ult["absoluto"] if ult is not None else None
                flecha = "↓" if dif is not None and dif < 0 else ("↑" if dif is not None and dif > 0 else "=")
                html(f"<div class='kpi' style='background:{TEMA['verde'][0] if (dif or 0) <= 0 else TEMA['naranja'][0]};"
                     f"flex-direction:column;align-items:flex-start;min-height:70px'><b>{flecha} {fmt(dif, 0)}</b>"
                     f"<div class='kpi-sub'>respecto al principio</div></div>")
        with c2, st.container(border=True):
            titulo_tarjeta("Mi tratamiento")
            html(f"<div style='display:flex;gap:1rem;align-items:center'><div>{icono('sanitizer', '3rem')}</div>"
                 f"<div><div style='font-size:1.3rem;font-weight:700'>{p['TRA02']}</div>"
                 f"<div>{'Aplicación: ' + p['TRA04'] if pd.notna(p['TRA04']) else ''}</div></div></div>")
            st.divider()
            if adh is None:
                st.markdown("El registro diario de aplicación es solo para el gel MIFUGEL.")
            else:
                dato_fila("Días con aplicación (últimas 4 semanas)", fmt(adh, 0, " %"))
                barra_progreso(adh)
                if adh < UMBRAL_ADHERENCIA_BAJA:
                    st.markdown("Si le cuesta aplicarlo, coméntelo con su equipo médico: pueden ayudarle.")

        c1, c2, c3 = st.columns(3)
        with c1, st.container(border=True):
            titulo_tarjeta("Cuánto le afecta la piel")
            b, s = ind07(d, pid, "skindex_global")
            ult = s["valor"].iloc[-1] if len(s) else None
            st.plotly_chart(donut(ult, 100, fmt(ult, 0), "#5b9cf0", alto=160), width="stretch", config={"displayModeBar": False}, key="p2")
            st.caption(f"De 0 a 100, menos es mejor. Al empezar: {fmt(b, 0)}.")
        with c2, st.container(border=True):
            titulo_tarjeta("Última valoración de su dermatólogo")
            st.markdown(f"**{TEXTO_RESPUESTA.get(resp, resp)}**  \n{fecha(f_resp)}" if resp else "Todavía no hay valoración.")
            titulo_tarjeta("Su opinión sobre el tratamiento")
            sat, mot, fsat = ind28(d, pid)
            st.markdown(f"{sat}" + (f" (motivo: {mot.lower()})" if pd.notna(mot) else "") if sat else "Aún no ha respondido.")
        with c3, st.container(border=True):
            titulo_tarjeta("Mis citas y cuestionarios")
            dato_fila("Última revisión", fecha(v["EVO01"].max()))
            dato_fila("Próxima cita", "la verá aquí cuando el hospital la registre")
            retraso = cuestionario_retraso(d, pid)
            dato_fila("Cuestionarios pendientes", "1 (calidad de vida, satisfacción y gastos)" if retraso else "Ninguno")
            b4, s4 = cambios_escala(d, pid, "EFI01")
            if b4 and len(s4):
                dato_fila("Piel afectada respecto al inicio", f"{fmt(s4['porcentual'].iloc[-1], 0, ' %')}")

        c1, c2 = st.columns([1.2, 1])
        with c1, st.container(border=True):
            titulo_tarjeta("Enviar una foto a su equipo")
            html(f"<div class='kpi' style='background:{TEMA['rojo'][0]};min-height:50px'>{icono('emergency')} "
                 "<div>Esto no es un canal de urgencias. Si algo es urgente, acuda a urgencias o llame al 112.</div></div>")
            foto = st.file_uploader("Foto de la lesión (JPG)", type=["jpg", "jpeg"], key="pac_foto")
            st.selectbox("Motivo", ["Lesión nueva", "Empeoramiento", "Reacción en la zona tratada"], index=None,
                         placeholder="Elija el motivo", key="pac_foto_motivo")
            if foto is not None:
                st.success("La app ha comprobado la nitidez, la luz y el encuadre: la foto es válida. Su equipo la revisará en 2 días laborables.")
            st.caption("Demostración: la foto no se envía ni se guarda.")
        with c2, st.container(border=True):
            titulo_tarjeta("Mis avisos enviados")
            a = d["app"][(d["app"]["DEM01"] == pid) & ((d["app"]["SEG01"] != "Ninguno") | d["app"]["SEG02"].notna())].tail(5)
            pend = set(ind10(d, pid)["fecha"])
            if a.empty:
                st.markdown("No ha enviado avisos.")
            for _, r in a.iloc[::-1].iterrows():
                txt = r["SEG02"] if pd.notna(r["SEG02"]) else r["SEG01"]
                estado = "Pendiente de revisar" if r["fecha"] in pend else "Revisado por su equipo"
                dato_fila(f"{fecha(r['fecha'])} · {txt}", estado)

        c1, = st.columns(1)
        with c1, st.container(border=True):
            titulo_tarjeta("Recomendaciones")
            html(f"<div class='kpi' style='background:{TEMA['naranja'][0]};min-height:60px'>{icono('error')} Avise desde la app si nota más picor, "
                 "lesiones nuevas o molestias con el tratamiento.</div>")
            st.write("")
            html(f"<div class='kpi' style='background:{TEMA['azul'][0]};min-height:60px'>{icono('info')} Mantenga el tratamiento y "
                 "complete los cuestionarios cuando la app se lo pida.</div>")

    elif seccion == "Mi evolución":
        st.caption("Las líneas muestran cuánto ha cambiado desde el principio. Por debajo de 0 significa que ha mejorado.")
        c1, c2 = st.columns(2)
        with c1, st.container(border=True):
            titulo_tarjeta("Gravedad de las lesiones (cambio en %)")
            b, s = cambios_escala(d, pid, "EFI03")
            if b:
                st.plotly_chart(grafico_linea(s, "porcentual", "Cambio (%)", 0), width="stretch", config={"displayModeBar": False}, key="pe1")
            else:
                st.markdown("No se puede calcular todavía.")
        with c2, st.container(border=True):
            titulo_tarjeta("Superficie de piel afectada (cambio en %)")
            b, s = cambios_escala(d, pid, "EFI01")
            if b:
                st.plotly_chart(grafico_linea(s, "porcentual", "Cambio (%)", 0, color=1), width="stretch", config={"displayModeBar": False}, key="pe2")
            else:
                st.markdown("No se puede calcular todavía.")
        c1, c2 = st.columns(2)
        with c1, st.container(border=True):
            titulo_tarjeta("Cuánto le afecta la piel en su vida diaria (menos es mejor)")
            b, s = ind07(d, pid, "skindex_global")
            st.plotly_chart(grafico_linea(s, "valor", "0 a 100", b, color=3), width="stretch", config={"displayModeBar": False}, key="pe3")
        with c2, st.container(border=True):
            titulo_tarjeta("Cómo valora su salud hoy (más es mejor)")
            b, s = ind07(d, pid, "eq5d_eva")
            st.plotly_chart(grafico_linea(s, "valor", "0 a 100", b, color=4), width="stretch", config={"displayModeBar": False}, key="pe4")


# ------------------------------------------------------- Medical
GRUPOS_TRATAMIENTO = {"MIFUGEL": "MIFUGEL", "PUVA": "Fototerapia (PUVA o UVB de banda estrecha)",
                      "UVB de banda estrecha": "Fototerapia (PUVA o UVB de banda estrecha)",
                      "Corticoides tópicos": "Corticoides tópicos"}


def grupo_tratamiento(x):
    return GRUPOS_TRATAMIENTO.get(x, "Otros")


def ind15_confirmada(d, p, meses):
    """IND15: respondedores (RC o RP según Olsen, confirmada en la visita siguiente) / evaluables a los
    `meses` meses del inicio del tratamiento. Evaluable = seguimiento de al menos `meses` meses.
    DEDUCCIÓN: la confirmación se acepta si la visita siguiente mantiene RC/RP o el mSWAT sigue ≤ 50 % del basal."""
    n = r = 0
    for _, f in p.iterrows():
        t0 = f["TRA05"]
        if pd.isna(t0) or (FECHA_CORTE - t0).days < meses * 30.44:
            continue
        n += 1
        v = visitas_de(d, f["DEM01"]).reset_index(drop=True)
        b, _ = cambios_escala(d, f["DEM01"], "EFI03")
        lim = t0 + pd.Timedelta(days=meses * 30.44)
        for i in v.index[:-1]:
            if v.loc[i, "EVO01"] <= lim and v.loc[i, "EFI05"] in CATEGORIAS_RESPUESTA:
                sig = v.loc[i + 1]
                if sig["EFI05"] in CATEGORIAS_RESPUESTA or (b and pd.notna(sig["EFI03"]) and sig["EFI03"] <= 0.5 * b):
                    r += 1
                    break
    return n, r


def efectividad_por_grupo(d, p):
    filas = []
    for (pais, grupo), sub in p.assign(Grupo=p["TRA02"].map(grupo_tratamiento)).groupby(["DEM03", "Grupo"]):
        for m in (6, 12):
            n, r = ind15_confirmada(d, sub, m)
            filas.append({"Cohorte": pais, "Tratamiento": grupo, "Momento": f"{m} meses", "n": n,
                          "tasa": r / n * 100 if n else None, "respondedores": r})
    return pd.DataFrame(filas)


def reacciones_por_tratamiento(d, p):
    """IND17: % de pacientes con al menos una reacción validada por el dermatólogo (SEG03), por tratamiento."""
    v = d["visitas"]
    con = set(v[v["SEG03"].notna() & (v["SEG03"] != "Ninguna")]["DEM01"])
    t = p.assign(Grupo=p["TRA02"].map(grupo_tratamiento), con=p["DEM01"].isin(con))
    g = t.groupby(["DEM03", "Grupo"]).agg(n=("con", "size"), con=("con", "sum")).reset_index()
    g["%"] = g["con"] / g["n"] * 100
    return g


def ind36(d, p):
    """IND36: características basales por cohorte (país y tratamiento). Grupos de menos de 5, ocultos."""
    filas = []
    for (pais, grupo), sub in p.assign(Grupo=p["TRA02"].map(grupo_tratamiento)).groupby(["DEM03", "Grupo"]):
        if len(sub) < MIN_PACIENTES_AGREGADO:
            continue
        bas = [basal_de(visitas_de(d, x), "EVO01", c, sub.set_index("DEM01").loc[x, "DEM07"]) for x in sub["DEM01"] for c in ["EFI01"]]
        msw = [basal_de(visitas_de(d, x), "EVO01", "EFI03", sub.set_index("DEM01").loc[x, "DEM07"]) for x in sub["DEM01"]]
        filas.append({"Cohorte": pais, "Tratamiento": grupo, "Pacientes": len(sub),
                      "Edad (mediana, años)": round(sub["DEM04"].median()),
                      "Hombres (%)": round((sub["DEM05"] == "Hombre").mean() * 100),
                      "Estadio IA a IIA (%)": round(sub["DIA16"].map(lambda e: ORDEN_ESTADIO.index(e) <= 2).mean() * 100),
                      "%BSA basal (mediana)": round(pd.Series(bas, dtype=float).median(), 1),
                      "mSWAT basal (mediana)": round(pd.Series(msw, dtype=float).median(), 1),
                      "Con corticoides previos (%)": round(sub["TRA01"].fillna("").str.contains("Corticoides").mean() * 100),
                      "Tiempo hasta el diagnóstico (mediana, meses)": round(((sub["DIA02"] - sub["DIA03"]).dt.days / 30.44).median(), 1)})
    return pd.DataFrame(filas)


def ind37(d, p):
    """IND37: uso de recursos por paciente y año, por país y tratamiento, en unidades (no en euros)."""
    rec = d["recursos"].groupby("DEM01")[["CAS01", "CAS02", "CAS03_urgencias", "CAS03_ingresos"]].sum()
    tra9 = d["visitas"].groupby("DEM01")["TRA09"].sum()
    desp = d["cuestionarios"].groupby("DEM01")["CAS04"].sum()
    filas = []
    for (pais, grupo), sub in p.assign(Grupo=p["TRA02"].map(grupo_tratamiento)).groupby(["DEM03", "Grupo"]):
        if len(sub) < MIN_PACIENTES_AGREGADO:
            continue
        anios = ((FECHA_CORTE - sub.set_index("DEM01")["DEM07"]).dt.days / 365.25).clip(lower=0.25)
        ids = sub["DEM01"]
        por = lambda serie: round((serie.reindex(ids).fillna(0).values / anios.reindex(ids).values).mean(), 1)
        filas.append({"Cohorte": pais, "Tratamiento": grupo, "Pacientes": len(sub),
                      "Sesiones de fototerapia": por(tra9), "Consultas": por(rec["CAS01"]), "Pruebas": por(rec["CAS02"]),
                      "Urgencias": por(rec["CAS03_urgencias"]), "Ingresos": por(rec["CAS03_ingresos"]),
                      "Desplazamientos al hospital": por(desp)})
    return pd.DataFrame(filas)


def informe_html(titulo, subtitulo, bloques, n_pacientes):
    """Informe descargable (HTML que se abre en el navegador y se imprime como PDF). Sin librerías nuevas."""
    partes = []
    for t, df, nota in bloques:
        tabla = df.to_html(index=False, border=0, na_rep="—") if df is not None and len(df) else "<p>Sin datos.</p>"
        partes.append(f"<h2>{t}</h2>{tabla}<p class='nota'>{nota}</p>")
    estilo = ("body{font-family:Arial,sans-serif;margin:32px;color:#1f2328}h1{margin:0}h2{margin-top:28px;font-size:18px}"
              "table{border-collapse:collapse;width:100%;font-size:13px}th,td{border-bottom:1px solid #d0d7e2;padding:6px;text-align:left}"
              "th{background:#eef3fa}.aviso{background:#fff8e6;border:1px solid #f6d58a;padding:8px 12px;border-radius:8px}"
              ".nota{font-size:12px;color:#4b5563}")
    return (f"<!doctype html><html lang='es'><head><meta charset='utf-8'><title>{titulo}</title><style>{estilo}</style></head><body>"
            f"<h1>{titulo}</h1><p>{subtitulo}</p><p class='aviso'><b>Datos ficticios, solo ilustrativos.</b> Fecha de corte "
            f"{FECHA_CORTE:%d/%m/%Y} · {n_pacientes} pacientes · Generado por Medical · Grupos de menos de "
            f"{MIN_PACIENTES_AGREGADO} pacientes ocultos.</p>{''.join(partes)}</body></html>")


def boton_informe(titulo, subtitulo, bloques, n, nombre, destinatario):
    contenido = informe_html(titulo, subtitulo, bloques, n)
    c1, c2 = st.columns([1.2, 2], vertical_alignment="center")
    with c1:
        st.download_button(f"Generar informe para {destinatario}", contenido.encode("utf-8"), file_name=nombre,
                           mime="text/html", icon=":material/description:", type="primary", width="stretch")
    with c2:
        st.caption(f"Descarga un HTML que se abre en el navegador y se imprime como PDF para enviarlo a {destinatario}. "
                   "Demostración: la plataforma no lo envía.")


def tabla_supuestos(d):
    c = d["costes"]
    claves = ["Consulta de dermatología", "Sesión de PUVA", "Sesión de UVB de banda estrecha", "MIFUGEL (Ledaga 160 µg/g gel, tubo de 60 g)",
              "Consulta médica subsiguiente", "Fotoquimioterapia sistémica (PUVA)", "Fototerapia con UVB", "Urgencias", "Ingreso hospitalario"]
    t = c[c["Recurso"].isin(claves)][["País", "Recurso", "Unidad", "Precio actualizado (€)", "Año del precio actualizado", "Fuente"]].copy()
    t["Año del precio actualizado"] = t["Año del precio actualizado"].str[:4]
    return t.rename(columns={"Precio actualizado (€)": "Precio (€)", "Año del precio actualizado": "Año"})


def ind17_por_grado(d, p):
    """IND17 desglosado por gravedad: % de pacientes según el peor grado registrado."""
    v = d["visitas"][d["visitas"]["DEM01"].isin(p["DEM01"]) & d["visitas"]["SEG03"].notna() & (d["visitas"]["SEG03"] != "Ninguna")]
    peor = v.assign(g=v["SEG04"].str.extract(r"(\d)").astype(float)).groupby("DEM01")["g"].max()
    n = len(p)
    return {"Leve (grado 1)": (peor == 1).sum() / n * 100, "Moderado (grado 2)": (peor == 2).sum() / n * 100,
            "Grave (grado 3 o 4)": (peor >= 3).sum() / n * 100}


def pantalla_medical(d, seccion):
    """Vistas de Medical. Cohortes del registro por país (DEM03): se comparan lado a lado por defecto."""
    saludo("Medical · " + seccion, "Datos de práctica real; no demuestran causalidad. Solo datos agregados, "
           f"mínimo {MIN_PACIENTES_AGREGADO} pacientes por grupo, con fecha de corte {FECHA_CORTE:%d/%m/%Y}.")
    if seccion.startswith("Informe"):
        return pantalla_informe(d, seccion)
    vista = st.segmented_control("Cohortes", ["Comparar España y Portugal", "Solo España", "Solo Portugal"],
                                 default="Comparar España y Portugal", key="vista_cohorte")
    vista = vista or "Comparar España y Portugal"
    paises = COHORTES if vista.startswith("Comparar") else [vista.replace("Solo ", "")]
    p = pacientes_filtrados(d, paises)
    if len(p) < MIN_PACIENTES_AGREGADO:
        st.warning(f"Menos de {MIN_PACIENTES_AGREGADO} pacientes: no se muestran resultados.")
        return
    cohortes = [c for c in COHORTES if c in paises]
    sin_mifugel = [c for c in cohortes if not (p.loc[p["DEM03"] == c, "TRA02"] == "MIFUGEL").any()]

    if seccion == "Inicio":
        with st.container(border=True):
            titulo_tarjeta("Diseño del estudio")
            c1, c2 = st.columns([1.3, 1])
            with c1:
                st.markdown(
                    "- **Registro observacional, multicéntrico y longitudinal** en España y Portugal "
                    "(Documento de trabajo, 3.1).\n"
                    "- **Dos cohortes según el país del centro** (DEM03): España, con MIFUGEL disponible, y "
                    "Portugal, tratada con fototerapia y corticoides tópicos.\n"
                    "- **Tiempo cero:** la confirmación del diagnóstico.\n"
                    "- **Portugal:** fase retrospectiva de 2 años y prospectiva de 12 meses (Documento de trabajo, 4.5).\n"
                    "- **Dos comparaciones:** entre cohortes, ajustada por estadio, extensión y tratamientos previos "
                    "(IND20, exploratoria), y dentro de España, MIFUGEL frente a fototerapia (informe de Acceso).\n"
                    "- **Tamaño previsto:** unos 230 pacientes, 180 en España y 50 en Portugal, en 25 a 30 centros. "
                    "Los datos que se ven son una muestra ficticia de 115 pacientes confirmados en 5 centros.")
                st.caption("Comparar países mezcla el efecto del tratamiento con las diferencias de organización y "
                           "precios (Documento de trabajo, 5.1); por eso la comparación se ajusta y se repite dentro de España.")
            with c2:
                filas = []
                for c in cohortes:
                    sub = p[p["DEM03"] == c]
                    seg = ((FECHA_CORTE - sub["DIA02"]).dt.days / 30.44).median()
                    filas.append({"Cohorte": c, "Pacientes": len(sub), "Centros": sub["DEM02"].nunique(),
                                  "Seguimiento (meses)": round(seg, 1)})
                st.dataframe(pd.DataFrame(filas), hide_index=True, width="stretch")
                st.caption(f"Fecha de corte {FECHA_CORTE:%d/%m/%Y}. Seguimiento: mediana de meses desde la confirmación del diagnóstico (DIA02).")

        ef = efectividad_por_grupo(d, p)
        rx = reacciones_por_tratamiento(d, p)
        for c in cohortes:
            sub = p[p["DEM03"] == c]
            e6 = ef[(ef["Cohorte"] == c) & (ef["Momento"] == "6 meses")]
            e12 = ef[(ef["Cohorte"] == c) & (ef["Momento"] == "12 meses")]
            r_ = rx[rx["DEM03"] == c]
            tasa = lambda e: e["respondedores"].sum() / e["n"].sum() * 100 if e["n"].sum() >= MIN_PACIENTES_AGREGADO else None
            html(f"<div class='titulo-tarjeta' style='margin-top:.6rem'>"
                 f"<span style='color:{COLOR_COHORTE[c]}'>●</span> Cohorte {c}</div>")
            k1, k2, k3, k4 = st.columns(4)
            with k1:
                kpi("group", "Pacientes", len(sub), f"{sub['DEM02'].nunique()} centros", "azul")
            with k2:
                kpi("check_circle", "Efectividad a 6 meses", fmt(tasa(e6), 0, " %"), f"RC o RP confirmada · {int(e6['n'].sum())} evaluables", "verde")
            with k3:
                kpi("check_circle", "Efectividad a 12 meses", fmt(tasa(e12), 0, " %"), f"RC o RP confirmada · {int(e12['n'].sum())} evaluables", "verde")
            with k4:
                kpi("error", "Reacciones validadas", fmt(r_["con"].sum() / r_["n"].sum() * 100, 0, " %"),
                    "pacientes con al menos una, validada por el dermatólogo", "naranja")
        st.write("")
        c1, c2 = st.columns([1.5, 1])
        with c1, st.container(border=True):
            titulo_tarjeta("Efectividad por cohorte y tratamiento", "IND15")
            etiquetas_instrumento("mSWAT")
            g, ocultos = suprimir(ef.dropna(subset=["tasa"]))
            g["x"] = g["Tratamiento"].str.replace(" (PUVA o UVB de banda estrecha)", "<br>(PUVA o UVB)", regex=False) + "<br>" + g["Momento"]
            g["etiqueta"] = g.apply(lambda f: f"{fmt(f['tasa'], 0, ' %')} (n={f['n']})", axis=1)
            st.plotly_chart(grafico_cohortes(g.sort_values(["Tratamiento", "Momento"]), "x", "tasa", "Respuesta confirmada (%)", "etiqueta"),
                            width="stretch", config={"displayModeBar": False}, key="m1")
            st.caption(f"Descriptivo, sin ajustar. Respuesta completa o parcial (Olsen et al., 2011, por mSWAT) confirmada en la visita "
                       f"siguiente, sobre los evaluables a 6 y 12 meses del inicio. La comparación ajustada va en el informe de Acceso. "
                       f"Grupos ocultos por tener menos de {MIN_PACIENTES_AGREGADO} pacientes: {ocultos}.")
        with c2, st.container(border=True):
            titulo_tarjeta("Reacciones adversas por tratamiento", "IND17")
            etiquetas_instrumento("CTCAE")
            g, ocultos = suprimir(rx)
            g = g.rename(columns={"DEM03": "Cohorte"})
            g["x"] = g["Grupo"].str.replace(" (PUVA o UVB de banda estrecha)", "<br>(PUVA o UVB)", regex=False)
            g["etiqueta"] = g.apply(lambda f: f"{fmt(f['%'], 0, ' %')} (n={f['n']})", axis=1)
            st.plotly_chart(grafico_cohortes(g, "x", "%", "% de pacientes", "etiqueta", alto=300),
                            width="stretch", config={"displayModeBar": False}, key="m2")
            st.caption("Pacientes con al menos una reacción validada por el dermatólogo (SEG03).")
        with st.container(border=True):
            titulo_tarjeta("Indicadores clave por cohorte", "IND26")
            filas = []
            for c in cohortes:
                sub = p[p["DEM03"] == c]
                km, _ = ind18(sub)
                adhs = pd.Series([ind08_4sem(d, pid) for pid in sub["DEM01"]], dtype="float").dropna()
                filas.append({"Cohorte": c, "Pacientes": len(sub),
                              "Duración mediana del tratamiento (meses)": round(pd.Series([ind26(d, x) for x in sub["DEM01"]]).median() / 30.44, 1),
                              "Siguen en tratamiento a los 6 meses (%)": round(km[km["t"] <= 6]["s"].iloc[-1] * 100),
                              "Adherencia media a MIFUGEL, últimas 4 semanas (%)": round(adhs.mean()) if len(adhs) >= MIN_PACIENTES_AGREGADO else "no aplica"})
            st.dataframe(pd.DataFrame(filas).astype(str), hide_index=True, width="stretch")
            st.caption("La adherencia solo se mide con el gel MIFUGEL (ADH01), por eso no aplica a la cohorte portuguesa.")
            decision(d, "IND26", "IND18")

    elif seccion == "Evidencia clínica":
        with st.container(border=True):
            titulo_tarjeta("Características basales por cohorte", "IND36")
            st.dataframe(ind36(d, p), hide_index=True, width="stretch")
            st.caption("Para valorar si los grupos son comparables antes de interpretar la comparación ajustada (IND20).")
        c1, c2 = st.columns(2)
        with c1, st.container(border=True):
            titulo_tarjeta("Tiempo hasta el diagnóstico", "IND14")
            filas = []
            for c in cohortes:
                med, n = ind14(p[p["DEM03"] == c])
                filas.append({"Cohorte": c, "Pacientes": n, "Mediana (meses)": round(med, 1) if n >= MIN_PACIENTES_AGREGADO else "oculto"})
            st.dataframe(pd.DataFrame(filas).astype(str), hide_index=True, width="stretch")
            st.caption("Desde el inicio de los síntomas (DIA03, día 1 del mes) hasta el diagnóstico (DIA02).")
            decision(d, "IND14")
        with c2, st.container(border=True):
            titulo_tarjeta("Tiempo desde la sospecha hasta el diagnóstico, por centro", "IND34")
            g, dias = ind34(p)
            g, ocultos = suprimir(g)
            st.dataframe(g.rename(columns={"DEM02": "Centro", "DEM03": "Cohorte", "n": "Pacientes",
                                           "mediana": "Mediana (días)"}), hide_index=True, width="stretch")
            st.caption(f"Pacientes que entraron con sospecha (diagnóstico posterior a la inclusión). "
                       f"Centros ocultos por tener menos de {MIN_PACIENTES_AGREGADO}: {ocultos}.")
            decision(d, "IND34")
        c1, c2 = st.columns(2)
        with c1, st.container(border=True):
            titulo_tarjeta("Adherencia agregada por estadio y país", "IND31")
            etiquetas_instrumento("Adherencia")
            filas = [{"Cohorte": f["DEM03"], "grupo_estadio": f["grupo_estadio"], "adh": ind08(d, f["DEM01"])} for _, f in p.iterrows()]
            t = pd.DataFrame(filas).dropna()
            g = t.groupby(["Cohorte", "grupo_estadio"])["adh"].agg(n="size", media="mean", mediana="median").reset_index()
            g, _ = suprimir(g)
            if g.empty:
                st.markdown("Sin grupos con datos de adherencia.")
            else:
                g["etiqueta"] = g.apply(lambda f: f"{fmt(f['media'], 0, ' %')} (n={f['n']})", axis=1)
                st.plotly_chart(grafico_cohortes(g, "grupo_estadio", "media", "% de días con aplicación (media)", "etiqueta", alto=260),
                                width="stretch", config={"displayModeBar": False}, key="ev1")
            if sin_mifugel:
                st.caption(f"Sin datos en: {', '.join(sin_mifugel)} (la adherencia se registra solo con MIFUGEL).")
            decision(d, "IND31")
        with c2, st.container(border=True):
            titulo_tarjeta("Cambio medio de mSWAT y de calidad de vida", "IND16")
            etiquetas_instrumento("mSWAT", "Skindex-29")
            g, _ = suprimir(por_cohorte(ind16, p, d))
            st.dataframe(g[["Cohorte", "escala", "grupo_estadio", "n", "media", "mediana"]].round(1).rename(columns={
                "escala": "Escala", "grupo_estadio": "Estadio", "n": "Pacientes", "media": "Cambio medio",
                "mediana": "Cambio mediano"}), hide_index=True, width="stretch")
            st.caption("Cambio = último valor − basal. En las dos escalas, un valor negativo es mejoría.")
            decision(d, "IND16")
        with st.container(border=True):
            titulo_tarjeta("Tiempo hasta la respuesta", "IND27")
            curvas, textos = {}, []
            for c in cohortes:
                km, n = ind27(d, p[p["DEM03"] == c])
                curvas[c] = km
                med = mediana_km(km)
                textos.append(f"{c}: mediana {fmt(med, 0, ' semanas') if med else 'no alcanzada'} (n={n})")
            st.plotly_chart(grafico_km_cohortes(curvas, "Semanas desde el inicio del tratamiento", 26, "Estudio 201: 26 semanas",
                                                "Proporción todavía sin respuesta"), width="stretch", config={"displayModeBar": False}, key="ev2")
            st.caption(" · ".join(textos) + ". Referencia: 26 semanas en el estudio 201 (MIFUGEL).")
            decision(d, "IND27")

    elif seccion == "Seguridad":
        with st.container(border=True):
            titulo_tarjeta("Seguridad agregada", "IND17")
            etiquetas_instrumento("CTCAE")
            cols = st.columns(len(cohortes) * 2)
            tipos = []
            for i, c in enumerate(cohortes):
                pct, por_tipo, interr, n = ind17(d, p[p["DEM03"] == c])
                with cols[2 * i]:
                    kpi("error", f"Con reacciones · {c}", fmt(pct, 0, " %"), f"de {n} pacientes", "naranja")
                with cols[2 * i + 1]:
                    kpi("pause_circle", f"Interrupciones · {c}", fmt(interr, 0, " %"), "por reacciones", "rojo")
                tipos.append(por_tipo.assign(Cohorte=c))
            por_tipo, ocultos = suprimir(pd.concat(tipos, ignore_index=True))
            st.plotly_chart(grafico_cohortes(por_tipo, "SEG03", "%", "% de pacientes", alto=300),
                            width="stretch", config={"displayModeBar": False}, key="s1")
            st.caption(f"Tipos de reacción ocultos por tener menos de {MIN_PACIENTES_AGREGADO} pacientes: {ocultos}.")
            decision(d, "IND17")
        with st.container(border=True):
            titulo_tarjeta("Persistencia y motivos de suspensión", "IND18")
            c1, c2 = st.columns([1.4, 1])
            curvas, motivos = {}, []
            for c in cohortes:
                km, mot = ind18(p[p["DEM03"] == c])
                curvas[c] = km
                motivos.append(mot.assign(Cohorte=c))
            with c1:
                st.plotly_chart(grafico_km_cohortes(curvas, "Meses desde el inicio", titulo_y="Siguen en tratamiento"),
                                width="stretch", config={"displayModeBar": False}, key="s2")
            with c2:
                mot, ocultos = suprimir(pd.concat(motivos, ignore_index=True))
                st.dataframe(mot[["Cohorte", "motivo", "n"]].rename(columns={"motivo": "Motivo de suspensión", "n": "Pacientes"}),
                             hide_index=True, width="stretch")
                st.caption(f"Motivos ocultos por tener menos de {MIN_PACIENTES_AGREGADO} pacientes: {ocultos}.")
            decision(d, "IND18")

    elif seccion == "Calidad de los datos":
        with st.container(border=True):
            titulo_tarjeta("Calidad de los datos por centro", "IND24")
            st.dataframe(ind24(d, p).rename(columns={"n": "Pacientes", "País": "Cohorte"}), hide_index=True, width="stretch")
            st.caption("Obligatorios = variables previstas en el Calendario para cada momento. Es un dato por centro, "
                       "no de pacientes, así que no se aplica el mínimo de 5.")
            decision(d, "IND24")


def pantalla_informe(d, seccion):
    p = d["pacientes"].assign(grupo_estadio=d["pacientes"]["DIA16"].map(grupo_estadio))
    if seccion == "Informe de Acceso":
        html(badge(f"{icono('event', '1rem')} Informe anual · lo genera Medical y lo envía a Acceso", "azul"))
        st.info("Valores ficticios hasta que lleguen los datos sintéticos de los tutores (enero de 2027). Los precios del apartado de "
                "supuestos son los reales de la hoja «Costes unitarios» del Excel.")
        t20 = d["ind20"].rename(columns={"estrato": "Estadio", "n_mifugel": "Pacientes con MIFUGEL", "n_fototerapia": "Pacientes con fototerapia",
                                         "respuesta_mifugel_pct": "Respuesta con MIFUGEL (%)", "respuesta_fototerapia_pct": "Respuesta con fototerapia (%)",
                                         "diferencia_pct": "Diferencia (puntos)", "IC95": "IC 95 %"})
        c21, _ = suprimir(por_cohorte(ind21, p, d))
        c21 = c21[["Cohorte", "grupo_estadio", "n", "media", "mediana"]].round(0).rename(columns={
            "grupo_estadio": "Estadio", "n": "Pacientes", "media": "Media (€ por paciente y año)", "mediana": "Mediana (€)"})
        t22 = ind22(d, p)
        t22["Tratamiento"] = t22["TRA02"].map(grupo_tratamiento)
        c22 = t22.groupby(["DEM03", "Tratamiento"]).agg(n=("desplazamientos", "size"), d_=("desplazamientos", "mean"),
                                                         h=("horas_desplazamiento", "mean"), g_=("gastos", "mean"),
                                                         b_=("dias_baja", "mean"), t_=("horas_trabajo", "mean")).reset_index()
        c22, _ = suprimir(c22)
        c22 = c22.round(1).rename(columns={"DEM03": "Cohorte", "n": "Pacientes", "d_": "Desplazamientos/año", "h": "Horas de desplazamiento/año",
                                           "g_": "Gastos del paciente (€/año)", "b_": "Días de baja/año", "t_": "Horas de trabajo perdidas/año"})
        t23 = ind23(d, p)
        c23 = pd.DataFrame([{"Cohorte": c, "Pacientes": int(t23[t23["DEM03"] == c]["basal"].notna().sum()),
                             "Utilidad basal": round(t23[t23["DEM03"] == c]["basal"].mean(), 2),
                             "Utilidad en el último cuestionario": round(t23[t23["DEM03"] == c]["ultima"].mean(), 2)} for c in COHORTES])
        c37 = ind37(d, p)
        sup = tabla_supuestos(d)
        bloques = [
            ("1. Comparación ajustada de la respuesta: MIFUGEL frente a fototerapia (IND20)", t20,
             "Exploratoria: en España MIFUGEL se usa después de la fototerapia. Puntuación de propensión con estadio, extensión y tratamientos previos. Valores ficticios."),
            ("2. Coste para el SNS por paciente y año (IND21)", c21, "Euros. Método MICADOS. En esta demostración, con parámetros ficticios (data/parametros.csv)."),
            ("3. Carga del paciente (IND22)", c22, "Por paciente y año; cinco resultados separados. Preguntas propias, no validadas."),
            ("4. Utilidades EQ-5D-5L (IND23)", c23, "Índice con la tarifa de cada país (aquí, una tarifa ficticia común)."),
            ("5. Uso de recursos por cohorte (IND37)", c37, "Unidades por paciente y año. España y Portugal se comparan en unidades, no en euros."),
            ("Supuestos de precios", sup, "España: MICADOS (Navarro Matilla et al., 2024) en euros de 2020 actualizados con el IPC (factor 1,2277, "
             "dic. 2020 a dic. 2025); MIFUGEL a su precio industrial. Portugal: Portaria n.º 274/2026/1. Tabla completa en la hoja «Costes unitarios»."),
        ]
        boton_informe("Informe anual de Acceso · MIFUGEL", "Datos para el dossier de valor y la nueva solicitud al INFARMED.", bloques,
                      len(p), "informe_acceso_MIFUGEL.html", "Acceso")
        codigos = ["IND20", "IND21", "IND22", "IND23", "IND37", None]
    else:
        html(badge(f"{icono('event', '1rem')} Informe trimestral · lo genera Medical y lo envía a Comercial e Industrial", "azul"))
        pe = p[p["TRA02"] == "MIFUGEL"]
        g19, _ = ind19(pe)
        g19, _ = suprimir(g19)
        g19 = g19.rename(columns={"grupo_estadio": "Estadio", "TRA03": "Régimen", "n": "Pacientes"}).round(1)
        t26 = pd.DataFrame([{"Estadio": f["grupo_estadio"], "dias": ind26(d, f["DEM01"])} for _, f in pe.iterrows()])
        g26 = t26.groupby("Estadio")["dias"].agg(n="size", mediana="median").reset_index()
        g26, _ = suprimir(g26)
        g26 = g26.rename(columns={"n": "Pacientes", "mediana": "Duración mediana (días)"})
        t32 = pd.DataFrame([{"Centro": f["DEM02"], "tubos": d["dispensaciones"].loc[d["dispensaciones"]["DEM01"] == f["DEM01"], "ADH02"].sum()}
                            for _, f in pe.iterrows()])
        g32 = t32.groupby("Centro").agg(n=("tubos", "size"), tubos=("tubos", "sum")).reset_index()
        g32["Tubos por paciente"] = (g32["tubos"] / g32["n"]).round(1)
        g32, _ = suprimir(g32)
        g32 = g32.rename(columns={"n": "Pacientes", "tubos": "Tubos dispensados"})
        bloques = [("Uso en combinación y por estadio (IND19)", g19, "% de pacientes con MIFUGEL por régimen y estadio. Solo España."),
                   ("Duración del tratamiento (IND26)", g26, "Días, mediana por estadio."),
                   ("Consumo de MIFUGEL (IND32)", g32, "Tubos de 60 g dispensados (informe mensual de farmacia).")]
        boton_informe("Informe trimestral de Comercial e Industrial · MIFUGEL", "Uso real para las previsiones de uso y de demanda.",
                      bloques, len(pe), "informe_comercial_industrial_MIFUGEL.html", "Comercial e Industrial")
        codigos = ["IND19", "IND26", "IND32"]
    for (t, df, nota), cod in zip(bloques, codigos):
        with st.container(border=True):
            titulo_tarjeta(t, cod)
            if df is None or df.empty:
                st.markdown("Sin grupos con al menos 5 pacientes.")
            else:
                st.dataframe(df, hide_index=True, width="stretch")
            st.caption(nota)


# ------------------------------------------------------- Formularios (demostración)
# Cada perfil ve sus preguntas separadas por momento de recogida, como en la app real.
# Todo sale del Diccionario (hoja «Diccionario»: pregunta, tipo, unidad y opciones; hoja «Calendario»:
# en qué momento se recoge). El texto de los ítems del Skindex-29 y del EQ-5D-5L no está en el
# Diccionario: sale del Excel «Datos.xlsx» de una compañera (data/escalas_items.csv) y es provisional
# hasta tener la versión validada. Nada se guarda: es una demostración.
#
# Regla de quién rellena cada variable (columna «Registra» del Diccionario):
#   - empieza por el código del perfil       -> lo rellena ese perfil
#   - "...; si no, DER"                      -> DER lo rellena si el centro no tiene enfermería
#   - "PLAT" / "DER valida"                  -> lo calcula o fecha la plataforma (campo gris, no se rellena)
#   - "a partir del informe"                 -> se copia de un informe (Regla 2)

# Pestañas de cada perfil = columnas de la hoja «Calendario»
MOMENTOS_CLINICOS = [("event", "Visita basal", "Basal"), ("event_repeat", "Cada visita", "Cada visita habitual"),
                     ("bolt", "Por evento", "Por evento")]
MOMENTOS_PACIENTE = [("event", "Al empezar", "Basal"), ("today", "Cada día", "App diario"),
                     ("date_range", "Cada semana o mes", "App semanal (meses 1-6) y mensual (7-12)"),
                     ("calendar_month", "Cada 3 o 6 meses", "App trimestral (año 1) y semestral"),
                     ("notifications", "Cuando lo necesite", "Por evento")]
# Finalidad de cada momento de recogida (texto que encabeza cada pestaña)
EXPLICA_MOMENTO = {
    "Basal": "Caracterización inicial del paciente: diagnóstico, estadificación, extensión de las lesiones y tratamientos "
             "previos. Es la referencia con la que se compara la evolución.",
    "Cada visita habitual": "Seguimiento de la extensión de las lesiones, de la evolución clínica y de la seguridad del tratamiento.",
    "Por evento": "Cambios clínicos relevantes: nueva biopsia, cambio de estadio, respuesta al final del ciclo, "
                  "reacción adversa o inicio, cambio o fin del tratamiento.",
}
EXPLICA_PACIENTE = {
    "Basal": "Situación de partida: datos personales, síntomas y calidad de vida al comenzar el seguimiento.",
    "App diario": "Confirmación diaria de la aplicación del tratamiento.",
    "App semanal (meses 1-6) y mensual (7-12)": "Seguimiento de los síntomas y de posibles molestias nuevas. "
                                                "Semanal durante los 6 primeros meses y mensual después.",
    "App trimestral (año 1) y semestral": "Calidad de vida, satisfacción con el tratamiento y repercusión de la enfermedad. "
                                          "Trimestral durante el primer año y semestral después.",
    "Por evento": "Avisos, fotografías y cambios en la situación personal o laboral.",
}
# Regiones y peso de cada región sobre la superficie corporal total (%), según el mSWAT (Olsen et al., 2011)
REGIONES_MSWAT = {"Cabeza": 7, "Cuello": 2, "Tronco anterior": 13, "Brazos": 8, "Antebrazos": 6, "Manos": 5,
                  "Tronco posterior": 13, "Nalgas": 5, "Muslos": 19, "Piernas": 14, "Pies": 7, "Ingles": 1}
FACTOR_MSWAT = {"Mancha": 1, "Placa": 2, "Tumor": 4}
OPCIONES_SKINDEX = ["Nunca", "Rara vez", "Alguna vez", "Seguido", "Siempre"]


def quien_rellena(registra, codigo):
    """'propio', 'sin_enfermeria', 'plataforma' o None, según la columna «Registra»."""
    r = registra.strip()
    if codigo and r.startswith(codigo):
        return "propio"
    if codigo and r.startswith("PAC") and f"{codigo} revisa" in r:
        return "revisa"            # lo responde el paciente en la app y el perfil lo revisa en la visita basal
    if codigo and f"si no, {codigo}" in r:
        return "sin_enfermeria"
    if r.startswith("PLAT"):
        return "plataforma"
    return None


def opciones_de(texto):
    """Separa «A / B / C» en una lista. Quita las aclaraciones entre paréntesis del final."""
    partes = [o.strip() for o in texto.split(" / ") if o.strip()]
    return [re.sub(r"\s*\((?:y fecha|varias)\)$", "", o).strip() for o in partes]


def rango_de(texto):
    m = re.match(r"^(\d+)\s*a\s*(\d+)", texto or "")
    return (int(m.group(1)), int(m.group(2))) if m else (0, None)


def etiqueta(v, paciente):
    """Texto de la pregunta: para el paciente, la pregunta tal cual si existe; si no, el nombre."""
    pregunta = v["Definición o pregunta"]
    texto_app = v.get("Pregunta en la app", "")
    if paciente and texto_app and not texto_app.startswith("Versión oficial"):
        return texto_app               # texto que ve el paciente en la app (columna del Diccionario)
    if paciente and v["Código"] == "EFI07":
        return v["Definición o pregunta"]   # «Intensidad del picor de 0 (nada) a 10 (el peor imaginable)»
    if paciente and "¿" in pregunta:
        p = pregunta[pregunta.index("¿"):]
        return "¿" + p[1:2].upper() + p[2:]
    texto = v["Variable"] + (f" ({v['Unidad']})" if v["Unidad"] and v["Unidad"] not in ("DD-MM-AAAA", "MM-AAAA", "JPG") else "")
    return texto


def ayuda(v):
    """Sin ayuda emergente: el formulario se presenta tal como lo vería el usuario final."""
    return None


def nota_campo(v, modo):
    """Línea bajo cada campo: unidad, momento de recogida y si es escala validada o pregunta propia (revisión)."""
    notas = []
    val = v.get("Validada", "")
    if val and not val.startswith("No aplica"):
        notas.append(val.replace("No (pregunta propia)", "Pregunta propia, no validada").replace("Sí (escala validada)", "Escala validada"))
    if notas:
        st.caption(" · ".join(notas))


def mapa_corporal(clave):
    """EFI02: %BSA por región y tipo de lesión. La plataforma calcula %BSA total y mSWAT (EFI03)."""
    st.caption("Escriba en cada región qué porcentaje de la superficie corporal total ocupa cada tipo de lesión "
               "(1 % ≈ la palma de la mano del paciente con los dedos). La suma de una región no puede superar su máximo.")
    base = pd.DataFrame({"Región": list(REGIONES_MSWAT), "Máximo de la región (%)": list(REGIONES_MSWAT.values()),
                         "Mancha": 0.0, "Placa": 0.0, "Tumor": 0.0})
    t = st.data_editor(base, key=clave, hide_index=True, width="stretch", height=36 * (len(base) + 1) + 3,
                       disabled=["Región", "Máximo de la región (%)"],
                       column_config={k: st.column_config.NumberColumn(f"{k} (%)", min_value=0.0, max_value=19.0, step=0.5)
                                      for k in FACTOR_MSWAT})
    total = t[list(FACTOR_MSWAT)].sum(axis=1)
    excede = t.loc[total > t["Máximo de la región (%)"], "Región"].tolist()
    mswat = sum(t[k].sum() * f for k, f in FACTOR_MSWAT.items())
    html(f"<div class='kpi-sub'>Cálculo automático: <b>%BSA = {total.sum():.1f} %</b> · "
         f"<b>mSWAT = {mswat:.1f}</b> (mancha × 1, placa × 2, tumor × 4)</div>")
    if excede:
        st.warning(f"La superficie supera el máximo de la región en: {', '.join(excede)}.")


def escala_skindex(d, clave, paciente, pref=""):
    items = d["escalas"][d["escalas"]["Escala"] == "CPE01"].assign(Orden=lambda t: t["Orden"].astype(int)).sort_values("Orden")
    st.markdown(f"**{pref}Calidad de vida (Skindex-29)** · en las últimas 4 semanas, ¿con qué frecuencia le ocurre lo siguiente?")
    for _, it in items.iterrows():
        st.radio(f"{it['Orden']}. {it['Texto']}", OPCIONES_SKINDEX, horizontal=True, index=None,
                 key=f"{clave}_sk{it['Orden']}")
    faltan = 29 - len(items)
    if faltan > 0:
        st.caption(f"Ítems {len(items) + 1} a 29: pendientes de incorporar.")


def escala_eq5d(d, clave, paciente, pref=""):
    items = d["escalas"][d["escalas"]["Escala"] == "CPE02"]
    st.markdown(f"**{pref}Salud general (EQ-5D-5L)** · elija una frase en cada apartado.")
    for dim, sub in items.groupby("Dimensión", sort=False):
        st.radio(dim, sub["Opción"].tolist(), index=None, key=f"{clave}_eq_{dim}")
    st.slider("Escala visual: puntúe su salud de hoy de 0 a 100", 0, 100, 50, key=f"{clave}_eq_eva")


def campo(d, v, clave, modo, paciente, perfil, num=None):
    """Pinta un campo del formulario según el tipo de variable del Diccionario. 'num': número de la pregunta."""
    cod, tipo, opc = v["Código"], v["Tipo"], v["Opciones de respuesta"]
    lab, hlp = etiqueta(v, paciente), ayuda(v)
    pref = f"{num}. " if num else ""
    lab = pref + lab
    k = f"{clave}_{cod}"
    if modo == "plataforma":
        st.text_input(lab, value="Cálculo automático", disabled=True, help=hlp, key=k)
        return
    if cod == "CPE01":
        return escala_skindex(d, k, paciente, pref)
    if cod == "CPE02":
        return escala_eq5d(d, k, paciente, pref)
    if cod == "EFI02":
        st.markdown(f"**{lab}**", help=hlp)
        return mapa_corporal(k)
    if cod in ("DIA19", "DIA20"):
        basico, adicionales = opc.split(". Adicionales (varias):")
        st.radio(f"{lab} · criterio básico", opciones_de(basico.replace("Básico:", "")), horizontal=True, index=None, help=hlp, key=k)
        st.multiselect("Criterios adicionales", opciones_de(adicionales), key=k + "_ad", placeholder="Elige uno o varios")
        return
    if cod == "EVO04":
        r = st.radio(lab, ["No", "Sí"], horizontal=True, index=None, help=hlp, key=k)
        if r == "Sí":
            c1, c2 = st.columns(2)
            c1.multiselect("Región", list(REGIONES_MSWAT), key=k + "_reg", placeholder="Regiones del mSWAT")
            c2.multiselect("Tipo de lesión", list(FACTOR_MSWAT), key=k + "_tipo", placeholder="Tipo")
        return
    if cod == "SEG02":
        st.file_uploader(lab, type=["jpg", "jpeg"], help=hlp, key=k)
        c1, c2 = st.columns(2)
        c1.text_input("Zona del cuerpo", key=k + "_zona")
        c2.selectbox("Motivo", opciones_de(opc.replace("Motivo:", "")), index=None, key=k + "_mot", placeholder="Elige el motivo")
        return
    if cod == "CAS03":
        c1, c2, c3 = st.columns(3)
        c1.number_input("Urgencias", 0, step=1, key=k + "_u", help=hlp)
        c2.number_input("Ingresos", 0, step=1, key=k + "_i")
        c3.number_input("Días de hospitalización", 0, step=1, key=k + "_d")
        return
    if cod == "TRA09":
        c1, c2, c3 = st.columns(3)
        c1.number_input("Sesiones realizadas", 0, step=1, key=k + "_r", help=hlp)
        c2.number_input("Sesiones programadas", 0, step=1, key=k + "_p")
        c3.selectbox("Tipo de fototerapia", ["PUVA", "UVB de banda estrecha"], index=None, key=k + "_t", placeholder="Elige")
        return
    if cod == "ADH02":
        c1, c2, c3 = st.columns(3)
        c1.date_input("Fecha de dispensación", value=None, format="DD/MM/YYYY", key=k + "_f", help=hlp)
        c2.number_input("Tubos", 0, step=1, key=k + "_n")
        c3.text_input("Lote", key=k + "_l")
        return
    if cod == "ANA02":
        c1, c2 = st.columns([2, 1])
        c1.number_input(lab, min_value=0.0, value=None, step=1.0, help=hlp, key=k, placeholder="Escribe un número")
        c2.checkbox("No realizado", key=k + "_nr")
        return
    if cod == "TRA06":
        c1, c2 = st.columns([2, 1])
        c1.date_input(lab, value=None, format="DD/MM/YYYY", help=hlp, key=k)
        c2.checkbox("Sigue activo", key=k + "_sa")
        return
    if tipo == "Imagen":
        st.file_uploader(lab, type=["jpg", "jpeg"], help=hlp, key=k)
        return
    if tipo == "Fecha":
        if v["Unidad"] == "MM-AAAA":
            st.text_input(lab, placeholder="MM-AAAA", help=hlp, key=k)
        else:
            st.date_input(lab, value=None, format="DD/MM/YYYY", help=hlp, key=k)
        return
    if tipo.startswith("Numérica"):
        lo, hi = rango_de(opc)
        if cod == "EFI07":
            st.slider(lab, 0, 10, 0, key=k)
        else:
            st.number_input(lab, min_value=lo, max_value=hi, value=None, step=1, help=hlp, key=k, placeholder="Escribe un número")
        return
    if tipo == "Categórica múltiple" or "(varias)" in opc:
        st.multiselect(lab, opciones_de(opc.replace("(varias)", "")), help=hlp, key=k, placeholder="Elige una o varias")
        return
    if tipo.startswith(("Categórica", "Dicotómica")):
        if not opc or opc.startswith("Lista de"):
            st.selectbox(lab, [], index=None, help=hlp, key=k, placeholder=opc or "Elige")
            return
        base = opc.split(",")[0] if cod == "DIA13" else opc
        ops = opciones_de(base)
        con_fecha = "(y fecha)" in opc
        if len(ops) <= 5 and sum(len(o) for o in ops) < 70:
            r = st.radio(lab, ops, horizontal=True, index=None, help=hlp, key=k)
        else:
            r = st.selectbox(lab, ops, index=None, help=hlp, key=k, placeholder="Elige una opción")
        if con_fecha and r == "Sí":
            st.date_input("Fecha", value=None, format="DD/MM/YYYY", key=k + "_fecha")
        if cod == "DIA13":
            st.caption("Subdivisión a o b según el clon.")
        return
    st.text_input(lab, help=hlp, key=k)


def variables_del_momento(d, codigo, momento):
    """Variables del momento (hoja «Calendario») con quién las rellena para el perfil."""
    cal = d["calendario"].set_index("Código")
    v = d["variables"].copy()
    v["modo"] = v["Registra"].map(lambda r: quien_rellena(r, codigo))
    v = v[v["modo"].notna() & v["Código"].map(lambda c: c in cal.index and cal.loc[c, momento] == "X")]
    return v


def mostrar_condicion(v, clave, paciente):
    """Saltos del formulario: preguntas que dependen de otra respuesta."""
    cod = v["Código"]
    if cod == "SAT02":
        return st.session_state.get(f"{clave}_SAT01") in ("Muy insatisfecho", "Insatisfecho")
    if cod in ("TRA03", "TRA04"):
        return st.session_state.get(f"{clave}_TRA02") == "MIFUGEL"
    if cod == "TRA07":
        return st.session_state.get(f"{clave}_TRA06") is not None
    return True


GRUPOS_DICCIONARIO = ["Demográficos", "Clínicos", "Analíticos", "Escalas", "Tratamiento", "Carga de enfermedad",
                      "Calidad de vida", "Garantía de calidad"]


def clase_registro(registra, codigo):
    """Para un perfil: 'registra', 'confirma' (lo calcula la plataforma y el perfil lo valida) o 'revisa'
    (lo responde el paciente y el perfil lo revisa). Columna «Registra» del Diccionario."""
    r = registra.strip()
    if r.startswith(codigo):
        return "registra"
    if r.startswith("PLAT") and re.search(rf"{codigo} (valida|confirma|puede)", r):
        return "confirma"
    if r.startswith("PAC") and f"{codigo} revisa" in r:
        return "revisa"
    return None


def resumen_formulario(d, perfil, codigo):
    """Tabla con los grupos del Excel y cuántas variables registra, confirma y revisa el perfil."""
    v = d["variables"].assign(clase=d["variables"]["Registra"].map(lambda r: clase_registro(r, codigo)))
    v = v[v["clase"].notna()]
    t = v.pivot_table(index="Grupo", columns="clase", values="Código", aggfunc="count", fill_value=0)
    t = t.reindex([g for g in GRUPOS_DICCIONARIO if g in t.index]).reset_index()
    for c in ["registra", "confirma", "revisa"]:
        if c not in t.columns:
            t[c] = 0
    nombres = {"registra": "Registra" if perfil != "Paciente" else "Responde en la app",
               "confirma": "Confirma (calcula la plataforma)", "revisa": "Revisa (responde el paciente)"}
    cols = ["registra"] + ([c for c in ["confirma", "revisa"] if t[c].sum()] if perfil != "Paciente" else [])
    t = t[["Grupo"] + cols].rename(columns=nombres)
    total = int(v["clase"].eq("registra").sum())
    with st.container(border=True):
        titulo_tarjeta(f"Qué rellena {'el ' + perfil.lower() if perfil != 'Paciente' else 'el paciente'}: {total} variables")
        st.dataframe(t, hide_index=True, width="stretch")
        extra = []
        if "confirma" in cols:
            extra.append(f"confirma {int(v['clase'].eq('confirma').sum())} que calcula la plataforma")
        if "revisa" in cols:
            extra.append(f"revisa {int(v['clase'].eq('revisa').sum())} que responde el paciente")
        inf = int((v["clase"].eq("registra") & v["Registra"].str.contains("informe")).sum())
        if inf:
            extra.append(f"{inf} se copian de informes")
        st.caption("Grupos y recuentos de la columna «Registra» del Diccionario (77 variables)" + (": " + "; ".join(extra) if extra else "") + ".")


def render_formularios(d, perfil):
    """Sección «Formularios»: preguntas reales de cada perfil, separadas por momento de recogida."""
    if not puede_introducir(perfil):
        # Defensa: un perfil de solo lectura nunca llega aquí (no tiene «Formularios» en el menú)
        st.warning("Este perfil es de solo lectura: no puede introducir datos.")
        return
    paciente = perfil == "Paciente"
    codigo = PERMISOS[perfil]["codigo"]
    saludo("Formularios" if not paciente else "Mis cuestionarios", aviso=False)
    momentos = MOMENTOS_PACIENTE if paciente else MOMENTOS_CLINICOS
    # Número de preguntas que rellena el propio perfil en cada momento (va en el nombre de la pestaña)
    n_preg = {col: int((variables_del_momento(d, codigo, col)["modo"] == "propio").sum()) for _, _, col in momentos}

    tabs = st.tabs([f":material/{ic}: {nombre} ({n_preg[col]})" for ic, nombre, col in momentos])
    for tab, (_, nombre, col) in zip(tabs, momentos):
        with tab:
            html(f"<div class='finalidad'>{EXPLICA_PACIENTE.get(col, '') if paciente else EXPLICA_MOMENTO.get(col, '')}</div>")
            v = variables_del_momento(d, codigo, col)
            if paciente and col == "Por evento":
                v = v[v["Código"] != "SAT02"]          # va con SAT01, en «Cada 3 o 6 meses»
            if paciente and col == "App trimestral (año 1) y semestral":
                sat02 = d["variables"][d["variables"]["Código"] == "SAT02"].assign(modo="propio")
                i = v.index[v["Código"] == "SAT01"]
                v = pd.concat([v.loc[:i[0]], sat02, v.loc[i[0]:].iloc[1:]]) if len(i) else v
            clave = f"f_{perfil}_{col}"
            valida = v[(v["modo"] == "plataforma") & v["Registra"].str.contains(f"{codigo} (?:valida|confirma|puede)", regex=True)]
            plataforma = v[(v["modo"] == "plataforma") & ~v.index.isin(valida.index)]
            propias = v[v["modo"] == "propio"]
            sin_enf = v[v["modo"] == "sin_enfermeria"]
            revisa = v[v["modo"] == "revisa"]
            if not paciente and len(plataforma):
                html("<div class='kpi-sub'><b>Registro automático de la plataforma:</b> "
                     + " · ".join(f"{r['Variable']}" for _, r in plataforma.iterrows()) + "</div>")
            if propias.empty and sin_enf.empty:
                st.markdown("Nada que rellenar en este momento.")
            num = 0
            propias = propias.assign(Bloque=propias["Grupo"] + propias["Subgrupo"].map(lambda x: f" · {x}" if x else ""))
            for grupo, sub in propias.groupby("Bloque", sort=False):
                with st.container(border=True):
                    if not paciente or len(propias["Bloque"].unique()) > 1:
                        titulo_tarjeta(grupo)
                    for _, fila in sub.iterrows():
                        if mostrar_condicion(fila, clave, paciente):
                            num += 1
                            campo(d, fila, clave, fila["modo"], paciente, perfil, num)
                            nota_campo(fila, fila["modo"])
            # Los datos calculados que el dermatólogo valida van al final, en gris
            if len(valida):
                with st.container(border=True):
                    titulo_tarjeta("Cálculo automático pendiente de validación")
                    for _, fila in valida.iterrows():
                        st.checkbox(f"Validar: {fila['Variable']}",
                                    key=f"{clave}_{fila['Código']}_val")
            if len(revisa):
                with st.container(border=True):
                    titulo_tarjeta("Respondido por el paciente en la app · pendiente de revisar")
                    for _, fila in revisa.iterrows():
                        st.checkbox(f"Revisado: {fila['Variable']}", key=f"{clave}_{fila['Código']}_rev")
            if len(sin_enf):
                with st.expander(f"Registro de enfermería (centros sin enfermería) · {len(sin_enf)}", icon=":material/medical_services:"):
                    for _, fila in sin_enf.iterrows():
                        num += 1
                        campo(d, fila, clave, "propio", paciente, perfil, num)
            if propias.shape[0] or sin_enf.shape[0]:
                if st.button("Guardar", key=f"{clave}_guardar", type="primary", icon=":material/save:"):
                    st.success("Registro completado (versión de demostración: los datos no se almacenan).")


# =============================================================================
# 5. ARRANQUE: inicio de sesión y menú según el perfil
# =============================================================================

# ------------------------------------------------------- Enfermería: revisión de fotos
def dias_laborables(desde, hasta):
    """Días laborables (lunes a viernes) entre dos fechas, sin contar el día de inicio. Sin festivos."""
    return max(len(pd.bdate_range(desde + pd.Timedelta(days=1), hasta)), 0)


def fotos_pendientes(d):
    """Fotos enviadas por el paciente (SEG02) pendientes de revisar por enfermería, desde la última visita.
    Ordenadas de más a menos días esperando."""
    filas = []
    for pid in d["pacientes"]["DEM01"]:
        av = ind10(d, pid)
        for _, a in av[av["SEG02"].notna()].iterrows():
            dias = dias_laborables(a["fecha"], FECHA_CORTE)
            filas.append({"Paciente": pid, "Fecha de envío": a["fecha"], "Motivo de la foto": a["SEG02"],
                          "Aviso del paciente": a["SEG01"] if a["SEG01"] != "Ninguno" else "",
                          "Días laborables esperando": dias,
                          "Plazo": "● Fuera de plazo" if dias > PLAZO_REVISION_FOTOS else "● Dentro de plazo"})
    t = pd.DataFrame(filas)
    return t.sort_values("Días laborables esperando", ascending=False).reset_index(drop=True) if not t.empty else t


def pantalla_enf_fotos(d):
    """Bandeja de enfermería: fotos del paciente pendientes de revisar. Solo consulta: el resultado de la
    revisión (pasarla o no al dermatólogo) no tiene variable en el Diccionario todavía."""
    saludo("Revisión de fotos", f"Fotos enviadas por los pacientes desde la app. Plazo de revisión: "
           f"{PLAZO_REVISION_FOTOS} días laborables. Las importantes o preocupantes pasan al dermatólogo.")
    if not ve_fotos(st.session_state.get("perfil")):
        st.warning("Este perfil no puede ver las fotos del paciente.")
        return
    t = fotos_pendientes(d)
    fuera = int((t["Plazo"] == "● Fuera de plazo").sum()) if not t.empty else 0
    k1, k2 = st.columns(2)
    with k1:
        kpi("photo_camera", "Fotos pendientes de revisar", len(t), "enviadas por los pacientes del centro", "azul")
    with k2:
        kpi("schedule", "Fuera de plazo", fuera, f"Más de {PLAZO_REVISION_FOTOS} días laborables", "rojo" if fuera else "verde")
    st.write("")
    with st.container(border=True):
        titulo_tarjeta("Bandeja de revisión", "IND10")
        if t.empty:
            st.markdown("No hay fotos pendientes de revisar.")
        for i, r in t.head(8).iterrows():
            clave = f"rev_{r['Paciente']}_{r['Fecha de envío']:%Y%m%d}"
            estado = st.session_state.get(clave)
            c1, c2, c3 = st.columns([0.8, 2.2, 1.6], vertical_alignment="center")
            with c1:
                html(f"<div class='foto-hueco' style='height:84px'>{icono('photo_camera', '1.5rem')}<br>miniatura</div>")
            with c2:
                html(f"<b>{r['Paciente']}</b> · {r['Motivo de la foto']} · enviada el {fecha(r['Fecha de envío'])}<br>"
                     f"<span class='kpi-sub'>Zona del mapa corporal: no registrada en los datos ficticios · "
                     f"{r['Días laborables esperando']} días laborables esperando</span><br>"
                     f"<span style='{color_semaforo(r['Plazo'])}'>{r['Plazo']}</span>")
            with c3:
                if estado:
                    html(badge(estado, "verde" if "sin hallazgos" in estado else "naranja"))
                else:
                    b1, b2 = st.columns(2)
                    if b1.button("Pasa al dermatólogo", key=clave + "_d", width="stretch"):
                        st.session_state[clave] = "Pasada al dermatólogo"
                        st.rerun()
                    if b2.button("Sin hallazgos", key=clave + "_s", width="stretch"):
                        st.session_state[clave] = "Revisada sin hallazgos"
                        st.rerun()
            st.divider()
        st.caption("Ordenadas por días esperando (laborables, sin festivos). Demostración: el resultado de la revisión no se guarda, "
                   "porque el Diccionario aún no tiene esa variable. Los datos ficticios no traen imágenes.")
    with st.container(border=True):
        titulo_tarjeta("Lo que registra enfermería")
        st.markdown("- Fotos estandarizadas de consulta (EFI08)\n- Sesiones de fototerapia (TRA09)\n"
                    "- Dispensaciones del informe mensual de farmacia (ADH02)\n- Consultas, pruebas, urgencias e ingresos (CAS01 a CAS03)")
        st.caption("Se rellenan en «Formularios». Si el centro no tiene enfermería, los registra el dermatólogo.")


# ------------------------------------------------------- Dermatólogo: pacientes en sospecha (IND35, IND34)
def pantalla_sospecha(d):
    saludo("Pacientes en sospecha", "Pacientes incluidos con sospecha de micosis fungoide, pendientes de confirmar o descartar.")
    t = ind35(d)
    c1, c2 = st.columns([1.6, 1])
    with c1, st.container(border=True):
        titulo_tarjeta("Pacientes en sospecha", "IND35")
        if t.empty:
            st.markdown("No hay pacientes en sospecha.")
        else:
            t.insert(0, "Nº", range(1, len(t) + 1))
            st.dataframe(t, hide_index=True, width="stretch",
                         column_config={"Fecha de inclusión": st.column_config.DateColumn(format="DD/MM/YYYY"),
                                        "Nº": st.column_config.NumberColumn(width=50)})
            st.caption("Primero los que llevan más días. Algoritmo ISCL/EORTC (DIA18): 4 puntos o más apoyan el diagnóstico "
                       "de MF precoz; es un apoyo y decide el dermatólogo. Vacío = faltan datos de la biopsia.")
        decision(d, "IND35")
    with c2, st.container(border=True):
        titulo_tarjeta("Tiempo desde la sospecha hasta el diagnóstico", "IND34")
        g, dias = ind34(d["pacientes"])
        html(f"<span class='grande'>{fmt(dias.median(), 0)}</span> <span class='kpi-sub'>días (mediana, todos los centros; "
             f"n = {len(dias)})</span>")
        st.dataframe(g.drop(columns="DEM03").rename(columns={"DEM02": "Centro", "n": "Pacientes", "mediana": "Mediana (días)"}),
                     hide_index=True, width="stretch")
        st.caption("Pacientes que entraron con sospecha y ya tienen el diagnóstico confirmado.")
        decision(d, "IND34")


# ------------------------------------------------------- Gestor de datos: calidad por centro y consultas (IND24, CAL03)
PREVISION_ANUAL_CENTRO = 8   # referencia: mínimo de pacientes elegibles al año del estudio de viabilidad (guion, Irene)


def pantalla_gd_calidad(d):
    saludo("Calidad por centro", "Campos completados, seguimientos, pacientes incluidos frente a lo previsto y consultas de calidad. "
           "Sin fotos ni resultados clínicos.")
    p = d["pacientes"]
    t = ind24(d, p).rename(columns={"n": "Pacientes", "País": "Cohorte"})
    inc = pd.concat([p, d["sospecha"]])
    ult12 = inc[inc["DEM07"] > FECHA_CORTE - pd.Timedelta(days=365)].groupby("DEM02").size()
    cq = d["consultas"]
    abiertas = cq[cq["estado"] == "abierta"].groupby("DEM02").size()
    t["Incluidos en 12 meses"] = t["Centro"].map(ult12).fillna(0).astype(int)
    t["Previstos al año"] = PREVISION_ANUAL_CENTRO
    t["Inclusión frente a lo previsto (%)"] = (t["Incluidos en 12 meses"] / PREVISION_ANUAL_CENTRO * 100).round(0)
    t["Consultas abiertas"] = t["Centro"].map(abiertas).fillna(0).astype(int)
    with st.container(border=True):
        titulo_tarjeta("Calidad de los datos e inclusión por centro", "IND24")
        st.dataframe(t, hide_index=True, width="stretch")
        st.caption(f"Previsión de referencia: {PREVISION_ANUAL_CENTRO} pacientes elegibles al año por centro (mínimo del estudio de viabilidad); "
                   "la previsión real de cada centro saldrá de ese estudio. A los 6 meses de inclusión, si un centro no llega, se decide "
                   "si se añaden centros o se alarga la inclusión. Es un dato por centro: no se aplica el mínimo de 5 pacientes.")


def pantalla_gd_consultas(d):
    saludo("Consultas de calidad", "La plataforma genera la consulta; el gestor de datos la revisa y la cierra cuando el centro responde (CAL03).")
    cq = d["consultas"].copy()
    with st.container(border=True):
        titulo_tarjeta("Abiertas y resueltas por motivo")
        g = cq.pivot_table(index="motivo", columns="estado", values="consulta", aggfunc="count", fill_value=0).reset_index()
        st.dataframe(g.rename(columns={"motivo": "Motivo", "abierta": "Abiertas", "resuelta": "Resueltas"}), hide_index=True, width="stretch")
    with st.container(border=True):
        titulo_tarjeta("Consultas abiertas")
        ab = cq[cq["estado"] == "abierta"].sort_values("fecha_apertura")
        for _, r in ab.iterrows():
            clave = f"cq_{r['consulta']}"
            c1, c2 = st.columns([3, 1], vertical_alignment="center")
            with c1:
                html(f"<b>{r['consulta']}</b> · {r['DEM02']} · paciente {r['DEM01']} · variable {r['variable']} · motivo: {r['motivo']}"
                     f"<br><span class='kpi-sub'>Abierta el {fecha(r['fecha_apertura'])} · "
                     f"{(FECHA_CORTE - r['fecha_apertura']).days} días</span>")
            with c2:
                if st.session_state.get(clave):
                    html(badge("Cerrada", "verde"))
                elif st.button("Cerrar consulta", key=clave + "_b", width="stretch"):
                    st.session_state[clave] = True
                    st.rerun()
        st.caption("Demostración: cerrar una consulta no se guarda. Revisión mensual (Diccionario, CAL03).")
    with st.container(border=True):
        titulo_tarjeta("Abrir una consulta manual")
        c1, c2, c3 = st.columns(3)
        c1.selectbox("Centro", sorted(d["pacientes"]["DEM02"].unique()), key="cq_centro")
        c2.selectbox("Motivo", ["faltante", "duplicado", "fecha incompatible", "fuera de rango"], key="cq_motivo")
        c3.text_input("Variable", placeholder="Código, por ejemplo DIA03", key="cq_var")
        if st.button("Abrir consulta", icon=":material/add:", type="primary"):
            st.success("Consulta abierta (demostración: no se guarda).")


# ------------------------------------------------------- Gestor de datos: datos registrados (solo lectura)
# Propuesta de Yaiza (10/12/2026, pendiente de confirmar en grupo): el gestor de datos solo ve los datos que
# introducen el paciente, enfermería y el dermatólogo. No ve indicadores, resultados ni la parte de Medical.
TABLAS_GD = {
    "Datos basales y tratamiento": "pacientes",
    "Pacientes en sospecha": "sospecha",
    "Visitas (dermatólogo y enfermería)": "visitas",
    "App: prurito y avisos": "app",
    "App: confirmación diaria de la aplicación": "adherencia",
    "App: cuestionarios": "cuestionarios",
    "Dispensaciones": "dispensaciones",
    "Recursos sanitarios": "recursos",
}


def pantalla_gd_datos(d):
    saludo("Datos registrados", "Solo lectura. Datos tal como los introducen el paciente, enfermería y el dermatólogo, "
           "sin indicadores ni resultados.")
    nombre = st.selectbox("Tabla", list(TABLAS_GD))
    t = d[TABLAS_GD[nombre]].copy()
    if "SEG02" in t.columns and not ve_fotos(st.session_state.get("perfil")):
        t = t.drop(columns=["SEG02"])          # el gestor de datos no ve nada de las fotos del paciente
    pac = pd.concat([d["pacientes"], d["sospecha"]])
    f1, f2 = st.columns([1, 1])
    with f1:
        centros = st.multiselect("Centro", sorted(pac["DEM02"].dropna().unique()), placeholder="Todos")
    with f2:
        busca = st.text_input("Paciente", placeholder="Buscar…")
    if centros:
        t = t[t["DEM01"].isin(pac.loc[pac["DEM02"].isin(centros), "DEM01"])]
    if busca:
        t = t[t["DEM01"].str.contains(busca.strip(), case=False)]
    nombres = d["variables"].set_index("Código")["Variable"].to_dict()
    renombrar = {c: f"{c} · {nombres[c]}" for c in t.columns if c in nombres}
    renombrar.update({"fecha": "Fecha de registro (PLAT)"})
    config = {c: st.column_config.DateColumn(format="DD/MM/YYYY") for c in t.columns
              if pd.api.types.is_datetime64_any_dtype(t[c])}
    config = {renombrar.get(c, c): v_ for c, v_ in config.items()}
    with st.container(border=True):
        titulo_tarjeta(f"{nombre} · {len(t)} registros")
        st.dataframe(t.rename(columns=renombrar), hide_index=True, width="stretch", height=460, column_config=config)
        st.caption("Celdas vacías = dato no registrado (nunca cero). Los ítems del Skindex-29 (CPE01_01 a CPE01_29) y las "
                   "dimensiones del EQ-5D-5L (CPE02_…) van en columnas separadas.")


# Menú de cada perfil: {opción: (icono, función que pinta la pantalla)}.
# «Formularios» solo se añade a los perfiles que pueden introducir datos (PERMISOS).
def _medical(seccion):
    return lambda d: pantalla_medical(d, seccion)


def _paciente(seccion):
    return lambda d: pantalla_paciente(d, seccion)


VISTAS_CLINICAS = {"Inicio": ("home", pantalla_derm_inicio), "Mis pacientes": ("group", pantalla_derm_pacientes),
                   "Alertas": ("notifications", pantalla_derm_alertas)}
VISTAS_MEDICAL = {"Inicio": ("home", _medical("Inicio")), "Evidencia clínica": ("bar_chart", _medical("Evidencia clínica")),
                  "Seguridad": ("shield", _medical("Seguridad")),
                  "Informe de Acceso": ("euro", _medical("Informe de Acceso")),
                  "Informe Comercial e Industrial": ("inventory_2", _medical("Informe Comercial e Industrial")),
                  "Calidad de los datos": ("fact_check", _medical("Calidad de los datos"))}

MENUS = {
    # IND35 (pacientes en sospecha) solo tiene como cliente al dermatólogo (hoja «Indicadores»)
    "Dermatólogo": {**VISTAS_CLINICAS, "Pacientes en sospecha": ("person_search", pantalla_sospecha)},
    # Enfermería usa la web clínica, como el dermatólogo (Documento de trabajo, apartado 3.2)
    "Enfermería": {**VISTAS_CLINICAS, "Revisión de fotos": ("photo_camera", pantalla_enf_fotos)},
    "Paciente": {"Inicio": ("home", _paciente("Inicio")), "Mi evolución": ("monitoring", _paciente("Mi evolución"))},
    "Medical": dict(VISTAS_MEDICAL),
    # Gestor de datos (revisión del 13/12/2026): calidad por centro (IND24), consultas de calidad (CAL03) y datos
    # registrados. Sin fotos ni resultados clínicos.
    "Gestor de datos": {"Calidad por centro": ("fact_check", pantalla_gd_calidad),
                        "Consultas de calidad": ("rule", pantalla_gd_consultas),
                        "Datos registrados": ("table_view", pantalla_gd_datos)},
}
for _perfil, _menu in MENUS.items():
    if puede_introducir(_perfil):
        _menu["Formularios"] = ("edit_note", None)     # None = se resuelve en main() con render_formularios


def main():
    st.set_page_config(page_title="MIFUGEL · Cuadro de mandos (ilustrativo)", page_icon=":material/dermatology:", layout="wide")
    html(CSS)
    d = cargar_datos()
    if st.query_params.get("presentacion") == "1" and "perfil" not in st.session_state:
        ir_a_paso(0)
    if "perfil" not in st.session_state:
        pantalla_login()
        return
    perfil = st.session_state["perfil"]
    st.session_state["_codigos_vista"] = []
    # El dermatólogo, enfermería y el paciente trabajan con los datos de su centro; Medical y el gestor, con todos
    if perfil in ("Dermatólogo", "Enfermería", "Paciente"):
        d = datos_del_centro(d, st.session_state.get("centro"))
    if st.session_state.get("presentacion"):
        barra_presentacion()
    menu = MENUS[perfil]
    seccion = barra_lateral(list(menu), {k: v[0] for k, v in menu.items()})
    if seccion == "Formularios":
        render_formularios(d, perfil)
    else:
        menu[seccion][1](d)
    pie_vista()


main()
