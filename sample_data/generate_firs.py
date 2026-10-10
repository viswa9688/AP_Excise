"""Build fictional practice FIRs. Degraded prints, not handwriting.

Run from the repo root after installing Pillow and reportlab:

    api/.venv/bin/pip install -e "./api[samples]"
    api/.venv/bin/python sample_data/generate_firs.py
"""

from __future__ import annotations

import json
import random
import urllib.request
from copy import deepcopy
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "sample_data" / "firs"
FONT_DIR = ROOT / "sample_data" / "fonts"
LATIN_FONT = FONT_DIR / "NotoSans-Regular.ttf"
TELUGU_FONT = FONT_DIR / "NotoSansTelugu-Regular.ttf"

LATIN_URLS = [
    "https://cdn.jsdelivr.net/fontsource/fonts/noto-sans@5.2.8/latin-400-normal.ttf",
    "https://github.com/notofonts/latin-greek-cyrillic/raw/main/fonts/NotoSans/hinted/ttf/NotoSans-Regular.ttf",
]
TELUGU_URLS = [
    "https://github.com/notofonts/noto-fonts/raw/main/hinted/ttf/NotoSansTelugu/NotoSansTelugu-Regular.ttf",
    "https://cdn.jsdelivr.net/fontsource/fonts/noto-sans-telugu@5.2.8/telugu-400-normal.ttf",
]

LABELS = {
    "en": {
        "banner": "FICTIONAL PRACTICE FIR - NOT A REAL CASE",
        "fir_number": "FIR number",
        "occurred_at": "Date and time",
        "station": "Station",
        "district": "District",
        "name": "Accused",
        "aliases": "Aliases",
        "father_name": "Father's name",
        "age": "Age",
        "address": "Address",
        "phone": "Phone",
        "vehicles": "Vehicle",
        "seizures": "Seizure",
        "place_of_offence": "Place of offence",
        "sections": "Sections",
        "complainant_or_officer": "Complainant or officer",
    },
    "te": {
        "banner": "కల్పిత అభ్యాస ఎఫ్.ఐ.ఆర్ - నిజమైన కేసు కాదు",
        "fir_number": "ఎఫ్.ఐ.ఆర్ నంబర్",
        "occurred_at": "తేదీ మరియు సమయం",
        "station": "స్టేషన్",
        "district": "జిల్లా",
        "name": "నిందితుడు",
        "aliases": "మారుపేర్లు",
        "father_name": "తండ్రి పేరు",
        "age": "వయస్సు",
        "address": "చిరునామా",
        "phone": "ఫోన్",
        "vehicles": "వాహనం",
        "seizures": "స్వాధీనం",
        "place_of_offence": "సంఘటన స్థలం",
        "sections": "సెక్షన్లు",
        "complainant_or_officer": "ఫిర్యాదుదారు / అధికారి",
    },
}


def person(name, aliases, father, age, address, phone):
    return {
        "name": name,
        "aliases": aliases,
        "father_name": father,
        "age": age,
        "address": address,
        "phone": phone,
    }


def vehicle(number, description):
    return {"number": number, "description": description}


def seizure(item, quantity, unit):
    return {"item": item, "quantity": quantity, "unit": unit}


def fir(**fields):
    return fields


def changed(truth, **updates):
    copy = deepcopy(truth)
    copy.update(updates)
    return copy


STORIES = []


def add(filename, language, truth, extraction, ocr_text, **render):
    STORIES.append(
        {
            "filename": filename,
            "language": language,
            "ground_truth": truth,
            "extraction": extraction,
            "ocr_text": ocr_text,
            "render": {
                "rotate": 0,
                "warp": False,
                "shadow": False,
                "blur": 0,
                "noise": 0,
                "stamp": False,
                "jpeg_quality": 35,
                **render,
            },
        }
    )


def build_stories() -> None:
    first = fir(
        fir_number="VSP/EX/2024/0142",
        occurred_at="2024-03-12T21:40:00",
        station="Visakhapatnam Excise Station",
        district="Visakhapatnam",
        accused=[
            person("Ramesh Babu", ["Ramu"], "Venkata Rao", 34, "Dwaraka Nagar, Visakhapatnam", "9848012345")
        ],
        vehicles=[vehicle("AP31AB1234", "white goods auto")],
        seizures=[seizure("illicit liquor", 24, "bottles")],
        place_of_offence="Near MVP Colony main road",
        sections=["34(a) AP Excise Act"],
        complainant_or_officer="SI K. Prasad",
    )
    first_read = changed(first, accused=[person("Ramessh Babu", ["Ramu"], "Venkata Rao", 34, "Dwaraka Nagar, Visakhapatnam", None)])
    add(
        "01-english-vsp.pdf",
        "en",
        first,
        first_read,
        "FIR VSP/EX/2024/0142. 12 Mar 2024 21:40. Visakhapatnam Excise Station.\n"
        "Accused Ramessh Babu alias Ramu, father Venkata Rao, age 34, Dwaraka Nagar.\n"
        "Phone not readable. Vehicle AP31AB1234 white goods auto.\n"
        "Seizure illicit liquor 24 bottles. Near MVP Colony main road. Section 34(a). SI K. Prasad.",
    )

    second = fir(
        fir_number="GNT/EX/2024/0088",
        occurred_at="2024-04-02T18:15:00",
        station="గుంటూరు ఎక్సైజ్ స్టేషన్",
        district="గుంటూరు",
        accused=[person("శ్రీనివాస్ రెడ్డి", ["శ్రీను"], "వెంకటరెడ్డి", 41, "బ్రాడీపేట, గుంటూరు", "9908011122")],
        vehicles=[vehicle("AP07T4410", "ఆటో")],
        seizures=[seizure("ఇల్లిసిట్ లిక్కర్", 18, "సీసాలు")],
        place_of_offence="కంకర రోడ్డు, గుంటూరు",
        sections=["34(a)"],
        complainant_or_officer="SI లక్ష్మీ",
    )
    second_read = deepcopy(second)
    second_read["accused"][0]["name"] = "శ్రీనివాసరెడ్డి"
    second_read["seizures"][0]["unit"] = None
    add(
        "02-telugu-gnt.pdf",
        "te",
        second,
        second_read,
        "ఎఫ్.ఐ.ఆర్ GNT/EX/2024/0088. 02-04-2024 18:15. గుంటూరు ఎక్సైజ్ స్టేషన్.\n"
        "నిందితుడు శ్రీనివాసరెడ్డి, మారుపేరు శ్రీను, తండ్రి వెంకటరెడ్డి, వయస్సు 41.\n"
        "స్వాధీనం ఇల్లిసిట్ లిక్కర్ 18. కొలత కనబడలేదు. వాహనం AP07T4410.",
    )

    third = fir(
        fir_number="VSP/EX/2024/0201",
        occurred_at="2024-05-19T23:05:00",
        station="Visakhapatnam Excise Station",
        district="Visakhapatnam",
        accused=[person("Venkatesh", ["వెంకటేష్", "Venky"], "Narayana", 29, "Gajuwaka", "9848099001")],
        vehicles=[vehicle("AP39R2201", "motorcycle")],
        seizures=[seizure("arrack", 40, "litres")],
        place_of_offence="Pedagantyada",
        sections=["34(a) AP Excise Act", "7-B"],
        complainant_or_officer="ASI Ravi",
    )
    third_read = deepcopy(third)
    third_read["accused"][0]["aliases"] = []
    add(
        "03-mixed-vsp.pdf",
        "mixed",
        third,
        third_read,
        "FIR VSP/EX/2024/0201. 19 May 2024 23:05. Visakhapatnam Excise Station.\n"
        "Accused Venkatesh s/o Narayana, age 29, Gajuwaka. Alias line covered.\n"
        "Vehicle AP39R2201 motorcycle. Arrack 40 litres. Pedagantyada. ASI Ravi.",
    )

    fourth = fir(
        fir_number="GNT/EX/2024/0110",
        occurred_at="2024-06-01T20:10:00",
        station="Guntur Excise Station",
        district="Guntur",
        accused=[person("Suresh Kumar", ["Suri"], "Anjaneyulu", 38, "Arundelpet, Guntur", "9988776655")],
        vehicles=[vehicle("AP07BX9090", "goods van")],
        seizures=[seizure("IMFL", 10, "bottles")],
        place_of_offence="Brodipet lane",
        sections=["34(a) AP Excise Act"],
        complainant_or_officer="CI Naidu",
    )
    fourth_read = deepcopy(fourth)
    fourth_read["accused"][0]["name"] = "Suresh Kumr"
    fourth_read["vehicles"][0]["number"] = "AP07BX909O"
    add(
        "04-english-warp-gnt.jpg",
        "en",
        fourth,
        fourth_read,
        "FIR GNT/EX/2024/0110. Page photographed at an angle.\n"
        "Accused Suresh Kumr alias Suri. Vehicle looks like AP07BX909O.\n"
        "IMFL 10 bottles. Brodipet lane. CI Naidu.",
        rotate=7,
        warp=True,
        shadow=True,
        jpeg_quality=30,
    )

    fifth = fir(
        fir_number="VSP/EX/2024/0177",
        occurred_at="2024-06-14T16:45:00",
        station="విశాఖపట్నం ఎక్సైజ్ స్టేషన్",
        district="విశాఖపట్నం",
        accused=[person("నాగేశ్వరరావు", ["నాగు"], "రామయ్య", 45, "మధురవాడ", "9700012345")],
        vehicles=[vehicle("AP31Q1008", "కారు")],
        seizures=[seizure("గంజాయి", 1.5, "కిలోలు")],
        place_of_offence="మధురవాడ బైపాస్",
        sections=["NDPS 20(b)"],
        complainant_or_officer="SI ప్రసాద్",
    )
    fifth_read = deepcopy(fifth)
    fifth_read["seizures"][0]["quantity"] = 15
    add(
        "05-telugu-shadow-vsp.jpg",
        "te",
        fifth,
        fifth_read,
        "ఎఫ్.ఐ.ఆర్ VSP/EX/2024/0177. నీడ పడిన పేజీ.\n"
        "నిందితుడు నాగేశ్వరరావు. స్వాధీనం గంజాయి 15 కిలోలు అని అనిపించింది.\n"
        "వాహనం AP31Q1008. మధురవాడ బైపాస్.",
        shadow=True,
        noise=0.08,
        jpeg_quality=28,
        rotate=3,
    )

    sixth = fir(
        fir_number="GNT/EX/2024/0302",
        occurred_at="2024-07-03T19:20:00",
        station="Guntur Excise Station",
        district="Guntur",
        accused=[person("Mahesh", ["మహేష్", "Mahi"], "Krishna", 27, "Patnam Bazaar, Guntur", "9123456780")],
        vehicles=[vehicle("AP07C3301", "scooter")],
        seizures=[seizure("illicit liquor", 30, "bottles")],
        place_of_offence="Patnam Bazaar",
        sections=["34(a) AP Excise Act"],
        complainant_or_officer="HC Babu",
    )
    sixth_read = deepcopy(sixth)
    sixth_read["accused"][0]["name"] = "Mahe"
    sixth_read["accused"][0]["aliases"] = []
    add(
        "06-mixed-stamp-gnt.jpg",
        "mixed",
        sixth,
        sixth_read,
        "FIR GNT/EX/2024/0302. A red stamp covers the accused name.\n"
        "Name reads Mahe. Father Krishna, age 27, Patnam Bazaar.\n"
        "Vehicle AP07C3301. Illicit liquor 30 bottles. HC Babu.",
        stamp=True,
        warp=True,
        jpeg_quality=32,
        rotate=4,
    )

    seventh = fir(
        fir_number="VSP/EX/2024/0255",
        occurred_at="2024-07-21T22:00:00",
        station="Anakapalle Excise Station",
        district="Visakhapatnam",
        accused=[
            person(
                "Pothina Appala Naidu",
                ["Appala", "Pappu"],
                "Pothina Ramu",
                36,
                "Anakapalle",
                "9848112233",
            )
        ],
        vehicles=[vehicle("AP31TT7781", "tractor")],
        seizures=[seizure("jaggery wash", 200, "litres")],
        place_of_offence="Anakapalle outskirts",
        sections=["34(a) AP Excise Act"],
        complainant_or_officer="SI Devi",
    )
    seventh_read = deepcopy(seventh)
    seventh_read["accused"][0]["aliases"] = ["Pappu"]
    add(
        "07-english-aliases-vsp.pdf",
        "en",
        seventh,
        seventh_read,
        "FIR VSP/EX/2024/0255. Anakapalle Excise Station. 21 Jul 2024 22:00.\n"
        "Accused Pothina Appala Naidu alias Pappu. The other alias is smudged.\n"
        "Father Pothina Ramu, age 36. Tractor AP31TT7781. Jaggery wash 200 litres. SI Devi.",
    )

    eighth = fir(
        fir_number="GNT/EX/2024/0419",
        occurred_at="2024-08-09T17:30:00",
        station="తెనాలి ఎక్సైజ్ స్టేషన్",
        district="గుంటూరు",
        accused=[person("రాజు", ["రాజన్న"], "సాంబయ్య", 32, "తెనాలి", None)],
        vehicles=[],
        seizures=[seizure("లిక్కర్", 8, "సీసాలు")],
        place_of_offence="తెనాలి బస్టాండ్",
        sections=["34(a)"],
        complainant_or_officer="ASI కుమార్",
    )
    eighth_read = deepcopy(eighth)
    eighth_read["accused"][0]["age"] = None
    add(
        "08-telugu-missing-gnt.pdf",
        "te",
        eighth,
        eighth_read,
        "ఎఫ్.ఐ.ఆర్ GNT/EX/2024/0419. తెనాలి ఎక్సైజ్ స్టేషన్.\n"
        "నిందితుడు రాజు, మారుపేరు రాజన్న, తండ్రి సాంబయ్య. వయస్సు ఖాళీగా కనిపించింది.\n"
        "ఫోన్ లేదు. వాహనం లేదు. లిక్కర్ 8 సీసాలు. తెనాలి బస్టాండ్.",
    )

    ninth = fir(
        fir_number="VSP/EX/2024/0288",
        occurred_at="2024-08-18T21:12:00",
        station="Gopalapatnam Excise Outpost",
        district="Visakhapatnam",
        accused=[person("K. Lakshmi", ["Lucky"], "K. Rao", 31, "Gopalapatnam", "9000011111")],
        vehicles=[vehicle("AP31K5544", "car")],
        seizures=[seizure("beer", 48, "cans")],
        place_of_offence="Gopalapatnam",
        sections=[],
        complainant_or_officer="WSI Anitha",
    )
    ninth_read = deepcopy(ninth)
    ninth_read["sections"] = ["34(a) AP Excise Act"]
    add(
        "09-mixed-missing-sections-vsp.jpg",
        "mixed",
        ninth,
        ninth_read,
        "FIR VSP/EX/2024/0288. Gopalapatnam Excise Outpost.\n"
        "Accused K. Lakshmi alias Lucky, father K. Rao, age 31. Phone 9000011111.\n"
        "Sections box is blank on the page. Beer 48 cans. Car AP31K5544. WSI Anitha.",
        shadow=True,
        warp=True,
        jpeg_quality=34,
        rotate=5,
    )

    tenth = fir(
        fir_number="GNT/EX/2024/0501",
        occurred_at="2024-09-02T01:10:00",
        station="Guntur Excise Station",
        district="Guntur",
        accused=[person("D. Venkata Rao", ["Venkat"], "D. Subba Rao", 44, "Nallapadu, Guntur", "9949001122")],
        vehicles=[vehicle("AP07M8080", "lorry")],
        seizures=[seizure("illicit liquor", 120, "bottles")],
        place_of_offence="Nallapadu check post",
        sections=["34(a) AP Excise Act"],
        complainant_or_officer="CI Farooq",
    )
    tenth_read = changed(
        tenth,
        accused=[],
        vehicles=[],
        seizures=[seizure("bottles", None, None)],
        place_of_offence=None,
        sections=[],
        complainant_or_officer=None,
        station=None,
        occurred_at=None,
    )
    add(
        "10-english-noise-gnt.jpg",
        "en",
        tenth,
        tenth_read,
        "Very poor scan. FIR GNT/EX/2024/0501 is partly visible.\n"
        "Accused name unreadable. Some bottles. The rest of the page is noise.",
        rotate=9,
        warp=True,
        shadow=True,
        blur=2.4,
        noise=0.22,
        jpeg_quality=18,
    )

    eleventh = fir(
        fir_number="VSP/EX/2024/0330",
        occurred_at="2024-09-15T20:40:00",
        station="విశాఖపట్నం ఎక్సైజ్ స్టేషన్",
        district="విశాఖపట్నం",
        accused=[person("అప్పారావు", ["అప్పు"], "సత్యం", 39, "గాజువాక", "9866123400")],
        vehicles=[vehicle("AP31Z4545", "ఆటో")],
        seizures=[seizure("అర్రాక్", 60, "లీటర్లు")],
        place_of_offence="గాజువాక కూడలి",
        sections=["34(a)"],
        complainant_or_officer="SI రమేష్",
    )
    eleventh_read = changed(
        eleventh,
        accused=[],
        vehicles=[],
        seizures=[],
        place_of_offence=None,
        sections=[],
        complainant_or_officer=None,
        station=None,
        occurred_at=None,
    )
    add(
        "11-telugu-poor-vsp.jpg",
        "te",
        eleventh,
        eleventh_read,
        "చదవలేని పేజీ. FIR VSP/EX/2024/0330 మాత్రమే కనిపించింది.\n"
        "మిగతా పాఠ్యం నీడ, గీతలు మరియు మసకతో పోయింది.",
        rotate=8,
        warp=True,
        shadow=True,
        blur=3.0,
        noise=0.28,
        stamp=True,
        jpeg_quality=16,
    )

    twelfth = fir(
        fir_number="GNT/EX/2024/0606",
        occurred_at=None,
        station=None,
        district="Guntur",
        accused=[person("B. Naresh", ["Nari"], "B. Raju", 22, "Mangalagiri", "9811112222")],
        vehicles=[vehicle("AP07Z1010", "bike")],
        seizures=[seizure("ID liquor", 6, "bottles")],
        place_of_offence="Mangalagiri bus stand",
        sections=["34(a) AP Excise Act"],
        complainant_or_officer="SI Rao",
    )
    twelfth_read = deepcopy(twelfth)
    twelfth_read["vehicles"] = []
    add(
        "12-english-missing-date-gnt.pdf",
        "en",
        twelfth,
        twelfth_read,
        "FIR GNT/EX/2024/0606. Date and station were left blank on the form.\n"
        "Accused B. Naresh alias Nari, father B. Raju, age 22, Mangalagiri, phone 9811112222.\n"
        "Vehicle line is smudged. ID liquor 6 bottles. Mangalagiri bus stand. SI Rao.",
    )


def download(path: Path, urls: list[str], min_bytes: int = 1000) -> None:
    if path.exists() and path.stat().st_size >= min_bytes:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    last_error = "no url succeeded"
    for url in urls:
        try:
            urllib.request.urlretrieve(url, path)
        except Exception as exc:
            last_error = str(exc)
            continue
        if path.exists() and path.stat().st_size >= min_bytes:
            return
    raise SystemExit(f"Could not download {path.name}: {last_error}")


def has_telugu(text: str) -> bool:
    return any("\u0c00" <= char <= "\u0c7f" for char in text)


def script_runs(text: str) -> list[tuple[str, str]]:
    if not text:
        return []
    runs: list[tuple[str, str]] = []
    current = text[0]
    script = "te" if has_telugu(text[0]) else "en"
    for char in text[1:]:
        next_script = "te" if has_telugu(char) else "en"
        if next_script == script:
            current += char
        else:
            runs.append((current, script))
            current = char
            script = next_script
    runs.append((current, script))
    return runs


def lines_for(story: dict) -> list[str]:
    language = "te" if story["language"] == "te" else "en"
    labels = LABELS[language]
    truth = story["ground_truth"]
    rows = [labels["banner"], f"{labels['fir_number']}: {truth['fir_number']}"]
    for key in ("occurred_at", "station", "district", "place_of_offence", "complainant_or_officer"):
        value = truth.get(key)
        if value:
            rows.append(f"{labels[key]}: {value}")
    for accused in truth["accused"]:
        for key in ("name", "aliases", "father_name", "age", "address", "phone"):
            value = accused.get(key)
            if value in (None, [], ""):
                continue
            shown = ", ".join(value) if isinstance(value, list) else value
            rows.append(f"{labels[key]}: {shown}")
    for item in truth["vehicles"]:
        rows.append(f"{labels['vehicles']}: {item['number']} {item['description']}")
    for item in truth["seizures"]:
        rows.append(f"{labels['seizures']}: {item['item']} {item['quantity']} {item['unit']}")
    if truth["sections"]:
        rows.append(f"{labels['sections']}: {', '.join(truth['sections'])}")
    return rows


def wrap(text: str, width: int) -> list[str]:
    words = text.split(" ")
    rows: list[str] = []
    current = ""
    for word in words:
        trial = word if not current else f"{current} {word}"
        if len(trial) > width and current:
            rows.append(current)
            current = word
        else:
            current = trial
    if current:
        rows.append(current)
    return rows or [""]


def write_pdf(story: dict, path: Path, fonts: dict[str, str]) -> None:
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.pdfgen import canvas

    pdfmetrics.registerFont(TTFont("NotoSans", fonts["en"]))
    pdfmetrics.registerFont(TTFont("NotoSansTelugu", fonts["te"]))
    page = canvas.Canvas(str(path), pagesize=(595, 842))
    y = 800
    for row in lines_for(story):
        for piece in wrap(row, 70):
            x = 48
            for run, script in script_runs(piece):
                font = "NotoSansTelugu" if script == "te" else "NotoSans"
                page.setFont(font, 11)
                page.drawString(x, y, run)
                x += page.stringWidth(run, font, 11)
            y -= 18
    page.save()


def write_jpeg(story: dict, path: Path, fonts: dict[str, object]) -> None:
    from PIL import Image, ImageDraw, ImageFilter, ImageFont

    page = Image.new("RGB", (900, 1240), (250, 247, 240))
    draw = ImageDraw.Draw(page)
    y = 48
    for row in lines_for(story):
        for piece in wrap(row, 42):
            x = 48
            for run, script in script_runs(piece):
                face = fonts[script]
                draw.text((x, y), run, fill=(22, 22, 22), font=face)
                x += face.getlength(run)
            y += 34
    render = story["render"]
    if render["stamp"]:
        page = stamp(page, fonts["en"])
    if render["blur"]:
        page = page.filter(ImageFilter.GaussianBlur(radius=render["blur"]))
    if render["rotate"]:
        page = page.rotate(render["rotate"], expand=True, fillcolor=(196, 190, 180))
    desk = Image.new("RGB", (page.width + 120, page.height + 120), (176, 170, 158))
    desk.paste(page, (60, 60))
    if render["warp"]:
        desk = warp(desk)
    if render["shadow"]:
        desk = shadow(desk)
    if render["noise"]:
        desk = noise(desk, render["noise"], story["filename"])
    desk.save(path, format="JPEG", quality=render["jpeg_quality"], optimize=True)


def stamp(image, font):
    from PIL import Image, ImageDraw

    stamp_image = Image.new("RGBA", image.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(stamp_image)
    draw.ellipse((70, 220, 520, 430), outline=(176, 24, 24, 190), width=8)
    draw.text((160, 290), "EXCISE", fill=(176, 24, 24, 200), font=font)
    return Image.alpha_composite(image.convert("RGBA"), stamp_image).convert("RGB")


def warp(image):
    from PIL import Image

    width, height = image.size
    source = [(0, 0), (width - 1, 0), (width - 1, height - 1), (0, height - 1)]
    destination = [
        (48, 24),
        (width - 28, 70),
        (width - 90, height - 30),
        (22, height - 100),
    ]
    return image.transform(
        image.size,
        Image.Transform.PERSPECTIVE,
        perspective(source, destination),
        Image.Resampling.BICUBIC,
        fillcolor=(176, 170, 158),
    )


def perspective(source, destination) -> list[float]:
    matrix = []
    vector = []
    for (x_out, y_out), (x_in, y_in) in zip(destination, source, strict=True):
        matrix.append([x_out, y_out, 1, 0, 0, 0, -x_in * x_out, -x_in * y_out])
        matrix.append([0, 0, 0, x_out, y_out, 1, -y_in * x_out, -y_in * y_out])
        vector.extend([x_in, y_in])
    return solve(matrix, vector)


def solve(matrix: list[list[float]], vector: list[float]) -> list[float]:
    rows = [row[:] + [vector[index]] for index, row in enumerate(matrix)]
    size = len(vector)
    for col in range(size):
        pivot = max(range(col, size), key=lambda row: abs(rows[row][col]))
        rows[col], rows[pivot] = rows[pivot], rows[col]
        scale = rows[col][col]
        if abs(scale) < 1e-8:
            raise RuntimeError("Could not warp the page")
        for column in range(col, size + 1):
            rows[col][column] /= scale
        for row in range(size):
            if row == col:
                continue
            factor = rows[row][col]
            for column in range(col, size + 1):
                rows[row][column] -= factor * rows[col][column]
    return [rows[index][size] for index in range(size)]


def shadow(image):
    from PIL import Image

    small = Image.new("L", (48, 48))
    pixels = small.load()
    for y in range(48):
        for x in range(48):
            distance = ((x / 47) ** 2 + (y / 47) ** 2) ** 0.5
            pixels[x, y] = max(70, min(255, int(70 + (1 - distance) * 185)))
    mask = small.resize(image.size, Image.Resampling.BILINEAR)
    dark = Image.new("RGB", image.size, (42, 38, 32))
    return Image.composite(image, dark, mask)


def noise(image, amount: float, seed: str):
    rng = random.Random(seed)
    speckled = image.copy()
    pixels = speckled.load()
    width, height = speckled.size
    for _ in range(int(width * height * amount)):
        x = rng.randrange(width)
        y = rng.randrange(height)
        delta = rng.randint(-70, 70)
        red, green, blue = pixels[x, y]
        pixels[x, y] = (
            max(0, min(255, red + delta)),
            max(0, min(255, green + delta)),
            max(0, min(255, blue + delta)),
        )
    return speckled


def main() -> None:
    build_stories()
    download(LATIN_FONT, LATIN_URLS)
    download(TELUGU_FONT, TELUGU_URLS, min_bytes=180_000)
    from PIL import ImageFont

    image_fonts = {
        "en": ImageFont.truetype(str(LATIN_FONT), 28),
        "te": ImageFont.truetype(str(TELUGU_FONT), 28),
    }
    pdf_fonts = {"en": str(LATIN_FONT), "te": str(TELUGU_FONT)}
    OUT.mkdir(parents=True, exist_ok=True)
    catalog = []
    for story in STORIES:
        if story["extraction"] == story["ground_truth"]:
            raise SystemExit(f"{story['filename']} extraction matches ground truth")
        target = OUT / story["filename"]
        if target.suffix == ".pdf":
            write_pdf(story, target, pdf_fonts)
        else:
            write_jpeg(story, target, image_fonts)
        truth_path = target.with_suffix(".json")
        truth_path.write_text(
            json.dumps(story["ground_truth"], ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        catalog.append(
            {
                "filename": story["filename"],
                "ocr_text": story["ocr_text"],
                "extraction": story["extraction"],
            }
        )
    catalog_path = ROOT / "sample_data" / "catalog.json"
    catalog_path.write_text(json.dumps(catalog, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {len(STORIES)} FIRs to {OUT}")


if __name__ == "__main__":
    main()
