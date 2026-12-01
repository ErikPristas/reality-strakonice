import streamlit as st
import requests
from bs4 import BeautifulSoup
import xml.etree.ElementTree as ET
import re

st.set_page_config(page_title="Reality Strakonicko (Bez RK)", page_icon="🏠", layout="centered")

st.title("🏠 Soukromé nemovitosti")
st.caption("Vyhledávač soukromé inzerce v okruhu 40 km od Strakonic")

col1, col2 = st.columns(2)
with col1:
    kategorie = st.selectbox("Typ nemovitosti", ["Vše", "Byty", "Domy", "Pozemky"])
with col2:
    max_cena = st.number_input("Max. cena (Kč)", min_value=0, value=20000000, step=500000)

zdroje = st.multiselect(
    "Prohledávané portály",
    ["Bazoš.cz", "SBazar.cz", "Annonce.cz", "Hyperinzerce.cz"],
    default=["Bazoš.cz", "SBazar.cz", "Annonce.cz", "Hyperinzerce.cz"]
)

ZAKAZANA_SLOVA = [
    r"\brk\b", r"\brealitní\b", r"\brealitka\b", r"\bmakléř\b", r"\bprovize\b",
    r"\bzprostředkování\b", r"\bexkluzivně\b", r"re/max", r"remax", r"century 21",
    r"m&m", r"\bsting\b", r"\bbidli\b", r"fincentrum", r"next reality", r"dumrealit"
]

OKOLI_STRAKONIC = [
    "strakonice", "volyně", "blatná", "vodňany", "horažďovice", "bavorov",
    "sedlice", "radomyšl", "katovice", "štěkeň", "čestice", "vacov",
    "stachy", "vimperk", "písek", "protivín", "mirotice", "čimelice",
    "lhenice", "netolice", "prachatice", "vlachovo březí", "husinec",
    "sušice", "klatovy", "nepomuk", "kasejovice", "březnice", "rožmitál", "jihočeský"
]

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Accept-Language": "cs-CZ,cs;q=0.9"
}

def je_realitka(text):
    return any(re.search(vzor, text.lower()) for vzor in ZAKAZANA_SLOVA)

def je_v_okoli(lokalita_text):
    return any(obec in lokalita_text.lower() for obec in OKOLI_STRAKONIC)

def najdi_kontakty(text):
    telefony = list(set([t.strip() for t in re.findall(r'(?:\+420\s*)?(?:\d{3}\s*\d{3}\s*\d{3}|\d{9})', text) if not t.strip().startswith(("000", "123"))]))
    emaily = list(set(re.findall(r'[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}', text)))
    return telefony, emaily

def stahni_bazos(kat, cena_do):
    vysledky = []
    try:
        resp = requests.get("https://bazos.cz", params={"rub": "reality", "hlokalita": "38601", "humkreis": "40", "cenado": str(cena_do)}, headers=HEADERS, timeout=12)
        if resp.status_code != 200:
            return [], "Bazoš RSS chyba kód: " + str(resp.status_code)
        polozky = ET.fromstring(resp.content).findall('.//item')
        if not polozky:
            return [], "Bazoš RSS vrátil 0 položek"
        for item in polozky[:30]:
            nadpis = item.find('title').text if item.find('title') is not None else ""
            odkaz = item.find('link').text if item.find('link') is not None else ""
            popis = item.find('description').text if item.find('description') is not None else ""
            if kat == "Byty" and "/byt/" not in odkaz and "byt" not in nadpis.lower():
                continue
            if kat == "Domy" and "/dum/" not in odkaz and "dům" not in nadpis.lower() and "dum" not in nadpis.lower():
                continue
            if kat == "Pozemky" and "/pozemek/" not in odkaz and "pozemek" not in nadpis.lower():
                continue
            if "pronajmu" in odkaz or "pronájem" in nadpis.lower() or "koupím" in nadpis.lower():
                continue
            if je_realitka(nadpis + " " + popis):
                continue
            tel, em = najdi_kontakty(popis)
            vysledky.append({"zdroj": "Bazoš.cz", "nadpis": nadpis, "cena": "Viz popis / detail", "lokalita": "Okolí Strakonic (do 40 km)", "popis": popis, "odkaz": odkaz, "telefony": tel, "emaily": em})
        return vysledky, "Bazoš RSS OK (nalezeno " + str(len(vysledky)) + " soukromých)"
    except Exception as e:
        return [], "Bazoš chyba: " + str(e)

def stahni_sbazar(cena_do):
    vysledky = []
    try:
        resp = requests.get("https://sbazar.cz", params={"category_id": "108", "limit": "30", "price_to": str(cena_do), "phrase": "strakonice"}, headers=HEADERS, timeout=10)
        if resp.status_code == 200:
            for item in resp.json().get("results", []):
                nazev = item.get("name", "")
                popis = item.get("description", "")
                if je_realitka(nazev + " " + popis):
                    continue
                cena_val = item.get("price", 0)
                cena_str = str(cena_val) + " Kč" if cena_val else "Dohodou"
                odkaz = "https://sbazar.cz" + str(item.get("id", "")) + "-" + item.get("seo_name", "")
                lokalita = item.get("locality", {}).get("municipality", "Strakonicko")
                tel, em = najdi_kontakty(popis)
                vysledky.append({"zdroj": "SBazar.cz", "nadpis": nazev, "cena": cena_str, "lokalita": lokalita, "popis": popis, "odkaz": odkaz, "telefony": tel, "emaily": em})
            return vysledky, "SBazar OK (nalezeno " + str(len(vysledky)) + " soukromých)"
        return [], "SBazar kód " + str(resp.status_code)
    except Exception as e:
        return [], "SBazar chyba: " + str(e)

def stahni_annonce(kat):
    vysledky = []
    urls = {"Vše": "https://annonce.cz", "Byty": "https://annonce.cz", "Domy": "https://annonce.cz", "Pozemky": "https://annonce.cz"}
    try:
        resp = requests.get(urls[kat], params={"nabidka": "soukroma", "kraj": "jihocesky-kraj"}, headers=HEADERS, timeout=10)
        soup = BeautifulSoup(resp.text, 'html.parser')
        for box in soup.find_all('div', class_='box-inzerat')[:30]:
            nadpis_tag = box.find('h2')
            if not nadpis_tag or not nadpis_tag.find('a'):
                continue
            nadpis = nadpis_tag.text.strip()
            odkaz = "https://annonce.cz" + nadpis_tag.find('a')['href']
            text_boxu = box.text.strip()
            if not je_v_okoli(text_boxu) or je_realitka(text_boxu):
                continue
            cena_tag = box.find('strong', class_='price')
            cena = cena_tag.text.strip() if cena_tag else "Neuvedena"
            tel, em = najdi_kontakty(text_boxu)
            vysledky.append({"zdroj": "Annonce.cz", "nadpis": nadpis, "cena": cena, "lokalita": "Strakonicko / Jihočeský kraj", "popis": text_boxu[:400] + "...", "odkaz": odkaz, "telefony": tel, "emaily": em})
        return vysledky, "Annonce OK (nalezeno " + str(len(vysledky)) + " v okolí)"
    except Exception as e:
        return [], "Annonce chyba: " + str(e)

def stahni_hyperinzerce():
    vysledky = []
    try:
        resp = requests.get("https://hyperinzerce.cz", params={"typ": "prodej", "inzerent": "soukromy"}, headers=HEADERS, timeout=10)
        soup = BeautifulSoup(resp.text, 'html.parser')
        for item in soup.find_all('div', class_='inzerat')[:30]:
            nadpis_tag = item.find('h2')
            if not nadpis_tag or not nadpis_tag.find('a'):
                continue
            nadpis = nadpis_tag.text.strip()
            odkaz = nadpis_tag.find('a')['href']
            if not odkaz.startswith("http"):
                odkaz = "https://hyperinzerce.cz" + odkaz
            popis = item.text.strip()
            if not je_v_okoli(popis) or je_realitka(popis):
                continue
            tel, em = najdi_kontakty(popis)
            vysledky.append({"zdroj": "Hyperinzerce.cz", "nadpis": nadpis, "cena": "Viz detail", "lokalita": "Okolí Strakonic", "popis": popis[:350] + "...", "odkaz": odkaz, "telefony": tel, "emaily": em})
        return vysledky, "Hyperinzerce OK (nalezeno " + str(len(vysledky)) + " v okolí)"
    except Exception as e:
        return [], "Hyperinzerce chyba: " + str(e)

def zobraz_kartu(item):
    with st.container(border=True):
        st.caption("🌐 Zdroj: **" + item['zdroj'] + "** | 📍 " + item['lokalita'])
        st.subheader(item["nadpis"])
        st.markdown("**Cena:** " + item['cena'])
        for tel in item["telefony"]:
            st.markdown("📞 **Telefon:** [" + tel + "](tel:" + tel.replace(" ", "") + ")")
        if not item["telefony"]:
            st.markdown("📞 *Telefon je skrytý pod tlačítkem v původním inzerátu*")
        for em in item["emaily"]:
            st.markdown("✉️ **E-mail:** [" + em + "](mailto:" + em + ")")
        with st.expander("Zobrazit popis inzerátu"):
            st.write(item["popis"])
        st.link_button("Otevřít inzerát na " + item['zdroj'], item["odkaz"], use_container_width=True)

def spustit_vyhledavani():
    vsechny_vysledky = []
    logy = []
    st.info("⏳ Spouštím vyhledávání, prosím vyčkejte...")
    if "Bazoš.cz" in zdroje:
        res_b, stav_b = stahni_bazos(kategorie, max_cena)
        vsechny_vysledky.extend(res_b)
        logy.append(stav_b)
    if "SBazar.cz" in zdroje:
        res_s, stav_s = stahni_sbazar(max_cena)
        vsechny_vysledky.extend(res_s)
        logy.append(stav_s)
    if "Annonce.cz" in zdroje:
        res_a, stav_a = stahni_annonce(kategorie)
        vsechny_vysledky.extend(res_a)
        logy.append(stav_a)
    if "Hyperinzerce.cz" in zdroje:
        res_h, stav_h = stahni_hyperinzerce()
        vsechny_vysledky.extend(res_h)
        logy.append(stav_h)

    st.markdown("### 📊 Výsledek připojení k portálům:")
    st.write("\n".join(["• " + x for x in logy]))

    if not vsechny_vysledky:
        st.warning("Nebyly nalezeny žádné soukromé inzeráty odpovídající filtru.")
        return

    st.success("Nalezeno celkem " + str(len(vsechny_vysledky)) + " soukromých nabídek!")
    list(map(zobraz_kartu, vsechny_vysledky))

if st.button("🔍 Prohledat všechny portály", use_container_width=True, type="primary"):
    spustit_vyhledavani()

st.divider()
st.subheader("🔗 Přímé odkazy s přednastaveným filtrem (Strakonice + 40 km)")
c1, c2 = st.columns(2)
with c1:
