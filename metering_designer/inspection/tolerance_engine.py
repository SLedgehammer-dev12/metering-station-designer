"""
Tolerance computation engine. Always returns absolute bounds.
"""


def compute_tolerance(spec: dict, reference_values: dict) -> dict:
    t_type = spec.get("type", "max_value")

    if t_type == "percentage_or_absolute":
        base_val = reference_values.get(spec.get("base_param", "d"), 100)
        pct_tol = spec.get("percentage", 0.05) / 100 * base_val
        abs_tol = spec.get("absolute_mm", 0.01)
        tol = max(abs(pct_tol), abs_tol) if spec.get("use", "larger") == "larger" else abs(pct_tol)
        return {"lower": base_val - tol, "upper": base_val + tol, "nominal": base_val}

    elif t_type == "range_from_D":
        D = reference_values.get("D", 200)
        lo = spec.get("min_factor", 0.005) * D
        hi = spec.get("max_factor", 0.02) * D
        mid = (lo + hi) / 2
        return {"lower": lo, "upper": hi, "nominal": round(mid, 2)}

    elif t_type == "percentage":
        base_val = reference_values.get(spec.get("base_param", "D"), 200)
        pct = spec.get("value", 0.3) / 100 * base_val
        return {"lower": base_val - pct, "upper": base_val + pct, "nominal": base_val}

    elif t_type == "conditional_max":
        conditions = spec.get("conditions", [])
        for cond in conditions:
            param = cond["if"]["param"]
            op = cond["if"]["op"]
            threshold = cond["if"]["value"]
            actual = reference_values.get(param, 0)
            if _evaluate(actual, op, threshold):
                hi = cond["max"]
                return {"lower": None, "upper": hi, "nominal": round(hi * 0.75, 3)}
        return {"lower": None, "upper": None, "nominal": 0}

    elif t_type == "max_value":
        val = spec.get("value", 1.0)
        return {"lower": None, "upper": val, "nominal": round(val * 0.7, 3)}

    elif t_type == "min_value":
        val = spec.get("value", 1.0)
        if isinstance(val, str) and "t_min" in val:
            val = reference_values.get("t_min_mm", 3.0)
        return {"lower": val, "upper": None, "nominal": round(val * 1.5, 3)}

    elif t_type == "range":
        lo = spec.get("min", 0)
        hi = spec.get("max", 100)
        lo = _resolve_expr(lo, reference_values, 0.0)
        hi = _resolve_expr(hi, reference_values, 100.0)
        return {"lower": lo, "upper": hi, "nominal": round((lo + hi) / 2, 2)}

    elif t_type == "max_from_param":
        base_val = reference_values.get(spec.get("base_param", "d"), 100)
        hi = round(spec.get("factor", 0.1) * base_val, 3)
        return {"lower": None, "upper": hi, "nominal": round(hi * 0.5, 3)}

    elif t_type == "min_length_D":
        if spec.get("beta_dependent") and "beta" in reference_values:
            beta = float(reference_values["beta"])
            if spec.get("role") == "downstream":
                # ISO 5167-2:2022 Table 3 Col 14A (zero additional uncertainty)
                if beta <= 0.20:
                    min_D = 4
                elif beta <= 0.50:
                    min_D = 6
                elif beta <= 0.67:
                    min_D = 7
                else:
                    min_D = 8
            else:
                # ISO 5167-2:2022 Table 3 Col 2A (single 90 deg bend, zero additional uncertainty)
                if beta <= 0.20:
                    min_D = 6
                elif beta <= 0.40:
                    min_D = 16
                elif beta <= 0.50:
                    min_D = 22
                elif beta <= 0.60:
                    min_D = 42
                else:
                    min_D = 44
        else:
            min_D = spec.get("min_factor", 10)
        D = reference_values.get("D", 200)
        min_val = min_D * D
        return {"lower": min_val, "upper": None, "nominal": round(min_val * 1.3, 1)}

    elif t_type == "enum":
        return {"lower": None, "upper": None, "nominal": 0}

    return {"lower": None, "upper": None, "nominal": 0}


def _evaluate(value: float, op: str, threshold: float) -> bool:
    ops = {">": lambda a, b: a > b, ">=": lambda a, b: a >= b,
           "<": lambda a, b: a < b, "<=": lambda a, b: a <= b,
           "==": lambda a, b: a == b}
    return ops.get(op, lambda a, b: False)(value, threshold)


def _resolve_expr(val, reference_values: dict, fallback: float) -> float:
    """Resolve numeric or symbolic bound expressions like '1.5×d_tube'."""
    if isinstance(val, (int, float)):
        return float(val)
    s = str(val).strip()
    for param, ref in reference_values.items():
        if param in s and "×" in s:
            coeff_part, _, ref_part = s.partition("×")
            try:
                coeff = float(coeff_part.strip())
                if ref_part.strip() == param:
                    return round(coeff * ref, 3)
            except ValueError:
                break
    if "×" in s:
        for param, ref in reference_values.items():
            if param in s:
                try:
                    coeff = float(s.split("×")[0].strip())
                    return round(coeff * ref, 3)
                except ValueError:
                    break
    try:
        return float(s)
    except ValueError:
        return fallback
