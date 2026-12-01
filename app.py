import streamlit as st
import requests
from bs4 import BeautifulSoup
import re
import time

# Nastavení vzhledu stránky pro mobil
st.set_page_config(page_title="Reality Strakonicko (Všechny weby)", page_icon="🏠", layout="centered")

st.title("🏠 Soukromé nemovitosti")
st.caption("Agregátor soukromé inzerce v okruhu 40 km od Strakonic")

# Filtry v aplikaci
col1, col2 = st.columns(2)
with col1:
    kategorie = st.selectbox("Typ nemovitosti", ["Vše", "Byty", "Domy", "Pozemky"])
with col2:
    max_cena = st.number_input("Max. cena (Kč)", min_value=0, value=15000000, step=500000)

zdroje = st.multiselect(
    "Prohledávané portály",
    ["Bazoš.cz", "Annonce.cz", "Hyperinzerce.cz", "SBazar.cz"],
    default=["Bazoš.cz", "Annonce.cz", "Hyperinzerce.cz", "SBazar.cz"]
)

# Klíčová slova pro přísné odfiltrování realitek
ZAKAZANA_SLOVA = [
    "rk", "realitní", "realitka", "makléř", "provize", "zprostředkování", 
    "exkluzivně", "re/max", "remax", "century 21", "m&m", "sting", "bidli", 
    "fincentrum", "next reality", "svoboda & williams", "evropa", "dumrealit"
]

# Obce v okruhu cca 40 km od Strakonic pro kontrolu lokalit na krajských portálech
OKOLI_STRAKONIC = [
    "strakonice", "volyně", "blatná", "vodňany", "horažďovice", "bavorov", 
    "sedlice", "radomyšl", "katovice", "štěkeň", "čestice", "vacov", 
    "stachy", "vimperk", "písek", "protivín", "mirotice", "čimelice", 
    "lhenice", "netolice", "prachatice", "vlachovo březí", "husinec", 
    "sušice", "klatovy", "nepomuk", "kasejovice", "březnice", "rožmitál"
]

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
}

def je_realitka(text):
    text_lower = text.lower()
    return any(slovo in text_lower for slovo in ZAKAZANA_SLOVA)

def je_v_okoli(lokalita_text):
    lok_lower = lokalita_text.lower()
    return any(obec in lok_lower for obec in OKOLI_STRAKONIC)

def najdi_kontakty(text):
    telefony = re.findall(r'(?:\+420\s*)?(?:\d{3}\s*\d{3}\s*\d{3}|\d{9})', text)
    telefony = list(set([t.strip() for t in telefony if not t.strip().startswith("000")]))
    emaily = re.findall(r'[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}', text)
    emaily = list(set(emaily))
    return telefony, emaily

# 1. SCRAPER: BAZOŠ.CZ
def stahni_bazos(kat, cena_do):
    vysledky = []
    mapping = {"Vše": "", "Byty": "byt/", "Domy": "dum/", "Pozemky": "pozemek/"}
    url = f"https://bazos.cz{mapping[kat]}?hledat=&rubriky=reality&hlokalita=38601&humkreis=40&cenaod=&cenado={cena_do}&Submit=Hledat"
    try:
        resp = requests.get(url, headers=HEADERS, timeout=10)
        soup = BeautifulSoup(resp.text, 'html.parser')
        for inz in soup.find_all('div', class_='inzeraty')[:15]:
            nadpis_tag = inz.find('h2', class_='nadpis')
            if not nadpis_tag: continue
            nadpis = nadpis_tag.text.strip()
            odkaz = "https://bazos.cz" + nadpis_tag.find('a')['href']
            popis = inz.find('div', class_='popis').text.strip()
            cena = inz.find('div', class_='inzeratycena').text.strip()
            lokalita = inz.find('div', class_='inzeratylok').text.strip().replace("\n", " ")
            
            if je_realitka(nadpis + " " + popis): continue
            
            det_resp = requests.get(odkaz, headers=HEADERS, timeout=8)
            det_soup = BeautifulSoup(det_resp.text, 'html.parser')
            plny_popis_div = det_soup.find('div', class_='popisdetail')
            plny_popis = plny_popis_div.text.strip() if plny_popis_div else popis
            
            if je_realitka(plny_popis): continue
            tel, em = najdi_kontakty(plny_popis)
            vysledky.append({
                "zdroj": "Bazoš.cz", "nadpis": nadpis, "cena": cena,
                "lokalita": lokalita, "popis": plny_popis, "odkaz": odkaz,
                "telefony": tel, "emaily": em
            })
            time.sleep(0.2)
    except Exception:
        pass
    return vysledky

# 2. SCRAPER: ANNONCE.CZ
def stahni_annonce(kat):
    vysledky = []
    mapping = {"Vše": "nemovitosti", "Byty": "byty", "Domy": "domy", "Pozemky": "pozemky"}
    url = f"https://annonce.cz{mapping[kat]}-prodej$18-jihocesky-kraj.html?nabidka=soukroma"
    try:
        resp = requests.get(url, headers=HEADERS, timeout=10)
        soup = BeautifulSoup(resp.text, 'html.parser')
        for box in soup.find_all('div', class_='box-inzerat')[:15]:
            nadpis_tag = box.find('h2')
            if not nadpis_tag or not nadpis_tag.find('a'): continue
            nadpis = nadpis_tag.text.strip()
            odkaz = "https://annonce.cz" + nadpis_tag.find('a')['href']
            text_boxu = box.text.strip()
            
            if not je_v_okoli(text_boxu) or je_realitka(text_boxu): continue
            
            cena_tag = box.find('strong', class_='price')
            cena = cena_tag.text.strip() if cena_tag else "Neuvedena"
            
            det_resp = requests.get(odkaz, headers=HEADERS, timeout=8)
            det_soup = BeautifulSoup(det_resp.text, 'html.parser')
            plny_text = det_soup.text
            if je_realitka(plny_text): continue
            
            tel, em = najdi_kontakty(plny_text)
            vysledky.append({
                "zdroj": "Annonce.cz", "nadpis": nadpis, "cena": cena,
                "lokalita": "Strakonicko / Jihočeský kraj", "popis": text_boxu[:400] + "...",
                "odkaz": odkaz, "telefony": tel, "emaily": em
            })
            time.sleep(0.2)
    except Exception:
        pass
    return vysledky

# 3. SCRAPER: HYPERINZERCE.CZ
def stahni_hyperinzerce():
    vysledky = []
    url = "https://hyperinzerce.cz"
    try:
        resp = requests.get(url, headers=HEADERS, timeout=10)
        soup = BeautifulSoup(resp.text, 'html.parser')
        for item in soup.find_all('div', class_='inzerat')[:15]:
            nadpis_tag = item.find('h2')
            if not nadpis_tag or not nadpis_tag.find('a'): continue
            nadpis = nadpis_tag.text.strip()
            odkaz = nadpis_tag.find('a')['href']
            if not odkaz.startswith("http"): odkaz = "https://hyperinzerce.cz" + odkaz
            popis = item.text.strip()
            
            if not je_v_okoli(popis) or je_realitka(popis): continue
            tel, em = najdi_kontakty(popis)
            vysledky.append({
                "zdroj": "Hyperinzerce.cz", "nadpis": nadpis, "cena": "Viz detail",
                "lokalita": "Okolí Strakonic", "popis": popis[:350] + "...",
                "odkaz": odkaz, "telefony": tel, "emaily": em
            })
    except Exception:
        pass
    return vysledky

# 4. SCRAPER: SBAZAR.CZ (Seznam API)
def stahni_sbazar(cena_do):
    vysledky = []
    # API endpoint Seznamu pro kategorii Reality (108), lokalita Strakonice a okolí
    api_url = f"https://sbazar.cz{cena_do}&locality=strakonice&radius=40"
    try:
        resp = requests.get(api_url, headers=HEADERS, timeout=10)
        if resp.status_code == 200:
            data = resp.json()
            for item in data.get("results", []):
                nazev = item.get("name", "")
                popis = item.get("description", "")
                if je_realitka(nazev + " " + popis): continue
                
                cena_val = item.get("price", 0)
                cena_str = f"{cena_val:,} Kč".replace(",", " ") if cena_val else "Dohodou"
                seo_name = item.get("seo_name", "")
                item_id = item.get("id", "")
                odkaz = f"https://sbazar.cz{item_id}-{seo_name}"
                lokalita = item.get("locality", {}).get("municipality", "Strakonicko")
                
                tel, em = najdi_kontakty(popis)
                vysledky.append({
                    "zdroj": "SBazar.cz", "nadpis": nazev, "cena": cena_str,
                    "lokalita": lokalita, "popis": popis, "odkaz": odkaz,
                    "telefony": tel, "emaily": em
                })
    except Exception:
        pass
    return vysledky

# Tlačítko pro spuštění vyhledávání
if st.button("🔍 Prohledat všechny portály", use_container_width=True, type="primary"):
    vsechny_vysledky = []
    
    with st.spinner("Prohledávám vybrané portály v okolí Strakonic a filtruji realitky..."):
        if "Bazoš.cz" in zdroje:
            vsechny_vysledky.extend(stahni_bazos(kategorie, max_cena))
        if "Annonce.cz" in zdroje:
            vsechny_vysledky.extend(stahni_annonce(kategorie))
        if "Hyperinzerce.cz" in zdroje:
            vsechny_vysledky.extend(stahni_hyperinzerce())
        if "SBazar.cz" in zdroje:
            vsechny_vysledky.extend(stahni_sbazar(max_cena))
            
    if not vsechny_vysledky:
        st.warning("Aktuálně nebyly nalezeny žádné nové soukromé inzeráty odpovídající filtru.")
    else:
        st.success(f"Nalezeno celkem {len(vsechny_vysledky)} soukromých nabídek!")
        
        for item in vsechny_vysledky:
            with st.container(border=True):
                st.caption(f"🌐 Zdroj: **{item['zdroj']}** | 📍 {item['lokalita']}")
                st.subheader(item["nadpis"])
                st.markdown(f"**Cena:** {item['cena']}")
                
                if item["telefony"]:
                    for tel in item["telefony"]:
                        ciste_tel = tel.replace(" ", "")
                        st.markdown(f"📞 **Telefon:** [{tel}](tel:{ciste_tel})")
                else:
                    st.markdown("📞 *Telefon je skrytý pod tlačítkem v původním inzerátu*")
                    
                if item["emaily"]:
                    for em in item["emaily"]:
                        st.markdown(f"✉️ **E-mail:** [{em}](mailto:{em})")
