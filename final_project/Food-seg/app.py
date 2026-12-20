from __future__ import annotations

import html
import json
import hashlib
from pathlib import Path

import streamlit as st
from PIL import Image

from inference import get_model_bundle, predict_image, validate_deployment_files

st.set_page_config(
    page_title="NutriFit AI | Egyptian Food Recognition",
    page_icon="🥗",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown(
    """
    <style>
      @import url('https://fonts.googleapis.com/css2?family=Cairo:wght@400;500;600;700;800&family=Inter:wght@400;500;600;700;800&display=swap');
      html, body, [class*="css"] { font-family: 'Inter', 'Cairo', sans-serif; }
      .stApp { background: radial-gradient(circle at 8% 0%, rgba(20,184,166,.13), transparent 27%), #0b1220; }
      [data-testid="stHeader"] { background: rgba(11,18,32,.85); }
      [data-testid="stSidebar"] { background: #101a2c; border-right: 1px solid rgba(148,163,184,.15); }
      .hero { padding: 1.3rem 1.5rem; border: 1px solid rgba(148,163,184,.20); border-radius: 22px;
              background: linear-gradient(125deg, rgba(15,118,110,.24), rgba(30,41,59,.88) 55%, rgba(15,23,42,.96));
              margin-bottom: 1.2rem; }
      .eyebrow { color:#5eead4; text-transform:uppercase; letter-spacing:.16em; font-size:.72rem; font-weight:800; }
      .hero h1 { font-size:2rem; color:#f8fafc; margin:.35rem 0 .35rem; font-weight:800; }
      .hero p { color:#cbd5e1; margin:0; font-size:.96rem; }
      .panel { background:rgba(15,23,42,.82); border:1px solid rgba(148,163,184,.18); border-radius:18px; padding:1.05rem 1.15rem; }
      .result-name { color:#f8fafc; font-size:1.65rem; font-weight:800; line-height:1.25; margin:.15rem 0; }
      .muted { color:#94a3b8; font-size:.86rem; }
      .pill { display:inline-block; padding:.35rem .65rem; margin:.18rem .25rem .18rem 0; border-radius:999px;
              background:rgba(20,184,166,.12); border:1px solid rgba(45,212,191,.23); color:#99f6e4; font-size:.82rem; }
      .pill-soft { display:inline-block; padding:.32rem .62rem; margin:.18rem .25rem .18rem 0; border-radius:999px;
              background:rgba(148,163,184,.10); border:1px solid rgba(148,163,184,.18); color:#cbd5e1; font-size:.80rem; }
      .section-title { color:#e2e8f0; font-size:1.02rem; font-weight:750; margin:.3rem 0 .65rem; }
      .small-note { color:#94a3b8; font-size:.78rem; line-height:1.55; }
      .ok-note { border-left:3px solid #2dd4bf; padding:.55rem .8rem; background:rgba(20,184,166,.08); border-radius:8px; color:#ccfbf1; }
      .warn-note { border-left:3px solid #fbbf24; padding:.55rem .8rem; background:rgba(245,158,11,.08); border-radius:8px; color:#fde68a; }
      div[data-testid="stMetric"] { background:rgba(15,23,42,.8); border:1px solid rgba(148,163,184,.16); padding:.8rem; border-radius:14px; }
      .stButton > button[kind="primary"] { background:linear-gradient(90deg,#0f766e,#14b8a6); border:0; color:#06221f; font-weight:800; border-radius:12px; }
      .stDownloadButton > button { border-radius:11px; }
      hr { border-color:rgba(148,163,184,.18); }
    </style>
    """,
    unsafe_allow_html=True,
)


def pills(items, soft: bool = False) -> str:
    if not items:
        return '<span class="muted">Not available</span>'
    cls = "pill-soft" if soft else "pill"
    return "".join(f'<span class="{cls}">{html.escape(str(x))}</span>' for x in items)


# Sidebar: model facts and intended scope.
with st.sidebar:
    st.markdown("## 🥗 NutriFit AI")
    st.caption("Food Vision · Motmaen Egyptian Food Classifier")
    st.markdown("---")
    try:
        deployment = validate_deployment_files()
        metrics = deployment.get("metrics", {})
        st.success("Model checkpoint found")
        st.markdown("**Model file**")
        st.code("models/nutrifit_motmaen_classifier.keras", language="text")
        st.markdown("**Supported classes**")
        for name in deployment["class_names"]:
            meta = deployment["class_metadata"][name]
            st.write(f"• {meta['name_ar']} · {name}")
        if metrics:
            st.markdown("---")
            st.markdown("**Recorded test results**")
            c1, c2 = st.columns(2)
            c1.metric("Accuracy", f"{metrics.get('test_accuracy', 0) * 100:.2f}%")
            c2.metric("Macro-F1", f"{metrics.get('test_macro_f1', 0):.3f}")
            st.caption("Values read from the supplied training report; not recalculated by this web app.")
    except Exception as exc:
        st.error(f"Deployment files are incomplete: {exc}")
        st.stop()
    st.markdown("---")
    st.caption("This demo recognizes only the nine classes listed above. It is not an open-world food detector.")

st.markdown(
    """
    <div class="hero">
      <div class="eyebrow">NUTRITION · COMPUTER VISION · EGYPT</div>
      <h1>Egyptian Food Recognition</h1>
      <p>Upload a meal photo to identify the most likely Egyptian dish and view its cuisine profile, typical ingredients and model confidence.</p>
    </div>
    """,
    unsafe_allow_html=True,
)

try:
    with st.spinner("Loading NutriFit model..."):
        bundle = get_model_bundle()
except Exception as exc:
    st.error("The model could not be loaded. Check the model file and dependencies.")
    st.exception(exc)
    st.stop()

left, right = st.columns([1.02, 1.18], gap="large")
with left:
    st.markdown('<div class="section-title">① Upload your food image</div>', unsafe_allow_html=True)
    upload_tab, camera_tab = st.tabs(["📁 Upload image", "📷 Camera"])
    with upload_tab:
        uploaded = st.file_uploader(
            "Choose a meal photo",
            type=["jpg", "jpeg", "png", "webp"],
            help="Use a clear photo with the meal visible. Maximum file size: 12 MB.",
            label_visibility="collapsed",
        )
    with camera_tab:
        camera_image = st.camera_input("Take a photo of your meal")
    image_file = uploaded if uploaded is not None else camera_image

    if image_file is not None:
        current_bytes = image_file.getvalue()
        current_signature = hashlib.sha256(current_bytes).hexdigest()
        if st.session_state.get("last_image_signature") != current_signature:
            st.session_state.pop("last_report", None)
            st.session_state["last_image_signature"] = current_signature
        try:
            image_file.seek(0)
            preview = Image.open(image_file).convert("RGB")
            st.image(preview, caption="Image ready for analysis", use_container_width=True)
            st.caption(f"{preview.width} × {preview.height} pixels")
        except Exception:
            st.error("This image could not be previewed. Please choose another file.")
            image_file = None
    else:
        st.markdown(
            '<div class="panel"><div style="font-size:2.2rem">🍽️</div><b style="color:#e2e8f0">Your meal preview will appear here</b><p class="muted">Upload JPG, PNG or WEBP, or use your camera.</p></div>',
            unsafe_allow_html=True,
        )

    threshold = st.slider("Low-confidence review threshold", 0.30, 0.90, 0.55, 0.05)
    analyze = st.button("Analyze meal  →", type="primary", use_container_width=True, disabled=image_file is None)

with right:
    st.markdown('<div class="section-title">② Recognition report</div>', unsafe_allow_html=True)
    if analyze and image_file is not None:
        with st.spinner("Analyzing image..."):
            try:
                image_file.seek(0)
                report = predict_image(image_file, bundle=bundle, top_k=3, review_threshold=threshold)
                st.session_state["last_report"] = report
                st.session_state["last_image_name"] = getattr(image_file, "name", "uploaded_image")
            except Exception as exc:
                st.error(f"Could not analyze this image: {exc}")
                st.stop()

    report = st.session_state.get("last_report")
    if report:
        food = report["food"]
        recognition = report["recognition"]
        ingredients = report["ingredients"]
        st.markdown(
            f'''<div class="panel">
              <div class="eyebrow">PREDICTED DISH</div>
              <div class="result-name">{html.escape(food.get("name_ar") or food.get("name_en") or "Unknown")}</div>
              <div style="color:#cbd5e1;font-size:1rem">{html.escape(food.get("name_en") or "")}</div>
              <div style="margin-top:.75rem">{pills([food.get("country_association", "Not available"), food.get("cuisine", "Cuisine not available")])}</div>
            </div>''',
            unsafe_allow_html=True,
        )
        m1, m2 = st.columns(2)
        m1.metric("Model confidence", f"{recognition['confidence_percent']:.2f}%")
        m2.metric("Model class", recognition["predicted_label"])
        if recognition["review_status"] == "needs_review_low_confidence":
            st.markdown('<div class="warn-note">Low confidence: treat this result as uncertain and review the image.</div>', unsafe_allow_html=True)
        else:
            st.markdown('<div class="ok-note">Prediction returned by the trained classifier.</div>', unsafe_allow_html=True)
        st.markdown('<div class="section-title">Top predictions</div>', unsafe_allow_html=True)
        for pred in recognition["top_predictions"]:
            st.write(f"**{pred['name_ar']}** · {pred['confidence_percent']:.2f}%")
            st.progress(float(pred["confidence"]))
    else:
        st.markdown(
            '<div class="panel"><div style="font-size:2.2rem">🔎</div><b style="color:#e2e8f0">Waiting for an image</b><p class="muted">After you press Analyze, the predicted dish and confidence will appear here.</p></div>',
            unsafe_allow_html=True,
        )

if report:
    st.markdown("---")
    st.markdown('<div class="section-title">③ Dish details</div>', unsafe_allow_html=True)
    detail_left, detail_right = st.columns(2, gap="large")
    with detail_left:
        st.markdown('<div class="panel"><div class="section-title">Typical ingredients</div>' + pills(report["ingredients"].get("items", [])) + '</div>', unsafe_allow_html=True)
        optional_items = report["ingredients"].get("optional_items", [])
        st.markdown('<div class="panel"><div class="section-title">Optional ingredients</div>' + pills(optional_items, soft=True) + '</div>', unsafe_allow_html=True)
    with detail_right:
        st.markdown('<div class="panel"><div class="section-title">Cuisine & origin</div>' +
                    f'<p style="color:#e2e8f0">{html.escape(report["food"].get("origin_note") or "No origin note available.")}</p>' +
                    '<p class="small-note">Country association refers to the dish/cuisine. It does not indicate where the ingredients were grown or produced.</p></div>',
                    unsafe_allow_html=True)
        allergens = report["ingredients"].get("potential_allergens", [])
        st.markdown('<div class="panel"><div class="section-title">Potential allergens</div>' + pills(allergens, soft=True) +
                    '<p class="small-note">These are typical-recipe references, not a guarantee of the exact ingredients in the uploaded meal.</p></div>',
                    unsafe_allow_html=True)

    st.markdown("---")
    st.markdown('<div class="section-title">④ Nutrition information</div>', unsafe_allow_html=True)
    st.info("Nutrition values are not calculated yet. The image classifier does not measure portion weight or confirm the recipe. We will populate calories and macros after connecting a verified recipe, ingredient quantities and serving size.")
    st.markdown("---")
    json_text = json.dumps(report, ensure_ascii=False, indent=2)
    dl1, dl2 = st.columns([1, 3])
    with dl1:
        st.download_button(
            "⬇ Download JSON report",
            data=json_text.encode("utf-8"),
            file_name="nutrifit_food_report.json",
            mime="application/json",
            use_container_width=True,
        )
    with dl2:
        with st.expander("View raw JSON response"):
            st.json(report)
    with st.expander("Model limitations & interpretation"):
        for item in report.get("limitations", []):
            st.write(f"• {item}")

st.markdown("---")
st.markdown(
    '<p class="small-note" style="text-align:center">NutriFit AI · Motmaen Egyptian Food Classifier · Demo / Model validation interface</p>',
    unsafe_allow_html=True,
)
