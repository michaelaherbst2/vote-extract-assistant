
import streamlit as st


def apply_styles():
    st.markdown("""
    <style>
    @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap');

    .stApp {
        background-color: #f4f6f9;
        font-family: 'Inter', sans-serif;
    }

    .block-container {
        padding-top: 2rem;
        padding-bottom: 2rem;
        max-width: 1600px;
    }

    [data-testid="stSidebar"] {
        background-color: #172536;
        border-right: 1px solid #26384c;
    }

    [data-testid="stSidebar"] {
    color: #ffffff;
}

    [data-testid="stSidebar"] label,
    [data-testid="stSidebar"] p,
    [data-testid="stSidebar"] button {
        color: #ffffff !important;
    }

    [data-testid="stSidebar"] input,
    [data-testid="stSidebar"] [data-baseweb="select"] * {
        color: #172536 !important;
    }

    [data-testid="stSidebar"] [data-testid="stVerticalBlock"] {
        gap: 0.65rem;
    }

    [data-testid="stSidebar"] .stButton button {
        min-height: 38px;
        padding: 8px 12px;
    }

    [data-testid="stSidebar"] .stButton button {
        background-color: #26384c;
        border: none;
        text-align: left;
        justify-content: flex-start;
        width: 100%;
        padding: 12px 16px;
    }

    [data-testid="stSidebar"] .stButton button:hover {
        background-color: #3b5068;
    }

    .brand {
        display: flex;
        align-items: center;
        gap: 14px;
        margin-bottom: 30px;
    }

    .ap-logo {
        background: white;
        color: black !important;
        font-size: 30px;
        font-weight: 800;
        padding: 3px 10px;
        border-bottom: 5px solid #e51b23;
    }

    .brand-name {
        font-size: 17px;
        font-weight: 700;
        line-height: 1.4;
    }

    .nav-label {
        font-size: 11px;
        font-weight: 700;
        letter-spacing: 1.5px;
        opacity: 0.6;
        margin: 25px 0 10px;
    }

    .page-title {
        font-size: 30px;
        font-weight: 800;
        color: #172536;
        margin-bottom: 4px;
    }

    .page-subtitle {
        font-size: 14px;
        color: #64748b;
        margin-bottom: 25px;
    }

    .metric-card {
        background: white;
        border: 1px solid #e2e8f0;
        border-radius: 12px;
        padding: 22px;
        min-height: 130px;
        box-shadow: 0 2px 5px rgba(0,0,0,0.03);
    }

    .metric-label {
        font-size: 13px;
        color: #64748b;
        font-weight: 600;
    }

    .metric-value {
        font-size: 36px;
        font-weight: 800;
        color: #172536;
        margin-top: 10px;
    }

    .metric-detail {
        font-size: 12px;
        color: #64748b;
        margin-top: 5px;
    }

    .stButton button {
        border-radius: 7px;
        font-weight: 600;
        min-height: 42px;
    }

    [data-testid="stFileUploader"] {
        background-color: white;
        border: 1px dashed #94a3b8;
        border-radius: 12px;
        padding: 20px;
    }

    [data-testid="stVerticalBlockBorderWrapper"] {
        background-color: white;
        border-radius: 10px;
    }

    .footer {
        color: #94a3b8;
        font-size: 12px;
        padding-top: 20px;
        border-top: 1px solid #e2e8f0;
        margin-top: 40px;
    }

    #MainMenu {
        visibility: hidden;
    }

    footer {
        visibility: hidden;
    }
    </style>
    """, unsafe_allow_html=True)


def page_header(title, subtitle):
    st.markdown(
        f'<div class="page-title">{title}</div>'
        f'<div class="page-subtitle">{subtitle}</div>',
        unsafe_allow_html=True
    )


def metric_card(label, value, detail):
    st.markdown(f"""
        <div class="metric-card">
            <div class="metric-label">{label}</div>
            <div class="metric-value">{value}</div>
            <div class="metric-detail">{detail}</div>
        </div>
    """, unsafe_allow_html=True)
