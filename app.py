"""Dashboard Ekspor Provinsi 2025 (Jatim, Bali, NTB, NTT).

Port dari model Power BI: HS_Detail, Country_by_Province, Cluster_Definitions.
Semua nilai dalam USD (FOB), bukan laba/margin.
"""
from pathlib import Path

import pandas as pd
import plotly.express as px
import streamlit as st

DATA = Path(__file__).parent / "data"

st.set_page_config(page_title="Dashboard Ekspor Provinsi 2025", page_icon="📦", layout="wide")


# ---------- Data ----------
@st.cache_data
def load():
    hs = pd.read_csv(DATA / "HS_Detail.csv", dtype={"hs_code": str})
    hs["hs_code"] = hs["hs_code"].str.zfill(6)  # kode 5 digit kehilangan nol di depan
    ctry = pd.read_csv(DATA / "Country_by_Province.csv")
    clus = pd.read_csv(DATA / "Cluster_Definitions.csv")
    rec = pd.read_csv(DATA / "Reconciliation.csv")
    notes = pd.read_csv(DATA / "Notes.csv")
    return hs, ctry, clus, rec, notes


hs, ctry, clus, rec, notes = load()


def usd(v: float) -> str:
    for div, suf in ((1e9, " M"), (1e6, " jt"), (1e3, " rb")):
        if abs(v) >= div:
            return f"US$ {v / div:,.2f}{suf}"
    return f"US$ {v:,.0f}"


# ---------- Filter (setara slicer Power BI) ----------
st.sidebar.header("Filter")
prov_all = sorted(hs["province_label"].unique())
prov_sel = st.sidebar.multiselect("Provinsi", prov_all, default=prov_all)
cluster_all = clus.drop_duplicates("cluster_id").sort_values("cluster_id")["cluster_name"].tolist()
cluster_sel = st.sidebar.multiselect("Klaster produk", cluster_all, default=cluster_all)
country_all = sorted(ctry["destination"].unique())
country_sel = st.sidebar.multiselect(
    "Negara tujuan", country_all, default=[], placeholder="Kosong = semua negara"
)
hs_query = st.sidebar.text_input("Cari produk (kode HS / deskripsi)")

if not prov_sel or not cluster_sel:
    st.warning("Pilih minimal satu provinsi dan satu klaster.")
    st.stop()

# ---------- Perhitungan (port DAX) ----------
h = hs[hs["province_label"].isin(prov_sel) & hs["cluster_name"].isin(cluster_sel)]
if hs_query:
    q = hs_query.strip()
    h = h[h["hs_code"].str.contains(q, case=False) | h["description"].str.contains(q, case=False, na=False)]

c_prov = ctry[ctry["province_label"].isin(prov_sel)]
c_sel = c_prov[c_prov["destination"].isin(country_sel)] if country_sel else c_prov

# Product Export USD = SUM(HS_Detail[value_usd])
product_total = h["value_usd"].sum()
# Country Export USD = SUM(Country_by_Province[value_usd])
country_total = c_sel["value_usd"].sum()

# Bobot negara per provinsi = ekspor ke negara terpilih / total ekspor provinsi (semua negara)
prov_total = ctry.groupby("province_label")["value_usd"].sum()
w = (c_sel.groupby("province_label")["value_usd"].sum() / prov_total).reindex(prov_all).fillna(0)

# Estimated Cluster Export = sum_prov( Product Export prov * bobot negara prov )
prod_pc = h.groupby(["province_label", "cluster_name"], as_index=False)["value_usd"].sum()
prod_pc["bobot_negara"] = prod_pc["province_label"].map(w)
prod_pc["estimasi_usd"] = prod_pc["value_usd"] * prod_pc["bobot_negara"]
estimated_total = prod_pc["estimasi_usd"].sum()

# ---------- Tampilan ----------
st.title("📦 Dashboard Ekspor Provinsi 2025")
st.caption(
    "Nilai ekspor FOB (USD) sebagaimana dipublikasikan sumber, **bukan laba/margin**. "
    "Provinsi: Jawa Timur, Bali, NTB, NTT."
)

k1, k2, k3 = st.columns(3)
k1.metric("Ekspor produk (HS)", usd(product_total))
k2.metric(
    "Ekspor ke negara terpilih" if country_sel else "Ekspor semua negara",
    usd(country_total),
)
k3.metric(
    "Estimasi ekspor klaster ke negara terpilih" if country_sel else "Estimasi ekspor klaster",
    usd(estimated_total),
    help="Ekspor produk × porsi negara di provinsi tersebut. Ini alokasi proporsional, bukan data aktual per produk-negara.",
)

tab1, tab2, tab3, tab4, tab5 = st.tabs(
    ["Klaster", "Negara tujuan", "Produk HS", "Estimasi klaster × negara", "Catatan & rekonsiliasi"]
)

with tab1:
    cl = h.groupby("cluster_name", as_index=False)["value_usd"].sum().sort_values("value_usd")
    cl["share_pct"] = cl["value_usd"] / cl["value_usd"].sum() * 100
    a, b = st.columns([3, 2])
    fig = px.bar(cl, x="value_usd", y="cluster_name", orientation="h", text=cl["share_pct"].map("{:.1f}%".format),
                 labels={"value_usd": "Nilai ekspor (USD)", "cluster_name": ""})
    fig.update_layout(height=450, margin=dict(l=0, r=0, t=10, b=0))
    a.plotly_chart(fig, width="stretch")
    mat = h.pivot_table(index="cluster_name", columns="province_label", values="value_usd", aggfunc="sum", fill_value=0)
    b.markdown("**Klaster × provinsi (USD)**")
    b.dataframe(mat.style.format("{:,.0f}"), width="stretch")

with tab2:
    cc = c_prov.groupby("destination", as_index=False)["value_usd"].sum().sort_values("value_usd", ascending=False)
    cc["share_pct"] = cc["value_usd"] / cc["value_usd"].sum() * 100  # Country Share %
    n = st.slider("Tampilkan N negara teratas", 5, 40, 15)
    top = cc.head(n).sort_values("value_usd")
    fig = px.bar(top, x="value_usd", y="destination", orientation="h", text=top["share_pct"].map("{:.1f}%".format),
                 labels={"value_usd": "Nilai ekspor (USD)", "destination": ""})
    fig.update_layout(height=max(350, 24 * n), margin=dict(l=0, r=0, t=10, b=0))
    st.plotly_chart(fig, width="stretch")
    st.dataframe(
        cc.rename(columns={"destination": "Negara", "value_usd": "USD", "share_pct": "Porsi %"})
        .style.format({"USD": "{:,.0f}", "Porsi %": "{:.2f}"}),
        width="stretch", hide_index=True,
    )

with tab3:
    p = h.groupby(["hs_code", "description", "cluster_name"], as_index=False)["value_usd"].sum()
    p["share_pct"] = p["value_usd"] / p["value_usd"].sum() * 100  # Product Share %
    p = p.sort_values("value_usd", ascending=False).reset_index(drop=True)
    p.index += 1
    st.caption(f"{len(p):,} produk. Porsi dihitung terhadap total pada filter saat ini.")
    st.dataframe(
        p.rename(columns={"hs_code": "Kode HS", "description": "Deskripsi", "cluster_name": "Klaster",
                          "value_usd": "USD", "share_pct": "Porsi %"})
        .style.format({"USD": "{:,.0f}", "Porsi %": "{:.2f}"}),
        width="stretch", height=520,
    )

with tab4:
    st.info(
        "**Estimasi, bukan data aktual.** Dihitung per provinsi: ekspor klaster × porsi negara terpilih "
        "di provinsi itu, lalu dijumlahkan. Mengasumsikan komposisi produk sama untuk semua negara tujuan."
    )
    # matriks klaster x negara: nilai klaster per provinsi x porsi negara per provinsi
    pc = h.groupby(["province_label", "cluster_name"], as_index=False)["value_usd"].sum()
    cs = c_sel.copy()
    cs["porsi"] = cs["value_usd"] / cs["province_label"].map(prov_total)
    m = pc.merge(cs[["province_label", "destination", "porsi"]], on="province_label")
    m["estimasi_usd"] = m["value_usd"] * m["porsi"]
    top_c = (m.groupby("destination")["estimasi_usd"].sum().sort_values(ascending=False)
             .head(st.slider("N negara teratas", 5, 25, 10, key="m")).index)
    mm = m[m["destination"].isin(top_c)].pivot_table(
        index="cluster_name", columns="destination", values="estimasi_usd", aggfunc="sum", fill_value=0
    )[list(top_c)]
    fig = px.imshow(mm / 1e6, aspect="auto", color_continuous_scale="Blues",
                    labels=dict(color="Estimasi (juta USD)", x="", y=""))
    fig.update_layout(height=480, margin=dict(l=0, r=0, t=10, b=0))
    st.plotly_chart(fig, width="stretch")
    st.dataframe(mm.style.format("{:,.0f}"), width="stretch")

with tab5:
    st.subheader("Rekonsiliasi total per provinsi")
    st.dataframe(rec, width="stretch", hide_index=True)
    st.subheader("Catatan metodologi")
    st.dataframe(notes, width="stretch", hide_index=True)
