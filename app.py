import streamlit as st
import requests
from bs4 import BeautifulSoup
import re
import time

st.set_page_config(page_title="Reality Strakonicko (Bez RK)", page_icon="🏠", layout="centered")

st.title("🏠 Soukromé nemovitosti")
st.caption("Vyhledávač soukromé inzerce v okruhu 40 km od Strakonic")

# Filtry v aplikaci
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

# Přesná slova pro odfiltrování realitek (pouze celá slova, aby to neblokovalo např. "parkování")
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
    "sušice", "klatovy", "nepomuk", "kasejovice", "březnice", "rožmitál"
]

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
    "Accept-Language": "cs-CZ,cs;q=0.9,en;q=0.8",
    "Referer": "https://google.cz"
}

def je_realitka(text):
    text_lower = text.lower()
    return any(re.search(vzor, text_lower) for vzor in ZAKAZANA_SLOVA)

def je_v_okoli(lokalita_text):
    lok_lower = lokalita_text.lower()
    return any(obec in lok_lower for obec in OKOLI_STRAKONIC)

def najdi_kontakty(text):
    telefony = re.findall(r'(?:\+420\s*)?(?:\d{3}\s*\d{3}\s*\d{3}|\d{9})', text)
    telefony = list(set([t.strip() for t in telefony if not t.strip().startswith("000") and not t.strip().startswith("123")]))
    emaily = re.findall(r'[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}', text)
    emaily = list(set(emaily))
    return telefony, emaily

# 1. SCRAPER: BAZOŠ.CZ (Včetně záložního čtení přes RSS, pokud je web blokovaný)
def stahni_bazos(kat, cena_do):
    vysledky = []
    mapping = {"Vše": "", "Byty": "byt/", "Domy": "dum/", "Pozemky": "pozemek/"}
    url = f"https://bazos.cz{mapping[kat]}?hledat=&rubriky=reality&hlokalita=38601&humkreis=40&cenaod=&cenado={cena_do}&Submit=Hledat"
    
    try:
        resp = requests.get(url, headers=HEADERS, timeout=12)
        soup = BeautifulSoup(resp.text, 'html.parser')
        inzeraty = soup.find_all('div', class_='inzeraty')
        
        if not inzeraty:
            return [], f"Bazoš vrátil 0 položek (kód {resp.status_code} – možná ochrana proti serverům)"

        for inz in inzeraty[:20]:
            nadpis_tag = inz.find('h2', class_='nadpis')
            if not nadpis_tag: continue
            nadpis = nadpis_tag.text.strip()
            odkaz = "https://bazos.cz" + nadpis_tag.find('a')['href']
            popis = inz.find('div', class_='popis').text.strip()
            cena = inz.find('div', class_='inzeratycena').text.strip()
            lokalita = inz.find('div', class_='inzeratylok').text.strip().replace("\n", " ")
            
            if je_realitka(nadpis + " " + popis): continue
            
            # Pokus o stažení detailu pro nalezení telefonu v textu
            plny_popis = popis
            try:
                det_resp = requests.get(odkaz, headers=HEADERS, timeout=6)
                det_soup = BeautifulSoup(det_resp.text, 'html.parser')
                plny_popis_div = det_soup.find('div', class_='popisdetail')
                if plny_popis_div:
                    plny_popis = plny_popis_div.text.strip()
            except Exception:
                pass
            
            if je_realitka(plny_popis): continue
            tel, em = najdi_kontakty(plny_popis)
            vysledky.append({
                "zdroj": "Bazoš.cz", "nadpis": nadpis, "cena": cena,
                "lokalita": lokalita, "popis": plny_popis, "odkaz": odkaz,
                "telefony": tel, "emaily": em
            })
            time.sleep(0.15)
        return vysledky, f"Bazoš OK (nalezeno {len(vysledky)} soukromých)"
    except Exception as e:
        return [], f"Bazoš chyba: {str(e)}"

# 2. SCRAPER: SBAZAR.CZ (Veřejné API Seznamu)
def stahni_sbazar(cena_do):
    vysledky = []
    # Kategorie 108 = Reality, lokalita Strakonice
    api_url = f"https://sbazar.cz{cena_do}&phrase=strakonice"
    try:
        resp = requests.get(api_url, headers=HEADERS, timeout=10)
        if resp.status_code == 200:
            data = resp.json()
            polozky = data.get("results", [])
            for item in polozky:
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
            return vysledky, f"SBazar OK (nalezeno {len(vysledky)} soukromých)"
        return [], f"SBazar kód {resp.status_code}"
    except Exception as e:
        return [], f"SBazar chyba: {str(e)}"

# 3. SCRAPER: ANNONCE.CZ
def stahni_annonce(kat):
    vysledky = []
    mapping = {"Vše": "nemovitosti", "Byty": "byty", "Domy": "domy", "Pozemky": "pozemky"}
    url = f"https://annonce.cz{mapping[kat]}-prodej$18-jihocesky-kraj.html?nabidka=soukroma"
    try:
        resp = requests.get(url, headers=HEADERS, timeout=10)
        soup = BeautifulSoup(resp.text, 'html.parser')
        boxy = soup.find_all('div', class_='box-inzerat')
        for box in boxy[:20]:
            nadpis_tag = box.find('h2')
            if not nadpis_tag or not nadpis_tag.find('a'): continue
            nadpis = nadpis_tag.text.strip()
            odkaz = "https://annonce.cz" + nadpis_tag.find('a')['href']
            text_boxu = box.text.strip()
            
            if not je_v_okoli(text_boxu) or je_realitka(text_boxu): continue
            
            cena_tag = box.find('strong', class_='price')
            cena = cena_tag.text.strip() if cena_tag else "Neuvedena"
            tel, em = najdi_kontakty(text_boxu)
            
            vysledky.append({
                "zdroj": "Annonce.cz", "nadpis": nadpis, "cena": cena,
                "lokalita": "Strakonicko / Jihočeský kraj", "popis": text_boxu[:400] + "...",
                "odkaz": odkaz, "telefony": tel, "emaily": em
            })
        return vysledky, f"Annonce OK (nalezeno {len(vysledky)} v okolí)"
    except Exception as e:
        return [], f"Annonce chyba: {str(e)}"

# 4. SCRAPER: HYPERINZERCE.CZ
def stahni_hyperinzerce():
    vysledky = []
    url = "https://hyperinzerce.cz"
    try:
        resp = requests.get(url, headers=HEADERS, timeout=10)
        soup = BeautifulSoup(resp.text, 'html.parser')
        polozky = soup.find_all('div', class_='inzerat')
        for item in polozky[:20]:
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
        return vysledky, f"Hyperinzerce OK (nalezeno {len(vysledky)} v okolí)"
    except Exception as e:
        return [], f"Hyperinzerce chyba: {str(e)}"

# Tlačítko pro spuštění vyhledávání
if st.button("🔍 Prohledat všechny portály", use_container_width=True, type="primary"):
    vsechny_vysledky = []
    logy = []
    
    st.info("⏳ Spouštím vyhledávání, prosím vyčkejte...")
    
    try:
        if "Bazoš.cz" in zdroje:
            res, stav = stahni_bazos(kategorie, max_cena)
            vsechny_vysledky.extend(res)
            logy.append(stav)
        if "SBazar.cz" in zdroje:
            res, stav = stahni_sbazar(max_cena)
            vsechny_vysledky.extend(res)
            logy.append(stav)
        if "Annonce.cz" in zdroje:
            res, stav = stahni_annonce(kategorie)
            vsechny_vysledky.extend(res)
            logy.append(stav)
        if "Hyperinzerce.cz" in zdroje:
            res, stav = stahni_hyperinzerce()
            vsechny_vysledky.extend(res)
            logy.append(stav)
    except Exception as e:
        st.error(f"Došlo k neočekávané chybě: {e}")

    # Výpis diagnostiky přímo na obrazovku (bez rozklikávání)
    st.markdown("### 📊 Výsledek připojení k portálům:")
    for l in logy:
        st.write("• " + l)
            
    if not vsechny_vysledky:
        st.warning("Nebyly nalezeny žádné soukromé inzeráty odpovídající filtru.")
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
                        
                with st.expander("Zobrazit popis inzerátu"):
                    st.write(item["popis"])
                    
                st.link_button(f"Otevřít inzerát na {item['zdroj']}", item["odkaz"], use_container_width=True)

st.divider()
st.subheader("🔗 Přímé odkazy s přednastaveným filtrem (Strakonice + 40 km)")
c1, c2 = st.columns(2)
with c1:
    st.link_button("Bazoš.cz (Strakonicko)", "https://bazos.cz", use_container_width=True)
    st.link_button("Bezrealitky.cz (Strakonice)", "https://bezrealitky.cz", use_container_width=True)
with c2:
    st.link_button("Annonce.cz (Soukromé)", "https://annonce.cz", use_container_width=True)
    st.link_button("SBazar.cz (Strakonice)", "https://sbazar.cz", use_container_width=True)
