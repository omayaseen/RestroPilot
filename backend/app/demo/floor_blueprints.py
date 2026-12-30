"""Concept-specific, non-overlapping floor-plan blueprints for Kozhikode demo branches."""

from typing import Any


def _sec(
    key: str,
    name: str,
    stype: str,
    x: float,
    y: float,
    w: float,
    h: float,
    color: str,
) -> dict[str, Any]:
    return {
        "key": key,
        "name": name,
        "section_type": stype,
        "pos_x": x,
        "pos_y": y,
        "width": w,
        "height": h,
        "visual_props": {"color": color, "opacity": 0.14},
    }


def _el(
    etype: str,
    label: str,
    x: float,
    y: float,
    w: float,
    h: float,
    rotation: float = 0.0,
) -> dict[str, Any]:
    return {
        "element_type": etype,
        "label": label,
        "pos_x": x,
        "pos_y": y,
        "width": w,
        "height": h,
        "rotation": rotation,
    }


def _tbl(
    number: str,
    capacity: int,
    shape: str,
    x: float,
    y: float,
    w: float,
    h: float,
    section_key: str,
    description: str = "",
) -> dict[str, Any]:
    return {
        "table_number": number,
        "capacity": capacity,
        "shape": shape,
        "pos_x": x,
        "pos_y": y,
        "width": w,
        "height": h,
        "rotation": 0.0,
        "section_key": section_key,
        "description": description,
    }


def assert_no_table_overlaps(floors: list[dict[str, Any]]) -> None:
    """Guard against accidental overlapping tables in demo blueprints."""
    for floor in floors:
        tables = floor["tables"]
        for i, a in enumerate(tables):
            ax1, ay1 = a["pos_x"], a["pos_y"]
            ax2, ay2 = ax1 + a["width"], ay1 + a["height"]
            for b in tables[i + 1 :]:
                bx1, by1 = b["pos_x"], b["pos_y"]
                bx2, by2 = bx1 + b["width"], by1 + b["height"]
                if ax1 < bx2 and ax2 > bx1 and ay1 < by2 and ay2 > by1:
                    raise ValueError(
                        f"Overlapping tables {a['table_number']} and {b['table_number']} "
                        f"on floor {floor['name']}"
                    )


def _malabar_ground() -> dict[str, Any]:
    return {
        "name": "Ground Floor",
        "width": 1200,
        "height": 740,
        "sections": [
            _sec("main", "Main Dining Hall", "indoor", 240, 60, 560, 440, "#1e3a8a"),
            _sec("family", "Family Lounge", "indoor", 830, 60, 320, 440, "#0284c7"),
            _sec("verandah", "Sea Breeze Verandah", "terrace", 240, 530, 560, 165, "#059669"),
        ],
        "elements": [
            _el("wall", "", 20, 20, 1160, 14),
            _el("wall", "", 20, 20, 14, 700),
            _el("wall", "", 1166, 20, 14, 700),
            _el("wall", "", 20, 706, 1160, 14),
            _el("door", "Main Entry", 90, 700, 96, 18),
            _el("reception", "Reception", 55, 560, 150, 72),
            _el("counter", "Sulaimani Counter", 55, 360, 145, 130),
            _el("kitchen", "Malabar Kitchen", 55, 60, 155, 250),
            _el("partition", "", 810, 60, 10, 440),
            _el("window", "Beach Windows", 300, 706, 440, 12),
            _el("restroom", "Washrooms", 860, 550, 260, 120),
        ],
        "tables": [
            _tbl("T1", 4, "rectangle", 280, 110, 110, 74, "main", "Near spice display"),
            _tbl("T2", 4, "rectangle", 460, 110, 110, 74, "main", "Center dining"),
            _tbl("T3", 4, "round", 640, 108, 86, 86, "main", "Corner round table"),
            _tbl("T4", 2, "square", 290, 250, 72, 72, "main", "Two-top window side"),
            _tbl("T5", 6, "rectangle", 435, 248, 146, 80, "main", "Family centerpiece"),
            _tbl("T6", 4, "square", 648, 252, 82, 82, "main", "Main aisle booth"),
            _tbl("T7", 2, "round", 290, 390, 72, 72, "main", "Quiet corner"),
            _tbl("T8", 4, "rectangle", 455, 388, 116, 76, "main", "Near counter"),
            _tbl("T9", 4, "round", 642, 384, 86, 86, "main", "Main hall south"),
            _tbl("F1", 6, "rectangle", 870, 108, 146, 82, "family", "Family alcove 1"),
            _tbl("F2", 8, "oval", 870, 242, 190, 96, "family", "Grand family table"),
            _tbl("F3", 6, "rectangle", 870, 388, 146, 82, "family", "Family alcove 2"),
            _tbl("V1", 4, "round", 295, 572, 84, 84, "verandah", "Sea breeze view"),
            _tbl("V2", 4, "round", 465, 572, 84, 84, "verandah", "Sea breeze view"),
            _tbl("V3", 4, "round", 635, 572, 84, 84, "verandah", "Sea breeze view"),
        ],
    }


def _malabar_first() -> dict[str, Any]:
    return {
        "name": "First Floor — Majlis & PDR",
        "width": 1100,
        "height": 640,
        "sections": [
            _sec("pdr", "Private Dining Suites", "private_dining", 60, 60, 440, 260, "#4f46e5"),
            _sec("upper", "Heritage Gallery", "indoor", 540, 60, 500, 520, "#1e3a8a"),
            _sec("balcony", "Upper Balcony", "outdoor", 60, 360, 440, 220, "#059669"),
        ],
        "elements": [
            _el("wall", "", 20, 20, 1060, 14),
            _el("wall", "", 20, 20, 14, 600),
            _el("wall", "", 1066, 20, 14, 600),
            _el("wall", "", 20, 606, 1060, 14),
            _el("partition", "", 516, 60, 10, 520),
            _el("counter", "Service Station", 890, 460, 130, 80),
            _el("window", "Skyline View", 120, 606, 300, 12),
        ],
        "tables": [
            _tbl("P1", 10, "rectangle", 105, 130, 180, 96, "pdr", "Private dining suite A"),
            _tbl("P2", 6, "oval", 325, 136, 140, 86, "pdr", "Private dining suite B"),
            _tbl("U1", 4, "rectangle", 590, 110, 116, 76, "upper", "Gallery window"),
            _tbl("U2", 4, "rectangle", 790, 110, 116, 76, "upper", "Gallery east"),
            _tbl("U3", 6, "rectangle", 590, 250, 146, 84, "upper", "Group dining"),
            _tbl("U4", 4, "round", 810, 250, 88, 88, "upper", "Center round"),
            _tbl("U5", 4, "square", 595, 420, 82, 82, "upper", "South gallery"),
            _tbl("U6", 2, "round", 745, 428, 72, 72, "upper", "Intimate corner"),
            _tbl("B1", 4, "round", 120, 425, 86, 86, "balcony", "Balcony breeze"),
            _tbl("B2", 4, "round", 315, 425, 86, 86, "balcony", "Balcony sunset"),
        ],
    }


def _kerala_layout() -> dict[str, Any]:
    return {
        "name": "Heritage Courtyard Floor",
        "width": 1160,
        "height": 700,
        "sections": [
            _sec("sadya", "Sadya Hall", "indoor", 250, 60, 560, 380, "#1e3a8a"),
            _sec("courtyard", "Nalukettu Courtyard", "patio", 250, 470, 560, 180, "#059669"),
            _sec("alcove", "Family Alcove", "private_dining", 840, 60, 270, 590, "#4f46e5"),
        ],
        "elements": [
            _el("wall", "", 20, 20, 1120, 14),
            _el("wall", "", 20, 20, 14, 660),
            _el("wall", "", 1126, 20, 14, 660),
            _el("wall", "", 20, 666, 1120, 14),
            _el("kitchen", "Oottupura Kitchen", 52, 60, 165, 290),
            _el("counter", "Chaya & Snack Bar", 52, 390, 165, 115),
            _el("reception", "Welcome Desk", 52, 545, 165, 72),
            _el("door", "Wooden Gate", 92, 660, 96, 16),
            _el("partition", "", 824, 60, 10, 380),
        ],
        "tables": [
            _tbl("K1", 4, "rectangle", 290, 100, 118, 76, "sadya", "Banana leaf seating"),
            _tbl("K2", 6, "rectangle", 470, 100, 150, 76, "sadya", "Sadya long table"),
            _tbl("K3", 4, "rectangle", 675, 100, 112, 76, "sadya", "East row"),
            _tbl("K4", 4, "rectangle", 290, 226, 118, 76, "sadya", "Center left"),
            _tbl("K5", 6, "rectangle", 470, 226, 150, 76, "sadya", "Center sadya table"),
            _tbl("K6", 4, "rectangle", 675, 226, 112, 76, "sadya", "Center right"),
            _tbl("K7", 2, "square", 308, 342, 72, 72, "sadya", "Two-seater"),
            _tbl("K8", 4, "round", 495, 336, 86, 86, "sadya", "Round dining"),
            _tbl("K9", 2, "square", 695, 342, 72, 72, "sadya", "Two-seater"),
            _tbl("C1", 4, "round", 305, 520, 84, 84, "courtyard", "Open courtyard"),
            _tbl("C2", 4, "round", 488, 520, 84, 84, "courtyard", "Courtyard fountain side"),
            _tbl("C3", 4, "round", 665, 520, 84, 84, "courtyard", "Under frangipani"),
            _tbl("A1", 8, "rectangle", 885, 120, 180, 96, "alcove", "Family feast table"),
            _tbl("A2", 6, "oval", 895, 310, 160, 88, "alcove", "Private alcove"),
            _tbl("A3", 4, "square", 925, 495, 92, 92, "alcove", "Corner family"),
        ],
    }


def _arabian_ground() -> dict[str, Any]:
    return {
        "name": "Ground Floor — Grill Hall",
        "width": 1200,
        "height": 720,
        "sections": [
            _sec("grill", "Main Grill Hall", "indoor", 250, 60, 560, 420, "#1e3a8a"),
            _sec("majlis", "Arabic Majlis Booths", "private_dining", 840, 60, 310, 420, "#4f46e5"),
            _sec("patio", "Charcoal Terrace", "outdoor", 250, 515, 560, 160, "#059669"),
        ],
        "elements": [
            _el("wall", "", 20, 20, 1160, 14),
            _el("wall", "", 20, 20, 14, 680),
            _el("wall", "", 1166, 20, 14, 680),
            _el("wall", "", 20, 686, 1160, 14),
            _el("kitchen", "Mandi Pit & Grills", 50, 60, 168, 280),
            _el("counter", "Shawarma Counter", 50, 380, 168, 120),
            _el("reception", "Host Desk", 50, 540, 168, 72),
            _el("door", "Entrance", 92, 680, 96, 16),
            _el("partition", "", 824, 60, 10, 420),
            _el("restroom", "Wash Area", 860, 530, 270, 115),
        ],
        "tables": [
            _tbl("M1", 4, "rectangle", 290, 100, 116, 76, "grill", "Grill view"),
            _tbl("M2", 6, "rectangle", 470, 100, 148, 78, "grill", "Mandi platter table"),
            _tbl("M3", 4, "rectangle", 665, 100, 114, 76, "grill", "North hall"),
            _tbl("M4", 4, "square", 300, 232, 82, 82, "grill", "Center west"),
            _tbl("M5", 8, "rectangle", 448, 226, 180, 90, "grill", "Large group table"),
            _tbl("M6", 4, "square", 680, 232, 82, 82, "grill", "Center east"),
            _tbl("M7", 2, "round", 308, 368, 72, 72, "grill", "Quick shawarma"),
            _tbl("M8", 6, "rectangle", 465, 364, 150, 78, "grill", "South platter"),
            _tbl("M9", 4, "round", 672, 360, 86, 86, "grill", "Near majlis"),
            _tbl("J1", 8, "rectangle", 888, 106, 195, 92, "majlis", "Royal Majlis 1"),
            _tbl("J2", 8, "rectangle", 888, 240, 195, 92, "majlis", "Royal Majlis 2"),
            _tbl("J3", 6, "rectangle", 895, 370, 175, 82, "majlis", "Family Majlis"),
            _tbl("O1", 4, "round", 300, 556, 84, 84, "patio", "Terrace north"),
            _tbl("O2", 4, "round", 488, 556, 84, 84, "patio", "Terrace center"),
            _tbl("O3", 4, "round", 665, 556, 84, 84, "patio", "Terrace south"),
        ],
    }


def _arabian_rooftop() -> dict[str, Any]:
    return {
        "name": "Rooftop Majlis",
        "width": 1060,
        "height": 600,
        "sections": [
            _sec("roof", "Starlight Terrace", "terrace", 60, 60, 940, 480, "#0284c7"),
        ],
        "elements": [
            _el("wall", "", 20, 20, 1020, 14),
            _el("wall", "", 20, 20, 14, 560),
            _el("wall", "", 1026, 20, 14, 560),
            _el("wall", "", 20, 566, 1020, 14),
            _el("bar", "Arabic Tea Bar", 820, 85, 150, 160),
            _el("window", "Skyline Rail", 120, 566, 780, 12),
        ],
        "tables": [
            _tbl("R1", 4, "round", 110, 110, 88, 88, "roof", "Rooftop view"),
            _tbl("R2", 6, "rectangle", 290, 108, 152, 82, "roof", "Group terrace"),
            _tbl("R3", 8, "rectangle", 520, 108, 190, 86, "roof", "Feast table"),
            _tbl("R4", 4, "round", 110, 280, 88, 88, "roof", "West breeze"),
            _tbl("R5", 4, "square", 320, 282, 86, 86, "roof", "Center terrace"),
            _tbl("R6", 6, "oval", 520, 278, 165, 92, "roof", "Lounging booth"),
            _tbl("R7", 2, "round", 120, 430, 74, 74, "roof", "Couple table"),
            _tbl("R8", 4, "rectangle", 300, 428, 124, 76, "roof", "South view"),
        ],
    }


def _family_ground() -> dict[str, Any]:
    return {
        "name": "Ground Floor — Family Dining",
        "width": 1180,
        "height": 700,
        "sections": [
            _sec("main", "Central Atrium", "indoor", 240, 60, 580, 410, "#1e3a8a"),
            _sec("kids", "Family Zone", "indoor", 850, 60, 280, 410, "#0284c7"),
            _sec("garden", "Garden Deck", "outdoor", 240, 505, 580, 150, "#059669"),
        ],
        "elements": [
            _el("wall", "", 20, 20, 1140, 14),
            _el("wall", "", 20, 20, 14, 660),
            _el("wall", "", 1146, 20, 14, 660),
            _el("wall", "", 20, 666, 1140, 14),
            _el("kitchen", "Multi-Cuisine Kitchen", 48, 60, 160, 270),
            _el("counter", "Service Pass", 48, 365, 160, 95),
            _el("reception", "Reception", 48, 510, 160, 82),
            _el("door", "Main Door", 88, 660, 96, 16),
            _el("restroom", "Restrooms", 870, 515, 245, 115),
        ],
        "tables": [
            _tbl("D1", 4, "rectangle", 280, 100, 118, 76, "main", "Atrium north"),
            _tbl("D2", 4, "rectangle", 460, 100, 118, 76, "main", "Center north"),
            _tbl("D3", 4, "round", 650, 98, 86, 86, "main", "Corner round"),
            _tbl("D4", 6, "rectangle", 280, 232, 146, 82, "main", "Mid group"),
            _tbl("D5", 8, "oval", 462, 224, 186, 94, "main", "Center oval feast"),
            _tbl("D6", 4, "square", 690, 230, 82, 82, "main", "Aisle table"),
            _tbl("D7", 2, "round", 295, 360, 72, 72, "main", "Two-top"),
            _tbl("D8", 4, "rectangle", 460, 358, 120, 76, "main", "South center"),
            _tbl("D9", 4, "square", 665, 358, 82, 82, "main", "South east"),
            _tbl("G1", 6, "rectangle", 890, 108, 152, 82, "kids", "Family booth 1"),
            _tbl("G2", 6, "rectangle", 890, 236, 152, 82, "kids", "Family booth 2"),
            _tbl("G3", 4, "rectangle", 895, 356, 130, 78, "kids", "Family corner"),
            _tbl("O1", 4, "round", 300, 540, 82, 82, "garden", "Garden table"),
            _tbl("O2", 4, "round", 486, 540, 82, 82, "garden", "Garden table"),
            _tbl("O3", 4, "round", 665, 540, 82, 82, "garden", "Garden table"),
        ],
    }


def _family_banquet() -> dict[str, Any]:
    return {
        "name": "First Floor — Banquet & PDR",
        "width": 1060,
        "height": 580,
        "sections": [
            _sec("banquet", "Bayview Banquet Room", "private_dining", 60, 60, 560, 460, "#4f46e5"),
            _sec("lounge", "Mocktail Lounge", "lounge", 660, 60, 340, 460, "#0284c7"),
        ],
        "elements": [
            _el("wall", "", 20, 20, 1020, 14),
            _el("wall", "", 20, 20, 14, 540),
            _el("wall", "", 1026, 20, 14, 540),
            _el("wall", "", 20, 546, 1020, 14),
            _el("partition", "", 636, 60, 10, 460),
            _el("bar", "Mocktail Bar", 710, 415, 220, 70),
        ],
        "tables": [
            _tbl("Q1", 10, "rectangle", 110, 120, 185, 92, "banquet", "Celebration table A"),
            _tbl("Q2", 10, "rectangle", 360, 120, 185, 92, "banquet", "Celebration table B"),
            _tbl("Q3", 8, "oval", 220, 310, 200, 96, "banquet", "VIP center oval"),
            _tbl("L1", 4, "round", 705, 118, 86, 86, "lounge", "Lounge seating"),
            _tbl("L2", 4, "round", 855, 118, 86, 86, "lounge", "Lounge seating"),
            _tbl("L3", 4, "round", 705, 265, 86, 86, "lounge", "Soft sofa corner"),
            _tbl("L4", 2, "round", 865, 272, 74, 74, "lounge", "Window two-top"),
        ],
    }


def _cafe_layout() -> dict[str, Any]:
    return {
        "name": "Cafe & Garden Deck",
        "width": 1000,
        "height": 620,
        "sections": [
            _sec("indoor", "Coffee Bar Seating", "indoor", 60, 60, 540, 500, "#1e3a8a"),
            _sec("window", "Window Counter", "lounge", 630, 60, 310, 230, "#0284c7"),
            _sec("garden", "Garden Outdoor", "outdoor", 630, 320, 310, 240, "#059669"),
        ],
        "elements": [
            _el("wall", "", 20, 20, 960, 14),
            _el("wall", "", 20, 20, 14, 580),
            _el("wall", "", 966, 20, 14, 580),
            _el("wall", "", 20, 586, 960, 14),
            _el("counter", "Espresso & Bakery Bar", 88, 90, 290, 82),
            _el("kitchen", "Bakehouse", 415, 90, 145, 115),
            _el("window", "Beach Window", 660, 20, 250, 12),
            _el("door", "Cafe Door", 180, 580, 92, 16),
        ],
        "tables": [
            _tbl("C1", 2, "round", 105, 245, 68, 68, "indoor", "Near espresso bar"),
            _tbl("C2", 2, "round", 250, 245, 68, 68, "indoor", "Center two-top"),
            _tbl("C3", 4, "rectangle", 395, 245, 120, 74, "indoor", "Laptop table"),
            _tbl("C4", 4, "square", 110, 395, 80, 80, "indoor", "Cozy booth"),
            _tbl("C5", 4, "round", 280, 392, 84, 84, "indoor", "Center cafe"),
            _tbl("C6", 2, "square", 440, 400, 70, 70, "indoor", "Reading nook"),
            _tbl("W1", 2, "square", 675, 125, 68, 68, "window", "Window seat 1"),
            _tbl("W2", 2, "square", 815, 125, 68, 68, "window", "Window seat 2"),
            _tbl("G1", 4, "round", 690, 395, 82, 82, "garden", "Patio deck"),
            _tbl("G2", 2, "round", 830, 402, 68, 68, "garden", "Garden two-top"),
        ],
    }


def _asian_layout() -> dict[str, Any]:
    return {
        "name": "Wok Bar & Dining Hall",
        "width": 1120,
        "height": 660,
        "sections": [
            _sec("wok", "Main Noodle Bar", "indoor", 240, 60, 560, 420, "#1e3a8a"),
            _sec("zen", "Zen Private Corner", "private_dining", 830, 60, 240, 420, "#4f46e5"),
            _sec("terrace", "Lantern Terrace", "terrace", 240, 510, 560, 110, "#059669"),
        ],
        "elements": [
            _el("wall", "", 20, 20, 1080, 14),
            _el("wall", "", 20, 20, 14, 620),
            _el("wall", "", 1086, 20, 14, 620),
            _el("wall", "", 20, 626, 1080, 14),
            _el("kitchen", "Open Wok Kitchen", 48, 60, 160, 270),
            _el("bar", "Dimsum Steamer Bar", 48, 365, 160, 115),
            _el("reception", "Reception", 48, 515, 160, 72),
            _el("partition", "", 812, 60, 10, 420),
            _el("door", "Entry", 92, 620, 92, 16),
        ],
        "tables": [
            _tbl("S1", 2, "square", 285, 105, 72, 72, "wok", "Wok counter view"),
            _tbl("S2", 4, "rectangle", 430, 102, 118, 76, "wok", "Center north"),
            _tbl("S3", 4, "round", 630, 98, 86, 86, "wok", "Round dimsum table"),
            _tbl("S4", 4, "rectangle", 285, 242, 116, 76, "wok", "Booth west"),
            _tbl("S5", 6, "round", 468, 224, 108, 108, "wok", "Lazy Susan table"),
            _tbl("S6", 4, "square", 645, 238, 82, 82, "wok", "East booth"),
            _tbl("S7", 2, "round", 295, 376, 72, 72, "wok", "Quick ramen"),
            _tbl("S8", 4, "rectangle", 455, 374, 120, 76, "wok", "Center south"),
            _tbl("S9", 4, "square", 645, 372, 82, 82, "wok", "South east"),
            _tbl("Z1", 6, "rectangle", 872, 130, 152, 84, "zen", "Zen room A"),
            _tbl("Z2", 6, "oval", 872, 315, 152, 88, "zen", "Zen room B"),
            _tbl("T1", 4, "round", 320, 526, 76, 76, "terrace", "Lantern view"),
            _tbl("T2", 4, "round", 510, 526, 76, 76, "terrace", "Lantern view"),
        ],
    }


def get_branch_floors(branch_code: str) -> list[dict[str, Any]]:
    """Return validated, non-overlapping floor blueprints for each demo branch."""
    if branch_code == "MSP-BCH":
        floors = [_malabar_ground(), _malabar_first()]
    elif branch_code == "MSP-BYP":
        floors = [_malabar_ground()]
    elif branch_code in ("TO-NDK", "TO-WHL"):
        floors = [_kerala_layout()]
    elif branch_code == "QAM-MVR":
        floors = [_arabian_ground(), _arabian_rooftop()]
    elif branch_code == "QAM-TDY":
        floors = [_arabian_ground()]
    elif branch_code == "BB-PLY":
        floors = [_family_ground(), _family_banquet()]
    elif branch_code == "BB-MCH":
        floors = [_family_ground()]
    elif branch_code in ("KRB-BCH", "KRB-KVR"):
        floors = [_cafe_layout()]
    elif branch_code in ("SSW-PTK", "SSW-MKV"):
        floors = [_asian_layout()]
    else:
        floors = [_cafe_layout()]

    assert_no_table_overlaps(floors)
    return floors
