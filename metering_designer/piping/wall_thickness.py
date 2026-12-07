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


# ASME B31.8 §841.1.1 / Table 841.1.6-1 & 841.1.6-2 location-class design factors.
# Note: Table 841.1.6-2 specifies 0.60 for pressure/flow control and metering facilities
# in Location Class 1 & 2, 0.50 in Class 3, and 0.40 in Class 4.
_B318_LOCATION_FACTOR = {
    "1_div1": 0.80,  # Location Class 1, Division 1
    "1": 0.72,       # Location Class 1, Division 2
    "2": 0.60,       # Location Class 2 / metering facilities
    "3": 0.50,       # Location Class 3 / dense buildings
    "4": 0.40,       # Location Class 4 / multi-story buildings
}

_VALID_STANDARDS = ("B31.3", "B31.4", "B31.8")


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


def flange_group_for_material(material: str) -> str:
    """Map pipe material key/name to ASME B16.5 flange material group."""
    m = str(material or "").lower()
    if "316" in m:
        return "ss_316"
    if "304" in m or "321" in m:
        return "ss_304"
    return "carbon_steel"


def _resolve_material_key(material: str, mats: dict) -> tuple[str | None, str | None]:
    """Resolve material key with exact, case-insensitive, normalized, then unique substring match."""
    if material in mats:
        return material, None
    m_low = material.lower()
    for k in mats:
        if k.lower() == m_low:
            return k, None
    norm = lambda s: s.lower().replace("_", "").replace("-", "").replace(" ", "")
    m_norm = norm(material)
    for k in mats:
        if norm(k) == m_norm:
            return k, None
    sub_matches = [k for k in mats if m_low in k.lower() or k.lower() in m_low]
    if len(sub_matches) == 1:
        return sub_matches[0], None
    if len(sub_matches) > 1:
        return None, f"Malzeme '{material}' belirsiz, birden fazla eşleşme var: {', '.join(sub_matches)}"
    return None, f"Malzeme {material} veritabanında bulunamadı"


def _b313_y_factor(material_key: str, temp_C: float, y_factor: float) -> float:
    """ASME B31.3 Table 304.1.1 coefficient Y when default 0.4 is requested."""
    if y_factor != 0.4:
        return y_factor
    mk = material_key.lower()
    is_austenitic = any(s in mk for s in ("304", "316", "321"))
    if is_austenitic:
        if temp_C <= 566:
            return 0.4
        if temp_C >= 621:
            return 0.7
        if temp_C <= 593:
            return 0.4 + 0.1 * (temp_C - 566) / (593 - 566)
        return 0.5 + 0.2 * (temp_C - 593) / (621 - 593)
    return y_factor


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
    if mill_tolerance_pct >= 100:
        raise ValueError("mill_tolerance_pct must be < 100%")
    if mill_tolerance_pct < 0:
        return {"error": f"mill_tolerance_pct negatif olamaz: {mill_tolerance_pct}"}
    if design_p_bar <= 0:
        return {"error": f"Tasarım basıncı pozitif olmalıdır: {design_p_bar} bar"}
    if od_mm <= 0:
        return {"error": f"Boru dış çapı (od_mm) pozitif olmalıdır: {od_mm} mm"}
    if not (0 < joint_efficiency <= 1.0):
        return {"error": f"Kaynak faktörü E (0, 1] aralığında olmalıdır: {joint_efficiency}"}
    if corrosion_mm < 0:
        return {"error": f"Korozyon payı negatif olamaz: {corrosion_mm} mm"}
    if standard not in _VALID_STANDARDS:
        return {"error": f"Bilinmeyen boru standardı: '{standard}'. Geçerli: {', '.join(_VALID_STANDARDS)}"}

    data = load_stress_data()
    mats = data.get("materials", {})

    material_key, mat_err = _resolve_material_key(material, mats)
    if mat_err or material_key is None:
        return {"error": mat_err or f"Malzeme {material} veritabanında bulunamadı"}

    mat = mats[material_key]
    max_temp = mat.get("max_temp_C", 400)
    min_temp = mat.get("min_temp_C", -29)
    if design_t_C > max_temp:
        return {"error": f"Tasarım sıcaklığı {design_t_C}°C, {mat.get('name', material)} maksimum sıcaklığını ({max_temp}°C) aşıyor. Malzeme değiştirin."}
    if design_t_C < min_temp:
        return {"error": f"Tasarım sıcaklığı {design_t_C}°C, {mat.get('name', material)} minimum sıcaklığının ({min_temp}°C) altında."}

    stress_table = mat.get("allowable_stress", {})
    S = _interpolate_stress(stress_table, design_t_C)
    if S is None:
        return {"error": f"{material} için {design_t_C}°C'de gerilme değeri yok"}

    P_MPa = design_p_bar * 0.1  # bar → MPa (for ASME B31.3 S in MPa)
    D = od_mm
    E = joint_efficiency
    Y = _b313_y_factor(material_key, design_t_C, y_factor)
    CA = corrosion_mm
    W = 1.0  # weld joint strength reduction factor

    warnings: list[str] = []
    if standard == "B31.3":
        tm = P_MPa * D / (2 * (S * E * W + P_MPa * Y))
        if tm >= D / 6 or (S * E > 0 and P_MPa / (S * E) > 0.385):
            warnings.append(
                f"Kalın etli boru sınırı aşıldı (tm/D={tm/D:.3f} ≥ 1/6 veya P/(SE)={P_MPa/(S*E):.3f} > 0.385); ASME B31.3 §304.1.2 gereği kalın cidar analizi gerekir."
            )
    elif standard == "B31.4":
        # ASME B31.4 §404.1.2: t = P*D / (2 * 0.72 * SMYS * E)
        smys = mat.get("min_yield_MPa") or S
        tm = P_MPa * D / (2 * 0.72 * smys * E)
    else:  # standard == "B31.8"
        # ASME B31.8 §841.1.1: t = P·D/(2·S·F·E·T)
        loc_key = str(location_class)
        if loc_key not in _B318_LOCATION_FACTOR:
            return {"error": f"Bilinmeyen ASME B31.8 location_class: '{location_class}'. Geçerli: {', '.join(_B318_LOCATION_FACTOR)}"}
        smys = mat.get("min_yield_MPa") or S
        F = _B318_LOCATION_FACTOR[loc_key]
        Tf = _b318_temp_derating(design_t_C)
        tm = P_MPa * D / (2 * smys * E * W * F * Tf)

    t_required = tm + CA
    t_with_mill = t_required / (1 - mill_tolerance_pct / 100)

    if design_t_C > max_temp * 0.85:
        warnings.append(f"Sıcaklık {design_t_C}°C — malzeme limitine yakın (maks {max_temp}°C)")

    # Burst pressure based on Specified Minimum Yield Stress (SMYS)
    smys = mat.get("min_yield_MPa")
    burst_stress = smys if smys else S
    burst_p = 2 * burst_stress * t_with_mill / D * 10  # MPa·mm/mm → bar
    if burst_p < design_p_bar * 2.5:
        warnings.append(f"Patlama basıncı {burst_p:.0f} bar, tasarımın {burst_p/design_p_bar:.1f} katı (min 2.5x önerilir).")

    temp_warning = "; ".join(warnings) if warnings else None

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
    if design_t_C < -29.0:
        return {"error": f"ASME B16.5 flanşlar -29°C altındaki sıcaklıklarda kullanılamaz ({design_t_C}°C)"}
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
    if temp_C > temps_sorted[-1]:
        return None

    for i in range(len(temps_sorted) - 1):
        if temps_sorted[i] <= temp_C <= temps_sorted[i + 1]:
            ratio = (temp_C - temps_sorted[i]) / (temps_sorted[i + 1] - temps_sorted[i])
            return vals_sorted[i] + ratio * (vals_sorted[i + 1] - vals_sorted[i])

    return None


def _parse_temp_key(k: str) -> float | None:
    """Parse temperature table keys including 'ambient' (38 °C) and '-29_to_40' (upper bound 40 °C)."""
    s = str(k).strip().lower()
    if s == "ambient":
        return 38.0
    s = s.replace("_", " ")
    s = s.replace("to ", " ")
    parts = [p for p in s.split() if p]
    digit_parts = [p for p in parts if p.lstrip("-").replace(".", "").isdigit()]
    if digit_parts:
        return float(digit_parts[-1])
    try:
        return float(k)
    except (ValueError, TypeError):
        return None
