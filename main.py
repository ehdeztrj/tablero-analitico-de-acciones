import time
import requests
import pandas as pd
import streamlit as st
import plotly.express as px

try:
    token = st.secrets["av_token"]
except Exception:
    st.error("Falta la llave de Alpha Vantage. Agregala como av_token en los Secrets de la app.")
    st.stop()

@st.cache_data(ttl=60 * 60 * 12)
def cargar_accion(simbolo, token):
    time.sleep(1.5)
    respuesta = requests.get(
        "https://www.alphavantage.co/query",
        params={"function": "TIME_SERIES_WEEKLY", "symbol": simbolo, "apikey": token},
        timeout=15,
    )
    datos = respuesta.json()

    if "Weekly Time Series" not in datos:
        aviso = datos.get("Note") or datos.get("Information") or datos.get("Error Message") or "respuesta inesperada"
        raise ValueError(f"{simbolo}: {aviso}")

    df = pd.DataFrame.from_dict(datos["Weekly Time Series"], orient="index")
    df.columns = ["apertura", "maximo", "minimo", "cierre", "volumen"]
    df = df.astype(float)
    df.index = pd.to_datetime(df.index)
    df = df.sort_index()
    df["accion"] = simbolo
    return df


# DATOS
ACCIONES = ["NVDA", "JPM", "KO", "XOM"]
INICIO = "2024-06-14"
try:
    partes = [cargar_accion(simbolo, token) for simbolo in ACCIONES]
except (ValueError, requests.RequestException) as error:
    st.error(f"No se pudieron cargar los datos. {error}")
    st.stop()

df = pd.concat(partes)
df = df[df.index >= INICIO]
df["rendimiento"] = df.groupby("accion")["cierre"].pct_change() * 100
df = df.dropna(subset=["rendimiento"])


# FILTROS
st.title("Cuatro acciones, cuatro comportamientos")

st.sidebar.header("Filtros")
elegidas = st.sidebar.multiselect("Acciones", ACCIONES, default=ACCIONES)

primera = df.index.min().date()
ultima = df.index.max().date()
rango = st.sidebar.date_input("Periodo", (primera, ultima), min_value=primera, max_value=ultima)

if len(rango) != 2:
    st.info("Elige tambien la fecha final del periodo.")
    st.stop()

inicio, fin = pd.Timestamp(rango[0]), pd.Timestamp(rango[1])
vista = df[df["accion"].isin(elegidas) & (df.index >= inicio) & (df.index <= fin)]

if vista.empty:
    st.warning("No hay datos con estos filtros. Elige al menos una accion o amplia el periodo.")
    st.stop()


# TARJETAS

col1, col2, col3 = st.columns(3)

col1.metric("Rendimiento semanal promedio", f"{vista['rendimiento'].mean():.2f} %")

pos = vista["rendimiento"].to_numpy().argmax()   # posición de la mejor fila, no su fecha
mejor = vista.iloc[pos]
col2.metric("Mejor semana", f"{mejor['rendimiento']:.1f} %",
            help=f"{mejor['accion']}, {vista.index[pos]:%d/%m/%Y}")

col3.metric("Volumen semanal promedio", f"{vista['volumen'].mean() / 1_000_000:.1f} M")

# GRAFICAS
COLORES = {"NVDA": "#E69F00", "JPM": "#0072B2", "KO": "#009E73", "XOM": "#56B4E9"}

graf = vista.reset_index(names="semana")
graf["indice"] = graf.groupby("accion")["cierre"].transform(lambda s: s / s.iloc[0] * 100)

fig1 = px.line(
    graf, x="semana", y="indice", color="accion", color_discrete_map=COLORES,
    labels={"semana": "Semana", "indice": "Valor de $100 invertidos (USD)", "accion": "Accion"},
    title="NVIDIA perdio en 2 meses lo que gano en 2 años, las demas terminaron con ganancias",
)
fig1.add_hline(y=100, line_color="#B9C3D1", line_dash="dot")
st.plotly_chart(fig1)


fig2 = px.box(
    graf, x="accion", y="rendimiento", color="accion", color_discrete_map=COLORES,
    points="outliers",
    labels={"accion": "Accion", "rendimiento": "Rendimiento semanal (%)"},
    title="NVIDIA es la que mas se mueve, semanas de hasta +20 % y −22 %",
)
fig2.update_layout(showlegend=False)
st.plotly_chart(fig2)


resumen = (graf.groupby("accion")["indice"].last() - 100).reset_index(name="ganancia")
resumen = resumen.sort_values("ganancia", ascending=False)
# solo la ganadora va en azul; las demás en gris de contexto
resumen["color"] = ["#1C4C9A" if g == resumen["ganancia"].max() else "#B9C3D1" for g in resumen["ganancia"]]

fig3 = px.bar(
    resumen, x="accion", y="ganancia",
    labels={"accion": "Accion", "ganancia": "Ganancia en el periodo (%)"},
    title="JPM gano mas (+54 %), seguida muy de cerca por KO; NVIDIA termino en cero",
)
fig3.update_traces(marker_color=resumen["color"])
st.plotly_chart(fig3)


graf["vol_rel"] = graf["volumen"] / graf.groupby("accion")["volumen"].transform("mean")
graf["movimiento"] = graf["rendimiento"].abs()

fig4 = px.scatter(
    graf, x="vol_rel", y="movimiento", color="accion", color_discrete_map=COLORES,
    labels={"vol_rel": "Volumen respecto a su promedio (veces)",
            "movimiento": "Tamaño del movimiento semanal (%)", "accion": "Accion"},
    title="Las semanas con mas volumen suelen traer movimientos mas grandes (correlacion 0.42)",
)
st.plotly_chart(fig4)
st.caption(f"Correlación entre volumen y tamaño del movimiento: {graf['vol_rel'].corr(graf['movimiento']):.2f}")