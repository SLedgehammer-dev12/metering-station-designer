import streamlit as st
import sys, os, math
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".."))
from metering_designer.core.i18n import get_text
from metering_designer.core.weights import CATEGORY_LABELS_TR
from metering_designer.piping.wall_thickness import (
    calc_min_wall_thickness, get_od_from_nps, calc_flange_min_class, flange_group_for_material,
)
from metering_designer.piping.materials import select_material
from metering_designer.piping.schedule import recommend_schedule
from metering_designer.safety.ex_classification import classify_ex
from metering_designer.safety.sil import assess_sil
from metering_designer.metrology.uncertainty import calc_uncertainty_budget
from metering_designer.auxiliaries.straight_pipe import calc_straight_pipe
from metering_designer.auxiliaries.pressure_loss import estimate_permanent_pressure_loss
from metering_designer.conditioners.scoring import score_all_conditioners, recommend_conditioner
from metering_designer.fluids.gas import calc_gas_properties
from metering_designer.auxiliaries.erosional_velocity import check_erosional_velocity
from metering_designer.instruments.layout import (
    compute_instrument_layout, summarize_layout,
    INSTRUMENT_TYPE_LABELS_TR, INSTRUMENT_TYPE_LABELS_EN,
)
from metering_designer.instruments.schematic import render_schematic
from metering_designer.instruments.scene3d import build_station_3d_scene, scene_to_html_bytes


@st.cache_data(max_entries=32, ttl=3600)
def _cached_3d_scene(
    meter_key: str,
    nps: int,
    wall_mm: float,
    upstream_config: str,
    conditioner_key: str | None,
    up_D: float | None,
    down_D: float | None,
    beta: float | None,
    lang: str,
):
    sp_arg = (
        {"upstream_required_diameters": up_D, "downstream_required_diameters": down_D}
        if up_D is not None or down_D is not None
        else None
    )
    md_arg = {"beta": beta} if beta is not None else None
    return build_station_3d_scene(
        meter_key=meter_key,
        nps=nps,
        wall_mm=wall_mm,
        upstream_config=upstream_config,
        conditioner_key=conditioner_key,
        straight_pipe=sp_arg,
        meter_details=md_arg,
        lang=lang,
    )

lang = st.session_state.lang
t = lambda k: get_text(k, lang)

st.header(t("engineering_header"))
st.caption(t("engineering_caption"))

selected = st.session_state.selected_meter
proc = st.session_state.process
req = st.session_state.requirements

if not selected:
    st.warning(t("engineering_no_meter"))
    if st.button(t("engineering_back_results"), key="nav_eng_back_results"):
        st.session_state.page = "results"
        st.rerun()
    st.stop()

st.success(f"{t('engineering_selected')} {selected.name_tr} (Puan: {selected.total_score:.1f}/100 {selected.tier_label})")

# Gas properties for detailed calculations
nps = proc.get("nps", 8)
design_p = proc.get("design_p_bar", 50)
design_t = proc.get("design_t_c", 50)
oper_p = proc.get("oper_p_bar", 40)
oper_t = proc.get("oper_t_c", 40)
# UI pressures are entered as gauge (barg); thermodynamics need absolute.
from metering_designer.core.units import gauge_to_absolute
oper_p_abs = gauge_to_absolute(oper_p)
qmin = proc.get("qmin", 5000)
qmax = proc.get("qmax", 30000)
qnorm = proc.get("qnormal", 10000)
material = proc.get("material", "A106_GrB")
od_mm = proc.get("od_mm", 219.1)

# Compute gas properties (never fall back silently: wrong rho/Z/mu corrupts all sizing)
_GAS_DEFAULTS = {"rho_oper_kg_m3": 40, "rho_std_kg_m3": 0.75, "mu_dynamic_Pa_s": 1.5e-6, "Z_oper": 0.9}
gas = dict(_GAS_DEFAULTS)
if proc.get("composition") and proc.get("fluid_type") == "doğal_gaz":
    try:
        gas = calc_gas_properties(proc["composition"], oper_p_abs, oper_t,
                                  gauge_to_absolute(design_p), design_t)
    except Exception as _e:
        gas = {"error": str(_e)}
    if gas.get("error"):
        st.error(f"Gaz özellikleri hesaplanamadı, boyutlandırma durduruldu: {gas['error']}")
        st.stop()
else:
    st.warning("Akışkan özellikleri kompozisyondan hesaplanamıyor; yaklaşık varsayılan değerler "
               "(ρ=40 kg/m³, Z=0.9, μ=1.5e-6 Pa·s) kullanılıyor. Sonuçlar yalnızca ön tasarım içindir.")

rho_oper = gas.get("rho_oper_kg_m3", 40)
rho_std = gas.get("rho_std_kg_m3", 0.75)
mu = gas.get("mu_dynamic_Pa_s", 1.5e-6)
Z_oper = gas.get("Z_oper", 0.9)

# ═══════════════ 1. METRE BOYUTLANDIRMA ═══════════════
st.subheader(t("engineering_meter_sizing"))

meter_key = selected.meter_key
meter_details = {}

# --- Design standard selector (per-meter-type, standards framework) ---
from metering_designer.standards.design_standards import list_standards, default_standard

_std_options = list_standards(meter_key)
_design_standard = st.session_state.get("design_standard", {})
if _std_options:
    _cur_std = _design_standard.get(meter_key, default_standard(meter_key))
    _std_ids = [o["id"] for o in _std_options]
    if _cur_std not in _std_ids:
        _cur_std = _std_ids[0]
    _std_names = [o["name"] for o in _std_options]
    _std_choice = st.selectbox(
        t("engineering_standard_label"), _std_ids,
        format_func=lambda sid: next((o["name"] for o in _std_options if o["id"] == sid), sid),
        index=_std_ids.index(_cur_std),
        key=f"std_select_{meter_key}",
    )
    _design_standard[meter_key] = _std_choice
    st.session_state["design_standard"] = _design_standard
    st.caption(t("engineering_standard_caption"))
    _std_prof = next((o for o in list_standards(meter_key) if o["id"] == _std_choice), None)
    if _std_prof and _std_prof.get("description_key"):
        st.info(t(_std_prof["description_key"]))

if "orifice" in meter_key:
    from metering_designer.meters.orifice import size_orifice_for_flow, generate_design_advisories
    _dp_default = int(proc.get("dp_design_mbar", 250))
    _dp_min, _dp_max = 20, 1000
    dp_design = st.number_input(t("engineering_dp_design"), min_value=_dp_min, max_value=_dp_max,
                                value=_dp_default, step=50, help=t("engineering_dp_design_help"),
                                key="dp_design_mbar_input")
    proc["dp_design_mbar"] = int(dp_design)
    from metering_designer.piping import pipe_id_mm
    try:
        meter_details = size_orifice_for_flow(qmax, qmin, pipe_id_mm(nps), oper_p_abs, oper_t, rho_oper, mu, Z_oper, rho_std,
                                              tap_type=None, standard=_std_choice if _std_options else None,
                                              dp_design_mbar=int(dp_design))
    except ValueError as _e:
        st.error(f"Orifis boyutlandırma girdileri geçersiz: {_e}")
        st.stop()
    col_a, col_b, col_c = st.columns(3)
    with col_a:
        st.metric(t("metric_beta_ratio"), f"{meter_details.get('beta', 0):.4f}")
    with col_b:
        st.metric(t("metric_orifice_d"), f"{meter_details.get('d_mm', 0):.1f} mm")
    with col_c:
        st.metric(t("metric_cd"), f"{meter_details.get('Cd', 0):.5f}")
    col_d, col_e, col_f = st.columns(3)
    with col_d:
        st.metric(t("metric_dp_qmax"), f"{meter_details.get('dp_at_qmax_mbar', 0):.0f} mbar")
    with col_e:
        st.metric(t("metric_dp_at_qmin"), f"{meter_details.get('dp_at_qmin_mbar', 0):.1f} mbar")
    with col_f:
        st.metric(t("metric_dp_perm"), f"{meter_details.get('dp_permanent_mbar', 0):.0f} mbar")
    col_g, col_h, col_i = st.columns(3)
    with col_g:
        st.metric(t("metric_re"), f"{meter_details.get('Re', 0):.0f}")
    with col_h:
        st.metric(t("metric_turndown"), f"1:{meter_details.get('turndown_actual', 0):.0f}")
    with col_i:
        st.metric(t("metric_tap_type"), meter_details.get("tap_type_description", "").split("(")[0].strip())
    if meter_details.get("notes"):
        st.caption(meter_details["notes"])
    for adv in generate_design_advisories(meter_details.get("beta", 0),
                                          meter_details.get("dp_at_qmin_mbar", 0),
                                          meter_details.get("dp_design_mbar", dp_design),
                                          dp_attainable=meter_details.get("dp_attainable", True),
                                          dp_actual_mbar=meter_details.get("dp_actual_mbar")):
        if adv["level"] == "warning":
            st.warning(t(adv["key"]).format(**adv.get("values", {})))
        else:
            st.info(t(adv["key"]).format(**adv.get("values", {})))

elif "ultrasonic" in meter_key:
    from metering_designer.meters.ultrasonic import size_ultrasonic
    meter_details = size_ultrasonic(nps, qmax, qmin, oper_p_abs, oper_t, rho_oper, mu, rho_std,
                                    standard=_std_choice if _std_options else None)
    col_a, col_b, col_c = st.columns(3)
    with col_a:
        st.metric(t("metric_usm_config"), f"{meter_details.get('recommended_paths', 4)}-yollu")
    with col_b:
        st.metric(t("metric_vmax"), f"{meter_details.get('v_max_ms', 0):.1f} m/s")
    with col_c:
        st.metric(t("metric_meter_size"), f"NPS {meter_details.get('meter_size_nps', nps)}")
    col_d, col_e = st.columns(2)
    with col_d:
        st.metric(t("metric_kfactor"), f"{meter_details.get('k_factor_estimated', 0):.4f}")
    with col_e:
        st.metric(t("metric_unc"), f"±{meter_details.get('typical_uncertainty_pct', 0.4)}%")
    st.info(meter_details.get("sizing_note", ""))

elif "turbine" in meter_key:
    from metering_designer.meters.turbine import size_turbine
    meter_details = size_turbine(nps, qmax, qmin, oper_p_abs, oper_t, rho_oper, mu, rho_std)
    col_a, col_b, col_c = st.columns(3)
    with col_a:
        st.metric(t("metric_max_capacity"), f"{meter_details.get('q_act_max_m3h', 0):.0f} m³/h")
    with col_b:
        st.metric(t("metric_kfactor"), f"{int(meter_details.get('K_factor_pulses_per_m3', 0))} puls/m³")
    with col_c:
        st.metric(t("metric_bearing_life"), f"{meter_details.get('estimated_bearing_life_h', 0):.0f} h")
    col_d, col_e = st.columns(2)
    with col_d:
        st.metric(t("metric_turndown"), f"1:{meter_details.get('turndown_actual', 0):.0f}")
    with col_e:
        st.metric(t("metric_dp"), f"{meter_details.get('dp_estimate_mbar', 0):.1f} mbar")
    st.info(meter_details.get("sizing_note", ""))

elif "coriolis" in meter_key:
    from metering_designer.meters.coriolis import size_coriolis
    meter_details = size_coriolis(nps, qmax, qmin, oper_p_abs, oper_t, rho_oper, mu, rho_std)
    col_a, col_b, col_c = st.columns(3)
    with col_a:
        st.metric(t("metric_meter_size"), f"NPS {meter_details.get('meter_size_inches', 2)}\"")
    with col_b:
        st.metric(t("metric_capacity_use"), f"%{meter_details.get('capacity_percent', 0):.0f}")
    with col_c:
        st.metric(t("metric_dp"), f"{meter_details.get('dp_estimate_mbar', 0):.0f} mbar")
    col_d, col_e = st.columns(2)
    with col_d:
        st.metric(t("metric_zero_effect"), f"%{meter_details.get('zero_effect_at_qmin_pct', 0):.3f}")
    with col_e:
        st.metric(t("metric_mass_flow"), f"{meter_details.get('qm_max_kg_s', 0):.1f} kg/s")
    st.info(meter_details.get("sizing_note", ""))

elif "positive_displacement" in meter_key or "pd" in meter_key:
    from metering_designer.meters.pd_meter import size_pd_meter
    q_act_max = qmax * rho_std / rho_oper if rho_oper > 0 else qmax
    q_act_min = qmin * rho_std / rho_oper if rho_oper > 0 else qmin
    meter_details = size_pd_meter(nps, q_act_max, q_act_min, rho_oper, 5.0, oper_p_abs, oper_t)
    col_a, col_b, col_c = st.columns(3)
    with col_a:
        st.metric(t("metric_meter_size"), f"NPS {meter_details.get('meter_size_inches', nps)}\"")
    with col_b:
        st.metric(t("metric_capacity_use"), f"%{meter_details.get('capacity_percent', 0):.0f}")
    with col_c:
        st.metric(t("metric_kfactor"), f"{meter_details.get('K_factor_pulses_per_m3', 0)} puls/m³")
    col_d, col_e = st.columns(2)
    with col_d:
        st.metric(t("metric_slip"), f"%{meter_details.get('slip_pct_at_qmin', 0):.3f}")
    with col_e:
        st.metric(t("metric_dp"), f"{meter_details.get('delta_p_mbar', 0):.0f} mbar")
    st.info(meter_details.get("sizing_note", ""))

elif "vortex" in meter_key:
    from metering_designer.meters.vortex import size_vortex
    is_gas = proc.get("fluid_type", "gas") in ("doğal_gaz", "gas")
    meter_details = size_vortex(nps, qmax, qmin, oper_p_abs, oper_t, rho_oper, mu, rho_std, is_gas)
    col_a, col_b, col_c = st.columns(3)
    with col_a:
        st.metric(t("metric_vmax"), f"{meter_details.get('v_max_ms', 0):.1f} m/s")
    with col_b:
        st.metric(t("metric_frequency"), f"{meter_details.get('f_max_hz', 0):.0f} Hz")
    with col_c:
        st.metric(t("metric_kfactor"), f"{meter_details.get('K_factor_pulses_per_m3', 0)} puls/m³")
    col_d, col_e = st.columns(2)
    with col_d:
        st.metric(t("metric_turndown"), f"1:{meter_details.get('turndown_actual', 0):.0f}")
    with col_e:
        st.metric(t("metric_dp"), f"{meter_details.get('dp_mbar', 0):.1f} mbar")
    if not meter_details.get("velocity_ok", True):
        st.warning("Hız vortex sınırları dışında!")
    if not meter_details.get("frequency_ok", True):
        st.warning("Frekans çok düşük!")
    st.info(meter_details.get("notes", ""))

elif "v_cone" in meter_key or "vcone" in meter_key:
    from metering_designer.meters.vcone import size_v_cone
    is_gas = proc.get("fluid_type", "gas") in ("doğal_gaz", "gas")
    meter_details = size_v_cone(nps, qmax, qmin, oper_p_abs, oper_t, rho_oper, mu, rho_std, is_gas)
    col_a, col_b, col_c = st.columns(3)
    with col_a:
        st.metric(t("metric_beta_ratio"), f"{meter_details.get('beta', 0):.4f}")
    with col_b:
        st.metric(t("metric_cone_d"), f"{meter_details.get('d_cone_mm', 0):.1f} mm")
    with col_c:
        st.metric(t("metric_cd"), f"{meter_details.get('Cd', 0):.5f}")
    col_d, col_e = st.columns(2)
    with col_d:
        st.metric(t("metric_dp"), f"{meter_details.get('dp_mbar', 0):.0f} mbar")
    with col_e:
        st.metric(t("metric_dp_perm"), f"{meter_details.get('dp_perm_mbar', 0):.0f} mbar")
    st.info(meter_details.get("notes", ""))

# Merge instead of overwriting so selections like conditioner_selected survive page reruns
if not isinstance(st.session_state.get("engineering"), dict):
    st.session_state.engineering = {}
st.session_state.engineering["meter_details"] = meter_details
st.session_state.engineering["gas"] = gas

st.divider()

# ═══════════════ 2. BORU TASARIMI ═══════════════
st.subheader(t("engineering_pipe"))

pipe = calc_min_wall_thickness(design_p, design_t, od_mm, material)
if "error" not in pipe:
    col_a, col_b, col_c = st.columns(3)
    with col_a:
        st.metric(t("metric_min_wall"), f"{pipe.get('t_min_pressure_mm', 0):.2f} mm")
    with col_b:
        st.metric(t("metric_wall_corr"), f"{pipe.get('t_required_mm', 0):.2f} mm")
    with col_c:
        st.metric(t("metric_material"), material.replace("_", " "))
    if pipe.get("warning"):
        st.warning(pipe["warning"])
    burst_pressure_bar = pipe.get("burst_pressure_bar")
    if burst_pressure_bar:
        st.caption(f"Patlama Basıncı: {burst_pressure_bar:.0f} bar | Malzeme Max Sıcaklık: {pipe.get('material_max_temp_C', '?')}°C")

    # Schedule recommendation
    sched = recommend_schedule(nps, pipe.get("t_with_tolerance_mm", pipe.get("t_required_mm", 0)))
    if sched.get("recommended"):
        st.success(f"Önerilen: **{sched['recommended']['schedule_name']}** ({sched['recommended']['wall_mm']} mm) | NPS {nps} OD: {sched['od_mm']} mm")
        with st.expander("Diğer Schedule Seçenekleri"):
            for s in sched.get("available_schedules", []):
                st.caption(f"  {s['name']}: {s['wall']} mm")
    else:
        st.warning(sched.get("notes", ""))
    st.session_state.engineering["pipe"] = pipe
    st.session_state.engineering["schedule"] = sched
else:
    st.error(pipe.get("error"))

# Flange
flange = calc_flange_min_class(design_p, design_t, flange_group_for_material(material))
if "error" not in flange:
    st.metric("Flanş Sınıfı", f"Class {flange.get('flange_class', '?')}#")
    st.session_state.engineering["flange"] = flange
else:
    st.warning(flange.get("error"))

# Erosional velocity check
if rho_oper > 0 and rho_oper < 1000:
    D_m = od_mm / 1000
    A_m2 = math.pi * (D_m / 2) ** 2 if D_m > 0 else 0.01
    q_act = qmax * rho_std / rho_oper / 3600 if rho_oper > 0 else 0
    v_act = q_act / A_m2 if A_m2 > 0 else 0
    erosional = check_erosional_velocity(v_act, rho_oper)
    if erosional.get("ok") is False:
        st.warning(f"⚠️ {erosional.get('warning','Erozyonel hız aşıldı')}")
    else:
        st.caption(f"✅ Erozyonel Hız: {v_act:.1f} m/s < {erosional.get('v_erosional_m_s',0):.1f} m/s (API RP 14E, C={erosional.get('C_factor','?')})")

st.divider()

# ═══════════════ 3. AKIŞ DÜZENLEYICI SEÇIMI ═══════════════
st.subheader(t("engineering_conditioner"))
st.caption(t("engineering_conditioner_score_caption"))

up_conf = proc.get("upstream_config", "single_bend_90")
site_limit = req.get("site_length_limit_m", 0.0)

# Baseline straight-pipe requirement (no conditioner)
sp_base = calc_straight_pipe(meter_key, nps, up_conf)

# Conditioner options
conditioner_results = score_all_conditioners(meter_key, nps, up_conf, site_limit, sp_base.get("total_required_m", 4.0))
if conditioner_results:
    st.session_state.engineering["conditioner_scores"] = conditioner_results

cond_options = ["none"] + [c["key"] for c in conditioner_results]
cond_labels = {"none": t("engineering_conditioner_none")}
for c in conditioner_results:
    cond_labels[c["key"]] = f"{c['name_tr']} ({c['total_score']:.0f}/100)"

prev_sel = st.session_state.engineering.get("conditioner_selected", "none")
sel_idx = cond_options.index(prev_sel) if prev_sel in cond_options else 0
cond_key = st.selectbox(t("engineering_conditioner_select"), cond_options,
                        format_func=lambda x: cond_labels.get(x, x), index=sel_idx, key="eng_conditioner")
if cond_key == "none":
    cond_key = None
st.session_state.engineering["conditioner_selected"] = cond_key

# Straight pipe for the actual selection
sp = sp_base
if cond_key:
    sp = calc_straight_pipe(meter_key, nps, up_conf, with_conditioner=cond_key)
st.session_state.engineering["straight_pipe"] = sp

col_s1, col_s2, col_s3 = st.columns(3)
with col_s1:
    st.metric(t("engineering_straight_needed"), f"{sp.get('total_required_m', 0):.2f} m")
with col_s2:
    st.metric(t("engineering_site_limit"), f"{site_limit} m" if site_limit > 0 else t("engineering_unlimited"))
with col_s3:
    if sp.get("with_conditioner"):
        st.metric("Upstream / Downstream",
                  f"{sp['upstream_required_diameters']:.0f}D / {sp['downstream_required_diameters']:.0f}D")
    else:
        st.metric("Upstream / Downstream",
                  f"{sp['upstream_required_diameters']:.0f}D / {sp['downstream_required_diameters']:.0f}D")

if sp.get("conditioner_notes"):
    st.caption(f"📜 {sp['conditioner_notes']}")

if conditioner_results:
    cond_data = []
    for c in conditioner_results[:4]:
        cond_data.append({
            t("category_legend"): c["name_tr"],
            t("score_value"): f"{c['total_score']:.0f}",
            "K": c["k_factor"],
            t("reduction_col"): f"%{c['reduction_pct']:.0f}",
            t("iso_compliant_col"): "✅" if c["iso_compliant"] else "❌",
            t("eff_length_col"): c["effective_length_m"],
        })
    st.dataframe(cond_data, hide_index=True, use_container_width=True)

st.divider()

# ═══════════════ 4. Emniyet & Metroloji ═══════════════
st.subheader(t("engineering_safety"))


col_ex, col_sil, col_unc = st.columns(3)
with col_ex:
    ex = classify_ex(fluid_type=proc.get("fluid_type", "gas"), h2s=req.get("h2s", False),
                     has_gas_detection=req.get("has_gas_detection", True))
    st.metric("Ex Zone", ex.get("zone", "-"))
    st.caption(f"Grup {ex.get('gas_group', '-')} | T{ex.get('temperature_class', '3').replace('T', '')} | IP66")

with col_sil:
    sil = assess_sil(consequence="serious" if proc.get("service_type") == "custody_transfer" else "minor")
    st.metric("SIL", sil.get("sil_rating", "-"))

with col_unc:
    unc = calc_uncertainty_budget(meter_key)
    st.metric("Belirsizlik (k=2)", f"±{unc.get('expanded_uncertainty_k2_95pct', 0):.3f}%")

st.session_state.engineering["ex"] = ex
st.session_state.engineering["sil"] = sil
st.session_state.engineering["uncertainty"] = unc

st.divider()

# ═══════════════ 5. ENSTRÜMAN YERLEŞİMİ + ŞEMATİK ═══════════════
st.subheader(t("engineering_instrument_layout"))
st.caption(t("engineering_instrument_caption"))

inst_type_labels = INSTRUMENT_TYPE_LABELS_EN if lang == "en" else INSTRUMENT_TYPE_LABELS_TR
layout = compute_instrument_layout(meter_key, nps, conditioner_key=cond_key)
st.session_state.engineering["instrument_layout"] = layout

inst_rows = []
for inst in layout["instruments"]:
    inst_rows.append({
        t("instrument_type_label"): inst_type_labels.get(inst["type"], inst["type"]),
        t("instrument_count_label"): inst["count"],
        t("instrument_tag_label"): ", ".join(inst["tag_list"]),
        t("instrument_pos_label"): f"{inst['position_D']:+.1f}D",
        t("instrument_pos_m_label"): f"{inst['position_m']:.2f} m",
        t("instrument_side_label"): t(inst["side"]) if inst["side"] in ("upstream", "downstream") else inst["side"],
        t("instrument_std_label"): inst["standard"],
    })
st.dataframe(inst_rows, hide_index=True, use_container_width=True)

if layout.get("notes"):
    for n in layout["notes"]:
        st.caption(f"📜 {n}")

st.divider()
st.subheader(t("engineering_schematic"))
st.caption(t("engineering_schematic_caption"))

_tab_2d, _tab_3d = st.tabs([
    t("engineering_schematic"),
    "🧊 3D İstasyon Görünümü" if lang != "en" else "🧊 3D Station View",
])

with _tab_2d:
    try:
        _up_conf_label = up_conf.replace("_", " ").title()
        _fig = render_schematic(meter_key, nps, upstream_config=up_conf,
                                conditioner_key=cond_key, straight_pipe=sp,
                                lang=lang, upstream_config_label=_up_conf_label)
        st.pyplot(_fig)
        _fig.clf()
    except Exception as e:
        st.warning(f"Şematik oluşturulamadı: {e}")

with _tab_3d:
    try:
        _rec_wall = (st.session_state.engineering.get("schedule") or {}).get("recommended", {}).get("wall_mm", 8.18)
        _fig3d = _cached_3d_scene(
            meter_key=meter_key,
            nps=int(nps),
            wall_mm=float(_rec_wall or 8.18),
            upstream_config=str(up_conf),
            conditioner_key=cond_key,
            up_D=float(sp.get("upstream_required_diameters")) if sp and sp.get("upstream_required_diameters") is not None else None,
            down_D=float(sp.get("downstream_required_diameters")) if sp and sp.get("downstream_required_diameters") is not None else None,
            beta=float(meter_details.get("beta")) if isinstance(meter_details, dict) and meter_details.get("beta") is not None else None,
            lang=lang,
        )
        st.plotly_chart(_fig3d, use_container_width=True)
        st.download_button(
            "📥 3D Modeli İndir (HTML)" if lang != "en" else "📥 Download 3D Model (HTML)",
            data=scene_to_html_bytes(_fig3d),
            file_name=f"station_3d_nps{nps}_{meter_key}.html",
            mime="text/html",
            key="dl_3d_html",
        )
    except Exception as e:
        st.warning(f"3D görünüm oluşturulamadı: {e}")

st.divider()

# Gezinme
col_n1, col_n2 = st.columns(2)
with col_n1:
    if st.button("⬅️ Sonuçlara Dön", use_container_width=True, key="nav_eng_back_literal"):
        st.session_state.page = "results"
        st.rerun()
with col_n2:
    if st.button("📄 Raporu Görüntüle", use_container_width=True, type="primary", key="nav_eng_report"):
        st.session_state.page = "report"
        st.rerun()
