import streamlit as st
import requests
from bs4 import BeautifulSoup
import xml.etree.ElementTree as ET
import re

st.set_page_config(page_title="Reality Strakonicko (Bez RK)", page_icon="🏠", layout="centered")

st.title("🏠 Soukromé nemovitosti")
st.caption("Vyhledávač soukromé inzerce v okruhu 40 km od Strakonic")

col1, col2 = st.columns(2)
kategorie = col1.selectbox("Typ nemovitosti", ["Vše", "Byty", "Domy", "Pozemky"])
max_cena = col2.number_input("Max. cena (Kč)", min_value=0, value=20000000, step=500000)

zdroje = st.multiselect(
    "Prohledávané zdroje",
    ["Vyhledávač inzerce (Bazoš, SBazar, Bezrealitky)", "Annonce.cz (Jihočeský + Plzeňský)", "Hyperinzerce.cz"],
    default=["Vyhledávač inzerce (Bazoš, SBazar, Bezrealitky)", "Annonce.cz (Jihočeský + Plzeňský)", "Hyperinzerce.cz"]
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
    "sušice", "klatovy", "nepomuk", "kasejovice", "březnice", "rožmitál",
    "386 01", "38601", "387 01", "388 01", "389 01", "341 01", "397 01"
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
    telefony = list(set([t.strip() for t in re.findall(r'(?:\+420\s*)?(?:\d{3}\s*\d{3}\s*\d{3}|\d{9})', text) if not t.strip().startswith(("000", "123", "386", "387", "388", "389"))]))
    emaily = list(set(re.findall(r'[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}', text)))
    return telefony, emaily

# 1. PROHLEDÁVÁNÍ INDEXU (Obchází blokaci Bazoše i SBazaru ze zahraničních serverů)
def stahni_pres_vyhledavac(kat):
    vysledky = []
    slovo = "prodej nemovitosti"
    if kat == "Byty":
        slovo = "prodej bytu"
    elif kat == "Domy":
        slovo = "prodej domu"
    elif kat == "Pozemky":
        slovo = "prodej pozemku"

    mesta = ["Strakonice", "Volyně", "Blatná", "Vodňany", "Horažďovice", "Písek", "Vimperk"]
    portaly = ["reality.bazos.cz", "sbazar.cz", "bezrealitky.cz"]

    try:
        for portal in portaly:
            for mesto in mesta:
                q = "site:" + portal + " " + slovo + " " + mesto
                resp = requests.get(
                    "https://bing.com",
                    params={"q": q, "format": "rss", "count": "10", "cc": "CZ", "setlang": "cs"},
                    headers=HEADERS,
                    timeout=10
                )
                if resp.status_code != 200:
                    continue
                try:
                    root = ET.fromstring(resp.content)
                    for item in root.findall('.//item'):
                        nadpis = item.find('title').text if item.find('title') is not None else ""
                        odkaz = item.find('link').text if item.find('link') is not None else ""
                        popis = item.find('description').text if item.find('description') is not None else ""
                        cely_text = nadpis + " " + popis

                        # Přísná kontrola, že odkaz je opravdu z vybraného českého portálu
                        if portal not in odkaz:
                            continue
                        # Vyřazení obecných výpisů kategorií (chceme konkrétní inzeráty)
                        if "bazos.cz" in odkaz and "/inzerat/" not in odkaz:
                            continue
                        if "sbazar.cz" in odkaz and "/inzerat/" not in odkaz:
                            continue
                        if "bezrealitky.cz" in odkaz and "/nemovitosti-byty-domy/" not in odkaz:
                            continue

                        if je_realitka(cely_text) or not je_v_okoli(cely_text):
                            continue
                        if "pronájem" in cely_text.lower() or "pronajmu" in cely_text.lower() or "koupím" in cely_text.lower():
                            continue

                        zdroj_nazev = "Bazoš.cz" if "bazos" in odkaz else ("SBazar.cz" if "sbazar" in odkaz else "Bezrealitky.cz")
                        tel, em = najdi_kontakty(cely_text)

                        if not any(v["odkaz"] == odkaz for v in vysledky):
                            vysledky.append({
                                "zdroj": zdroj_nazev,
                                "nadpis": nadpis,
                                "cena": "Viz popis / detail inzerátu",
                                "lokalita": mesto + " a okolí",
                                "popis": popis,
                                "odkaz": odkaz,
                                "telefony": tel,
                                "emaily": em
                            })
                except Exception:
                    continue
        return vysledky, "Vyhledávač portálů OK (nalezeno " + str(len(vysledky)) + " reálných inzerátů)"
    except Exception as e:
        return [], "Vyhledávač chyba: " + str(e)


# 2. ANNONCE.CZ (Jihočeský i Plzeňský kraj)
def stahni_annonce(kat):
    vysledky = []
    urls = {
        "Vše": "https://annonce.cz",
        "Byty": "https://annonce.cz",
        "Domy": "https://annonce.cz",
        "Pozemky": "https://annonce.cz"
    }
    kraje = ["jihocesky-kraj", "plzensky-kraj"]
    try:
        for kraj in kraje:
            resp = requests.get(urls[kat], params={"nabidka": "soukroma", "kraj": kraj}, headers=HEADERS, timeout=10)
            soup = BeautifulSoup(resp.text, 'html.parser')
            for box in soup.find_all('div', class_='box-inzerat')[:40]:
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
                vysledky.append({
                    "zdroj": "Annonce.cz",
                    "nadpis": nadpis,
                    "cena": cena,
                    "lokalita": "Strakonicko (" + kraj + ")",
                    "popis": text_boxu[:400] + "...",
                    "odkaz": odkaz,
                    "telefony": tel,
                    "emaily": em
                })
        return vysledky, "Annonce OK (nalezeno " + str(len(vysledky)) + " v okolí)"
    except Exception as e:
        return [], "Annonce chyba: " + str(e)

# 3. HYPERINZERCE.CZ
def stahni_hyperinzerce():
    vysledky = []
    try:
        resp = requests.get("https://hyperinzerce.cz", params={"typ": "prodej", "inzerent": "soukromy"}, headers=HEADERS, timeout=10)
        soup = BeautifulSoup(resp.text, 'html.parser')
        for item in soup.find_all('div', class_='inzerat')[:40]:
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
            vysledky.append({
                "zdroj": "Hyperinzerce.cz",
                "nadpis": nadpis,
                "cena": "Viz detail",
                "lokalita": "Okolí Strakonic",
                "popis": popis[:350] + "...",
                "odkaz": odkaz,
                "telefony": tel,
                "emaily": em
            })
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
    st.info("⏳ Prohledávám inzerci v okruhu 40 km od Strakonic...")
    if "Vyhledávač inzerce (Bazoš, SBazar, Bezrealitky)" in zdroje:
        res_v, stav_v = stahni_pres_vyhledavac(kategorie)
        vsechny_vysledky.extend(res_v)
        logy.append(stav_v)
    if "Annonce.cz (Jihočeský + Plzeňský)" in zdroje:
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
c1.link_button("Bazoš.cz (Strakonicko)", "https://bazos.cz", use_container_width=True)
c1.link_button("Bezrealitky.cz (Strakonice)", "https://bezrealitky.cz", use_container_width=True)
c2.link_button("Annonce.cz (Soukromé)", "https://annonce.cz", use_container_width=True)
c2.link_button("SBazar.cz (Strakonice)", "https://sbazar.cz", use_container_width=True)
