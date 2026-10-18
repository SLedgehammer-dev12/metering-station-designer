"""
ASME B31.3/4/8 based pipe wall thickness calculation.
"""

from functools import lru_cache
import json
import os

KNOWLEDGE_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "..", "knowledge")


_NPS_TO_OD = {
    2: 60.3, 3: 88.9, 4: 114.3, 6: 168.3, 8: 219.1,
    10: 273.1, 12: 323.8, 14: 355.6, 16: 406.4, 18: 457.2,
    20: 508.0, 22: 558.8, 24: 609.6, 30: 762.0, 36: 914.4,
    42: 1066.8, 48: 1219.2,
}

_OD_TO_NPS = {v: k for k, v in _NPS_TO_OD.items()}


# ASME B31.8 §841.1.1 location-class design factors.
_B318_LOCATION_FACTOR = {
    "1": 0.72,   # farms, open country, no buildings
    "2": 0.60,   # scattered buildings / metering stations
    "3": 0.50,   # dense buildings / industrial areas
    "4": 0.40,   # multi-story buildings, high population
}


def _b318_temp_derating(temp_C: float) -> float:
    """ASME B31.8 §841.1.1 temperature derating factor T (below 250 °F → 1.0)."""
    if temp_C < 121: return 1.000
    if temp_C < 149: return 0.967
    if temp_C < 177: return 0.933
    if temp_C < 205: return 0.900
    if temp_C < 232: return 0.867
    return 0.833


@lru_cache(maxsize=1)
def load_stress_data():
    path = os.path.join(KNOWLEDGE_DIR, "asme_b313_stress.json")
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


@lru_cache(maxsize=1)
def load_ratings_data():
    path = os.path.join(KNOWLEDGE_DIR, "asme_b165_ratings.json")
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def get_nps_from_od(od_mm: float) -> int:
    closest = min(_OD_TO_NPS.keys(), key=lambda x: abs(x - od_mm))
    return _OD_TO_NPS.get(closest, 0)


def get_od_from_nps(nps: int) -> float:
    return _NPS_TO_OD.get(nps, nps * 25.4)


def calc_min_wall_thickness(
    design_p_bar: float,
    design_t_C: float,
    od_mm: float,
    material: str,
    corrosion_mm: float = 3.0,
    joint_efficiency: float = 1.0,
    standard: str = "B31.3",
    y_factor: float = 0.4,
    mill_tolerance_pct: float = 12.5,
    location_class: str = "2",
) -> dict:
    data = load_stress_data()
    mats = data.get("materials", {})

    material_key = material
    if material_key not in mats:
        for k in mats:
            if material.lower() in k.lower() or k.lower() in material.lower():
                material_key = k
                break
        else:
            return {"error": f"Malzeme {material} veritabanında bulunamadı"}

    mat = mats[material_key]
    stress_table = mat.get("allowable_stress", {})

    S = _interpolate_stress(stress_table, design_t_C)
    if S is None:
        return {"error": f"{material} için {design_t_C}°C'de gerilme değeri yok"}

    P_MPa = design_p_bar * 0.1  # bar → MPa (for ASME B31.3 S in MPa)
    D = od_mm
    E = joint_efficiency
    Y = y_factor
    CA = corrosion_mm
    W = 1.0  # weld joint strength reduction factor

    if standard in ("B31.3", "B31.4"):
        tm = P_MPa * D / (2 * (S * E * W + P_MPa * Y))
    elif standard == "B31.8":
        # ASME B31.8 §841.1.1: t = P·D/(2·S·F·E·T) where S is the Specified
        # Minimum Yield Strength (SMYS), F the location-class design factor and
        # T the temperature derating factor. Using the B31.3 allowable stress
        # here double-reduced the wall; B31.8 must use SMYS directly.
        smys = mat.get("min_yield_MPa") or S
        F = _B318_LOCATION_FACTOR.get(str(location_class), 0.60)
        Tf = _b318_temp_derating(design_t_C)
        tm = P_MPa * D / (2 * smys * E * W * F * Tf)
    else:
        tm = P_MPa * D / (2 * S)

    t_required = tm + CA
    if mill_tolerance_pct >= 100:
        raise ValueError("mill_tolerance_pct must be < 100%")
    t_with_mill = t_required / (1 - mill_tolerance_pct / 100)

    max_temp = mat.get("max_temp_C", 400)
    temp_warning = None
    if design_t_C > max_temp * 0.85:
        temp_warning = f"Sıcaklık {design_t_C}°C — malzeme limitine yakın (maks {max_temp}°C)"
    if design_t_C > max_temp:
        return {"error": f"Tasarım sıcaklığı {design_t_C}°C, {mat.get('name', material)} maksimum sıcaklığını ({max_temp}°C) aşıyor. Malzeme değiştirin."}

    # Burst pressure must be based on the Specified Minimum Yield Stress (SMYS),
    # not the allowable design stress — using S≈134 MPa reported ~98 bar for an
    # A106 GrB NPS 8 design at 50 bar, while the true burst is ≈2·SMYS·t/D.
    smys = mat.get("min_yield_MPa")
    burst_stress = smys if smys else S
    burst_p = 2 * burst_stress * t_with_mill / D * 10  # MPa·mm/mm → bar
    if burst_p < design_p_bar * 2.5:
        temp_warning = (temp_warning or "") + f" Patlama basıncı {burst_p:.0f} bar, tasarımın {burst_p/design_p_bar:.1f} katı (min 2.5x önerilir)."

    return {
        "material": mat.get("name", material),
        "material_key": material_key,
        "standard": standard,
        "design_P_bar": design_p_bar,
        "design_T_C": design_t_C,
        "od_mm": D,
        "allowable_stress_MPa": round(S, 2),
        "t_min_pressure_mm": round(tm, 3),
        "corrosion_allowance_mm": CA,
        "t_required_mm": round(t_required, 3),
        "t_with_tolerance_mm": round(t_with_mill, 3),
        "joint_efficiency": E,
        "material_max_temp_C": max_temp,
        "burst_pressure_bar": round(burst_p, 1),
        "warning": temp_warning,
        "notes": "ASME B31.3 Eq. (3a): tm = P*D/(2*(S*E*W + P*Y))" if standard == "B31.3" else "",
    }


def calc_flange_min_class(
    design_p_bar: float,
    design_t_C: float,
    material_group: str = "carbon_steel",
) -> dict:
    data = load_ratings_data()

    groups = data.get("material_groups", {})
    if material_group not in groups:
        return {"error": f"Malzeme grubu {material_group} bulunamadı"}

    group = groups[material_group]
    ratings = group.get("ratings", {})
    classes = sorted(ratings.keys(), key=lambda c: int(c.split("_")[1]))

    for cls in classes:
        pt_table = ratings[cls]
        max_p = _interpolate_stress(pt_table, design_t_C, temp_key_format="standard")
        if max_p is not None and design_p_bar <= max_p:
            cls_num = int(cls.split("_")[1])
            return {
                "flange_class": cls_num,
                "max_p_at_T_bar": round(max_p, 1),
                "material_group": group.get("name", material_group),
                "notes": f"{cls_num}# flanş {design_p_bar} bar @ {design_t_C}°C için yeterli",
            }

    return {
        "error": f"{design_p_bar} bar @ {design_t_C}°C için uygun flanş bulunamadı (2500# üstü gerekebilir)"
    }


def _interpolate_stress(table: dict, temp_C: float, temp_key_format: str = "standard") -> float | None:
    if not table:
        return None

    temps = []
    values = []
    for k, v in table.items():
        t = _parse_temp_key(k)
        if t is not None:
            temps.append(t)
            values.append(float(v))

    if not temps:
        return None

    sorted_pairs = sorted(zip(temps, values))
    temps_sorted, vals_sorted = zip(*sorted_pairs)

    if temp_C <= temps_sorted[0]:
        return vals_sorted[0]
    if temp_C >= temps_sorted[-1]:
        return vals_sorted[-1]

    for i in range(len(temps_sorted) - 1):
        if temps_sorted[i] <= temp_C <= temps_sorted[i + 1]:
            ratio = (temp_C - temps_sorted[i]) / (temps_sorted[i + 1] - temps_sorted[i])
            return vals_sorted[i] + ratio * (vals_sorted[i + 1] - vals_sorted[i])

    return vals_sorted[-1]


def _parse_temp_key(k: str) -> float | None:
    """Parse temperature table keys including 'ambient' and '-29_to_40'."""
    s = str(k).strip().lower()
    if s == "ambient":
        return 20.0
    s = s.replace("_", " ")
    s = s.replace("to ", " ")
    parts = [p for p in s.split() if p]
    digit_parts = [p for p in parts if p.lstrip("-").replace(".", "").isdigit()]
    if digit_parts:
        return float(digit_parts[0])
    try:
        return float(k)
    except (ValueError, TypeError):
        return None
