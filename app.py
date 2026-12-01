import streamlit as st
import requests
from bs4 import BeautifulSoup
import math
import re
import time

st.set_page_config(page_title="Reality Strakonicko (Bez RK)", page_icon="🏠", layout="centered")

st.title("🏠 Soukromé nemovitosti (PC verze)")
st.caption("Přímí majitelé v okruhu 40 km od Strakonic – Bazoš, Sreality, SBazar, Annonce")

col1, col2 = st.columns(2)
kategorie = col1.selectbox("Typ nemovitosti", ["Vše", "Byty", "Domy", "Pozemky"])
max_cena = col2.number_input("Max. cena (Kč)", min_value=0, value=20000000, step=500000)

zdroje = st.multiselect(
    "Prohledávané portály",
    ["Bazoš.cz", "Sreality.cz", "SBazar.cz", "Annonce.cz"],
    default=["Bazoš.cz", "Sreality.cz", "SBazar.cz", "Annonce.cz"]
)

STRAKONICE_LAT = 49.2614
STRAKONICE_LON = 13.9024

ZAKAZANA_SLOVA = [
    r"\brk\b", r"\brealitní\b", r"\brealitka\b", r"\bmakléř\b", r"\bprovize\b",
    r"\bzprostředkování\b", r"\bexkluzivně\b", r"re/max", r"remax", r"century 21",
    r"m&m", r"\bsting\b", r"\bbidli\b", r"fincentrum", r"next reality", r"dumrealit",
    r"s\.r\.o", r"a\.s\.", r"spol\."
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
    "Accept-Language": "cs-CZ,cs;q=0.9"
}

def vzdalenost_km(lat, lon):
    if not lat or not lon:
        return 999
    r = 6371.0
    dlat = math.radians(lat - STRAKONICE_LAT)
    dlon = math.radians(lon - STRAKONICE_LON)
    a = math.sin(dlat / 2)**2 + math.cos(math.radians(STRAKONICE_LAT)) * math.cos(math.radians(lat)) * math.sin(dlon / 2)**2
    return r * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))

def je_realitka(text):
    return any(re.search(vzor, text.lower()) for vzor in ZAKAZANA_SLOVA)

def je_v_okoli(lokalita_text):
    return any(obec in lokalita_text.lower() for obec in OKOLI_STRAKONIC)

def najdi_kontakty(text):
    telefony = list(set([t.strip() for t in re.findall(r'(?:\+420\s*)?(?:\d{3}\s*\d{3}\s*\d{3}|\d{9})', text) if not t.strip().startswith(("000", "123", "386", "387", "388", "389"))]))
    emaily = list(set(re.findall(r'[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}', text)))
    return telefony, emaily

# 1. BAZOŠ.CZ (Přímé čtení z české IP adresy)
def stahni_bazos(kat, cena_do):
    vysledky = []
    mapping = {"Vše": "", "Byty": "byt/", "Domy": "dum/", "Pozemky": "pozemek/"}
    url = "https://bazos.cz" + mapping[kat]
    params = {
        "hledat": "",
        "rubriky": "reality",
        "hlokalita": "38601",
        "humkreis": "40",
        "cenado": str(cena_do),
        "Submit": "Hledat"
    }
    try:
        resp = requests.get(url, params=params, headers=HEADERS, timeout=12)
        soup = BeautifulSoup(resp.text, 'html.parser')
        inzeraty = soup.find_all('div', class_='inzeraty')
        for inz in inzeraty[:25]:
            nadpis_tag = inz.find('h2', class_='nadpis')
            if not nadpis_tag:
                continue
            nadpis = nadpis_tag.text.strip()
            odkaz = "https://bazos.cz" + nadpis_tag.find('a')['href']
            popis = inz.find('div', class_='popis').text.strip()
            cena = inz.find('div', class_='inzeratycena').text.strip()
            lokalita = inz.find('div', class_='inzeratylok').text.strip().replace("\n", " ")

            if je_realitka(nadpis + " " + popis):
                continue

            plny_popis = popis
            try:
                det_resp = requests.get(odkaz, headers=HEADERS, timeout=6)
                det_soup = BeautifulSoup(det_resp.text, 'html.parser')
                plny_popis_div = det_soup.find('div', class_='popisdetail')
                if plny_popis_div:
                    plny_popis = plny_popis_div.text.strip()
            except Exception:
                pass

            if je_realitka(plny_popis):
                continue

            tel, em = najdi_kontakty(plny_popis)
            vysledky.append({
                "zdroj": "Bazoš.cz",
                "nadpis": nadpis,
                "cena": cena,
                "lokalita": lokalita,
                "popis": plny_popis,
                "odkaz": odkaz,
                "telefony": tel,
                "emaily": em
            })
            time.sleep(0.15)
        return vysledky, "Bazoš.cz OK (nalezeno " + str(len(vysledky)) + " soukromých)"
    except Exception as e:
        return [], "Bazoš chyba: " + str(e)

# 2. SREALITY.CZ API
def stahni_sreality(kat, cena_do):
    vysledky = []
    kat_map = {"Vše": "", "Byty": "1", "Domy": "2", "Pozemky": "3"}
    kraje = ["1", "2"]
    try:
        for kraj_id in kraje:
            params = {
                "category_type_cb": "1",
                "locality_region_id": kraj_id,
                "per_page": "60",
                "czk_price_summary_order2": "0|" + str(cena_do)
            }
            if kat_map[kat]:
                params["category_main_cb"] = kat_map[kat]

            resp = requests.get("https://sreality.cz", params=params, headers=HEADERS, timeout=12)
            if resp.status_code != 200:
                continue

            for inz in resp.json().get("_embedded", {}).get("estates", []):
                gps = inz.get("gps", {})
                km = vzdalenost_km(gps.get("lat"), gps.get("lon"))
                if km > 40:
                    continue

                nazev = inz.get("name", "")
                lokalita = inz.get("locality", "")
                if je_realitka(nazev):
                    continue

                hash_id = str(inz.get("hash_id", ""))
                det_resp = requests.get("https://sreality.cz/" + hash_id, headers=HEADERS, timeout=8)
                if det_resp.status_code != 200:
                    continue

                detail = det_resp.json()
                popis = detail.get("text", {}).get("value", "")
                seller = detail.get("_embedded", {}).get("seller", {})
                premise = seller.get("_embedded", {}).get("premise", {})
                jmeno_prodejce = seller.get("user_name", "")

                if premise or je_realitka(popis + " " + jmeno_prodejce):
                    continue

                telefony = []
                for p in seller.get("phones", []):
                    cislo = str(p.get("code", "+420")) + " " + str(p.get("number", ""))
                    if cislo.strip():
                        telefony.append(cislo.strip())

                emaily = []
                if seller.get("email"):
                    emaily.append(seller.get("email"))

                tel_text, em_text = najdi_kontakty(popis)
                telefony = list(set(telefony + tel_text))
                emaily = list(set(emaily + em_text))

                cena_val = inz.get("price", 0)
                cena_str = str(cena_val) + " Kč" if cena_val else "Info u majitele"
                odkaz = "https://sreality.cz" + hash_id

                vysledky.append({
                    "zdroj": "Sreality.cz",
                    "nadpis": nazev + " (" + str(round(km, 1)) + " km od ST)",
                    "cena": cena_str,
                    "lokalita": lokalita,
                    "popis": popis,
                    "odkaz": odkaz,
                    "telefony": telefony,
                    "emaily": emaily
                })
        return vysledky, "Sreality.cz OK (nalezeno " + str(len(vysledky)) + " od přímých majitelů)"
    except Exception as e:
        return [], "Sreality chyba: " + str(e)

# 3. SBAZAR.CZ (Přímé čtení z české IP adresy)
def stahni_sbazar(cena_do):
    vysledky = []
    try:
        resp = requests.get("https://sbazar.cz", headers=HEADERS, timeout=10)
        soup = BeautifulSoup(resp.text, 'html.parser')
        for odkaz_tag in soup.find_all('a', href=True):
            href = odkaz_tag['href']
            text = odkaz_tag.text.strip()
            if "/inzerat/" in href and len(text) > 15:
                if je_realitka(text):
                    continue
                plny_odkaz = "https://sbazar.cz" + href if href.startswith("/") else href
                if any(v["odkaz"] == plny_odkaz for v in vysledky):
                    continue
                tel, em = najdi_kontakty(text)
                vysledky.append({
                    "zdroj": "SBazar.cz",
                    "nadpis": text[:90],
                    "cena": "Viz detail inzerátu",
                    "lokalita": "Strakonice a okolí",
                    "popis": text,
                    "odkaz": plny_odkaz,
                    "telefony": tel,
                    "emaily": em
                })
        return vysledky, "SBazar.cz OK (nalezeno " + str(len(vysledky)) + " nabídek)"
    except Exception as e:
        return [], "SBazar chyba: " + str(e)

# 4. ANNONCE.CZ
def stahni_annonce(kat):
    vysledky = []
    urls = {
        "Vše": "https://annonce.cz",
        "Byty": "https://annonce.cz",
        "Domy": "https://annonce.cz",
        "Pozemky": "https://annonce.cz"
    }
        st.markdown("### 📊 Výsledek připojení k portálům:")
    st.write("\n".join(["• " + x for x in logy]))

    if not vsechny_vysledky:
        st.warning("Nebyly nalezeny žádné soukromé inzeráty odpovídající filtru.")
        return

    st.success("Nalezeno celkem " + str(len(vsechny_vysledky)) + " nabídek od přímých majitelů!")
    list(map(zobraz_kartu, vsechny_vysledky))

if st.button("🔍 Prohledat všechny portály", use_container_width=True, type="primary"):
    spustit_vyhledavani()

